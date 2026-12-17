package net.pujakarya.pakaijalan.ui.screens

import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.Category
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.AddComment
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Layers
import androidx.compose.material.icons.filled.LocationOn
import androidx.compose.material.icons.filled.OpenInNew
import androidx.compose.material.icons.filled.Payments
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.Straighten
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.material3.TextButton
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import java.time.LocalDate
import java.util.Locale
import net.pujakarya.pakaijalan.domain.DateFormats
import net.pujakarya.pakaijalan.domain.LocalFix
import net.pujakarya.pakaijalan.domain.SuggestField
import net.pujakarya.pakaijalan.domain.Suggestion
import net.pujakarya.pakaijalan.domain.FeedItem
import net.pujakarya.pakaijalan.ui.components.LocalBigGuide
import net.pujakarya.pakaijalan.ui.share.ShareStoryDialog
import net.pujakarya.pakaijalan.ui.components.LocalOpenBrand
import net.pujakarya.pakaijalan.domain.PriceHistory
import net.pujakarya.pakaijalan.domain.ReleaseStatus
import net.pujakarya.pakaijalan.domain.SourceLink
import net.pujakarya.pakaijalan.ui.components.BrandBadge
import net.pujakarya.pakaijalan.ui.components.BrandLogo
import net.pujakarya.pakaijalan.ui.components.ImagePager
import net.pujakarya.pakaijalan.ui.components.LabelPill
import net.pujakarya.pakaijalan.ui.components.MaterialChip
import net.pujakarya.pakaijalan.ui.components.PhotoFixDialog
import net.pujakarya.pakaijalan.ui.components.SuggestInfoDialog
import net.pujakarya.pakaijalan.ui.components.ConfidencePill
import net.pujakarya.pakaijalan.ui.components.PromoNote
import net.pujakarya.pakaijalan.ui.components.TaggedTitle
import net.pujakarya.pakaijalan.ui.components.PakaiTopBar
import net.pujakarya.pakaijalan.ui.components.Pill
import net.pujakarya.pakaijalan.ui.components.VerifiedBadge
import net.pujakarya.pakaijalan.ui.components.ZoomGalleryDialog
import net.pujakarya.pakaijalan.ui.theme.LocalAccents
import net.pujakarya.pakaijalan.ui.theme.MonoBadge
import net.pujakarya.pakaijalan.ui.theme.MonoSmall
import net.pujakarya.pakaijalan.util.Links

/**
 * Release detail. Layout adapts to the pane it lives in:
 *  - narrow (cover screen / right pane of the unfolded Fold8): gallery on top, specs below
 *  - wide (inner screen in portrait, tablets): gallery and specs side by side
 *  - tabletop posture (horizontal hinge, half-opened): gallery above the hinge, specs below it
 */
