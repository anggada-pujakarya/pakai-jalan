package net.pujakarya.pakaijalan.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyGridState
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.SearchOff
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.InputChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import java.time.LocalDate
import net.pujakarya.pakaijalan.domain.Categories
import net.pujakarya.pakaijalan.domain.FeedFilters
import net.pujakarya.pakaijalan.domain.FeedItem
import net.pujakarya.pakaijalan.domain.RadarFilters
import net.pujakarya.pakaijalan.domain.StatusFilter
import net.pujakarya.pakaijalan.ui.AdaptiveLayout
import net.pujakarya.pakaijalan.ui.ListDetailLayout
import net.pujakarya.pakaijalan.ui.MainViewModel
import net.pujakarya.pakaijalan.ui.UiState
import net.pujakarya.pakaijalan.ui.components.EmptyState
import net.pujakarya.pakaijalan.ui.components.PakaiTopBar
import net.pujakarya.pakaijalan.ui.components.RefreshAction
import net.pujakarya.pakaijalan.ui.components.ReleaseCard
import net.pujakarya.pakaijalan.ui.components.SortMenu
import net.pujakarya.pakaijalan.ui.components.SyncLogDialog
import net.pujakarya.pakaijalan.ui.components.syncSubtitle
import net.pujakarya.pakaijalan.ui.theme.MonoSmall

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun RadarScreen(
    state: UiState,
    vm: MainViewModel,
    layout: AdaptiveLayout,
    bottomPadding: Dp,
    today: LocalDate,
) {
    val filters = state.controls.filters
    val items = remember(state.snapshot.items, filters) { FeedFilters.apply(state.snapshot.items, filters) }
    val gridState = rememberLazyGridState()
    val selected = state.snapshot.findItem(state.controls.selectedItemId)
    var showLog by remember { mutableStateOf(false) }
    if (showLog) SyncLogDialog(entries = state.controls.syncLog, onDismiss = { showLog = false })
    ListDetailLayout(
        layout = layout,
        hasSelection = selected != null,
        list = {
            Column(Modifier.fillMaxSize()) {
                PakaiTopBar(
                    title = "Radar",
                    subtitle = syncSubtitle(state.snapshot),
                    actions = {
                        IconButton(onClick = { showLog = true }) { Icon(Icons.Filled.History, contentDescription = "Sync log") }
                        RefreshAction(state.controls.isRefreshing) { vm.refresh() }
                    },
                )
                PullToRefreshBox(
                    isRefreshing = state.controls.isRefreshing,
                    onRefresh = { vm.refresh() },
                    modifier = Modifier.fillMaxSize(),
                ) {
                    FeedGrid(
                        items = items,
                        state = state,
                        gridState = gridState,
                        bottomPadding = bottomPadding,
                        today = today,
                        onOpen = vm::select,
                        onBookmark = vm::toggleBookmark,
                        header = {
                            RadarFilterBar(
                                filters = filters,
                                brandName = state.snapshot.brandName(filters.brandId),
                                resultCount = items.size,
                                vm = vm,
                            )
                        },
                        empty = {
                            EmptyState(
                                icon = Icons.Filled.SearchOff,
                                title = if (state.snapshot.items.isEmpty()) "No drops yet" else "Nothing matches these filters",
                                body = if (state.snapshot.items.isEmpty()) {
                                    "The crawler refreshes every 8 hours. Pull to refresh once the first crawl has run."
                                } else {
                                    "Try another category or status."
                                },
                            )
                        },
                    )
                }
            }
        },
        detail = { selected?.let { ItemDetail(it, state, vm, layout, bottomPadding, today) } },
        emptyDetail = { EmptyDetailPane() },
    )
}

/** Shared adaptive card grid (1 column on the cover screen, 2+ on the inner screen). */
@Composable
fun FeedGrid(
    items: List<FeedItem>,
    state: UiState,
    gridState: LazyGridState,
    bottomPadding: Dp,
    today: LocalDate,
    onOpen: (String) -> Unit,
    onBookmark: (String) -> Unit,
    header: @Composable () -> Unit,
    empty: @Composable () -> Unit,
    keyPrefix: String = "feed",
) {
    LazyVerticalGrid(
        columns = GridCells.Adaptive(minSize = 300.dp),
        state = gridState,
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 4.dp, bottom = 24.dp + bottomPadding),
        horizontalArrangement = Arrangement.spacedBy(14.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
        modifier = Modifier.fillMaxSize(),
    ) {
        // Stable header key: the search field lives here and must keep focus while typing.
        item(key = "grid-header", span = { GridItemSpan(maxLineSpan) }) { header() }
        if (items.isEmpty()) {
            item(key = "grid-empty", span = { GridItemSpan(maxLineSpan) }) { empty() }
        }
        items(items, key = { "$keyPrefix-${it.id}" }) { item ->
            ReleaseCard(
                item = item,
                bookmarked = item.id in state.watchlist,
                selected = item.id == state.controls.selectedItemId,
                today = today,
                onClick = { onOpen(item.id) },
                onToggleBookmark = { onBookmark(item.id) },
                logoUrl = state.snapshot.logoFor(item.brandId),
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun RadarFilterBar(filters: RadarFilters, brandName: String?, resultCount: Int, vm: MainViewModel) {
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        if (filters.brandId != null) {
            InputChip(
                selected = true,
                onClick = { vm.clearBrandFilter() },
                label = { Text("Brand: ${brandName ?: filters.brandId}") },
                trailingIcon = { Icon(Icons.Filled.Close, contentDescription = "Clear brand filter", modifier = Modifier.size(16.dp)) },
            )
        }
        LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(Categories.chips) { chip ->
                FilterChip(
                    selected = filters.category == chip,
                    onClick = { vm.setCategory(chip) },
                    label = { Text(chip, maxLines = 1) },
                )
            }
        }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            SingleChoiceSegmentedButtonRow(Modifier.weight(1f)) {
                StatusFilter.entries.forEachIndexed { index, status ->
                    SegmentedButton(
                        selected = filters.status == status,
                        onClick = { vm.setStatus(status) },
                        shape = SegmentedButtonDefaults.itemShape(index = index, count = StatusFilter.entries.size),
                        label = { Text(status.label, maxLines = 1) },
                    )
                }
            }
            SortMenu(current = filters.sort, onSelect = vm::setSort)
        }
        Text(
            "$resultCount tracked from the Top 100 verified Indonesian brands",
            style = MonoSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

/** Detail pane wiring shared by Radar, Other Local and Search. */
@Composable
fun ItemDetail(
    item: FeedItem,
    state: UiState,
    vm: MainViewModel,
    layout: AdaptiveLayout,
    bottomPadding: Dp,
    today: LocalDate,
) {
    DetailScreen(
        item = item,
        bookmarked = item.id in state.watchlist,
        today = today,
        showBack = !layout.twoPane,
        tabletopHingePx = layout.tabletopHingePx,
        bottomPadding = bottomPadding,
        onClose = vm::closeDetail,
        onToggleBookmark = { vm.toggleBookmark(item.id) },
        logoUrl = state.snapshot.logoFor(item.brandId),
        hasLocalFix = item.id in state.fixes,
        onSaveFix = { fix -> vm.saveFix(item.id, fix) },
    )
}
