package net.pujakarya.pakaijalan.ui.components

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.NotificationsActive
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.AssistChip
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedCard
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlin.math.roundToInt
import net.pujakarya.pakaijalan.domain.BigFit
import net.pujakarya.pakaijalan.domain.BigGuide
import net.pujakarya.pakaijalan.domain.GuideBrand
import net.pujakarya.pakaijalan.domain.SizeAlertSettings
import net.pujakarya.pakaijalan.ui.BigMode
import net.pujakarya.pakaijalan.ui.theme.LocalAccents
import net.pujakarya.pakaijalan.ui.theme.MonoSmall
import net.pujakarya.pakaijalan.util.Links

/** Big-size guide for any screen (Detail shows a fit note for brands in it). */
val LocalBigGuide = staticCompositionLocalOf { BigGuide.EMPTY }

@Composable
fun BigModeChips(mode: BigMode, onMode: (BigMode) -> Unit) {
    Row(
        Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 6.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        BigMode.entries.forEach { m ->
            FilterChip(selected = mode == m, onClick = { onMode(m) }, label = { Text(m.label, maxLines = 1) })
        }
    }
}

private fun cmText(v: Double): String = if (v % 1.0 == 0.0) v.toInt().toString() else String.format("%.1f", v)

private fun euText(v: Double): String = "EU " + if (v % 1.0 == 0.0) v.toInt().toString() else v.toString()

