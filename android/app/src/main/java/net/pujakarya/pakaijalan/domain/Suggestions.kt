package net.pujakarya.pakaijalan.domain

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull

/** What a suggestion changes. [line] is the key the import workflow reads. */
enum class SuggestField(val label: String, val line: String, val forBrand: Boolean = false, val global: Boolean = false) {
    PRICE("Price", "price"),
    LINK("Official product link", "link"),
    SIZES("Sizes", "sizes"),
    PHOTOS("Photos", "photos"),
    HIDE_PHOTOS("Hide photos", "hide photos"),
    BLOCK("Wrong photo", "block"),
    REFERENCE("Reference link", "reference"),
    WEBSITE("Brand website", "website", forBrand = true),
    BRAND_SIZES("Brand size range", "sizes", forBrand = true),
    BRAND_SOURCE("Brand source", "source", forBrand = true),
    BRAND_LOGO("Brand logo", "logo", forBrand = true),
    /** target = domain, value = trusted | low | blocked | watch */
    SOURCE_SITE("Source site", "source", global = true),
    /** target = brand id, value = "TYPE|model|url|photo|note" */
    SPOTTED("Spotted post", "spot", global = true),
    /** target = brand slug, value = BrandSuggest.encode(draft) */
    NEW_BRAND("New brand", "newbrand", global = true),
}

/** Source-site choices: watch = search this site every crawl. */
enum class SiteRule(val value: String, val label: String) {
    WATCH("watch", "Watch for news"),
    TRUSTED("trusted", "Trusted source"),
    LOW("low", "Low quality (needs confirmation)"),
    BLOCKED("blocked", "Block"),
}

/** What a shared post is about. */
enum class SpotType(val label: String) { RELEASE("Release"), RUMOR("Rumor"), PROMO("Promo"), EVENT("Event") }

/** One entry in the Suggestions outbox (card or brand fix waiting to be sent in a batch). */
data class Suggestion(
    val targetId: String,
    val field: SuggestField,
    val value: String,
    val label: String,
    val createdAt: Long,
) {
    val key: String get() = "${if (this.field.forBrand) "brand" else "card"}:$targetId:${this.field.name}"

    /** "card: kanky-nxt-2026 | price: Rp 1.299.000" — the import workflow reads these lines. */
    fun toLine(): String {
        val v = value.replace('\n', ' ').trim()
        return when (this.field) {
            SuggestField.HIDE_PHOTOS -> "card: $targetId | hide photos"
            SuggestField.SOURCE_SITE -> if (v == "watch") "site: $targetId | watch" else "source: $targetId | $v"
            SuggestField.NEW_BRAND -> BrandSuggest.line(value)
            SuggestField.SPOTTED -> {
                val p = v.split('|')
                buildString {
                    append("spot: ").append(targetId).append(" | ").append(p.getOrElse(0) { "RELEASE" }.lowercase())
                    append(" | ").append(p.getOrElse(1) { "" }).append(" | ").append(p.getOrElse(2) { "" })
                    p.getOrNull(3)?.takeIf { it.isNotBlank() }?.let { append(" | photo: ").append(it) }
                    p.getOrNull(4)?.takeIf { it.isNotBlank() }?.let { append(" | note: ").append(it) }
                }
            }
            else -> "${if (this.field.forBrand) "brand" else "card"}: $targetId | ${this.field.line}: $v"
        }
    }
}

object Suggestions {
    private const val MAX_URL = 7000

