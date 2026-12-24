package net.pujakarya.pakaijalan.domain

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import java.text.Normalizer

/** A brand suggested in the app, as the crawler reports it (data/brand_requests.json). */
data class BrandRequest(
    val id: String,
    val name: String,
    /** checking | added | tracked | needs_info | not_added */
    val status: String,
    val label: String,
    val reason: String,
    val brandId: String?,
    val submitted: String?,
    val checked: String?,
    val trust: Boolean,
    /** Top 100 rank once it earns one at a monthly re-rank. */
    val rank: Int?,
    val news: Int,
    val shop: String?,
) {
    val isAdded: Boolean get() = status == "added" || status == "tracked"
}

/** What the "Suggest a brand" form collects. */
data class BrandDraft(
    val name: String,
    val link: String = "",
    val city: String = "",
    val category: String = "",
    val note: String = "",
    val trust: Boolean = false,
)

/** One line in "My suggestions": either still on this phone, sent and waiting, or reported by the crawler. */
data class BrandSuggestionRow(
    val id: String,
    val name: String,
    val label: String,
    val detail: String,
    val status: String,
    val brandId: String? = null,
    val rank: Int? = null,
)

object BrandSuggest {
    val CATEGORIES = listOf(
        "Sneakers & Running", "Formal/Dress", "Outdoor & Mountain", "Football & Futsal", "Basketball", "Sandal",
        "Safety Shoes",
    )

    /** Same ids as the crawler's slugify(): "Sepatu Kalcer!" → "sepatu-kalcer". */
    fun slug(name: String): String =
        Normalizer.normalize(name, Normalizer.Form.NFKD).replace(Regex("\\p{M}+"), "")
            .lowercase().replace(Regex("[^a-z0-9]+"), "-").trim('-').take(60)

    /** Null error = fine. */
    fun check(d: BrandDraft): String? {
        val n = d.name.trim()
        return when {
            n.length !in 2..40 -> "Type the brand name (2–40 characters)"
            !n.any { it.isLetter() } -> "The name needs letters"
            n.split(Regex("\\s+")).size > 4 -> "Just the brand name, max 4 words"
            d.link.isNotBlank() && !Regex("""^(https?://\S+\.\S+|@?[A-Za-z0-9._]{2,30})$""").matches(d.link.trim()) ->
                "Paste a full link (https://…) or an Instagram @handle"
            else -> null
        }
    }

    private fun clean(s: String) = s.replace('|', '/').replace('\n', ' ').trim()

    /** Stored as the outbox value: name|link|city|category|note|trust. */
    fun encode(d: BrandDraft): String =
        listOf(d.name, d.link, d.city, d.category, d.note.take(200), if (d.trust) "yes" else "")
            .joinToString("|") { clean(it) }

    fun decode(value: String): BrandDraft {
        val p = value.split('|')
        return BrandDraft(
            name = p.getOrElse(0) { "" }, link = p.getOrElse(1) { "" }, city = p.getOrElse(2) { "" },
            category = p.getOrElse(3) { "" }, note = p.getOrElse(4) { "" }, trust = p.getOrElse(5) { "" } == "yes",
        )
    }

    fun suggestion(d: BrandDraft, now: Long): Suggestion =
        Suggestion(slug(d.name), SuggestField.NEW_BRAND, encode(d), d.name.trim(), now)

    /** "newbrand: Kalcer | link: https://… | city: Bandung | category: … | note: … | trust: yes" */
    fun line(value: String): String {
        val d = decode(value)
        return buildString {
            append("newbrand: ").append(d.name)
            if (d.link.isNotBlank()) append(" | link: ").append(d.link.trim())
            if (d.city.isNotBlank()) append(" | city: ").append(d.city)
            if (d.category in CATEGORIES) append(" | category: ").append(d.category)
            if (d.note.isNotBlank()) append(" | note: ").append(d.note)
            if (d.trust) append(" | trust: yes")
        }
    }

    fun parse(text: String?): List<BrandRequest> {
        if (text.isNullOrBlank()) return emptyList()
        val root = runCatching { Json.parseToJsonElement(text) as? JsonObject }.getOrNull() ?: return emptyList()
        return root.arr("requests")?.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            BrandRequest(
                id = o.str("id") ?: return@mapNotNull null,
                name = o.str("name") ?: return@mapNotNull null,
                status = o.str("status") ?: "checking",
                label = o.str("label") ?: "Checking",
                reason = o.str("reason").orEmpty(),
                brandId = o.str("brand_id"),
                submitted = o.str("submitted"),
                checked = o.str("checked"),
                trust = o.bool("trust") ?: false,
                rank = o.int("rank"),
                news = o.int("news") ?: 0,
                shop = o.str("shop"),
            )
        }.orEmpty()
    }

    /**
     * Everything for "My suggestions", newest first: still in the outbox ("Not sent yet"), sent but not yet
     * picked up ("Sent"), then what the crawler reports.
     */
    fun rows(outbox: List<Suggestion>, sent: List<Pair<String, String>>, server: List<BrandRequest>): List<BrandSuggestionRow> {
        val known = server.map { it.id }.toSet()
        val local = outbox.filter { it.field == SuggestField.NEW_BRAND }.map {
            BrandSuggestionRow(it.targetId, it.label, "Not sent yet", "Send it from Suggestions (the outbox).", "outbox")
        }
        val waiting = sent.filter { (id, _) -> id !in known && local.none { it.id == id } }.map { (id, name) ->
            BrandSuggestionRow(id, name, "Sent", "Waiting for the crawler: it checks a few brands every 2 hours.", "sent")
        }
        val reported = server.filter { r -> local.none { it.id == r.id } }.map { r ->
            val detail = buildString {
                append(r.reason)
                if (r.rank != null) append(" · Now #${r.rank} in the Top 100")
                else if (r.isAdded) append(" · Joins the Top 100 re-rank on the 24th")
            }
            BrandSuggestionRow(r.id, r.name, r.label, detail, r.status, r.brandId, r.rank)
        }
        return local + waiting + reported
    }
}
