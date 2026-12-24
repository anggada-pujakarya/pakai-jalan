package net.pujakarya.pakaijalan.ui.screens

import net.pujakarya.pakaijalan.ui.components.BrandSuggestChips
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Storefront
import androidx.compose.material.icons.filled.Verified
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import java.time.LocalDate
import androidx.compose.runtime.remember
import net.pujakarya.pakaijalan.domain.FeedFilters
import net.pujakarya.pakaijalan.domain.FeedItem
import net.pujakarya.pakaijalan.domain.SessionMemory
import net.pujakarya.pakaijalan.domain.SortOrder
import net.pujakarya.pakaijalan.ui.components.SortMenu
import net.pujakarya.pakaijalan.domain.FeedParser
import net.pujakarya.pakaijalan.ui.AdaptiveLayout
import net.pujakarya.pakaijalan.ui.ListDetailLayout
import net.pujakarya.pakaijalan.ui.MainViewModel
import net.pujakarya.pakaijalan.ui.UiState
import net.pujakarya.pakaijalan.ui.components.EmptyState
import net.pujakarya.pakaijalan.ui.components.PakaiTopBar
import net.pujakarya.pakaijalan.ui.components.RefreshAction
import net.pujakarya.pakaijalan.ui.components.ReleaseCard
import net.pujakarya.pakaijalan.ui.components.SectionHeader
import net.pujakarya.pakaijalan.ui.components.syncSubtitle
import net.pujakarya.pakaijalan.ui.theme.LocalAccents

/** Indonesian brands outside the Top 100: up to 100 cards (10 pages x 10), ranked by searches + newest. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun OtherLocalScreen(
    state: UiState,
    vm: MainViewModel,
    layout: AdaptiveLayout,
    bottomPadding: Dp,
    today: LocalDate,
) {
    val sort = state.controls.otherSort
    val all = state.snapshot.otherLocal
    val items = remember(all, sort) {
        if (sort == SortOrder.HOT) all.sortedWith(compareByDescending<FeedItem> { it.otherScore }.thenByDescending { it.metrics.hotScore })
        else FeedFilters.sort(all, SortOrder.NEWEST)
    }.take(FeedParser.OTHER_LIST_CAP)
    val positionKey = SessionMemory.key("other", sort)
    val selected = state.snapshot.findItem(state.controls.selectedItemId)
    ListDetailLayout(
        layout = layout,
        hasSelection = selected != null,
        list = {
            Column(Modifier.fillMaxSize()) {
                PakaiTopBar(
                    title = "Other Local",
                    subtitle = syncSubtitle(state.snapshot),
                    actions = { RefreshAction(state.controls.isRefreshing) { vm.refresh() } },
                )
                PullToRefreshBox(
                    isRefreshing = state.controls.isRefreshing,
                    onRefresh = { vm.refresh() },
                    modifier = Modifier.fillMaxSize(),
                ) {
                    FeedGrid(
                        items = items,
                        state = state,
                        positionKey = positionKey,
                        position = vm.listPosition(positionKey),
                        onPosition = { vm.saveListPosition(positionKey, it) },
                        bottomPadding = bottomPadding,
                        today = today,
                        onOpen = vm::select,
                        onBookmark = vm::toggleBookmark,
                        keyPrefix = "other",
                        maxPages = 10,
                        header = {
                            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                TrustBadgeCard()
                                BrandSuggestChips(state, vm)
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    SectionHeader(
                                        title = if (sort == SortOrder.HOT) "Most searched + newest" else "Newest releases",
                                        counter = "${items.size}/${FeedParser.OTHER_LIST_CAP}",
                                        subtitle = "Trending verified local brands · 10 per page",
                                        modifier = Modifier.weight(1f),
                                    )
                                    SortMenu(current = sort, onSelect = vm::setOtherSort)
                                }
                            }
                        },
                        empty = {
                            EmptyState(Icons.Filled.Storefront, "No local news yet", "The next crawl may surface new brands.")
                        },
                    )
                }
            }
        },
        detail = { selected?.let { ItemDetail(it, state, vm, layout, bottomPadding, today) } },
        emptyDetail = { EmptyDetailPane() },
    )
}

@Composable
private fun TrustBadgeCard() {
    val accents = LocalAccents.current
    Surface(
        shape = RoundedCornerShape(18.dp),
        color = accents.confirmedContainer,
        contentColor = MaterialTheme.colorScheme.onSurface,
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(Modifier.padding(14.dp), verticalAlignment = Alignment.Top) {
            Icon(Icons.Filled.Verified, contentDescription = null, tint = accents.confirmed, modifier = Modifier.size(22.dp))
            Spacer(Modifier.width(10.dp))
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text("Verified Indonesian Brand", style = MaterialTheme.typography.titleSmall, color = accents.confirmed)
                Text(
                    "Every card here passed a 3-stage origin check: foreign, foreign-owned, bankrupt and unverified " +
                        "brands are blocked; brands come from our verified watchlist, or the article itself must state " +
                        "Indonesian founding or ownership. Ambiguous brands stay in quarantine and never appear.",
                    style = MaterialTheme.typography.bodySmall,
                )
            }
        }
    }
}