    /** Validates and normalises user input; null = not acceptable (with [error] explaining why). */
    fun normalize(field: SuggestField, raw: String): Pair<String?, String?> {
        val s = raw.trim()
        return when (field) {
            SuggestField.PRICE -> {
                val digits = s.filter { it.isDigit() }
                val n = digits.toLongOrNull()
                if (n == null || n < 10_000) null to "Type the price in rupiah, e.g. 499000"
                else "Rp " + "%,d".format(java.util.Locale.US, n).replace(',', '.') to null
            }
            SuggestField.LINK, SuggestField.WEBSITE, SuggestField.REFERENCE, SuggestField.BRAND_SOURCE ->
                if (Regex("""^https?://\S+\.\S+$""").matches(s)) s to null else null to "Paste a full link starting with https://"
            SuggestField.BRAND_LOGO ->
                PhotoLinks.normalize(s)?.let { it to null } ?: (null to "Paste a https:// image link or a Google Drive link")
            SuggestField.SOURCE_SITE ->
                if (SiteRule.entries.any { it.value == s }) s to null else null to "Pick what to do with this site"
            SuggestField.SPOTTED -> s to null
            SuggestField.NEW_BRAND -> BrandSuggest.check(BrandSuggest.decode(s)).let { e -> if (e == null) s to null else null to e }
            SuggestField.SIZES, SuggestField.BRAND_SIZES -> {
                val m = Regex("""^(?:EU\s*)?(\d{2}(?:[.,]5)?)\s*(?:-|–|s/?d|sampai|to)\s*(\d{2}(?:[.,]5)?)$""", RegexOption.IGNORE_CASE).find(s)
                when {
                    m != null -> "EU ${m.groupValues[1]} - ${m.groupValues[2]}" to null
                    s.length in 2..60 -> s to null
                    else -> null to "Type a size range, e.g. 39-44"
                }
            }
            SuggestField.PHOTOS -> {
                val refs = s.split(Regex("""[,\s]+""")).mapNotNull { PhotoLinks.normalize(it) }
                if (refs.isEmpty()) null to "Paste a https:// image link or a Google Drive link" else refs.take(3).joinToString(", ") to null
            }
            SuggestField.HIDE_PHOTOS -> "yes" to null
            SuggestField.BLOCK -> if (s.startsWith("https://")) s to null else null to "Not a https:// link"
        }
    }

    /** Adds or replaces (same card + field) an entry. */
    fun upsert(list: List<Suggestion>, s: Suggestion): List<Suggestion> {
        val clash = when (s.field) {
            SuggestField.PHOTOS -> setOf(SuggestField.PHOTOS, SuggestField.HIDE_PHOTOS)
            SuggestField.HIDE_PHOTOS -> setOf(SuggestField.PHOTOS, SuggestField.HIDE_PHOTOS)
            else -> setOf(s.field)
        }
        // several of these can coexist for one target (each link / post is its own entry)
        val multi = s.field in setOf(SuggestField.BLOCK, SuggestField.REFERENCE, SuggestField.BRAND_SOURCE, SuggestField.SPOTTED)
        val keep = list.filterNot {
            it.targetId == s.targetId && it.field in clash && it.field.forBrand == s.field.forBrand &&
                !(multi && it.value != s.value)
        }
        return keep + s
    }

    fun body(batch: List<Suggestion>): String = buildString {
        batch.forEach { append(it.toLine()).append('\n') }
        append("\n(${batch.size} suggestion${if (batch.size == 1) "" else "s"} sent from the Pakai Jalan app. ")
        append("Submitting this issue updates the feed for everyone.)")
    }

    private fun enc(s: String) = java.net.URLEncoder.encode(s, "UTF-8").replace("+", "%20")

    /**
     * One prefilled GitHub issue per batch. A very long outbox is split so each link stays openable;
     * returns (url, entries in that batch).
     */
    fun issueBatches(repo: String, all: List<Suggestion>): List<Pair<String, List<Suggestion>>> {
        val out = mutableListOf<Pair<String, List<Suggestion>>>()
        var current = mutableListOf<Suggestion>()
        fun url(batch: List<Suggestion>) =
            "https://github.com/$repo/issues/new?title=${enc("suggest: ${batch.size} update${if (batch.size == 1) "" else "s"}")}&body=${enc(body(batch))}"
        for (s in all) {
            current.add(s)
            if (url(current).length > MAX_URL && current.size > 1) {
                current.removeAt(current.lastIndex)
                out += url(current) to current.toList()
                current = mutableListOf(s)
            }
        }
        if (current.isNotEmpty()) out += url(current) to current.toList()
        return out
    }

