package net.pujakarya.pakaijalan.domain

import java.text.Normalizer

enum class ReleaseStatus {
    CONFIRMED_RELEASE, RUMOR;

    companion object {
        fun from(raw: String?): ReleaseStatus =
            if (raw.equals("RUMOR", ignoreCase = true)) RUMOR else CONFIRMED_RELEASE
    }
}

/** One tag per card. PROMO = discount/sale seen recently, RUMOR = not out yet, RELEASED = out. */
enum class ItemTag(val label: String) {
    RELEASED("RELEASED"), RUMOR("RUMOR"), PROMO("PROMO");

    companion object {
        fun from(raw: String?, status: ReleaseStatus): ItemTag =
            entries.firstOrNull { it.name.equals(raw?.trim(), ignoreCase = true) }
                ?: if (status == ReleaseStatus.RUMOR) RUMOR else RELEASED
    }
}

data class SourceLink(
    val title: String,
    val publisher: String,
    val url: String,
    val publishedAt: String?,
    val kind: String,
    val tier: String = "normal",
) {
    val isOfficial: Boolean get() = kind.equals("official", ignoreCase = true)
}

/** How sure the card is. */
enum class Confidence(val label: String, val explain: String) {
    CONFIRMED("Confirmed", "On the brand's official store"),
    REPORTED("Reported", "Covered by 2+ independent sources"),
    SPOTTED("Spotted by you", "Shared from your phone; waiting for store or news confirmation"),
    SINGLE_SOURCE("Single source", "Only one article so far");

    companion object {
        fun from(raw: String?): Confidence = entries.firstOrNull { it.name.equals(raw?.trim(), ignoreCase = true) } ?: SINGLE_SOURCE
    }
}

/** EVENTS (brand events / activations) and brand-wide DEALS. */
enum class NewsKind { EVENT, DEAL }

data class FeaturedLink(val name: String, val itemId: String?)

data class BrandNews(
    val id: String,
    val kind: NewsKind,
    val brandId: String,
    val brandName: String,
    val title: String,
    val typeLabel: String,
    /** UPCOMING / ONGOING / PAST / REPORTED */
    val status: String,
    val dateLabel: String?,
    val sortDate: String?,
    val places: List<String>,
    val featured: List<FeaturedLink>,
    val bullets: List<String>,
    val images: List<String>,
    val sources: List<SourceLink>,
    val spotted: Boolean,
    val isTop100: Boolean = false,
) {
    val searchText: String by lazy { "$title $brandName $typeLabel ${places.joinToString(" ")} ${featured.joinToString(" ") { it.name }} ${bullets.joinToString(" ")}".lowercase() }
}

data class Metrics(
    val articleCount: Int = 0,
    val uniquePublishers: Int = 0,
    val shareOfVoice: Double = 0.0,
    val searchability: Double = 0.0,
    val hotScore: Double = 0.0,
    val articleCountScore: Double = 0.0,
    val recencyFactor: Double = 0.0,
    val brandSiteConfirmed: Boolean = false,
    val mentions7d: Int = 0,
    val mentions30d: Int = 0,
)

data class FeedItem(
    val id: String,
    val brandId: String,
    val brandName: String,
    val brandRank: Int?,
    val brandRankLabel: String,
    val brandCity: String,
    val isTop100: Boolean,
    val verifiedOrigin: String,
    val category: String,
    val modelName: String,
    val status: ReleaseStatus,
    val releaseDate: String?,
    val rumorDate: String?,
    val sortDate: String?,
    val discoveredAt: String?,
    val summary: String,
    val images: List<String>,
    val materials: List<String>,
    val sizesAvailable: String?,
    val priceIdr: String?,
    val metrics: Metrics,
    val officialUrl: String?,
    val sources: List<SourceLink>,
    val anticipationLabel: String?,
    val lastUpdated: String?,
    /** Brand + shoe model only (no news title), e.g. "Kanky x Tirta Story Mizu". */
    val headline: String = modelName,
    val tag: ItemTag = if (status == ReleaseStatus.RUMOR) ItemTag.RUMOR else ItemTag.RELEASED,
    val sizesSource: String? = null,
    val releaseSource: String? = null,
    /** Store price points (date, rupiah), oldest first — from the crawler's store memory. */
    val priceHistory: List<Pair<String, Long>> = emptyList(),
    val otherScore: Double = 0.0,
    val confidence: Confidence = Confidence.SINGLE_SOURCE,
    /** "Price dropped: Rp 599.000 → Rp 449.000 (−25%)", "Bundle: beli 2 gratis 1", ... */
    val promoNote: String? = null,
    val promoKind: String? = null,
    val newArrival: Boolean = false,
) {
    /** "[RELEASED] Kanky x Tirta Story Mizu" */
    val title: String get() = "[${tag.label}] $headline"

    /** Lower-cased, accent-free haystack for instant local search. */
    val searchText: String by lazy {
        normalizeForSearch(
            listOf(
                modelName, headline, brandName, brandCity, category, summary, status.name, tag.name, verifiedOrigin,
                materials.joinToString(" "), sizesAvailable.orEmpty(), priceIdr.orEmpty(),
                if (status == ReleaseStatus.RUMOR) "rumor bocoran upcoming" else "release rilis",
            ).joinToString(" ")
        )
    }

    val rankBadge: String get() = brandRank?.let { "#$it" } ?: brandRankLabel
}

