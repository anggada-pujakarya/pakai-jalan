package net.pujakarya.pakaijalan.ui.screens

import net.pujakarya.pakaijalan.ui.components.BrandSuggestChips
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.SearchOff
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material3.AssistChip
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SuggestionChip
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import java.time.LocalDate
import net.pujakarya.pakaijalan.domain.SearchEngine
import net.pujakarya.pakaijalan.domain.SessionMemory
import net.pujakarya.pakaijalan.domain.StatusFilter
import net.pujakarya.pakaijalan.ui.AdaptiveLayout
import net.pujakarya.pakaijalan.ui.ListDetailLayout
import net.pujakarya.pakaijalan.ui.MainViewModel
import net.pujakarya.pakaijalan.ui.UiState
import net.pujakarya.pakaijalan.ui.components.EmptyState
import net.pujakarya.pakaijalan.ui.components.PakaiTopBar
import net.pujakarya.pakaijalan.ui.components.SectionHeader
import net.pujakarya.pakaijalan.ui.theme.MonoSmall

/** Instant local full-text search (models, brands, materials, categories, cities) + watchlist. */
@Composable
fun SearchScreen(
    state: UiState,
    vm: MainViewModel,
    layout: AdaptiveLayout,
    bottomPadding: Dp,
    today: LocalDate,
) {
    val query = state.controls.searchQuery
    val tag = state.controls.searchTag
    val all = state.snapshot.searchItems // today's cards + the last 90 days
    val results = remember(all, query, tag) { SearchEngine.search(all, query, tag) }
    val brandHits = remember(state.snapshot.brands, query) { SearchEngine.searchBrands(state.snapshot.brands, query) }
    val watchItems = remember(all, state.watchlist) { all.filter { it.id in state.watchlist } }
    val selected = state.snapshot.findItem(state.controls.selectedItemId)
    val searching = query.isNotBlank() || tag != StatusFilter.ALL
    // Stable while typing (the search field lives in the list header and must keep focus)
    val positionKey = SessionMemory.key("search", searching, tag)
    ListDetailLayout(
        layout = layout,
        hasSelection = selected != null,
        list = {
            Column(Modifier.fillMaxSize().imePadding()) {
                PakaiTopBar(title = "Search & Watchlist", subtitle = "${all.size} drops indexed offline")
                FeedGrid(
                    items = if (searching) results else watchItems,
                    state = state,
                    positionKey = positionKey,
                    position = vm.listPosition(positionKey),
                    onPosition = { vm.saveListPosition(positionKey, it) },
                    resetKey = query.trim(),
                    bottomPadding = bottomPadding,
                    today = today,
                    onOpen = vm::select,
                    onBookmark = vm::toggleBookmark,
                    keyPrefix = if (searching) "result" else "watch",
                    header = {
                        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            SearchHeader(
                                query = query,
                                onQuery = vm::setSearchQuery,
                                tag = tag,
                                onTag = vm::setSearchTag,
                                searching = searching,
                                resultCount = results.size,
                                watchCount = watchItems.size,
                                brandHits = brandHits.map { it.id to it.shortName },
                                onBrand = vm::showBrand,
                            )
                            // a brand nobody tracks yet → suggest it right from here
                            if (query.trim().length >= 2 && brandHits.isEmpty()) BrandSuggestChips(state, vm, prefill = query)
                        }
                    },
                    empty = {
                        if (searching) {
                            EmptyState(
                                Icons.Filled.SearchOff,
                                if (query.isBlank()) "No ${tag.label.lowercase()} cards right now" else "No matches for \"$query\"",
                                "Search works on models, brands, materials like Vibram or Cordovan, categories, cities and the RELEASED / RUMOR / PROMO tags.",
                            )
                        } else {
                            EmptyState(Icons.Outlined.BookmarkBorder, "Your watchlist is empty", "Tap the bookmark on any card to pin upcoming drops and rumors here. Saved on this device only.")
                        }
                    },
                )
            }
        },
        detail = { selected?.let { ItemDetail(it, state, vm, layout, bottomPadding, today) } },
        emptyDetail = { EmptyDetailPane() },
    )
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun SearchHeader(
    query: String,
    onQuery: (String) -> Unit,
    tag: StatusFilter,
    onTag: (StatusFilter) -> Unit,
    searching: Boolean,
    resultCount: Int,
    watchCount: Int,
    brandHits: List<Pair<String, String>>,
    onBrand: (String) -> Unit,
) {
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        OutlinedTextField(
            value = query,
            onValueChange = onQuery,
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
            placeholder = { Text("Try Vibram, Carbon, Cordovan, Bandung…") },
            leadingIcon = { Icon(Icons.Filled.Search, contentDescription = null) },
            trailingIcon = {
                if (query.isNotEmpty()) {
                    IconButton(onClick = { onQuery("") }) { Icon(Icons.Filled.Close, contentDescription = "Clear search") }
                }
            },
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
            shape = RoundedCornerShape(16.dp),
        )
        // Permanent tag filters
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf(StatusFilter.RELEASED, StatusFilter.RUMOR, StatusFilter.PROMO).forEach { t ->
                FilterChip(
                    selected = tag == t,
                    onClick = { onTag(if (tag == t) StatusFilter.ALL else t) },
                    label = { Text("[${t.tag!!.label}]", maxLines = 1) },
                )
            }
        }
        if (!searching) {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                SearchEngine.suggestions.forEach { s ->
                    SuggestionChip(onClick = { onQuery(s) }, label = { Text(s) })
                }
            }
            SectionHeader(title = "Watchlist", counter = "$watchCount pinned")
        } else {
            if (brandHits.isNotEmpty()) {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    brandHits.forEach { (id, name) ->
                        AssistChip(onClick = { onBrand(id) }, label = { Text("Brand: $name") })
                    }
                }
            }
            Text("$resultCount results", style = MonoSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}
