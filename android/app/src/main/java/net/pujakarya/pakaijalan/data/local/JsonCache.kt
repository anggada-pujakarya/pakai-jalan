package net.pujakarya.pakaijalan.data.local

import android.content.Context
import java.io.File

/**
 * Offline-first storage for the raw JSON feeds: last downloaded copies live in filesDir,
 * and a bundled snapshot in assets/data/ guarantees the app is never blank on first launch.
 */
class JsonCache(private val context: Context) {
    private val dir = File(context.filesDir, "feed_cache").apply { mkdirs() }
    private val prefs = context.getSharedPreferences("feed_cache_meta", Context.MODE_PRIVATE)

    fun readCached(name: String): String? =
        runCatching { File(dir, name).takeIf { it.isFile && it.length() > 0 }?.readText() }.getOrNull()

    fun readBundled(name: String): String? =
        runCatching { context.assets.open("data/$name").bufferedReader().use { it.readText() } }.getOrNull()

    fun write(name: String, text: String) {
        val tmp = File(dir, "$name.tmp")
        tmp.writeText(text)
        val target = File(dir, name)
        if (!tmp.renameTo(target)) {
            target.writeText(text)
            tmp.delete()
        }
    }

    var lastSyncMillis: Long?
        get() = prefs.getLong(KEY_LAST_SYNC, -1L).takeIf { it > 0 }
        set(value) {
            prefs.edit().putLong(KEY_LAST_SYNC, value ?: -1L).apply()
        }

    companion object {
        private const val KEY_LAST_SYNC = "last_sync_millis"
        const val FEED = "feed.json"
        const val OTHER_LOCAL = "other_local.json"
        const val BRANDS = "brands_index.json"
        const val META = "meta.json"
        const val BRAND_NEWS = "brand_news.json"
        const val BIG_GUIDE = "bigsize_index.json"
        const val ARCHIVE = "archive.json"
        const val BRAND_REQUESTS = "brand_requests.json"
        val ALL = listOf(FEED, OTHER_LOCAL, BRANDS, META, BRAND_NEWS, BIG_GUIDE, ARCHIVE, BRAND_REQUESTS)
    }
}
