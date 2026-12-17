package net.pujakarya.pakaijalan.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.padding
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
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Event
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Sell
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.SystemUpdate
import androidx.compose.material.icons.filled.SearchOff
import androidx.compose.material3.Badge
import androidx.compose.material.icons.filled.NotificationsActive
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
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
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import java.time.LocalDate
import net.pujakarya.pakaijalan.domain.Categories
import net.pujakarya.pakaijalan.domain.FeedFilters
import net.pujakarya.pakaijalan.domain.FeedItem
import kotlinx.coroutines.launch
import net.pujakarya.pakaijalan.BuildConfig
import net.pujakarya.pakaijalan.util.Links
import net.pujakarya.pakaijalan.domain.ItemTag
import net.pujakarya.pakaijalan.domain.ListPosition
import net.pujakarya.pakaijalan.domain.Paging
import net.pujakarya.pakaijalan.domain.SessionMemory
import net.pujakarya.pakaijalan.domain.RadarFilters
import net.pujakarya.pakaijalan.domain.RadarScope
import net.pujakarya.pakaijalan.domain.StatusFilter
import net.pujakarya.pakaijalan.ui.AdaptiveLayout
import net.pujakarya.pakaijalan.ui.ListDetailLayout
import net.pujakarya.pakaijalan.ui.MainViewModel
import net.pujakarya.pakaijalan.ui.UiState
import net.pujakarya.pakaijalan.ui.components.BackToTop
import net.pujakarya.pakaijalan.ui.components.AppMark
import net.pujakarya.pakaijalan.ui.components.EmptyState
import net.pujakarya.pakaijalan.ui.components.EventsHeader
import net.pujakarya.pakaijalan.ui.components.NewsCard
import net.pujakarya.pakaijalan.ui.components.PromoHeader
import net.pujakarya.pakaijalan.ui.components.RadarSectionTabs
import net.pujakarya.pakaijalan.ui.RadarSection
import net.pujakarya.pakaijalan.ui.components.OutboxDialog
import net.pujakarya.pakaijalan.ui.components.PagerBar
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
    val section = state.controls.radarSection
    val releaseFilters = if (filters.status == StatusFilter.PROMO) filters.copy(status = StatusFilter.ALL) else filters
    // All local = Top 100 + every other verified local brand; Top 100 narrows it (a brand filter always wins)
    val topOnly = filters.scope == RadarScope.TOP_100 && filters.brandId == null
    val items = remember(state.snapshot.radarItems, releaseFilters) {
        FeedFilters.apply(state.snapshot.radarItems.filter { it.tag != ItemTag.PROMO }, releaseFilters)
    }
    val promoItems = remember(state.snapshot.promoItems, filters) {
        FeedFilters.sort(
            state.snapshot.promoItems.filter {
                Categories.matches(filters.category, it.category) && (filters.brandId == null || it.brandId == filters.brandId) &&
                    (!topOnly || it.isTop100)
            },
            filters.sort,
        )
    }
    val events = remember(state.snapshot.events, filters.brandId, topOnly) {
        state.snapshot.events.filter { (filters.brandId == null || it.brandId == filters.brandId) && (!topOnly || it.isTop100) }
    }
    val deals = remember(state.snapshot.deals, filters.brandId, topOnly) {
        state.snapshot.deals.filter { (filters.brandId == null || it.brandId == filters.brandId) && (!topOnly || it.isTop100) }
    }
    val positionKey = SessionMemory.key("radar", section, if (section == RadarSection.RELEASES) releaseFilters else filters)
    val selected = state.snapshot.findItem(state.controls.selectedItemId)
    var showLog by remember { mutableStateOf(false) }
    var showOutbox by remember { mutableStateOf(false) }
    var menu by remember { mutableStateOf(false) }
    val context = LocalContext.current
    if (showLog) SyncLogDialog(entries = state.controls.syncLog, onDismiss = { showLog = false })
    if (showOutbox) {
        OutboxDialog(
            items = state.outbox,
            repo = BuildConfig.GITHUB_REPO,
            onRemove = vm::removeSuggestion,
            onOpenIssue = { url -> Links.open(context, url) },
            onSent = vm::markSent,
            onDismiss = { showOutbox = false },
            onAdd = vm::suggest,
        )
    }
    ListDetailLayout(
        layout = layout,
        hasSelection = selected != null,
        list = {
            Column(Modifier.fillMaxSize()) {
                PakaiTopBar(
                    title = "Pakai Jalan",
                    subtitle = syncSubtitle(state.snapshot),
                    navigationIcon = { AppMark(Modifier.padding(start = 12.dp, end = 4.dp)) },
                    actions = {
                        if (state.outbox.isNotEmpty()) {
                            IconButton(onClick = { showOutbox = true }) {
                                BadgedBox(badge = { Badge { Text("${state.outbox.size}") } }) {
                                    Icon(Icons.AutoMirrored.Filled.Send, contentDescription = "Suggestions to send")
                                }
                            }
                        }
                        RefreshAction(state.controls.isRefreshing) { vm.refresh() }
                        Box {
                            IconButton(onClick = { menu = true }) {
                                BadgedBox(badge = { if (state.controls.updateAvailable != null) Badge() }) {
                                    Icon(Icons.Filled.MoreVert, contentDescription = "More")
                                }
                            }
                            DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                                DropdownMenuItem(
                                    text = {
                                        Text(
                                            "Updates: ${state.controls.updatesLeft}/3 left today (resets 09:00) · auto 07:00 & 19:00",
                                            style = MaterialTheme.typography.bodySmall,
                                        )
                                    },
                                    onClick = { menu = false },
                                    enabled = false,
                                )
                                DropdownMenuItem(
                                    text = { Text("Size alerts" + if (state.controls.alerts.isActive) " · on" else "") },
                                    leadingIcon = { Icon(Icons.Filled.NotificationsActive, contentDescription = null) },
                                    onClick = { menu = false; vm.showAlerts(true) },
                                )
                                DropdownMenuItem(
                                    text = { Text("Sync log") },
                                    leadingIcon = { Icon(Icons.Filled.History, contentDescription = null) },
                                    onClick = { menu = false; showLog = true },
                                )
                                DropdownMenuItem(
                                    text = { Text("Suggestions (${state.outbox.size})") },
                                    leadingIcon = { Icon(Icons.AutoMirrored.Filled.Send, contentDescription = null) },
                                    onClick = { menu = false; showOutbox = true },
                                )
                                DropdownMenuItem(
                                    text = {
                                        Text(
                                            if (state.controls.updateAvailable != null) "New version available"
                                            else "Check new version"
                                        )
                                    },
                                    leadingIcon = { Icon(Icons.Filled.SystemUpdate, contentDescription = null) },
                                    onClick = { menu = false; vm.checkForUpdate() },
                                )
                            }
                        }
                    },
                )
                RadarSectionTabs(
                    section = section,
                    counts = Triple(items.size, promoItems.size + deals.size, events.size),
                    onSelect = vm::setRadarSection,
                )
                RadarScopeRow(
                    scope = filters.scope,
                    brandFiltered = filters.brandId != null,
                    onSelect = vm::setRadarScope,
                )
                PullToRefreshBox(
                    isRefreshing = state.controls.isRefreshing,
                    onRefresh = { vm.refresh() },
                    modifier = Modifier.fillMaxSize(),
                ) {
                    when (section) {
                        RadarSection.RELEASES -> FeedGrid(
                            items = items,
                            state = state,
                            positionKey = positionKey,
                            position = vm.listPosition(positionKey),
                            onPosition = { vm.saveListPosition(positionKey, it) },
                            bottomPadding = bottomPadding,
                            today = today,
                            onOpen = vm::select,
                            onBookmark = vm::toggleBookmark,
                            header = {
                                RadarFilterBar(
                                    filters = releaseFilters,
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
                                        "The crawler refreshes every 2 hours. Pull to refresh once the first crawl has run."
                                    } else {
                                        "Try another category or status."
                                    },
                                )
                            },
                        )
                        RadarSection.PROMO -> FeedGrid(
                            items = promoItems,
                            state = state,
                            positionKey = positionKey,
                            position = vm.listPosition(positionKey),
                            onPosition = { vm.saveListPosition(positionKey, it) },
                            bottomPadding = bottomPadding,
                            today = today,
                            onOpen = vm::select,
                            onBookmark = vm::toggleBookmark,
                            keyPrefix = "promo",
                            header = {
                                PromoHeader(
                                    deals = deals,
                                    count = promoItems.size,
                                    filters = filters,
                                    brandName = state.snapshot.brandName(filters.brandId),
                                    logoFor = state.snapshot::logoFor,
                                    vm = vm,
                                )
                            },
                            empty = {
                                if (deals.isEmpty()) {
                                    EmptyState(
                                        icon = Icons.Filled.Sell,
                                        title = "No promos right now",
                                        body = "Price drops, discounts, cashback and bundles on local shoes show up here.",
                                    )
                                }
                            },
                        )
                        RadarSection.EVENTS -> PagedGrid(
                            items = events,
                            key = { "event-${it.id}" },
                            positionKey = positionKey,
                            position = vm.listPosition(positionKey),
                            onPosition = { vm.saveListPosition(positionKey, it) },
                            bottomPadding = bottomPadding,
                            minCellWidth = 320.dp,
                            header = {
                                EventsHeader(
                                    count = events.size,
                                    brandName = state.snapshot.brandName(filters.brandId),
                                    onClearBrand = vm::clearBrandFilter,
                                )
                            },
                            empty = {
                                EmptyState(
                                    icon = Icons.Filled.Event,
                                    title = "No brand events right now",
                                    body = "Launch events, pop-ups, exhibitions, store openings and community runs by local brands appear here.",
                                )
                            },
                        ) { ev ->
                            NewsCard(
                                news = ev,
                                logoUrl = state.snapshot.logoFor(ev.brandId),
                                onFeatured = { link -> link.itemId?.let(vm::select) ?: vm.searchFor(link.name) },
                                onOpenSource = { url -> Links.open(context, url) },
                            )
                        }
                    }
                }
            }
        },
        detail = { selected?.let { ItemDetail(it, state, vm, layout, bottomPadding, today) } },
        emptyDetail = { EmptyDetailPane() },
    )
}