    /** Shows outbox values right away, before the feed is updated. */
    fun applyLocal(snapshot: FeedSnapshot, outbox: List<Suggestion>): FeedSnapshot {
        if (outbox.isEmpty()) return snapshot
        val byCard = outbox.filter { !it.field.forBrand }.groupBy { it.targetId }
        val brandSizes = outbox.filter { it.field == SuggestField.BRAND_SIZES }.associate { it.targetId to it.value }
        val brandSites = outbox.filter { it.field == SuggestField.WEBSITE }.associate { it.targetId to it.value }
        fun fix(items: List<FeedItem>) = items.map { item ->
            var out = item
            byCard[item.id]?.forEach { s ->
                out = when (s.field) {
                    SuggestField.PRICE -> out.copy(priceIdr = s.value)
                    SuggestField.LINK -> out.copy(officialUrl = s.value)
                    SuggestField.SIZES -> out.copy(sizesAvailable = s.value, sizesSource = "suggest")
                    SuggestField.PHOTOS -> out.copy(images = s.value.split(", ").map(PhotoLinks::displayUrl).take(3))
                    SuggestField.HIDE_PHOTOS -> out.copy(images = emptyList())
                    SuggestField.BLOCK -> out.copy(images = out.images - s.value)
                    else -> out
                }
            }
            if (out.sizesAvailable.isNullOrBlank()) brandSizes[item.brandId]?.let { out = out.copy(sizesAvailable = it, sizesSource = "suggest") }
            out
        }
        return snapshot.copy(
            items = fix(snapshot.items),
            otherItems = fix(snapshot.otherItems),
            otherRecent = fix(snapshot.otherRecent),
            otherAnticipated = fix(snapshot.otherAnticipated),
            brands = snapshot.brands.map { b -> brandSites[b.id]?.let { b.copy(officialUrl = it) } ?: b },
        )
    }

    fun encode(list: List<Suggestion>): String = JsonArray(
        list.map {
            JsonObject(
                mapOf(
                    "id" to JsonPrimitive(it.targetId), "field" to JsonPrimitive(it.field.name),
                    "value" to JsonPrimitive(it.value), "label" to JsonPrimitive(it.label),
                    "at" to JsonPrimitive(it.createdAt),
                )
            )
        }
    ).toString()

    fun decode(text: String?): List<Suggestion> {
        if (text.isNullOrBlank()) return emptyList()
        val arr = runCatching { Json.parseToJsonElement(text) as? JsonArray }.getOrNull() ?: return emptyList()
        return arr.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val field = SuggestField.entries.firstOrNull { it.name == o.str("field") } ?: return@mapNotNull null
            Suggestion(
                targetId = o.str("id") ?: return@mapNotNull null,
                field = field,
                value = (o["value"] as? JsonPrimitive)?.contentOrNull ?: "",
                label = o.str("label") ?: "",
                createdAt = o.int("at")?.toLong() ?: ((o["at"] as? JsonPrimitive)?.contentOrNull?.toLongOrNull() ?: 0L),
            )
        }
    }
}

/** Latest app build published on GitHub Releases (tag "build-<versionCode>"). */
data class UpdateInfo(val versionCode: Int, val versionName: String, val apkUrl: String, val notes: String) {
    fun isNewerThan(current: Int): Boolean = versionCode > current

    companion object {
        fun parse(text: String?): UpdateInfo? {
            val o = runCatching { Json.parseToJsonElement(text ?: "") as? JsonObject }.getOrNull() ?: return null
            val tag = o.str("tag_name") ?: return null
            val code = Regex("""(\d+)$""").find(tag)?.groupValues?.get(1)?.toIntOrNull() ?: return null
            val apk = (o["assets"] as? JsonArray)?.mapNotNull { a ->
                (a as? JsonObject)?.str("browser_download_url")
            }?.firstOrNull { it.endsWith(".apk") } ?: return null
            return UpdateInfo(code, o.str("name") ?: tag, apk, o.str("body") ?: "")
        }
    }
}
