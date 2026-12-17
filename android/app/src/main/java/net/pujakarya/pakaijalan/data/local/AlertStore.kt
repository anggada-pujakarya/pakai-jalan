package net.pujakarya.pakaijalan.data.local

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.emptyPreferences
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.core.stringSetPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import java.time.ZonedDateTime
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import net.pujakarya.pakaijalan.domain.SizeAlertSettings
import net.pujakarya.pakaijalan.domain.UpdateSchedule

private val Context.alertsDataStore: DataStore<Preferences> by preferencesDataStore(name = "alerts")

/** Size alerts, the cards already checked for alerts, and the 3-a-day manual update quota. */
class AlertStore(private val context: Context) {
    private val enabledKey = booleanPreferencesKey("enabled")
    private val euKey = stringSetPreferencesKey("eu")
    private val cmKey = stringSetPreferencesKey("cm")
    private val seenKey = stringSetPreferencesKey("seen_ids")
    private val quotaDayKey = stringPreferencesKey("quota_day")
    private val quotaCountKey = intPreferencesKey("quota_count")

    private val data = context.alertsDataStore.data.catch { emit(emptyPreferences()) }

    val settings: Flow<SizeAlertSettings> = data.map { p ->
        SizeAlertSettings(
            enabled = p[enabledKey] ?: false,
            eu = p[euKey].orEmpty().mapNotNull { it.toDoubleOrNull() }.toSet(),
            cm = p[cmKey].orEmpty().mapNotNull { it.toDoubleOrNull() }.toSet(),
        )
    }

    suspend fun save(s: SizeAlertSettings) {
        context.alertsDataStore.edit { p ->
            p[enabledKey] = s.enabled
            p[euKey] = s.eu.map { it.toString() }.toSet()
            p[cmKey] = s.cm.map { it.toString() }.toSet()
        }
    }

    suspend fun seen(): Set<String> = data.first()[seenKey].orEmpty()

    suspend fun markSeen(ids: Collection<String>) {
        context.alertsDataStore.edit { p ->
            val all = (p[seenKey].orEmpty() + ids)
            p[seenKey] = if (all.size > 2000) ids.toSet() else all
        }
    }

    /** Manual updates left in the current quota day (resets 09:00 Jakarta). */
    val updatesLeft: Flow<Int> = data.map { p -> UpdateSchedule.left(p[quotaDayKey], p[quotaCountKey] ?: 0, ZonedDateTime.now()) }

    /** Uses one manual update; false when today's 3 are gone. */
    suspend fun tryUseUpdate(now: ZonedDateTime = ZonedDateTime.now()): Boolean {
        var ok = false
        context.alertsDataStore.edit { p ->
            val day = UpdateSchedule.quotaDay(now).toString()
            val used = UpdateSchedule.used(p[quotaDayKey], p[quotaCountKey] ?: 0, now)
            if (used < UpdateSchedule.MANUAL_PER_DAY) {
                p[quotaDayKey] = day
                p[quotaCountKey] = used + 1
                ok = true
            }
        }
        return ok
    }
}