/**
 * Shared adaptive card grid (1 column on the cover screen, 2+ on the inner screen), 10 cards per page
 * with page buttons at the bottom; changing page jumps back to the top.
 *
 * Page and scroll live in the session memory under [positionKey] (one entry per list + filters), so
 * opening a card and going back, switching tabs, or clearing a filter returns to the same page and
 * spot. [resetKey] (e.g. the search text) starts that list from page 1 when it changes.
 */
@Composable
fun FeedGrid(
    items: List<FeedItem>,
    state: UiState,
    positionKey: String,
    position: ListPosition,
    onPosition: (ListPosition) -> Unit,
    bottomPadding: Dp,
    today: LocalDate,
    onOpen: (String) -> Unit,
    onBookmark: (String) -> Unit,
    header: @Composable () -> Unit,
    empty: @Composable () -> Unit,
    keyPrefix: String = "feed",
    resetKey: String = "",
    maxPages: Int = Int.MAX_VALUE,
    note: (FeedItem) -> String? = { null },
) {
    PagedGrid(
        items = items, key = { "$keyPrefix-${it.id}" }, positionKey = positionKey, position = position,
        onPosition = onPosition, bottomPadding = bottomPadding, header = header, empty = empty,
        resetKey = resetKey, maxPages = maxPages,
    ) { item ->
        ReleaseCard(
            item = item,
            bookmarked = item.id in state.watchlist,
            selected = item.id == state.controls.selectedItemId,
            today = today,
            onClick = { onOpen(item.id) },
            onToggleBookmark = { onBookmark(item.id) },
            logoUrl = state.snapshot.logoFor(item.brandId),
            note = note(item),
        )
    }
}

