package net.pujakarya.pakaijalan.data.local

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import net.pujakarya.pakaijalan.domain.SuggestField
import net.pujakarya.pakaijalan.domain.Suggestion
import net.pujakarya.pakaijalan.domain.Suggestions

/** The Suggestions outbox: fixes collected on this phone until they're sent as one batch. */
class SuggestionStore(context: Context) {
    private val prefs = context.getSharedPreferences("suggestions", Context.MODE_PRIVATE)
    private val _items = MutableStateFlow(Suggestions.decode(prefs.getString(KEY, null)))
    val items: StateFlow<List<Suggestion>> = _items.asStateFlow()

    fun add(s: Suggestion) = save(Suggestions.upsert(_items.value, s))

    fun remove(keys: Set<String>) = save(_items.value.filterNot { it.key in keys })

    fun removeSent(sent: List<Suggestion>) {
        // brand suggestions stay visible as "Sent" until the crawler reports them
        val brands = sent.filter { it.field == SuggestField.NEW_BRAND }.map { it.targetId to it.label }
        if (brands.isNotEmpty()) {
            val all = (_sentBrands.value.filterNot { (id, _) -> brands.any { it.first == id } } + brands).takeLast(50)
            _sentBrands.value = all
            prefs.edit().putString(KEY_SENT_BRANDS, all.joinToString("\n") { "${it.first}\t${it.second}" }).apply()
        }
        save(_items.value - sent.toSet())
    }

    private val _sentBrands = MutableStateFlow(
        prefs.getString(KEY_SENT_BRANDS, null).orEmpty().lines().mapNotNull { l ->
            l.split('\t').takeIf { it.size == 2 }?.let { it[0] to it[1] }
        }
    )
    /** (brand slug, name) of brand suggestions already sent from this phone. */
    val sentBrands: StateFlow<List<Pair<String, String>>> = _sentBrands.asStateFlow()

    private fun save(list: List<Suggestion>) {
        _items.value = list
        prefs.edit().putString(KEY, Suggestions.encode(list)).apply()
    }

    private companion object {
        const val KEY = "outbox"
        const val KEY_SENT_BRANDS = "sent_brands"
    }
}
