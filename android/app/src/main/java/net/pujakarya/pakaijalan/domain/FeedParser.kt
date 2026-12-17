package net.pujakarya.pakaijalan.domain

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull

/**
 * Tolerant parser for the crawler's JSON feeds. Uses the JsonElement tree (no reflection,
 * no codegen) so missing/extra fields or type drift (e.g. brand_rank = 17 or "Other Local")
 * never crash the app.
 */
object FeedParser {
    private val json = Json { ignoreUnknownKeys = true; isLenient = true }

    const val OTHER_RECENT_CAP = 3
    const val OTHER_ANTICIPATED_CAP = 5
    const val OTHER_LIST_CAP = 100

    private fun root(text: String?): JsonObject? {
        if (text.isNullOrBlank()) return null
        return try {
            json.parseToJsonElement(text) as? JsonObject
        } catch (e: Exception) {
            null
        }
    }

    /** True when the text is a structurally valid feed document (used before caching downloads). */
    fun isFeedDocument(text: String?): Boolean = root(text)?.get("items") is JsonArray

    fun isOtherLocalDocument(text: String?): Boolean {
        val r = root(text) ?: return false
        return r["items"] is JsonArray || (r["most_recent"] is JsonArray && r["most_anticipated"] is JsonArray)
    }

    /** brand_news.json → (events, deals). Missing / old file → empty lists. */
    fun parseBrandNews(text: String?): Pair<List<BrandNews>, List<BrandNews>> {
        val r = root(text) ?: return emptyList<BrandNews>() to emptyList()
        fun list(key: String, kind: NewsKind) = r.arr(key)?.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = o.str("id") ?: return@mapNotNull null
            BrandNews(
                id = id, kind = kind, brandId = o.str("brand_id") ?: "", brandName = o.str("brand_name") ?: "",
                title = o.str("title") ?: return@mapNotNull null, typeLabel = o.str("type_label") ?: "",
                status = o.str("status") ?: "REPORTED", dateLabel = o.str("date_label"), sortDate = o.str("sort_date"),
                places = o.strList("places"),
                featured = o.arr("featured_links")?.mapNotNull { f ->
                    val fo = f as? JsonObject ?: return@mapNotNull null
                    FeaturedLink(fo.str("name") ?: return@mapNotNull null, fo.str("item_id"))
                } ?: o.strList("featured").map { FeaturedLink(it, null) },
                bullets = o.strList("bullets"), images = o.strList("images"),
                sources = o.arr("sources")?.mapNotNull { s ->
                    val so = s as? JsonObject ?: return@mapNotNull null
                    val url = so.str("url") ?: return@mapNotNull null
                    SourceLink(so.str("title") ?: url, so.str("publisher") ?: "", url, so.str("published_at"),
                        so.str("kind") ?: "news", so.str("tier") ?: "normal")
                }.orEmpty(),
                spotted = o.bool("spotted") ?: false,
                isTop100 = o.bool("is_top_100") ?: false,
            )
        }.orEmpty()
        return list("events", NewsKind.EVENT) to list("deals", NewsKind.DEAL)
    }

    /** Other Local list (up to 100). Empty for feeds made before the list existed. */
    fun parseOtherList(text: String?): List<FeedItem> =
        root(text)?.arr("items")?.mapNotNull { (it as? JsonObject)?.let(::parseItem) }.orEmpty()
            .distinctBy { it.id }.take(OTHER_LIST_CAP)

    fun isBrandsDocument(text: String?): Boolean = root(text)?.get("brands") is JsonArray

    fun parseFeed(text: String?): List<FeedItem> =
        root(text)?.arr("items")?.mapNotNull { (it as? JsonObject)?.let(::parseItem) }.orEmpty()

    /** Enforces the strict caps client-side too: max 3 recent, max 5 anticipated. */
    fun parseOtherLocal(text: String?): Pair<List<FeedItem>, List<FeedItem>> {
        val r = root(text) ?: return emptyList<FeedItem>() to emptyList()
        val recent = r.arr("most_recent")?.mapNotNull { (it as? JsonObject)?.let(::parseItem) }.orEmpty()
        val anticipated = r.arr("most_anticipated")?.mapNotNull { (it as? JsonObject)?.let(::parseItem) }.orEmpty()
        return recent.take(OTHER_RECENT_CAP) to anticipated.take(OTHER_ANTICIPATED_CAP)
    }

    fun parseBrands(text: String?): List<BrandEntry> =
        root(text)?.arr("brands")?.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = o.str("id") ?: return@mapNotNull null
            val rank = o.int("rank") ?: return@mapNotNull null
            BrandEntry(
                rank = rank,
                tier = o.int("tier") ?: BrandDirectory.tierOf(rank),
                id = id,
                name = o.str("name") ?: id,
                shortName = o.str("short_name") ?: o.str("name") ?: id,
                category = o.str("category") ?: "Sneakers & Running",
                city = o.str("city") ?: "Indonesia",
                status = o.str("status") ?: "active",
                officialUrl = o.str("official_url"),
                instagramUrl = o.str("instagram_url"),
                socialHandles = o.strList("social_handles"),
                trackedReleases = o.int("tracked_releases") ?: 0,
                trackedRumors = o.int("tracked_rumors") ?: 0,
                logoUrl = o.str("logo_url")?.takeIf { it.startsWith("https://") },
                previousRank = o.int("previous_rank"),
                newInTop100 = o.bool("new_in_top100") ?: false,
            )
        }?.sortedBy { it.rank }.orEmpty()

    /** brands_index.json → logos of the verified brands outside the Top 100. */
    fun parseExtraLogos(text: String?): Map<String, String> =
        root(text)?.arr("extra_brands")?.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val url = o.str("logo_url")?.takeIf { it.startsWith("https://") } ?: return@mapNotNull null
            (o.str("id") ?: return@mapNotNull null) to url
        }.orEmpty().toMap()

    /** brands_index.json → latest monthly re-rank, if one ran. */
    fun parseTop100Update(text: String?): Top100Update? {
        val u = root(text)?.obj("top100_update") ?: return null
        fun pairs(key: String, rankKey: String) = u.arr(key)?.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            (o.str("name") ?: return@mapNotNull null) to (o.int(rankKey) ?: return@mapNotNull null)
        }.orEmpty()
        return Top100Update(u.str("month") ?: return null, u.str("date"), pairs("promoted", "rank"), pairs("demoted", "old_rank"))
    }

    /** Verified brands outside the Top 100: (id, name). */
    fun parseExtraBrands(text: String?): List<Pair<String, String>> =
        root(text)?.arr("extra_brands")?.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            (o.str("id") ?: return@mapNotNull null) to (o.str("name") ?: return@mapNotNull null)
        }.orEmpty()

    fun parseMeta(text: String?): Meta? {
        val r = root(text) ?: return null
        val stats = r.obj("stats")
        return Meta(
            lastCrawlAt = r.str("last_crawl_at"),
            durationSeconds = r.double("duration_seconds"),
            feedItems = stats?.int("feed_items") ?: 0,
            degradedRun = r.bool("degraded_run") ?: false,
        )
    }

    fun parseItem(o: JsonObject): FeedItem? {
        val id = o.str("id") ?: return null
        val model = o.str("model_name") ?: return null
        val rankPrim = o["brand_rank"] as? JsonPrimitive
        val rank = rankPrim?.intOrNull
        val m = o.obj("metrics")
        val metrics = Metrics(
            articleCount = m?.int("article_count") ?: 0,
            uniquePublishers = m?.int("unique_publishers") ?: 0,
            shareOfVoice = m?.double("share_of_voice_score") ?: 0.0,
            searchability = m?.double("searchability_score") ?: 0.0,
            hotScore = m?.double("hot_score") ?: m?.double("composite_hot_score") ?: 0.0,
            articleCountScore = m?.double("article_count_score") ?: 0.0,
            recencyFactor = m?.double("recency_factor") ?: 0.0,
            brandSiteConfirmed = m?.bool("brand_site_confirmed") ?: false,
            mentions7d = m?.int("mentions_7d") ?: 0,
            mentions30d = m?.int("mentions_30d") ?: 0,
        )
        val sources = o.arr("sources")?.mapNotNull { el ->
            val s = el as? JsonObject ?: return@mapNotNull null
            val url = s.str("url") ?: return@mapNotNull null
            SourceLink(
                title = s.str("title") ?: url,
                publisher = s.str("publisher") ?: "",
                url = url,
                publishedAt = s.str("published_at"),
                kind = s.str("kind") ?: "news",
                tier = s.str("tier") ?: "normal",
            )
        }.orEmpty()
        val isTop = o.bool("is_top_100") ?: (rank != null)
        val status = ReleaseStatus.from(o.str("status"))
        return FeedItem(
            id = id,
            brandId = o.str("brand_id") ?: "",
            brandName = o.str("brand_name") ?: "",
            brandRank = if (isTop) rank else null,
            brandRankLabel = if (isTop && rank != null) "#$rank" else (rankPrim?.contentOrNull ?: "Other Local"),
            brandCity = o.str("brand_city") ?: "Indonesia",
            isTop100 = isTop,
            verifiedOrigin = o.str("verified_origin") ?: "",
            category = o.str("category") ?: "Sneakers & Running",
            modelName = model,
            status = status,
            releaseDate = o.str("release_date"),
            rumorDate = o.str("rumor_date"),
            sortDate = o.str("sort_date"),
            discoveredAt = o.str("discovered_at"),
            summary = o.str("summary") ?: "",
            images = o.strList("images").filter { it.startsWith("https://") }.take(3),
            materials = o.strList("materials"),
            sizesAvailable = o.str("sizes_available"),
            priceIdr = o.str("price_idr"),
            metrics = metrics,
            officialUrl = o.str("official_url"),
            sources = sources,
            anticipationLabel = o.str("anticipation_label"),
            lastUpdated = o.str("last_updated"),
            headline = o.str("headline") ?: model,
            tag = ItemTag.from(o.str("tag"), status),
            sizesSource = o.str("sizes_source"),
            priceHistory = o.arr("price_history")?.mapNotNull { p ->
                val a = p as? JsonArray ?: return@mapNotNull null
                val d = (a.getOrNull(0) as? JsonPrimitive)?.content ?: return@mapNotNull null
                val v = (a.getOrNull(1) as? JsonPrimitive)?.content?.toLongOrNull() ?: return@mapNotNull null
                d to v
            }.orEmpty(),
            releaseSource = o.str("release_source"),
            otherScore = o.double("other_score") ?: 0.0,
            confidence = Confidence.from(o.str("confidence") ?: if (sources.any { it.isOfficial }) "CONFIRMED" else null),
            promoNote = o.str("promo_note"),
            promoKind = o.str("promo_kind"),
            newArrival = o.bool("new_arrival") ?: false,
        )
    }
}

internal fun JsonObject.str(key: String): String? =
    (this[key] as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

internal fun JsonObject.int(key: String): Int? =
    (this[key] as? JsonPrimitive)?.let { it.intOrNull ?: it.doubleOrNull?.toInt() }

internal fun JsonObject.double(key: String): Double? = (this[key] as? JsonPrimitive)?.doubleOrNull

internal fun JsonObject.bool(key: String): Boolean? = (this[key] as? JsonPrimitive)?.booleanOrNull

internal fun JsonObject.arr(key: String): JsonArray? = this[key] as? JsonArray

internal fun JsonObject.obj(key: String): JsonObject? = this[key] as? JsonObject

internal fun JsonObject.strList(key: String): List<String> =
    arr(key)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { s -> s.isNotEmpty() } }.orEmpty()