@Composable
fun DetailScreen(
    item: FeedItem,
    bookmarked: Boolean,
    today: LocalDate,
    showBack: Boolean,
    tabletopHingePx: Int?,
    bottomPadding: Dp,
    onClose: () -> Unit,
    onToggleBookmark: () -> Unit,
    logoUrl: String? = null,
    hasLocalFix: Boolean = false,
    onSaveFix: (LocalFix?) -> Unit = {},
    onSuggest: (Suggestion) -> Unit = {},
) {
    val context = LocalContext.current
    var fixing by remember(item.id) { mutableStateOf(false) }
    var suggesting by remember(item.id) { mutableStateOf(false) }
    if (suggesting) {
        SuggestInfoDialog(item = item, onDismiss = { suggesting = false }, onAdd = { s ->
            onSuggest(s)
            suggesting = false
            Toast.makeText(context, "Added to Suggestions — send them together from Radar", Toast.LENGTH_LONG).show()
        })
    }
    if (fixing) {
        PhotoFixDialog(
            item = item,
            hasLocalFix = hasLocalFix,
            onDismiss = { fixing = false },
            onSaveLocal = { refs ->
                onSaveFix(LocalFix(refs, refs.isEmpty()))
                fixing = false
                Toast.makeText(context, "Saved on this phone", Toast.LENGTH_SHORT).show()
            },
            onPublish = { refs, removed ->
                onSaveFix(LocalFix(refs, refs.isEmpty()))
                val now = System.currentTimeMillis()
                if (refs.isEmpty()) onSuggest(Suggestion(item.id, SuggestField.HIDE_PHOTOS, "yes", item.headline, now))
                else onSuggest(Suggestion(item.id, SuggestField.PHOTOS, refs.joinToString(", "), item.headline, now))
                removed.filter { it.startsWith("https://") && "drive.google.com" !in it }.forEach {
                    onSuggest(Suggestion(item.id, SuggestField.BLOCK, it, item.headline, now))
                }
                fixing = false
                Toast.makeText(context, "Added to Suggestions — send them together from Radar", Toast.LENGTH_LONG).show()
            },
            onReset = {
                onSaveFix(null)
                fixing = false
            },
        )
    }
    var galleryIndex by remember(item.id) { mutableStateOf<Int?>(null) }
    Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        PakaiTopBar(
            title = item.brandName,
            subtitle = "${item.category} · ${item.brandCity}",
            navigationIcon = {
                IconButton(onClick = onClose) {
                    Icon(
                        imageVector = if (showBack) Icons.AutoMirrored.Filled.ArrowBack else Icons.Filled.Close,
                        contentDescription = if (showBack) "Back" else "Close details",
                    )
                }
            },
            actions = {
                IconButton(onClick = { Links.share(context, item) }) {
                    Icon(Icons.Filled.Share, contentDescription = "Share")
                }
                IconButton(onClick = onToggleBookmark) {
                    Icon(
                        imageVector = if (bookmarked) Icons.Filled.Bookmark else Icons.Outlined.BookmarkBorder,
                        contentDescription = if (bookmarked) "Remove from watchlist" else "Add to watchlist",
                        tint = if (bookmarked) LocalAccents.current.hot else MaterialTheme.colorScheme.onSurface,
                    )
                }
            },
        )
        BoxWithConstraints(Modifier.fillMaxSize()) {
            val wide = maxWidth >= 600.dp
            val halfHeight = maxHeight * 0.5f
            val navBottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
            val endPadding = bottomPadding + navBottom + 24.dp
            if (wide && tabletopHingePx == null) {
                Row(Modifier.fillMaxSize()) {
                    ImagePager(
                        images = item.images,
                        contentDescription = item.headline,
                        modifier = Modifier
                            .weight(1f)
                            .fillMaxHeight()
                            .padding(start = 16.dp, top = 4.dp, bottom = 16.dp + bottomPadding),
                        shape = RoundedCornerShape(24.dp),
                        onImageClick = { galleryIndex = it },
                        brandName = item.brandName,
                        logoUrl = logoUrl,
                    )
                    Column(
                        Modifier
                            .weight(1f)
                            .fillMaxHeight()
                            .verticalScroll(rememberScrollState())
                            .padding(start = 20.dp, end = 20.dp, top = 4.dp, bottom = endPadding),
                        verticalArrangement = Arrangement.spacedBy(16.dp),
                    ) { DetailBody(item, today, logoUrl, onFixPhotos = { fixing = true }, onSuggestInfo = { suggesting = true }) }
                }
            } else {
                Column(
                    Modifier
                        .fillMaxSize()
                        .verticalScroll(rememberScrollState())
                        .padding(bottom = endPadding),
                    verticalArrangement = Arrangement.spacedBy(16.dp),
                ) {
                    val galleryModifier = if (tabletopHingePx != null) {
                        Modifier.fillMaxWidth().height(halfHeight)
                    } else {
                        Modifier.fillMaxWidth().aspectRatio(4f / 3f)
                    }
                    ImagePager(
                        images = item.images,
                        contentDescription = item.headline,
                        modifier = galleryModifier,
                        contentScale = ContentScale.Crop,
                        onImageClick = { galleryIndex = it },
                        brandName = item.brandName,
                        logoUrl = logoUrl,
                    )
                    Column(
                        Modifier.padding(horizontal = 16.dp),
                        verticalArrangement = Arrangement.spacedBy(16.dp),
                    ) { DetailBody(item, today, logoUrl, onFixPhotos = { fixing = true }, onSuggestInfo = { suggesting = true }) }
                }
            }
        }
    }
    val idx = galleryIndex
    if (idx != null && item.images.isNotEmpty()) {
        ZoomGalleryDialog(images = item.images, startIndex = idx, title = item.headline, onDismiss = { galleryIndex = null })
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun DetailBody(item: FeedItem, today: LocalDate, logoUrl: String?, onFixPhotos: () -> Unit, onSuggestInfo: () -> Unit) {
    val context = LocalContext.current
    FlowRow(
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        BrandLogo(name = item.brandName, logoUrl = logoUrl, size = 36.dp)
        BrandBadge(item)
        VerifiedBadge(item.verifiedOrigin)
        item.anticipationLabel?.let { LabelPill(it) }
    }
    TaggedTitle(item, MaterialTheme.typography.headlineSmall)
    item.promoNote?.let { PromoNote(it) }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        ConfidencePill(item.confidence)
        Text(
            item.confidence.explain + if (item.newArrival) " · in the store's New Arrivals" else "",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedButton(onClick = onFixPhotos) {
            Icon(Icons.Filled.Edit, contentDescription = null, modifier = Modifier.size(16.dp))
            Spacer(Modifier.width(6.dp))
            Text("Fix photos")
        }
        OutlinedButton(onClick = onSuggestInfo) {
            Icon(Icons.Filled.AddComment, contentDescription = null, modifier = Modifier.size(16.dp))
            Spacer(Modifier.width(6.dp))
            Text("Suggest info")
        }
        var sharing by remember(item.id) { mutableStateOf(false) }
        OutlinedButton(onClick = { sharing = true }) {
            Icon(Icons.Filled.Share, contentDescription = null, modifier = Modifier.size(16.dp))
            Spacer(Modifier.width(6.dp))
            Text("Share to Story")
        }
        if (sharing) {
            val brandLine = if (item.isTop100) "${item.brandName} · Top 100 ${item.rankBadge}" else "${item.brandName} · ${item.brandCity} · local brand"
            ShareStoryDialog(item = item, brandLine = brandLine, onDismiss = { sharing = false })
        }
    }
    TimelineRow(item, today)
    if (item.summary.isNotBlank()) {
        Text(item.summary, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
    ScoreBreakdown(item)
    SpecsGrid(item)
    val openBrand = LocalOpenBrand.current
    OutlinedButton(onClick = { openBrand(item.brandId) }, modifier = Modifier.fillMaxWidth()) {
        Text("About ${item.brandName}: links, big sizes & all cards")
    }
    if (!item.officialUrl.isNullOrBlank()) {
        FilledTonalButton(onClick = { Links.open(context, item.officialUrl) }, modifier = Modifier.fillMaxWidth()) {
            Icon(Icons.Filled.OpenInNew, contentDescription = null, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(8.dp))
            Text("Official ${item.brandName} page")
        }
    }
    SourcesList(item.sources)
    item.lastUpdated?.let { stamp ->
        Text(
            "Updated ${DateFormats.syncStamp(stamp) ?: stamp}",
            style = MonoSmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
    CardIdRow(item.id)
}

/** Card ID (tap to copy) — quote it when asking for a manual fix (wrong photo, name, etc.). */
@Composable
private fun CardIdRow(id: String) {
    val clipboard = LocalClipboardManager.current
    val context = LocalContext.current
    Text(
        text = "Card ID: $id  ·  tap to copy",
        style = MonoSmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        modifier = Modifier.clickable {
            clipboard.setText(AnnotatedString(id))
            Toast.makeText(context, "Card ID copied", Toast.LENGTH_SHORT).show()
        },
    )
}

@Composable
private fun TimelineRow(item: FeedItem, today: LocalDate) {
    val accents = LocalAccents.current
    val rumorText = DateFormats.pretty(item.rumorDate)
    val releaseText = DateFormats.pretty(item.releaseDate)
    val upcoming = DateFormats.isFuture(item.releaseDate, today)
    Surface(shape = RoundedCornerShape(16.dp), color = MaterialTheme.colorScheme.surfaceContainer) {
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            TimelineStop(
                label = "RUMOR",
                value = rumorText ?: "—",
                color = accents.rumor,
                modifier = Modifier.weight(1f),
            )
            Text("→", style = MonoBadge, color = MaterialTheme.colorScheme.onSurfaceVariant)
            TimelineStop(
                label = when {
                    upcoming -> "EXPECTED"
                    item.status == ReleaseStatus.CONFIRMED_RELEASE -> "RELEASE"
                    else -> "RELEASE"
                },
                value = releaseText ?: if (item.status == ReleaseStatus.RUMOR) "TBA" else "—",
                color = accents.confirmed,
                modifier = Modifier.weight(1f),
            )
        }
    }
}

@Composable
private fun TimelineStop(label: String, value: String, color: Color, modifier: Modifier = Modifier) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(label, style = MonoBadge, color = color)
        Text(value, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun ScoreBreakdown(item: FeedItem) {
    val accents = LocalAccents.current
    val m = item.metrics
    Surface(shape = RoundedCornerShape(16.dp), color = MaterialTheme.colorScheme.surfaceContainer) {
        Column(Modifier.fillMaxWidth().padding(14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("Score breakdown", style = MaterialTheme.typography.titleSmall)
            ScoreBar(
                label = "Article count",
                value = "${m.articleCount} articles · ${m.uniquePublishers} outlets",
                fraction = (m.articleCountScore / 35.0).toFloat(),
                color = MaterialTheme.colorScheme.primary,
            )
            ScoreBar("Share of voice", fmt(m.shareOfVoice), (m.shareOfVoice / 100.0).toFloat(), MaterialTheme.colorScheme.primary)
            ScoreBar("Searchability", fmt(m.searchability), (m.searchability / 100.0).toFloat(), MaterialTheme.colorScheme.primary)
            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
            ScoreBar("Composite hot score", fmt(m.hotScore), (m.hotScore / 100.0).toFloat(), accents.hot)
            var why by remember { mutableStateOf(false) }
            TextButton(onClick = { why = !why }, contentPadding = PaddingValues(0.dp)) {
                Text(if (why) "Hide how it's scored" else "How is this scored?")
            }
            if (why) {
                Text(
                    "The hot score (0–100) measures buzz, not quality. It adds up four things:\n" +
                        "• Article count — up to 35 pts: how many different sites wrote about it (8 or more = full).\n" +
                        "• Share of voice — up to 30 pts: more outlets than other shoes, the brand's own site confirms it, " +
                        "and more mentions this week than earlier this month.\n" +
                        "• Searchability — up to 20 pts: people google this exact model, and headlines use its exact name.\n" +
                        "• Freshness — up to 15 pts: out (or coming) in the last 2 weeks = full; older drops get less.\n" +
                        "Each bar above shows its own 0–100 score before it's scaled to those points.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

private fun fmt(v: Double): String = String.format(Locale.US, "%.1f / 100", v)

@Composable
private fun ScoreBar(label: String, value: String, fraction: Float, color: Color) {
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(label, style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f))
            Text(value, style = MonoSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        LinearProgressIndicator(
            progress = { fraction.coerceIn(0f, 1f) },
            modifier = Modifier.fillMaxWidth().height(6.dp),
            color = color,
            trackColor = MaterialTheme.colorScheme.surfaceVariant,
            strokeCap = StrokeCap.Round,
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun SpecsGrid(item: FeedItem) {
    val guide = LocalBigGuide.current
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text("Specs", style = MaterialTheme.typography.titleSmall)
        // GET IT BIG: how big this brand really goes (owner's big-size index)
        val big = guide.brand(item.brandId)
        val bigNote = guide.cardNote(item.brandId)
        if (item.priceHistory.size >= 2) {
            val low = PriceHistory.lowest(item)
            Text(
                "Price history: " + item.priceHistory.joinToString(" → ") { (day, v) -> "${PriceHistory.rupiah(v)} (${day.drop(5)})" } +
                    (low?.let { " · lowest seen ${PriceHistory.rupiah(it)}" } ?: ""),
                style = MaterialTheme.typography.bodySmall,
            )
        }
        if (bigNote != null) {
            Text(
                listOfNotNull("Big sizes: $bigNote", big?.note).joinToString(" — "),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            SpecTile(
                Icons.Filled.Straighten,
                "Sizes available",
                item.sizesAvailable?.let { sz ->
                    sz + when (item.sizesSource) {
                        "size_guide" -> " · brand size guide"
                        "sheet" -> " · size sheet"
                        "suggest" -> " · suggested"
                        else -> ""
                    }
                } ?: "Not stated",
                Modifier.weight(1f),
            )
            SpecTile(Icons.Filled.Payments, "Price", item.priceIdr ?: "Not found", Modifier.weight(1f))
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            SpecTile(Icons.Filled.LocationOn, "Brand origin", item.brandCity, Modifier.weight(1f))
            SpecTile(Icons.Filled.Category, "Category", item.category, Modifier.weight(1f))
        }
        Surface(shape = RoundedCornerShape(14.dp), color = MaterialTheme.colorScheme.surfaceContainer) {
            Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Filled.Layers, contentDescription = null, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(6.dp))
                    Text("Materials used", style = MaterialTheme.typography.labelMedium)
                }
                if (item.materials.isEmpty()) {
                    Text("Not stated in sources", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                } else {
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        item.materials.forEach { MaterialChip(it) }
                    }
                }
            }
        }
    }
}

@Composable
private fun SpecTile(icon: ImageVector, label: String, value: String, modifier: Modifier = Modifier) {
    Surface(shape = RoundedCornerShape(14.dp), color = MaterialTheme.colorScheme.surfaceContainer, modifier = modifier) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(icon, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(6.dp))
                Text(label, style = MaterialTheme.typography.labelMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Text(value, style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
    }
}

@Composable
private fun SourcesList(sources: List<SourceLink>) {
    val context = LocalContext.current
    val accents = LocalAccents.current
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("Sources (${sources.size})", style = MaterialTheme.typography.titleSmall)
        if (sources.isEmpty()) {
            Text("No sources recorded", style = MaterialTheme.typography.bodySmall)
        }
        sources.forEach { s ->
            Surface(
                shape = RoundedCornerShape(14.dp),
                color = MaterialTheme.colorScheme.surface,
                tonalElevation = 1.dp,
                modifier = Modifier.fillMaxWidth().clickable { Links.open(context, s.url) },
            ) {
                Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text(
                                s.publisher.ifBlank { "Source" },
                                style = MaterialTheme.typography.labelMedium,
                                color = accents.hot,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.weight(1f, fill = false),
                            )
                            if (s.isOfficial) {
                                Pill("OFFICIAL", accents.confirmedContainer, accents.confirmed)
                            }
                        }
                        Text(s.title, style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        DateFormats.pretty(s.publishedAt)?.let {
                            Text(it, style = MonoSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                    }
                    Spacer(Modifier.width(8.dp))
                    Icon(Icons.Filled.OpenInNew, contentDescription = "Open source", modifier = Modifier.size(18.dp))
                }
            }
        }
    }
}

@Composable
fun EmptyDetailPane(modifier: Modifier = Modifier) {
    Box(modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceContainerLow), contentAlignment = Alignment.Center) {
        Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Pick a drop", style = MaterialTheme.typography.titleMedium)
            Text(
                "Details, score breakdown and sources open here.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}
