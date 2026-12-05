package net.pujakarya.pakaijalan.ui.screens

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
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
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
import net.pujakarya.pakaijalan.domain.FeedItem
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

/** Indonesian brands outside the Top 100: strictly 3 most recent + 5 most anticipated. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun OtherLocalScreen(
    state: UiState,
    vm: MainViewModel,
    layout: AdaptiveLayout,
    bottomPadding: Dp,
    today: LocalDate,
) {
    val recent = state.snapshot.otherRecent.take(FeedParser.OTHER_RECENT_CAP)
    val anticipated = state.snapshot.otherAnticipated.take(FeedParser.OTHER_ANTICIPATED_CAP)
    val gridState = rememberLazyGridState()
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
                    LazyVerticalGrid(
                        columns = GridCells.Adaptive(minSize = 300.dp),
                        state = gridState,
                        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 4.dp, bottom = 24.dp + bottomPadding),
                        horizontalArrangement = Arrangement.spacedBy(14.dp),
                        verticalArrangement = Arrangement.spacedBy(14.dp),
                        modifier = Modifier.fillMaxSize(),
                    ) {
                        item(key = "trust", span = { GridItemSpan(maxLineSpan) }) { TrustBadgeCard() }
                        item(key = "recent-header", span = { GridItemSpan(maxLineSpan) }) {
                            SectionHeader(
                                title = "3 Most Recent",
                                counter = "${recent.size}/${FeedParser.OTHER_RECENT_CAP}",
                                subtitle = "Newest releases & news from verified local brands",
                            )
                        }
                        if (recent.isEmpty()) {
                            item(key = "recent-empty", span = { GridItemSpan(maxLineSpan) }) {
                                EmptyState(Icons.Filled.Storefront, "No recent local news yet", "The next crawl may surface new brands.")
                            }
                        }
                        items(recent, key = { "recent-${it.id}" }) { item -> OtherCard(item, state, vm, today) }
                        item(key = "anticipated-header", span = { GridItemSpan(maxLineSpan) }) {
                            SectionHeader(
                                title = "5 Most Anticipated",
                                counter = "${anticipated.size}/${FeedParser.OTHER_ANTICIPATED_CAP}",
                                subtitle = "Rumors & upcoming drops ranked by buzz",
                            )
                        }
                        if (anticipated.isEmpty()) {
                            item(key = "anticipated-empty", span = { GridItemSpan(maxLineSpan) }) {
                                EmptyState(Icons.Filled.Storefront, "No rumors spotted", "Teasers and leaks show up here first.")
                            }
                        }
                        items(anticipated, key = { "anticipated-${it.id}" }) { item -> OtherCard(item, state, vm, today) }
                    }
                }
            }
        },
        detail = { selected?.let { ItemDetail(it, state, vm, layout, bottomPadding, today) } },
        emptyDetail = { EmptyDetailPane() },
    )
}

@Composable
private fun OtherCard(item: FeedItem, state: UiState, vm: MainViewModel, today: LocalDate) {
    ReleaseCard(
        item = item,
        bookmarked = item.id in state.watchlist,
        selected = item.id == state.controls.selectedItemId,
        today = today,
        onClick = { vm.select(item.id) },
        onToggleBookmark = { vm.toggleBookmark(item.id) },
        logoUrl = state.snapshot.logoFor(item.brandId),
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
