package net.pujakarya.pakaijalan.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Event
import androidx.compose.material.icons.filled.LocalOffer
import androidx.compose.material.icons.filled.NewReleases
import androidx.compose.material.icons.filled.Verified
import androidx.compose.material3.AssistChip
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.InputChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedCard
import androidx.compose.material3.PrimaryTabRow
import androidx.compose.material3.Tab
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import net.pujakarya.pakaijalan.R
import net.pujakarya.pakaijalan.domain.BrandNews
import net.pujakarya.pakaijalan.domain.Confidence
import net.pujakarya.pakaijalan.domain.FeaturedLink
import net.pujakarya.pakaijalan.domain.RadarFilters
import net.pujakarya.pakaijalan.ui.MainViewModel
import net.pujakarya.pakaijalan.ui.RadarSection
import net.pujakarya.pakaijalan.ui.theme.LocalAccents
import net.pujakarya.pakaijalan.ui.theme.MonoSmall

/** App icon mark used in the header ("[icon] Pakai Jalan"). */
@Composable
fun AppMark(modifier: Modifier = Modifier, size: Dp = 34.dp) {
    Image(
        painter = painterResource(R.drawable.ic_brand_mark),
        contentDescription = null,
        modifier = modifier.size(size).clip(RoundedCornerShape(size * 0.26f)),
    )
}

/** Releases | Promo | Events */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun RadarSectionTabs(section: RadarSection, counts: Triple<Int, Int, Int>, onSelect: (RadarSection) -> Unit) {
    PrimaryTabRow(selectedTabIndex = section.ordinal, containerColor = MaterialTheme.colorScheme.background) {
        RadarSection.entries.forEach { s ->
            val n = when (s) {
                RadarSection.RELEASES -> counts.first
                RadarSection.PROMO -> counts.second
                RadarSection.EVENTS -> counts.third
            }
            Tab(
                selected = s == section,
                onClick = { onSelect(s) },
                text = { Text("${s.label.uppercase()} $n", maxLines = 1, fontWeight = FontWeight.SemiBold) },
                icon = {
                    Icon(
                        when (s) {
                            RadarSection.RELEASES -> Icons.Filled.NewReleases
                            RadarSection.PROMO -> Icons.Filled.LocalOffer
                            RadarSection.EVENTS -> Icons.Filled.Event
                        },
                        contentDescription = null,
                        modifier = Modifier.size(18.dp),
                    )
                },
            )
        }
    }
}

@Composable
fun ConfidencePill(confidence: Confidence, modifier: Modifier = Modifier) {
    val accents = LocalAccents.current
    val scheme = MaterialTheme.colorScheme
    val (container, content) = when (confidence) {
        Confidence.CONFIRMED -> accents.confirmedContainer to accents.confirmed
        Confidence.REPORTED -> scheme.secondaryContainer to scheme.onSecondaryContainer
        Confidence.SPOTTED -> accents.rumorContainer to accents.rumor
        Confidence.SINGLE_SOURCE -> scheme.surfaceVariant to scheme.onSurfaceVariant
    }
    Pill(
        text = confidence.label,
        container = container,
        content = content,
        icon = if (confidence == Confidence.CONFIRMED) Icons.Filled.Verified else null,
        modifier = modifier,
    )
}

/** Promo note line: "Price dropped: Rp 599.000 → Rp 449.000 (−25%)". */
@Composable
fun PromoNote(text: String, modifier: Modifier = Modifier) {
    val accents = LocalAccents.current
    Row(modifier, verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Icon(Icons.Filled.LocalOffer, contentDescription = null, tint = accents.hot, modifier = Modifier.size(16.dp))
        Text(text, style = MaterialTheme.typography.bodyMedium, color = accents.hot, fontWeight = FontWeight.SemiBold)
    }
}

