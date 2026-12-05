package net.pujakarya.pakaijalan.domain

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

enum class StatusFilter(val label: String) { ALL("All"), RELEASES("Releases"), RUMORS("Rumors") }

enum class SortOrder(val label: String) { HOT("Hot Score"), NEWEST("Newest"), MOST_ARTICLES("Most Articles") }

object Categories {
    const val ALL = "All"

    /** Chip labels shown on the Radar (short names map onto the crawler's category strings). */
    val chips = listOf("All", "Sneakers & Running", "Formal/Dress", "Outdoor", "Football & Futsal", "Basketball", "Sandal", "Safety")

    val directory = listOf(
        "Sneakers & Running", "Formal/Dress", "Outdoor & Mountain", "Football & Futsal", "Basketball", "Sandal", "Safety Shoes",
    )

    fun matches(chip: String, category: String): Boolean = when (chip) {
        ALL -> true
        "Outdoor" -> category == "Outdoor & Mountain"
        "Safety" -> category == "Safety Shoes"
        else -> category == chip
    }
}

data class RadarFilters(
    val category: String = Categories.ALL,
    val status: StatusFilter = StatusFilter.ALL,
    val sort: SortOrder = SortOrder.HOT,
    val brandId: String? = null,
)

object FeedFilters {
    private val ISO = Regex("""\d{4}-\d{2}-\d{2}""")

    fun newestKey(item: FeedItem): String {
        val release = item.releaseDate?.takeIf { ISO.matches(it) }
        return listOfNotNull(item.sortDate, release, item.rumorDate, item.discoveredAt).maxOrNull() ?: ""
    }

    fun apply(items: List<FeedItem>, f: RadarFilters): List<FeedItem> {
        val filtered = items.filter { item ->
            Categories.matches(f.category, item.category) &&
                when (f.status) {
                    StatusFilter.ALL -> true
                    StatusFilter.RELEASES -> item.status == ReleaseStatus.CONFIRMED_RELEASE
                    StatusFilter.RUMORS -> item.status == ReleaseStatus.RUMOR
                } &&
                (f.brandId == null || item.brandId == f.brandId)
        }
        return when (f.sort) {
            SortOrder.HOT -> filtered.sortedWith(
                compareByDescending<FeedItem> { it.metrics.hotScore }.thenByDescending { it.metrics.articleCount }
            )
            SortOrder.NEWEST -> filtered.sortedWith(
                compareByDescending<FeedItem> { newestKey(it) }.thenByDescending { it.metrics.hotScore }
            )
            SortOrder.MOST_ARTICLES -> filtered.sortedWith(
                compareByDescending<FeedItem> { it.metrics.articleCount }.thenByDescending { it.metrics.hotScore }
            )
        }
    }
}

object SearchEngine {
    val suggestions = listOf("Vibram", "Carbon", "Cordovan", "Suede", "Waterproof", "Bandung", "Rumor", "Futsal")

    fun tokens(query: String): List<String> = normalizeForSearch(query).split(' ').filter { it.isNotBlank() }

    /** AND-match every query token against model, brand, materials, category, city, status. */
    fun search(items: List<FeedItem>, query: String): List<FeedItem> {
        val toks = tokens(query)
        if (toks.isEmpty()) return emptyList()
        return items.filter { item -> toks.all { item.searchText.contains(it) } }
            .sortedByDescending { it.metrics.hotScore }
    }

    fun searchBrands(brands: List<BrandEntry>, query: String, limit: Int = 6): List<BrandEntry> {
        val toks = tokens(query)
        if (toks.isEmpty()) return emptyList()
        return brands.filter { b -> toks.all { b.searchText.contains(it) } }.take(limit)
    }
}

object BrandDirectory {
    fun tierOf(rank: Int): Int = ((rank - 1) / 20 + 1).coerceIn(1, 5)

    fun filter(
        brands: List<BrandEntry>,
        query: String,
        tier: Int?,
        category: String?,
        includeLegacy: Boolean = true,
    ): List<BrandEntry> {
        val toks = SearchEngine.tokens(query)
        return brands.filter { b ->
            (tier == null || b.tier == tier) &&
                (category == null || b.category == category) &&
                (includeLegacy || !b.isLegacy) &&
                toks.all { b.searchText.contains(it) }
        }
    }

    /** Official website first, Instagram as fallback. */
    fun primaryLink(b: BrandEntry): String? = b.officialUrl ?: b.instagramUrl
}

object DateFormats {
    private val ISO = Regex("""\d{4}-\d{2}-\d{2}""")
    private val pretty = DateTimeFormatter.ofPattern("d MMM yyyy", Locale.ENGLISH)
    private val stamp = DateTimeFormatter.ofPattern("d MMM yyyy, HH:mm", Locale.ENGLISH)

    fun parse(date: String?): LocalDate? =
        if (date != null && ISO.matches(date)) runCatching { LocalDate.parse(date) }.getOrNull() else null

    /** "2026-02-15" -> "15 Feb 2026"; month-only strings like "Feb 2026" pass through. */
    fun pretty(date: String?): String? {
        if (date.isNullOrBlank()) return null
        return parse(date)?.format(pretty) ?: date
    }

    fun isFuture(date: String?, today: LocalDate): Boolean = parse(date)?.isAfter(today) == true

    fun syncStamp(isoInstant: String?, zone: ZoneId = ZoneId.systemDefault()): String? {
        if (isoInstant.isNullOrBlank()) return null
        return runCatching { Instant.parse(isoInstant).atZone(zone).format(stamp) }.getOrNull()
    }

    fun syncStampMillis(millis: Long?, zone: ZoneId = ZoneId.systemDefault()): String? =
        millis?.let { Instant.ofEpochMilli(it).atZone(zone).format(stamp) }
}

object Badges {
    /** Short status line for cards, e.g. "RELEASE · 15 Feb 2026" or "RUMOR · spotted 28 Jan 2026". */
    fun statusLine(item: FeedItem, today: LocalDate): String {
        val release = DateFormats.pretty(item.releaseDate)
        return when (item.status) {
            ReleaseStatus.CONFIRMED_RELEASE -> when {
                DateFormats.isFuture(item.releaseDate, today) -> "DROPS · $release"
                release != null -> "RELEASE · $release"
                else -> "RELEASED"
            }
            ReleaseStatus.RUMOR -> when {
                DateFormats.isFuture(item.releaseDate, today) -> "RUMOR · drops $release"
                item.rumorDate != null -> "RUMOR · ${DateFormats.pretty(item.rumorDate)}"
                else -> "RUMOR"
            }
        }
    }

    fun hotLabel(score: Double): String = "HOT ${score.toInt()}"

    fun articlesLabel(count: Int): String = if (count == 1) "1 article" else "$count articles"

    fun originLabel(origin: String): String = when (origin) {
        "top_100_verified" -> "Top 100 verified"
        "verified_watchlist" -> "Verified Indonesian brand"
        "article_verified_local" -> "Verified local (press)"
        else -> "Verified"
    }
}
