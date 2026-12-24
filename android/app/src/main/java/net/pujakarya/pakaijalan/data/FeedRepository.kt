package net.pujakarya.pakaijalan.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import net.pujakarya.pakaijalan.data.local.JsonCache
import net.pujakarya.pakaijalan.data.remote.FeedApi
import net.pujakarya.pakaijalan.domain.BigGuide
import net.pujakarya.pakaijalan.domain.BrandSuggest
import net.pujakarya.pakaijalan.domain.FeedParser
import net.pujakarya.pakaijalan.domain.FeedSnapshot
import net.pujakarya.pakaijalan.domain.SnapshotOrigin

class FeedRepository(
    private val api: FeedApi,
    private val cache: JsonCache,
) {
    private val _snapshot = MutableStateFlow(FeedSnapshot.EMPTY)
    val snapshot: StateFlow<FeedSnapshot> = _snapshot.asStateFlow()

    /** Instant start: newest of (downloaded cache, bundled assets). */
    suspend fun loadLocal() = withContext(Dispatchers.IO) {
        val cached = JsonCache.ALL.associateWith { cache.readCached(it) }
        val bundled = JsonCache.ALL.associateWith { cache.readBundled(it) }
        val cachedCrawl = FeedParser.parseMeta(cached[JsonCache.META])?.lastCrawlAt.orEmpty()
        val bundledCrawl = FeedParser.parseMeta(bundled[JsonCache.META])?.lastCrawlAt.orEmpty()
        val useCache = cached[JsonCache.FEED] != null && cachedCrawl >= bundledCrawl
        val files = if (useCache) cached else bundled
        val origin = when {
            useCache -> SnapshotOrigin.CACHE
            files[JsonCache.FEED] != null || files[JsonCache.BRANDS] != null -> SnapshotOrigin.BUNDLED
            else -> SnapshotOrigin.EMPTY
        }
        // Directory falls back to the bundled list if the cache never stored one
        val merged = files.toMutableMap()
        if (merged[JsonCache.BRANDS] == null) merged[JsonCache.BRANDS] = bundled[JsonCache.BRANDS]
        if (merged[JsonCache.BIG_GUIDE] == null) merged[JsonCache.BIG_GUIDE] = bundled[JsonCache.BIG_GUIDE]
        if (merged[JsonCache.ARCHIVE] == null) merged[JsonCache.ARCHIVE] = bundled[JsonCache.ARCHIVE]
        if (merged[JsonCache.BRAND_REQUESTS] == null) merged[JsonCache.BRAND_REQUESTS] = cached[JsonCache.BRAND_REQUESTS]
        _snapshot.value = build(merged, origin, if (useCache) cache.lastSyncMillis else null)
    }

    /** Downloads all four feeds; only replaces the cache when every document parses. */
    suspend fun refresh(): Result<FeedSnapshot> = withContext(Dispatchers.IO) {
        runCatching {
            val files = coroutineScope {
                val feed = async { api.feed().use { it.string() } }
                val other = async { api.otherLocal().use { it.string() } }
                val brands = async { api.brands().use { it.string() } }
                val meta = async { api.meta().use { it.string() } }
                // optional: a feed made before EVENTS existed has no brand_news.json
                val news = async { runCatching { api.brandNews().use { it.string() } }.getOrNull() }
                val guide = async { runCatching { api.bigGuide().use { it.string() } }.getOrNull() }
                val archive = async { runCatching { api.archive().use { it.string() } }.getOrNull() }
                val requests = async { runCatching { api.brandRequests().use { it.string() } }.getOrNull() }
                mapOf(
                    JsonCache.FEED to feed.await(),
                    JsonCache.OTHER_LOCAL to other.await(),
                    JsonCache.BRANDS to brands.await(),
                    JsonCache.META to meta.await(),
                    JsonCache.BRAND_NEWS to news.await(),
                    JsonCache.BIG_GUIDE to (guide.await() ?: cache.readCached(JsonCache.BIG_GUIDE)
                        ?: cache.readBundled(JsonCache.BIG_GUIDE)),
                    JsonCache.ARCHIVE to (archive.await() ?: cache.readCached(JsonCache.ARCHIVE)
                        ?: cache.readBundled(JsonCache.ARCHIVE)),
                    JsonCache.BRAND_REQUESTS to (requests.await() ?: cache.readCached(JsonCache.BRAND_REQUESTS)),
                )
            }
            require(FeedParser.isFeedDocument(files[JsonCache.FEED])) { "feed.json is not a valid feed" }
            require(FeedParser.isOtherLocalDocument(files[JsonCache.OTHER_LOCAL])) { "other_local.json is invalid" }
            require(FeedParser.isBrandsDocument(files[JsonCache.BRANDS])) { "brands_index.json is invalid" }
            files.forEach { (name, text) -> if (text != null) cache.write(name, text) }
            val now = System.currentTimeMillis()
            cache.lastSyncMillis = now
            val snap = build(files, SnapshotOrigin.NETWORK, now)
            _snapshot.value = snap
            snap
        }
    }

    private fun build(files: Map<String, String?>, origin: SnapshotOrigin, syncedAt: Long?): FeedSnapshot {
        val (recent, anticipated) = FeedParser.parseOtherLocal(files[JsonCache.OTHER_LOCAL])
        val (events, deals) = FeedParser.parseBrandNews(files[JsonCache.BRAND_NEWS])
        return FeedSnapshot(
            items = FeedParser.parseFeed(files[JsonCache.FEED]),
            otherRecent = recent,
            otherAnticipated = anticipated,
            otherItems = FeedParser.parseOtherList(files[JsonCache.OTHER_LOCAL]),
            events = events,
            deals = deals,
            extraBrands = FeedParser.parseExtraBrands(files[JsonCache.BRANDS]),
            bigGuide = BigGuide.parse(files[JsonCache.BIG_GUIDE]),
            top100Update = FeedParser.parseTop100Update(files[JsonCache.BRANDS]),
            extraLogos = FeedParser.parseExtraLogos(files[JsonCache.BRANDS]),
            archiveItems = FeedParser.parseFeed(files[JsonCache.ARCHIVE]),
            archiveNews = FeedParser.parseBrandNews(files[JsonCache.ARCHIVE]).let { it.first + it.second },
            brandRequests = BrandSuggest.parse(files[JsonCache.BRAND_REQUESTS]),
            brands = FeedParser.parseBrands(files[JsonCache.BRANDS]),
            meta = FeedParser.parseMeta(files[JsonCache.META]),
            origin = origin,
            syncedAtMillis = syncedAt,
        )
    }
}
