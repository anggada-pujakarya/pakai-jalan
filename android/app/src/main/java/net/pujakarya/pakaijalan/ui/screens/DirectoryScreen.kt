package net.pujakarya.pakaijalan.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.grid.LazyGridState
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.snapshotFlow
import net.pujakarya.pakaijalan.domain.ListPosition
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.OpenInNew
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.SearchOff
import androidx.compose.material3.AssistChip
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedCard
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import net.pujakarya.pakaijalan.domain.BrandDirectory
import net.pujakarya.pakaijalan.domain.BrandEntry
import net.pujakarya.pakaijalan.domain.Categories
import net.pujakarya.pakaijalan.domain.FeedFilters
import net.pujakarya.pakaijalan.domain.FeedItem
import net.pujakarya.pakaijalan.domain.SortOrder
import net.pujakarya.pakaijalan.domain.Top100Update
import net.pujakarya.pakaijalan.ui.MainViewModel
import net.pujakarya.pakaijalan.ui.UiState
import net.pujakarya.pakaijalan.ui.components.BrandLogo
import net.pujakarya.pakaijalan.ui.components.EmptyState
import net.pujakarya.pakaijalan.ui.components.PakaiTopBar
import net.pujakarya.pakaijalan.ui.components.Pill
import net.pujakarya.pakaijalan.ui.theme.LocalAccents
import net.pujakarya.pakaijalan.ui.theme.MonoBadge
import net.pujakarya.pakaijalan.ui.theme.MonoSmall
import net.pujakarya.pakaijalan.util.Links

/** Searchable directory of the 100 verified brands; tapping one filters the Radar to that brand. */
@Composable
fun DirectoryScreen(state: UiState, vm: MainViewModel, bottomPadding: Dp) {
    val c = state.controls
    val brands = remember(state.snapshot.brands, c.directoryQuery, c.directoryTier, c.directoryCategory, c.showLegacy) {
        BrandDirectory.filter(state.snapshot.brands, c.directoryQuery, c.directoryTier, c.directoryCategory, c.showLegacy)
    }
    // Each brand's cards (releases, rumors, promos), newest first — shown on its row
    val updates = remember(state.snapshot.radarItems) {
        FeedFilters.sort(state.snapshot.radarItems, SortOrder.NEWEST).groupBy { it.brandId }
    }
    // Scroll position survives tab switches for the whole session
    val gridState = remember {
        val start = vm.listPosition("directory")
        LazyGridState(start.index, start.offset)
    }
    LaunchedEffect(gridState) {
        snapshotFlow { ListPosition(0, gridState.firstVisibleItemIndex, gridState.firstVisibleItemScrollOffset) }
            .collect { vm.saveListPosition("directory", it) }
    }
    Column(Modifier.fillMaxSize()) {
        PakaiTopBar(
            title = "Top 100 Directory",
            subtitle = "${state.snapshot.brands.size} verified Indonesian footwear brands",
        )
        LazyVerticalGrid(
            columns = GridCells.Adaptive(minSize = 320.dp),
            state = gridState,
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 4.dp, bottom = 24.dp + bottomPadding),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            modifier = Modifier.fillMaxSize(),
        ) {
            state.snapshot.top100Update?.let { up ->
                if (up.promoted.isNotEmpty() || up.demoted.isNotEmpty()) {
                    item(key = "dir-rerank", span = { GridItemSpan(maxLineSpan) }) { RerankBanner(up) }
                }
            }
            item(key = "dir-filters", span = { GridItemSpan(maxLineSpan) }) {
                DirectoryFilters(state, vm, brands.size)
            }
            if (c.directoryQuery.isNotBlank()) {
                item(key = "dir-cards", span = { GridItemSpan(maxLineSpan) }) {
                    AssistChip(
                        onClick = { vm.searchFor(c.directoryQuery) },
                        label = { Text("See every card matching \"${c.directoryQuery.trim()}\"") },
                        leadingIcon = { Icon(Icons.Filled.Search, contentDescription = null, modifier = Modifier.size(18.dp)) },
                    )
                }
            }
            if (brands.isEmpty()) {
                item(key = "dir-empty", span = { GridItemSpan(maxLineSpan) }) {
                    EmptyState(Icons.Filled.SearchOff, "No brand matches", "Try a city like Bandung or a category.")
                }
            }
            items(brands, key = { "brand-${it.id}" }) { brand ->
                BrandCard(brand = brand, updates = updates[brand.id].orEmpty(), onOpen = { vm.openBrand(brand.id) })
            }
        }
    }
}

