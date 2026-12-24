package net.pujakarya.pakaijalan.domain

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

/** Radar / Search tag filter: the three card tags. */
enum class StatusFilter(val label: String, val tag: ItemTag?) {
    ALL("All", null), RELEASED("Released", ItemTag.RELEASED), RUMOR("Rumor", ItemTag.RUMOR), PROMO("Promo", ItemTag.PROMO);

    fun matches(item: FeedItem): Boolean = tag == null || item.tag == tag
}

/** Hot Stuff = most talked about + searched (hot score). Newest = latest release date first. */
enum class SortOrder(val label: String) { HOT("Hot Stuff"), NEWEST("Newest") }

/** 10 cards per page. */
object Paging {
    const val PAGE_SIZE = 10

    fun pageCount(total: Int, maxPages: Int = Int.MAX_VALUE): Int =
        ((total + PAGE_SIZE - 1) / PAGE_SIZE).coerceIn(1, maxPages)

    fun <T> page(items: List<T>, page: Int, maxPages: Int = Int.MAX_VALUE): List<T> {
        val p = page.coerceIn(0, pageCount(items.size, maxPages) - 1)
        return items.drop(p * PAGE_SIZE).take(PAGE_SIZE)
    }

    /** Page numbers to show: first, last and a window around the current one (-1 = gap). */
    fun window(current: Int, count: Int, span: Int = 1): List<Int> {
        if (count <= 7) return (0 until count).toList()
        val set = sortedSetOf(0, count - 1)
        for (p in (current - span)..(current + span)) if (p in 0 until count) set += p
        val out = mutableListOf<Int>()
        var prev = -1
        for (p in set) {
            if (prev >= 0 && p - prev > 1) out += -1
            out += p
            prev = p
        }
        return out
    }
}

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

/** Radar opens on every verified local brand; Top 100 narrows it to the ranked brands. */
enum class RadarScope(val label: String) { ALL_LOCAL("All local"), TOP_100("Top 100") }

data class RadarFilters(
    val scope: RadarScope = RadarScope.ALL_LOCAL,
    val category: String = Categories.ALL,
    val status: StatusFilter = StatusFilter.ALL,
    val sort: SortOrder = SortOrder.HOT,
    val brandId: String? = null,
)

object FeedFilters {
    private val ISO = Regex("""\d{4}-\d{2}-\d{2}""")

    /**
     * Release date first (official store publish date, else the article date — set by the crawler);
     * upcoming drops count as "today" so they sit with the newest. Rumors without a date use when
     * they were spotted.
     */
    fun newestKey(item: FeedItem, today: String = java.time.LocalDate.now().toString()): String {
        val release = item.releaseDate?.takeIf { ISO.matches(it) }
        if (release != null) return minOf(release, today)
        return listOfNotNull(item.rumorDate, item.sortDate, item.discoveredAt).maxOrNull() ?: ""
    }

    fun apply(items: List<FeedItem>, f: RadarFilters): List<FeedItem> {
        val filtered = items.filter { item ->
            Categories.matches(f.category, item.category) && f.status.matches(item) &&
                (f.brandId == null || item.brandId == f.brandId) &&
                (f.brandId != null || f.scope == RadarScope.ALL_LOCAL || item.isTop100)
        }
        return sort(filtered, f.sort)
    }

    fun sort(filtered: List<FeedItem>, sort: SortOrder): List<FeedItem> {
        val today = java.time.LocalDate.now().toString()
        return when (sort) {
            SortOrder.HOT -> filtered.sortedWith(
                compareByDescending<FeedItem> { it.metrics.hotScore }.thenByDescending { it.metrics.articleCount }
            )
            SortOrder.NEWEST -> filtered.sortedWith(
                compareByDescending<FeedItem> { newestKey(it, today) }.thenByDescending { it.metrics.hotScore }
            )
        }
    }
}

object SearchEngine {
    val suggestions = listOf("Vibram", "Carbon", "Cordovan", "Suede", "Waterproof", "Bandung", "Futsal", "Boots")

    fun tokens(query: String): List<String> = normalizeForSearch(query).split(' ').filter { it.isNotBlank() }

    /** AND-match every query token against model, brand, materials, category, city, tag. */
    fun search(items: List<FeedItem>, query: String, tag: StatusFilter = StatusFilter.ALL): List<FeedItem> {
        val toks = tokens(query)
        if (toks.isEmpty() && tag == StatusFilter.ALL) return emptyList()
        return items.filter { item -> tag.matches(item) && toks.all { item.searchText.contains(it) } }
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
        "owner_suggested" -> "Suggested by you"
        else -> "Verified"
    }
}