data class BrandEntry(
    val rank: Int,
    val tier: Int,
    val id: String,
    val name: String,
    val shortName: String,
    val category: String,
    val city: String,
    val status: String,
    val officialUrl: String?,
    val instagramUrl: String?,
    val socialHandles: List<String>,
    val trackedReleases: Int,
    val trackedRumors: Int,
    val logoUrl: String? = null,
    /** Rank before the latest monthly re-rank (null = was not in the Top 100 or never re-ranked). */
    val previousRank: Int? = null,
    val newInTop100: Boolean = false,
) {
    val isLegacy: Boolean get() = status.equals("legacy", ignoreCase = true)

    /** +3 = climbed 3 places at the last re-rank. */
    val rankMove: Int? get() = previousRank?.let { it - rank }
    val searchText: String by lazy {
        normalizeForSearch("$name $shortName $category $city $status ${socialHandles.joinToString(" ")} tier $tier")
    }
}

data class Meta(
    val lastCrawlAt: String?,
    val durationSeconds: Double?,
    val feedItems: Int,
    val degradedRun: Boolean,
)

enum class SnapshotOrigin { EMPTY, BUNDLED, CACHE, NETWORK }

/** Monthly Top 100 re-rank summary: who joined (name, rank) and who dropped (name, old rank). */
data class Top100Update(
    val month: String,
    val date: String?,
    val promoted: List<Pair<String, Int>>,
    val demoted: List<Pair<String, Int>>,
)

data class FeedSnapshot(
    val items: List<FeedItem>,
    val otherRecent: List<FeedItem>,
    val otherAnticipated: List<FeedItem>,
    val brands: List<BrandEntry>,
    val meta: Meta?,
    val origin: SnapshotOrigin,
    val syncedAtMillis: Long?,
    /** Other Local: up to 100 cards ranked by searches + newest (10 pages x 10). */
    val otherItems: List<FeedItem> = emptyList(),
    val events: List<BrandNews> = emptyList(),
    val deals: List<BrandNews> = emptyList(),
    /** Verified brands outside the Top 100 (id, name). */
    val extraBrands: List<Pair<String, String>> = emptyList(),
    /** GET IT BIG brand guide (big-size index). */
    val bigGuide: BigGuide = BigGuide.EMPTY,
    /** Latest monthly Top 100 re-rank (24th of each month). */
    val top100Update: Top100Update? = null,
    /** Logos of verified brands outside the Top 100 (dropped into the Drive folder). */
    val extraLogos: Map<String, String> = emptyMap(),
    /** Last 90 days of cards / events (archive.json), including ones no longer on Radar. */
    val archiveItems: List<FeedItem> = emptyList(),
    val archiveNews: List<BrandNews> = emptyList(),
    /** Brands suggested in the app and what the crawler found (data/brand_requests.json). */
    val brandRequests: List<BrandRequest> = emptyList(),
) {
    /** Search & brand pages: today's cards first, then older ones from the 90-day archive. */
    val searchItems: List<FeedItem> by lazy {
        val now = allItems.map { it.id }.toSet()
        allItems + archiveItems.filter { it.id !in now }
    }

    /** Ids of cards that are only in the archive (no longer on Radar). */
    val archivedIds: Set<String> by lazy { (allItems.map { it.id }.toSet()).let { now -> archiveItems.map { it.id }.filter { it !in now }.toSet() } }

    /** Every event & deal from the last 90 days (current ones first). */
    val allNews: List<BrandNews> by lazy { (events + deals + archiveNews).distinctBy { it.id } }
    /** Radar "All local": Top 100 + every other verified local brand, once. */
    val radarItems: List<FeedItem> by lazy { (items + otherLocal).distinctBy { it.id } }
    /** Every verified brand for pickers: Top 100 first, then the others (id, name). */
    val allBrandChoices: List<Pair<String, String>> by lazy {
        (brands.map { it.id to it.shortName } + extraBrands + otherLocal.map { it.brandId to it.brandName })
            .distinctBy { it.first }
    }

    /** Every PROMO card (Top 100 + other local), once. */
    val promoItems: List<FeedItem> by lazy { (items + otherLocal).filter { it.tag == ItemTag.PROMO }.distinctBy { it.id } }

    /** Other Local list; falls back to the legacy recent/anticipated sections for old feeds. */
    val otherLocal: List<FeedItem> by lazy {
        otherItems.ifEmpty { (otherRecent + otherAnticipated).distinctBy { it.id } }
    }

    /** Every tracked item once (other-local sections may overlap when the pool is small). */
    val allItems: List<FeedItem> by lazy { (items + otherItems + otherRecent + otherAnticipated).distinctBy { it.id } }

    fun findItem(id: String?): FeedItem? =
        if (id == null) null else allItems.firstOrNull { it.id == id } ?: archiveItems.firstOrNull { it.id == id }

    fun brandName(id: String?): String? =
        brands.firstOrNull { it.id == id }?.shortName ?: allBrandChoices.firstOrNull { it.first == id }?.second

    private val logos: Map<String, String> by lazy {
        brands.mapNotNull { b -> b.logoUrl?.let { b.id to it } }.toMap()
    }

    /** Logo for any tracked brand (from brands_index.json), or null → monogram. */
    fun logoFor(brandId: String?): String? = brandId?.let { logos[it] ?: extraLogos[it] }

    companion object {
        val EMPTY = FeedSnapshot(emptyList(), emptyList(), emptyList(), emptyList(), null, SnapshotOrigin.EMPTY, null)
    }
}

/** Window-coordinate description of a foldable hinge (from Jetpack WindowManager). */
data class FoldInfo(
    val left: Int,
    val top: Int,
    val right: Int,
    val bottom: Int,
    val isVertical: Boolean,
    val isHalfOpened: Boolean,
    val isSeparating: Boolean,
)

fun normalizeForSearch(text: String): String {
    val decomposed = Normalizer.normalize(text, Normalizer.Form.NFD)
    return decomposed.replace(Regex("\\p{Mn}+"), "").lowercase().replace(Regex("\\s+"), " ").trim()
}