/** Promo section header: brand-wide deals first, then shoes on promo. */
@Composable
fun PromoHeader(
    deals: List<BrandNews>,
    count: Int,
    filters: RadarFilters,
    brandName: String?,
    logoFor: (String) -> String?,
    vm: MainViewModel,
) {
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (filters.brandId != null) {
            InputChip(
                selected = true,
                onClick = { vm.clearBrandFilter() },
                label = { Text("Brand: ${brandName ?: filters.brandId}") },
                trailingIcon = { Icon(Icons.Filled.Close, contentDescription = "Clear brand filter", modifier = Modifier.size(16.dp)) },
            )
        }
        if (deals.isNotEmpty()) {
            SectionHeader(title = "Brand deals", counter = "${deals.size}", subtitle = "Store-wide sales, cashback and bundles")
            deals.forEach { d ->
                NewsCard(news = d, logoUrl = logoFor(d.brandId), compact = true,
                    onFeatured = { link -> link.itemId?.let(vm::select) ?: vm.searchFor(link.name) },
                    onOpenSource = null)
            }
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            SectionHeader(
                title = "Shoes on promo",
                counter = "$count",
                subtitle = "Price drops & changes, discounts, cashback, bundles · 10 per page",
                modifier = Modifier.weight(1f),
            )
            SortMenu(current = filters.sort, onSelect = vm::setSort)
        }
    }
}

@Composable
fun EventsHeader(count: Int, brandName: String?, onClearBrand: () -> Unit) {
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (brandName != null) {
            InputChip(
                selected = true,
                onClick = onClearBrand,
                label = { Text("Brand: $brandName") },
                trailingIcon = { Icon(Icons.Filled.Close, contentDescription = "Clear brand filter", modifier = Modifier.size(16.dp)) },
            )
        }
        SectionHeader(
            title = "Events",
            counter = "$count",
            subtitle = "Launch events, pop-ups, exhibitions, store openings, community runs · 10 per page",
        )
    }
}

/** One EVENT or brand-wide DEAL: photo, title, status, bullet summary, featured products, sources. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun NewsCard(
    news: BrandNews,
    logoUrl: String?,
    onFeatured: (FeaturedLink) -> Unit,
    onOpenSource: ((String) -> Unit)?,
    modifier: Modifier = Modifier,
    compact: Boolean = false,
) {
    val scheme = MaterialTheme.colorScheme
    val accents = LocalAccents.current
    OutlinedCard(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.outlinedCardColors(containerColor = scheme.surface),
        border = BorderStroke(1.dp, scheme.outlineVariant),
    ) {
        if (!compact) {
            ImagePager(
                images = news.images,
                contentDescription = news.title,
                modifier = Modifier.fillMaxWidth().aspectRatio(16f / 9f),
                brandName = news.brandName,
                logoUrl = logoUrl,
            )
        }
        Column(Modifier.padding(horizontal = 14.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                BrandLogo(name = news.brandName, logoUrl = logoUrl, size = 28.dp)
                val (label, container, content) = when (news.status) {
                    "UPCOMING" -> Triple("UPCOMING", accents.confirmedContainer, accents.confirmed)
                    "ONGOING" -> Triple("ON NOW", accents.hotContainer, accents.hot)
                    "PAST" -> Triple("ENDED", scheme.surfaceVariant, scheme.onSurfaceVariant)
                    else -> Triple(news.typeLabel.uppercase(), scheme.secondaryContainer, scheme.onSecondaryContainer)
                }
                Pill(text = label, container = container, content = content)
                news.dateLabel?.let { Text(it, style = MonoSmall, color = scheme.onSurfaceVariant, maxLines = 1) }
            }
            Text(news.title, style = MaterialTheme.typography.titleMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                news.bullets.forEach { b ->
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("•", style = MaterialTheme.typography.bodyMedium, color = accents.hot)
                        Text(b, style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }
            if (news.featured.isNotEmpty()) {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    news.featured.forEach { f ->
                        AssistChip(onClick = { onFeatured(f) }, label = { Text(f.name, maxLines = 1) })
                    }
                }
            }
            if (onOpenSource != null && news.sources.isNotEmpty()) {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    news.sources.take(3).forEach { s ->
                        TextButton(onClick = { onOpenSource(s.url) }) {
                            Icon(Icons.AutoMirrored.Filled.OpenInNew, contentDescription = null, modifier = Modifier.size(14.dp))
                            Text(" ${s.publisher.ifBlank { "Source" }}", style = MaterialTheme.typography.labelMedium, maxLines = 1)
                        }
                    }
                }
            }
        }
    }
}
