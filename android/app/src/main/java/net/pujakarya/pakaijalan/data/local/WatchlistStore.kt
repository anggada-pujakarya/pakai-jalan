package net.pujakarya.pakaijalan.data.local

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.emptyPreferences
import androidx.datastore.preferences.core.stringSetPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.map

private val Context.watchlistDataStore: DataStore<Preferences> by preferencesDataStore(name = "watchlist")

/** Local bookmarks of drops/rumors the user wants to keep an eye on (no login, device only). */
class WatchlistStore(private val context: Context) {
    private val key = stringSetPreferencesKey("bookmarked_ids")

    val ids: Flow<Set<String>> = context.watchlistDataStore.data
        .catch { emit(emptyPreferences()) }
        .map { prefs -> prefs[key] ?: emptySet() }

    suspend fun toggle(id: String) {
        context.watchlistDataStore.edit { prefs ->
            val current = prefs[key] ?: emptySet()
            prefs[key] = if (id in current) current - id else current + id
        }
    }
}
