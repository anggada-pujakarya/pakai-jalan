package net.pujakarya.pakaijalan.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedCard
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import net.pujakarya.pakaijalan.ui.share.ShareStoryDialog
import androidx.compose.runtime.setValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import java.time.LocalDate
import net.pujakarya.pakaijalan.domain.FeedItem
import net.pujakarya.pakaijalan.domain.PriceHistory
import net.pujakarya.pakaijalan.ui.theme.LocalAccents

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ReleaseCard(
    item: FeedItem,
    bookmarked: Boolean,
    selected: Boolean,
    today: LocalDate,
    onClick: () -> Unit,
    onToggleBookmark: () -> Unit,
    modifier: Modifier = Modifier,
    logoUrl: String? = null,
    /** Extra context line (e.g. GET IT BIG fit note). */
    note: String? = null,
) {
    val scheme = MaterialTheme.colorScheme
    val accents = LocalAccents.current
    OutlinedCard(
        onClick = onClick,
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.outlinedCardColors(containerColor = scheme.surface),
        border = BorderStroke(
            width = if (selected) 2.dp else 1.dp,
            color = if (selected) scheme.primary else scheme.outlineVariant,
        ),
    ) {
        Box {
            ImagePager(
                images = item.images,
                contentDescription = item.headline,
                modifier = Modifier.fillMaxWidth().aspectRatio(4f / 3f),
                brandName = item.brandName,
                logoUrl = logoUrl,
            )
            Row(
                modifier = Modifier.align(Alignment.TopStart).padding(10.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                StatusBadge(item, today)
            }
            var sharing by remember(item.id) { mutableStateOf(false) }
            Row(Modifier.align(Alignment.TopEnd).padding(6.dp)) {
                // Share to Story, same style as Save
                FilledTonalIconButton(
                    onClick = { sharing = true },
                    colors = IconButtonDefaults.filledTonalIconButtonColors(
                        containerColor = scheme.surface.copy(alpha = 0.9f),
                        contentColor = scheme.onSurface,
                    ),
                ) {
                    Icon(Icons.Filled.Share, contentDescription = "Share to Story")
                }
                FilledTonalIconButton(
                    onClick = onToggleBookmark,
                    colors = IconButtonDefaults.filledTonalIconButtonColors(
                        containerColor = scheme.surface.copy(alpha = 0.9f),
                        contentColor = if (bookmarked) accents.hot else scheme.onSurface,
                    ),
                ) {
                    Icon(
                        imageVector = if (bookmarked) Icons.Filled.Bookmark else Icons.Outlined.BookmarkBorder,
                        contentDescription = if (bookmarked) "Remove from watchlist" else "Add to watchlist",
                    )
                }
            }
            if (sharing) {
                val brandLine = if (item.isTop100) "${item.brandName} · Top 100 ${item.rankBadge}" else "${item.brandName} · ${item.brandCity} · local brand"
                ShareStoryDialog(item = item, brandLine = brandLine, onDismiss = { sharing = false })
            }
        }
        Column(
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                BrandLogo(name = item.brandName, logoUrl = logoUrl, size = 28.dp)
                BrandBadge(item)
            }
            TaggedTitle(item = item, style = MaterialTheme.typography.titleMedium, maxLines = 2)
            note?.let {
                Text(it, style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant, maxLines = 2)
            }
            item.promoNote?.let { PromoNote(it) }
            item.anticipationLabel?.let { LabelPill(it) }
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                ConfidencePill(item.confidence)
                HotScorePill(item.metrics.hotScore)
                ArticlesPill(item.metrics.articleCount)
                item.sizesAvailable?.let { SizePill(it) }
                PriceHistory.dropFromPeak(item)?.let { pct ->
                    Pill(
                        if (PriceHistory.atLowest(item)) "▼$pct% · LOWEST" else "▼$pct%",
                        accents.hotContainer,
                        accents.hot,
                    )
                }
            }
            if (item.materials.isNotEmpty()) {
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    item.materials.take(3).forEach { MaterialChip(it) }
                    if (item.materials.size > 3) MaterialChip("+${item.materials.size - 3}")
                }
            }
        }
    }
}