/** 10-per-page grid of anything, with session-remembered page + scroll (see [FeedGrid]). */
@Composable
fun <T> PagedGrid(
    items: List<T>,
    key: (T) -> String,
    positionKey: String,
    position: ListPosition,
    onPosition: (ListPosition) -> Unit,
    bottomPadding: Dp,
    header: @Composable () -> Unit,
    empty: @Composable () -> Unit,
    resetKey: String = "",
    maxPages: Int = Int.MAX_VALUE,
    minCellWidth: Dp = 300.dp,
    itemContent: @Composable (T) -> Unit,
) {
    val start = remember(positionKey) { if (position.token == resetKey) position else ListPosition(token = resetKey) }
    val gridState = remember(positionKey) { LazyGridState(start.index, start.offset) }
    var pageState by remember(positionKey) { mutableIntStateOf(start.page) }
    var token by remember(positionKey) { mutableStateOf(start.token) }
    val pageCount = Paging.pageCount(items.size, maxPages)
    val page = pageState.coerceIn(0, pageCount - 1)
    val visible = remember(items, page, maxPages) { Paging.page(items, page, maxPages) }
    val total = if (maxPages == Int.MAX_VALUE) items.size else minOf(items.size, maxPages * Paging.PAGE_SIZE)
    val scope = rememberCoroutineScope()
    val showTop by remember(gridState) { derivedStateOf { gridState.firstVisibleItemIndex > 2 } }
    // New search text → page 1 of the new results
    LaunchedEffect(positionKey, resetKey) {
        if (token != resetKey) {
            token = resetKey
            pageState = 0
            gridState.scrollToItem(0)
        }
    }
    val save by rememberUpdatedState(onPosition)
    LaunchedEffect(positionKey) {
        snapshotFlow {
            ListPosition(pageState, gridState.firstVisibleItemIndex, gridState.firstVisibleItemScrollOffset, token)
        }.collect { save(it) }
    }
    Box(Modifier.fillMaxSize()) {
        LazyVerticalGrid(
            columns = GridCells.Adaptive(minSize = minCellWidth),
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
            items(visible, key = key) { item -> itemContent(item) }
            item(key = "grid-pager", span = { GridItemSpan(maxLineSpan) }) {
                PagerBar(page = page, pageCount = pageCount, total = total, onPage = { p ->
                    pageState = p.coerceIn(0, pageCount - 1)
                    scope.launch { gridState.scrollToItem(0) }
                })
            }
        }
        BackToTop(
            visible = showTop,
            onClick = { scope.launch { gridState.animateScrollToItem(0) } },
            modifier = Modifier.align(Alignment.BottomEnd).padding(end = 16.dp, bottom = 16.dp + bottomPadding),
        )
    }
}

