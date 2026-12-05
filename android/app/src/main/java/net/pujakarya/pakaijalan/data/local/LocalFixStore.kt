package net.pujakarya.pakaijalan.data.local

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.emptyPreferences
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.map
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import net.pujakarya.pakaijalan.domain.LocalFix

private val Context.fixesDataStore: DataStore<Preferences> by preferencesDataStore(name = "local_fixes")

/** Photo corrections made on this phone (card id → photos), applied on top of the feed instantly. */
class LocalFixStore(private val context: Context) {
    private val key = stringPreferencesKey("fixes_json")

    val fixes: Flow<Map<String, LocalFix>> = context.fixesDataStore.data
        .catch { emit(emptyPreferences()) }
        .map { prefs -> decode(prefs[key]) }

    suspend fun put(cardId: String, fix: LocalFix?) {
        context.fixesDataStore.edit { prefs ->
            val current = decode(prefs[key]).toMutableMap()
            if (fix == null) current.remove(cardId) else current[cardId] = fix
            prefs[key] = encode(current)
        }
    }

    private fun encode(map: Map<String, LocalFix>): String = JsonObject(
        map.mapValues { (_, f) ->
            JsonObject(
                mapOf(
                    "images" to JsonArray(f.images.map { JsonPrimitive(it) }),
                    "hide" to JsonPrimitive(f.hidePhotos),
                )
            )
        }
    ).toString()

    private fun decode(text: String?): Map<String, LocalFix> {
        if (text.isNullOrBlank()) return emptyMap()
        val root = runCatching { Json.parseToJsonElement(text) as? JsonObject }.getOrNull() ?: return emptyMap()
        return root.mapNotNull { (id, el) ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val imgs = (o["images"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }.orEmpty()
            val hide = (o["hide"] as? JsonPrimitive)?.booleanOrNull ?: false
            id to LocalFix(imgs, hide)
        }.toMap()
    }
}