/** The big-size brand guide: 52 local brands grouped by type, biggest sizes first. */
@Composable
fun BigGuideList(
    guide: BigGuide,
    bottomPadding: Dp,
    hasCards: (String) -> Boolean,
    onCards: (String) -> Unit,
    logoFor: (String) -> String? = { null },
) {
    if (guide.isEmpty) {
        EmptyState(Icons.Filled.Info, "Guide not loaded yet", "Pull to refresh on Cards, then come back.")
        return
    }
    var group by rememberSaveable { mutableStateOf<String?>(null) }
    val brands = remember(guide, group) {
        guide.brands.filter { group == null || it.group == group }.sortedWith(
            compareByDescending<GuideBrand> { it.maxEu }.thenBy { it.name },
        )
    }
    LazyColumn(
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 4.dp, bottom = 24.dp + bottomPadding),
        verticalArrangement = Arrangement.spacedBy(10.dp),
        modifier = Modifier.fillMaxSize(),
    ) {
        item(key = "guide-head") {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    "${guide.brands.size} Indonesian brands with verified EU 46–52 · from your big-size index (${guide.asOf ?: ""})",
                    style = MonoSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterChip(selected = group == null, onClick = { group = null }, label = { Text("All") })
                    guide.groups.forEach { (k, label) ->
                        FilterChip(selected = group == k, onClick = { group = if (group == k) null else k }, label = { Text(label, maxLines = 1) })
                    }
                }
                guide.warnings.forEach { w ->
                    Text("⚠ $w", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
        items(brands, key = { "g-${it.id}" }) { b ->
            GuideBrandCard(b, suggestion = null, hasCards = hasCards(b.id), onCards = { onCards(b.id) }, logoUrl = logoFor(b.id))
        }
    }
}

/** "My foot is __ cm": brands that should fit, with the size to pick where the brand publishes a chart. */
@Composable
fun MySizePanel(
    guide: BigGuide,
    footCm: Double,
    onFoot: (Double) -> Unit,
    alerts: SizeAlertSettings,
    onAlert: (Double) -> Unit,
    bottomPadding: Dp,
    hasCards: (String) -> Boolean,
    onCards: (String) -> Unit,
    logoFor: (String) -> String? = { null },
) {
    val matches = remember(guide, footCm) { BigFit.match(guide, footCm) }
    val fitting = matches.filter { it.fits }
    LazyColumn(
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 4.dp, bottom = 24.dp + bottomPadding),
        verticalArrangement = Arrangement.spacedBy(10.dp),
        modifier = Modifier.fillMaxSize(),
    ) {
        item(key = "size-head") {
            Surface(shape = RoundedCornerShape(18.dp), color = MaterialTheme.colorScheme.surfaceContainer) {
                Column(Modifier.fillMaxWidth().padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("My foot is ${cmText(footCm)} cm", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    FootScale(footCm = footCm)
                    Slider(
                        value = footCm.toFloat(),
                        onValueChange = { onFoot((it * 2).roundToInt() / 2.0) },
                        valueRange = 27f..35f,
                        steps = 15,
                    )
                    Text(
                        "Usually ≈ ${euText(BigFit.estimateEu(footCm))}. EU labels drift a lot between brands, so brands " +
                            "with a published chart get an exact size. ${fitting.size} of ${guide.brands.size} brands should fit.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    Text("Measure heel to longest toe, standing, in the evening.", style = MonoSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    if (alerts.enabled && footCm in alerts.cm) {
                        Text("Size alert on for ${cmText(footCm)} cm", style = MonoSmall, color = LocalAccents.current.confirmed)
                    } else {
                        FilledTonalButton(onClick = { onAlert(footCm) }, modifier = Modifier.fillMaxWidth()) {
                            Icon(Icons.Filled.NotificationsActive, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(8.dp))
                            Text("Alert me about new drops for ${cmText(footCm)} cm")
                        }
                    }
                }
            }
        }
        items(fitting, key = { "m-${it.brand.id}" }) { m ->
            val line = when {
                m.suggestedEu != null && m.chartCm != null -> "Pick ${euText(m.suggestedEu)} (their chart: ${cmText(m.chartCm)} cm foot)"
                m.suggestedEu != null -> "About ${euText(m.suggestedEu)} by their chart"
                m.brand.buy.contains("BESPOKE") -> "Made to your foot"
                else -> "Goes up to ${m.brand.maxLabel} · no cm chart, check before buying"
            }
            GuideBrandCard(m.brand, suggestion = line, hasCards = hasCards(m.brand.id), onCards = { onCards(m.brand.id) },
                logoUrl = logoFor(m.brand.id))
        }
        if (fitting.isEmpty()) {
            item(key = "none") {
                Text("No brand in the index covers this length yet — try the bespoke makers in Brand guide.",
                    style = MaterialTheme.typography.bodyMedium)
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun GuideBrandCard(b: GuideBrand, suggestion: String?, hasCards: Boolean, onCards: () -> Unit, logoUrl: String? = null) {
    val context = LocalContext.current
    val accents = LocalAccents.current
    val scheme = MaterialTheme.colorScheme
    var open by rememberSaveable(b.id) { mutableStateOf(false) }
    OutlinedCard(onClick = { open = !open }, shape = RoundedCornerShape(18.dp), modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                BrandLogo(name = b.name, logoUrl = logoUrl, size = 32.dp)
                Column(Modifier.weight(1f)) {
                    Text(b.name, style = MaterialTheme.typography.titleSmall, maxLines = 1)
                    Text(b.range, style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant, maxLines = if (open) 4 else 1)
                }
                Pill("UP TO ${b.maxLabel}", accents.hotContainer, accents.hot)
            }
            suggestion?.let { Text(it, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold, color = accents.confirmed) }
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                b.buy.forEach { Pill(BigFit.buyLabel(it).uppercase(), scheme.surfaceVariant, scheme.onSurfaceVariant) }
                b.price?.let { Pill(it, scheme.surfaceVariant, scheme.onSurfaceVariant) }
            }
            if (open) {
                b.models?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
                b.note?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant) }
                if (b.cm.isNotEmpty()) {
                    Text(
                        "Chart: " + b.cm.joinToString(" · ") { "${euText(it.eu)} = ${cmText(it.cm)} cm ${if (it.basis == "cm") "" else it.basis}".trim() },
                        style = MonoSmall,
                        color = scheme.onSurfaceVariant,
                    )
                }
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    b.where.forEach { (label, url) ->
                        AssistChip(onClick = { Links.open(context, url) }, label = { Text(label, maxLines = 1, modifier = Modifier.widthIn(max = 200.dp)) })
                    }
                }
            }
            if (hasCards) {
                TextButton(onClick = onCards) { Text("Brand page & cards") }
            }
        }
    }
}