@Composable
private fun DirectoryFilters(state: UiState, vm: MainViewModel, count: Int) {
    val c = state.controls
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        OutlinedTextField(
            value = c.directoryQuery,
            onValueChange = vm::setDirectoryQuery,
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
            placeholder = { Text("Search brand, city or category") },
            leadingIcon = { Icon(Icons.Filled.Search, contentDescription = null) },
            trailingIcon = {
                if (c.directoryQuery.isNotEmpty()) {
                    IconButton(onClick = { vm.setDirectoryQuery("") }) { Icon(Icons.Filled.Close, contentDescription = "Clear") }
                }
            },
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
            shape = RoundedCornerShape(16.dp),
        )
        LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            item(key = "tier-all") {
                FilterChip(selected = c.directoryTier == null, onClick = { vm.setDirectoryTier(null) }, label = { Text("All tiers") })
            }
            items((1..5).toList(), key = { "tier-$it" }) { tier ->
                FilterChip(
                    selected = c.directoryTier == tier,
                    onClick = { vm.setDirectoryTier(if (c.directoryTier == tier) null else tier) },
                    label = { Text("Tier $tier") },
                )
            }
            item(key = "legacy") {
                FilterChip(selected = c.showLegacy, onClick = { vm.setShowLegacy(!c.showLegacy) }, label = { Text("Show legacy") })
            }
        }
        LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            item(key = "cat-all") {
                FilterChip(selected = c.directoryCategory == null, onClick = { vm.setDirectoryCategory(null) }, label = { Text("All categories") })
            }
            items(Categories.directory, key = { "cat-$it" }) { cat ->
                FilterChip(
                    selected = c.directoryCategory == cat,
                    onClick = { vm.setDirectoryCategory(if (c.directoryCategory == cat) null else cat) },
                    label = { Text(cat, maxLines = 1) },
                )
            }
        }
        Text("$count brands · tap a brand for its page: links, big sizes & every card", style = MonoSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

/** "Top 100 updated on the 24th": who joined and who dropped. */
@Composable
private fun RerankBanner(up: Top100Update) {
    val accents = LocalAccents.current
    Surface(shape = RoundedCornerShape(18.dp), color = accents.hotContainer, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text("Top 100 re-ranked · ${up.date ?: up.month}", style = MaterialTheme.typography.titleSmall, color = accents.hot)
            if (up.promoted.isNotEmpty()) {
                Text("In: " + up.promoted.joinToString { "${it.first} #${it.second}" }, style = MaterialTheme.typography.bodySmall)
            }
            if (up.demoted.isNotEmpty()) {
                Text(
                    "Out (still on Radar & Other Local): " + up.demoted.joinToString { it.first },
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Text("Recalculated every 24th from 90 days of releases, news & events.", style = MonoSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun BrandCard(brand: BrandEntry, updates: List<FeedItem>, onOpen: () -> Unit) {
    val context = LocalContext.current
    val accents = LocalAccents.current
    val scheme = MaterialTheme.colorScheme
    OutlinedCard(onClick = onOpen, shape = RoundedCornerShape(18.dp), modifier = Modifier.fillMaxWidth()) {
        Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
            BrandLogo(name = brand.shortName, logoUrl = brand.logoUrl, size = 52.dp)
            Column(
                Modifier
                    .weight(1f)
                    .padding(horizontal = 12.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Text(brand.name, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(
                    "${brand.city} · ${brand.category}",
                    style = MaterialTheme.typography.bodySmall,
                    color = scheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Pill("#${brand.rank}", scheme.primary, scheme.onPrimary)
                    if (brand.newInTop100) {
                        Pill("NEW IN TOP 100", accents.hotContainer, accents.hot)
                    } else {
                        brand.rankMove?.takeIf { it != 0 }?.let { mv ->
                            Pill(if (mv > 0) "▲$mv" else "▼${-mv}", scheme.surfaceVariant, scheme.onSurfaceVariant)
                        }
                    }
                    Pill("TIER ${brand.tier}", scheme.surfaceVariant, scheme.onSurfaceVariant)
                    if (brand.isLegacy) {
                        Pill("LEGACY", scheme.surfaceVariant, scheme.onSurfaceVariant)
                    } else {
                        Pill("ACTIVE", accents.confirmedContainer, accents.confirmed)
                    }
                    if (updates.isNotEmpty()) {
                        Pill("${updates.size} UPDATE${if (updates.size == 1) "" else "S"}", accents.hotContainer, accents.hot)
                    }
                }
                updates.firstOrNull()?.let { latest ->
                    Text(
                        "Latest: [${latest.tag.label}] ${latest.headline}",
                        style = MaterialTheme.typography.bodySmall,
                        color = scheme.onSurfaceVariant,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
            val link = BrandDirectory.primaryLink(brand)
            if (link != null) {
                IconButton(onClick = { Links.open(context, link) }) {
                    Icon(Icons.Filled.OpenInNew, contentDescription = "Open ${brand.shortName} website or Instagram")
                }
            }
        }
    }
}
