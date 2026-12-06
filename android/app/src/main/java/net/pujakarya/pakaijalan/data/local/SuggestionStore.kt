package net.pujakarya.pakaijalan.data.local

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import net.pujakarya.pakaijalan.domain.Suggestion
import net.pujakarya.pakaijalan.domain.Suggestions

/** The Suggestions outbox: fixes collected on this phone until they're sent as one batch. */
class SuggestionStore(context: Context) {
    private val prefs = context.getSharedPreferences("suggestions", Context.MODE_PRIVATE)
    private val _items = MutableStateFlow(Suggestions.decode(prefs.getString(KEY, null)))
    val items: StateFlow<List<Suggestion>> = _items.asStateFlow()

    fun add(s: Suggestion) = save(Suggestions.upsert(_items.value, s))

    fun remove(keys: Set<String>) = save(_items.value.filterNot { it.key in keys })

    fun removeSent(sent: List<Suggestion>) = save(_items.value - sent.toSet())

    private fun save(list: List<Suggestion>) {
        _items.value = list
        prefs.edit().putString(KEY, Suggestions.encode(list)).apply()
    }

    private companion object {
        const val KEY = "outbox"
    }
}
