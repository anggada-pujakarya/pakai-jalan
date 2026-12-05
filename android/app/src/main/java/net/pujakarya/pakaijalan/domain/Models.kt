package net.pujakarya.pakaijalan.domain

import java.text.Normalizer

enum class ReleaseStatus {
    CONFIRMED_RELEASE, RUMOR;

    companion object {
        fun from(raw: String?): ReleaseStatus =
            if (raw.equals("RUMOR", ignoreCase = true)) RUMOR else CONFIRMED_RELEASE
    }
}

data class SourceLink(
    val title: String,
    val publisher: String,
    val url: String,
    val publishedAt: String?,
    val kind: String,
) {
    val isOfficial: Boolean get() = kind.equals("official", ignoreCase = true)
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
) {
    /** Lower-cased, accent-free haystack for instant local search. */
    val searchText: String by lazy {
        normalizeForSearch(
            listOf(
                modelName, brandName, brandCity, category, summary, status.name, verifiedOrigin,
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
) {
    val isLegacy: Boolean get() = status.equals("legacy", ignoreCase = true)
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

data class FeedSnapshot(
    val items: List<FeedItem>,
    val otherRecent: List<FeedItem>,
    val otherAnticipated: List<FeedItem>,
    val brands: List<BrandEntry>,
    val meta: Meta?,
    val origin: SnapshotOrigin,
    val syncedAtMillis: Long?,
) {
    /** Every tracked item once (other-local sections may overlap when the pool is small). */
    val allItems: List<FeedItem> by lazy { (items + otherRecent + otherAnticipated).distinctBy { it.id } }

    fun findItem(id: String?): FeedItem? = if (id == null) null else allItems.firstOrNull { it.id == id }

    fun brandName(id: String?): String? = brands.firstOrNull { it.id == id }?.shortName

    private val logos: Map<String, String> by lazy {
        brands.mapNotNull { b -> b.logoUrl?.let { b.id to it } }.toMap()
    }

    /** Logo for a Top 100 brand (from brands_index.json), or null → monogram. */
    fun logoFor(brandId: String?): String? = brandId?.let { logos[it] }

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
