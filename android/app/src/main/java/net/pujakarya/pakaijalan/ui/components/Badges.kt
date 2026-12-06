package net.pujakarya.pakaijalan.ui.components

import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Article
import androidx.compose.material.icons.filled.Straighten
import androidx.compose.material.icons.filled.Verified
import androidx.compose.material.icons.filled.Whatshot
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import java.time.LocalDate
import net.pujakarya.pakaijalan.domain.Badges
import net.pujakarya.pakaijalan.domain.FeedItem
import net.pujakarya.pakaijalan.domain.ReleaseStatus
import net.pujakarya.pakaijalan.ui.theme.LocalAccents
import net.pujakarya.pakaijalan.ui.theme.MonoBadge

@Composable
fun Pill(
    text: String,
    container: Color,
    content: Color,
    modifier: Modifier = Modifier,
    icon: ImageVector? = null,
    mono: Boolean = true,
) {
    Surface(shape = RoundedCornerShape(50), color = container, contentColor = content, modifier = modifier) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (icon != null) {
                Icon(icon, contentDescription = null, modifier = Modifier.size(13.dp))
                Spacer(Modifier.width(4.dp))
            }
            Text(
                text = text,
                style = if (mono) MonoBadge else MaterialTheme.typography.labelSmall,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

@Composable
fun StatusBadge(item: FeedItem, today: LocalDate, modifier: Modifier = Modifier) {
    val accents = LocalAccents.current
    val rumor = item.status == ReleaseStatus.RUMOR
    Pill(
        text = Badges.statusLine(item, today),
        container = if (rumor) accents.rumor else accents.confirmed,
        content = accents.onAccent,
        modifier = modifier,
    )
}

@Composable
fun BrandBadge(item: FeedItem, modifier: Modifier = Modifier) {
    Pill(
        text = "${item.brandName.uppercase()} · ${item.rankBadge}",
        container = MaterialTheme.colorScheme.primary,
        content = MaterialTheme.colorScheme.onPrimary,
        modifier = modifier,
    )
}

@Composable
fun HotScorePill(score: Double, modifier: Modifier = Modifier) {
    val accents = LocalAccents.current
    Pill(
        text = Badges.hotLabel(score),
        container = accents.hotContainer,
        content = accents.hot,
        icon = Icons.Filled.Whatshot,
        modifier = modifier,
    )
}

@Composable
fun ArticlesPill(count: Int, modifier: Modifier = Modifier) {
    Pill(
        text = Badges.articlesLabel(count),
        container = MaterialTheme.colorScheme.surfaceVariant,
        content = MaterialTheme.colorScheme.onSurfaceVariant,
        icon = Icons.Filled.Article,
        modifier = modifier,
    )
}

@Composable
fun SizePill(sizes: String, modifier: Modifier = Modifier) {
    Pill(
        text = sizes,
        container = MaterialTheme.colorScheme.surfaceVariant,
        content = MaterialTheme.colorScheme.onSurfaceVariant,
        icon = Icons.Filled.Straighten,
        modifier = modifier,
    )
}

@Composable
fun MaterialChip(text: String, modifier: Modifier = Modifier) {
    Pill(
        text = text,
        container = MaterialTheme.colorScheme.secondaryContainer,
        content = MaterialTheme.colorScheme.onSecondaryContainer,
        mono = false,
        modifier = modifier,
    )
}

@Composable
fun VerifiedBadge(origin: String, modifier: Modifier = Modifier) {
    val accents = LocalAccents.current
    Pill(
        text = Badges.originLabel(origin),
        container = accents.confirmedContainer,
        content = accents.confirmed,
        icon = Icons.Filled.Verified,
        mono = false,
        modifier = modifier,
    )
}

@Composable
fun LabelPill(text: String, modifier: Modifier = Modifier) {
    val accents = LocalAccents.current
    Pill(text = text.uppercase(), container = accents.hotContainer, content = accents.hot, modifier = modifier)
}

/** "[RELEASED] Kanky x Tirta Story Mizu" with the tag in its colour. */
@Composable
fun TaggedTitle(
    item: FeedItem,
    style: androidx.compose.ui.text.TextStyle,
    modifier: Modifier = Modifier,
    maxLines: Int = Int.MAX_VALUE,
) {
    val accents = LocalAccents.current
    val tagColor = when (item.tag) {
        net.pujakarya.pakaijalan.domain.ItemTag.RELEASED -> accents.confirmed
        net.pujakarya.pakaijalan.domain.ItemTag.RUMOR -> accents.rumor
        net.pujakarya.pakaijalan.domain.ItemTag.PROMO -> accents.hot
    }
    val text = androidx.compose.ui.text.buildAnnotatedString {
        pushStyle(androidx.compose.ui.text.SpanStyle(color = tagColor, fontWeight = androidx.compose.ui.text.font.FontWeight.Bold))
        append("[${item.tag.label}]")
        pop()
        append(" ")
        append(item.headline)
    }
    Text(
        text = text,
        style = style,
        color = MaterialTheme.colorScheme.onSurface,
        maxLines = maxLines,
        overflow = TextOverflow.Ellipsis,
        modifier = modifier,
    )
}
