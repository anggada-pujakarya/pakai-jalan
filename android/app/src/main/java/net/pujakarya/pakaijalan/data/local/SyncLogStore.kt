package net.pujakarya.pakaijalan.data.local

import android.content.Context
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.longOrNull

/** One refresh in the history: when it happened and its log lines. */
data class SyncLogEntry(val atMillis: Long, val lines: List<String>)

/** Keeps the last 20 refresh logs so the 1-second pop-up can be read again later. */
class SyncLogStore(context: Context) {
    private val prefs = context.getSharedPreferences("sync_log", Context.MODE_PRIVATE)

    fun load(): List<SyncLogEntry> {
        val text = prefs.getString(KEY, null) ?: return emptyList()
        val arr = runCatching { Json.parseToJsonElement(text) as? JsonArray }.getOrNull() ?: return emptyList()
        return arr.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val at = (o["at"] as? JsonPrimitive)?.longOrNull ?: return@mapNotNull null
            val lines = (o["lines"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }.orEmpty()
            SyncLogEntry(at, lines)
        }
    }

    fun add(entry: SyncLogEntry): List<SyncLogEntry> {
        val all = (listOf(entry) + load()).take(MAX)
        val json = JsonArray(
            all.map {
                JsonObject(mapOf("at" to JsonPrimitive(it.atMillis), "lines" to JsonArray(it.lines.map { l -> JsonPrimitive(l) })))
            }
        )
        prefs.edit().putString(KEY, json.toString()).apply()
        return all
    }

    private companion object {
        const val KEY = "entries"
        const val MAX = 20
    }
}
