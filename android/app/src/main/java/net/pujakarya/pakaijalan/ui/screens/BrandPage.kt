package net.pujakarya.pakaijalan.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.AssistChip
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedCard
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import java.time.LocalDate
import net.pujakarya.pakaijalan.domain.UpdateSchedule
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import net.pujakarya.pakaijalan.domain.BigFit
import net.pujakarya.pakaijalan.domain.FeedFilters
import net.pujakarya.pakaijalan.domain.FeedItem
import net.pujakarya.pakaijalan.domain.PriceHistory
import net.pujakarya.pakaijalan.domain.SortOrder
import net.pujakarya.pakaijalan.ui.MainViewModel
import net.pujakarya.pakaijalan.ui.UiState
import net.pujakarya.pakaijalan.ui.components.BrandLogo
import net.pujakarya.pakaijalan.ui.components.Pill
import net.pujakarya.pakaijalan.ui.theme.LocalAccents
import net.pujakarya.pakaijalan.ui.theme.MonoSmall
import net.pujakarya.pakaijalan.util.Links

/** One brand on one page: who they are, links, how big they go, and every card we track. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun BrandPage(brandId: String, state: UiState, vm: MainViewModel) {
    val snap = state.snapshot
    val context = LocalContext.current
    val accents = LocalAccents.current
    val scheme = MaterialTheme.colorScheme
    val entry = snap.brands.firstOrNull { it.id == brandId }
    val cards = remember(snap.searchItems, brandId) {
        FeedFilters.sort(snap.searchItems.filter { it.brandId == brandId }, SortOrder.NEWEST)
    }
    val news = remember(snap.allNews, brandId) { snap.allNews.filter { it.brandId == brandId } }
    val name = entry?.name ?: snap.brandName(brandId) ?: cards.firstOrNull()?.brandName ?: brandId
    val city = entry?.city ?: cards.firstOrNull()?.brandCity
    val big = snap.bigGuide.brand(brandId)
    val suggested = snap.brandRequests.firstOrNull { it.brandId == brandId && it.status == "added" }
    val links = buildList {
        entry?.officialUrl?.let { add("Website" to it) }
        entry?.instagramUrl?.let { add("Instagram" to it) }
        big?.where?.forEach { add(it) }
    }.distinctBy { it.second }
    // A card opened from here stays inside the brand page: Back (or ✕) returns to this list,
    // and closing the page returns to wherever it was opened from (Top 100, a card, GET IT BIG).
    var openId by rememberSaveable(brandId) { mutableStateOf<String?>(null) }
    val opened = openId?.let { id -> snap.findItem(id) }
    Dialog(
        onDismissRequest = { if (openId != null) openId = null else vm.openBrand(null) },
        properties = DialogProperties(usePlatformDefaultWidth = false),
    ) {
        Surface(Modifier.fillMaxSize(), color = scheme.background) {
            if (opened != null) {
                DetailScreen(
                    item = opened,
                    bookmarked = opened.id in state.watchlist,
                    today = LocalDate.now(UpdateSchedule.JAKARTA),
                    showBack = true,
                    tabletopHingePx = null,
                    bottomPadding = 0.dp,
                    onClose = { openId = null },
                    onToggleBookmark = { vm.toggleBookmark(opened.id) },
                    logoUrl = snap.logoFor(opened.brandId),
                    hasLocalFix = opened.id in state.fixes,
                    onSaveFix = { fix -> vm.saveFix(opened.id, fix) },
                    onSuggest = vm::suggest,
                )
                return@Surface
            }
            LazyColumn(
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
                modifier = Modifier.fillMaxSize(),
            ) {
                item(key = "head") {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        BrandLogo(name = name, logoUrl = snap.logoFor(brandId), size = 56.dp)
                        Column(Modifier.weight(1f).padding(horizontal = 12.dp)) {
                            Text(name, style = MaterialTheme.typography.titleLarge, maxLines = 2)
                            Text(
                                listOfNotNull(city, entry?.category).joinToString(" · "),
                                style = MaterialTheme.typography.bodySmall,
                                color = scheme.onSurfaceVariant,
                            )
                        }
                        IconButton(onClick = { vm.openBrand(null) }) { Icon(Icons.Filled.Close, contentDescription = "Close") }
                    }
                }
                item(key = "pills") {
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        if (entry != null) {
                            Pill("TOP 100 #${entry.rank}", scheme.primary, scheme.onPrimary)
                            if (entry.newInTop100) Pill("NEW IN TOP 100", accents.hotContainer, accents.hot)
                        } else {
                            Pill("VERIFIED LOCAL", accents.confirmedContainer, accents.confirmed)
                        }
                        suggested?.let {
                            Pill(if (it.reason.startsWith("Added on your word")) "OWNER-ADDED" else "SUGGESTED BY YOU",
                                accents.hotContainer, accents.hot)
                        }
                        Pill("${cards.size} CARDS", scheme.surfaceVariant, scheme.onSurfaceVariant)
                        if (news.isNotEmpty()) Pill("${news.size} EVENTS & DEALS", scheme.surfaceVariant, scheme.onSurfaceVariant)
                        big?.let { Pill("UP TO ${it.maxLabel}", accents.hotContainer, accents.hot) }
                    }
                }
                big?.let { b ->
                    item(key = "big") {
                        Surface(shape = RoundedCornerShape(16.dp), color = scheme.surfaceContainer, modifier = Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text("Big sizes", style = MaterialTheme.typography.titleSmall)
                                Text("${b.range} · ${b.buy.joinToString(" / ") { BigFit.buyLabel(it) }}", style = MaterialTheme.typography.bodySmall)
                                b.note?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant) }
                            }
                        }
                    }
                }
                if (links.isNotEmpty()) {
                    item(key = "links") {
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            links.forEach { (label, url) -> AssistChip(onClick = { Links.open(context, url) }, label = { Text(label, maxLines = 1) }) }
                        }
                    }
                }
                item(key = "radar") {
                    FilledTonalButton(onClick = { vm.openBrand(null); vm.showBrand(brandId) }, modifier = Modifier.fillMaxWidth()) {
                        Text("Open on Radar (releases, promos & events)")
                    }
                }
                if (cards.isEmpty()) {
                    item(key = "none") {
                        Text("No cards in the last 90 days — new drops show up here after the next update.", style = MaterialTheme.typography.bodyMedium)
                    }
                }
                items(cards, key = { "bp-${it.id}" }) { item ->
                    BrandCardRow(item, archived = item.id in snap.archivedIds) { openId = item.id }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun BrandCardRow(item: FeedItem, archived: Boolean, onOpen: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val accents = LocalAccents.current
    OutlinedCard(shape = RoundedCornerShape(14.dp), modifier = Modifier.fillMaxWidth().clickable(onClick = onOpen)) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text("[${item.tag.label}] ${item.headline}", style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                (item.releaseDate ?: item.rumorDate)?.let { Text(it, style = MonoSmall, color = scheme.onSurfaceVariant) }
                item.priceIdr?.let { Text(it, style = MonoSmall, color = scheme.onSurfaceVariant) }
                item.sizesAvailable?.let { Text(it, style = MonoSmall, color = scheme.onSurfaceVariant) }
                PriceHistory.dropFromPeak(item)?.let { Pill("▼$it%", accents.hotContainer, accents.hot) }
                if (archived) Pill("ARCHIVE", scheme.surfaceVariant, scheme.onSurfaceVariant)
            }
        }
    }
}