/** All local | Top 100, shown above every Radar section. */
@Composable
private fun RadarScopeRow(scope: RadarScope, brandFiltered: Boolean, onSelect: (RadarScope) -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 6.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        RadarScope.entries.forEach { s ->
            FilterChip(
                selected = scope == s && !brandFiltered,
                onClick = { onSelect(s) },
                label = { Text(s.label, maxLines = 1) },
                enabled = !brandFiltered,
            )
        }
        if (brandFiltered) {
            Text("One brand", style = MonoSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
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
            val statuses = listOf(StatusFilter.ALL, StatusFilter.RELEASED, StatusFilter.RUMOR)
            SingleChoiceSegmentedButtonRow(Modifier.weight(1f)) {
                statuses.forEachIndexed { index, status ->
                    SegmentedButton(
                        selected = filters.status == status,
                        onClick = { vm.setStatus(status) },
                        shape = SegmentedButtonDefaults.itemShape(index = index, count = statuses.size),
                        label = { Text(status.label, maxLines = 1) },
                    )
                }
            }
            SortMenu(current = filters.sort, onSelect = vm::setSort)
        }
        Text(
            "$resultCount new releases & rumors · " +
                (if (filters.scope == RadarScope.TOP_100) "Top 100 brands" else "every verified Indonesian brand") + " · 10 per page",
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
        onSuggest = vm::suggest,
    )
}
