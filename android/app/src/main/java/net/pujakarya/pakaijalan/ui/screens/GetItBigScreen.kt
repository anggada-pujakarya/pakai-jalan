package net.pujakarya.pakaijalan.ui.screens

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Straighten
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import java.time.LocalDate
import net.pujakarya.pakaijalan.domain.BigSize
import net.pujakarya.pakaijalan.domain.SessionMemory
import net.pujakarya.pakaijalan.domain.SortOrder
import net.pujakarya.pakaijalan.ui.AdaptiveLayout
import net.pujakarya.pakaijalan.ui.ListDetailLayout
import net.pujakarya.pakaijalan.ui.MainViewModel
import net.pujakarya.pakaijalan.ui.UiState
import net.pujakarya.pakaijalan.ui.components.EmptyState
import net.pujakarya.pakaijalan.ui.components.PakaiTopBar
import net.pujakarya.pakaijalan.ui.components.RefreshAction
import net.pujakarya.pakaijalan.ui.components.SectionHeader
import net.pujakarya.pakaijalan.ui.components.SortMenu
import net.pujakarya.pakaijalan.ui.BigMode
import net.pujakarya.pakaijalan.ui.components.BigGuideList
import net.pujakarya.pakaijalan.ui.components.BigModeChips
import net.pujakarya.pakaijalan.ui.components.MySizePanel
import net.pujakarya.pakaijalan.ui.components.syncSubtitle

/** GET IT BIG: every Radar + Other Local card listed up to EU 45–50 (29–35 cm), 10 per page. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun GetItBigScreen(
    state: UiState,
    vm: MainViewModel,
    layout: AdaptiveLayout,
    bottomPadding: Dp,
    today: LocalDate,
) {
    val min = state.controls.bigMin
    val sort = state.controls.bigSort
    val all = state.snapshot.allItems
    val items = remember(all, min, sort) { BigSize.list(all, min, sort) }
    val withSizes = remember(all) { all.count { BigSize.maxEu(it.sizesAvailable) != null } }
    val positionKey = SessionMemory.key("big", min, sort)
    val selected = state.snapshot.findItem(state.controls.selectedItemId)
    ListDetailLayout(
        layout = layout,
        hasSelection = selected != null,
        list = {
            Column(Modifier.fillMaxSize()) {
                PakaiTopBar(
                    title = "GET IT BIG",
                    subtitle = syncSubtitle(state.snapshot),
                    actions = { RefreshAction(state.controls.isRefreshing) { vm.refresh() } },
                )
                BigModeChips(mode = state.controls.bigMode, onMode = vm::setBigMode)
                val withCards = remember(all) { all.map { it.brandId }.toSet() }
                when (state.controls.bigMode) {
                    BigMode.GUIDE -> BigGuideList(
                        guide = state.snapshot.bigGuide,
                        bottomPadding = bottomPadding,
                        hasCards = { it in withCards },
                        onCards = vm::openBrand,
                        logoFor = { state.snapshot.logoFor(it) },
                    )
                    BigMode.MY_SIZE -> MySizePanel(
                        guide = state.snapshot.bigGuide,
                        footCm = state.controls.footCm,
                        onFoot = vm::setFootCm,
                        alerts = state.controls.alerts,
                        onAlert = { cm -> vm.saveAlerts(state.controls.alerts.copy(enabled = true, cm = state.controls.alerts.cm + cm)) },
                        bottomPadding = bottomPadding,
                        hasCards = { it in withCards },
                        onCards = vm::openBrand,
                        logoFor = { state.snapshot.logoFor(it) },
                    )
                    BigMode.CARDS -> PullToRefreshBox(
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
                        keyPrefix = "big",
                        resetKey = "$min-$sort",
                        note = { state.snapshot.bigGuide.cardNote(it.brandId) },
                        header = {
                            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    SectionHeader(
                                        title = "Big feet, sorted",
                                        counter = "${items.size}",
                                        subtitle = "Listed up to EU 45–50 (29–35 cm) · $withSizes of ${all.size} cards list sizes · " +
                                            "see Brand guide & My size for brands that go big",
                                        modifier = Modifier.weight(1f),
                                    )
                                    SortMenu(current = sort, onSelect = vm::setBigSort)
                                }
                                Row(
                                    Modifier.horizontalScroll(rememberScrollState()),
                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                ) {
                                    BigSize.FILTERS.forEach { eu ->
                                        FilterChip(
                                            selected = min == eu,
                                            onClick = { vm.setBigMin(eu) },
                                            label = { Text(if (eu == 45) "EU 45+ · 29 cm" else "EU $eu+", maxLines = 1) },
                                        )
                                    }
                                }
                            }
                        },
                        empty = {
                            EmptyState(
                                Icons.Filled.Straighten,
                                "Nothing up to EU $min yet",
                                "Only cards that list sizes show here. Add a size range on a card or a brand " +
                                    "(Suggest → Sizes / Brand size range) and it appears right away.",
                            )
                        },
                    )
                }
                }
            }
        },
        detail = { selected?.let { ItemDetail(it, state, vm, layout, bottomPadding, today) } },
        emptyDetail = { EmptyDetailPane() },
    )
}
