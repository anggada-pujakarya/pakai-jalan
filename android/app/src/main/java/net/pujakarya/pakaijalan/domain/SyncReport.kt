package net.pujakarya.pakaijalan.domain

/** What changed between the feed you had and the feed you just downloaded. */
data class SyncReport(
    val atMillis: Long,
    val crawlAt: String?,
    val sameCrawl: Boolean,
    val added: List<String>,
    val updated: List<String>,
    val removed: Int,
    val logosChanged: Int,
    val newEvents: List<String> = emptyList(),
    val newDeals: List<String> = emptyList(),
) {
    val hasChanges: Boolean get() = added.isNotEmpty() || updated.isNotEmpty() || removed > 0 || logosChanged > 0 ||
        newEvents.isNotEmpty() || newDeals.isNotEmpty()

    /** Short log lines for the pop-up and the sync history. */
    fun lines(): List<String> {
        val crawl = DateFormats.syncStamp(crawlAt) ?: "—"
        val out = mutableListOf(
            if (sameCrawl && !hasChanges) "Already up to date · last crawl $crawl" else "Feed updated · crawled $crawl"
        )
        if (added.isNotEmpty()) out += "+${added.size} new: " + preview(added)
        if (updated.isNotEmpty()) out += "${updated.size} updated: " + preview(updated)
        if (removed > 0) out += "$removed removed"
        if (newEvents.isNotEmpty()) out += "+${newEvents.size} event${if (newEvents.size == 1) "" else "s"}: " + preview(newEvents)
        if (newDeals.isNotEmpty()) out += "+${newDeals.size} brand deal${if (newDeals.size == 1) "" else "s"}: " + preview(newDeals)
        if (logosChanged > 0) out += "$logosChanged brand logo${if (logosChanged == 1) "" else "s"} updated"
        if (!hasChanges && !sameCrawl) out += "No changes in your feed"
        return out
    }

    private fun preview(names: List<String>): String =
        names.take(3).joinToString(", ") + if (names.size > 3) " +${names.size - 3} more" else ""
}

object SyncDiff {
    fun compute(old: FeedSnapshot, new: FeedSnapshot, nowMillis: Long): SyncReport {
        val before = old.allItems.associateBy { it.id }
        val after = new.allItems.associateBy { it.id }
        val added = after.keys.filter { it !in before }.mapNotNull { after[it]?.modelName }
        val updated = after.values.filter { n ->
            val o = before[n.id] ?: return@filter false
            o.images != n.images || o.status != n.status || o.releaseDate != n.releaseDate ||
                o.modelName != n.modelName || o.metrics.articleCount != n.metrics.articleCount ||
                kotlin.math.abs(o.metrics.hotScore - n.metrics.hotScore) >= 5.0
        }.map { it.modelName }
        val removed = before.keys.count { it !in after }
        val oldLogos = old.brands.associate { it.id to it.logoUrl }
        val logos = new.brands.count { b -> oldLogos.containsKey(b.id) && oldLogos[b.id] != b.logoUrl }
        val sameCrawl = old.meta?.lastCrawlAt != null && old.meta.lastCrawlAt == new.meta?.lastCrawlAt
        // First load from the bundled snapshot: everything would look "new" — report counts only
        val firstSync = old.allItems.isEmpty()
        return SyncReport(
            atMillis = nowMillis,
            crawlAt = new.meta?.lastCrawlAt,
            sameCrawl = sameCrawl,
            added = if (firstSync) emptyList() else added,
            updated = if (firstSync) emptyList() else updated,
            removed = if (firstSync) 0 else removed,
            logosChanged = if (firstSync) 0 else logos,
            newEvents = if (firstSync) emptyList() else new.events.filter { e -> old.events.none { it.id == e.id } }.map { it.title },
            newDeals = if (firstSync) emptyList() else new.deals.filter { d -> old.deals.none { it.id == d.id } }.map { it.title },
        )
    }
}

/** A photo correction made on this phone (applied instantly; optionally published to the feed). */
data class LocalFix(val images: List<String>, val hidePhotos: Boolean)

object PhotoLinks {
    private val driveId = Regex("""drive\.google\.com/(?:file/d/|open\?id=|uc\?(?:.*&)?id=|thumbnail\?id=)([\w-]{20,})""")

    /** Accepts a direct https image link or a Google Drive share link → "https://…" or "drive:<id>". */
    fun normalize(input: String): String? {
        val s = input.trim().removeSurrounding("<", ">")
        if (s.startsWith("drive:") && s.length > 26) return s
        driveId.find(s)?.let { return "drive:${it.groupValues[1]}" }
        return if (Regex("""^https://\S+\.\S+$""").matches(s)) s else null
    }

    /** What the app can load: Drive files are shown through Drive's public thumbnail endpoint. */
    fun displayUrl(ref: String): String =
        if (ref.startsWith("drive:")) "https://drive.google.com/thumbnail?id=${ref.removePrefix("drive:")}&sz=w1600" else ref

    fun applyFixes(snapshot: FeedSnapshot, fixes: Map<String, LocalFix>): FeedSnapshot {
        if (fixes.isEmpty()) return snapshot
        fun fix(items: List<FeedItem>) = items.map { item ->
            val f = fixes[item.id] ?: return@map item
            item.copy(images = if (f.hidePhotos) emptyList() else f.images.map(::displayUrl).take(3))
        }
        return snapshot.copy(
            items = fix(snapshot.items),
            otherItems = fix(snapshot.otherItems),
            otherRecent = fix(snapshot.otherRecent),
            otherAnticipated = fix(snapshot.otherAnticipated),
        )
    }

    /** Prefilled GitHub issue that the import workflow turns into a permanent feed fix. */
    fun issueUrl(repo: String, item: FeedItem, refs: List<String>, removed: List<String>): String {
        val body = buildString {
            append("card_id: ").append(item.id).append('\n')
            append("model: ").append(item.modelName).append('\n')
            if (refs.isEmpty()) {
                append("action: hide photos\n")
            } else {
                append("images:\n")
                refs.forEach { append(it).append('\n') }
            }
            removed.filter { it.startsWith("https://") && "drive.google.com" !in it }.forEach { append("block: ").append(it).append('\n') }
            append("\n(Sent from the Pakai Jalan app — submitting this issue updates the feed for everyone.)")
        }
        fun enc(s: String) = java.net.URLEncoder.encode(s, "UTF-8").replace("+", "%20")
        return "https://github.com/$repo/issues/new?title=${enc("photo-fix: ${item.id}")}&body=${enc(body)}"
    }
}
