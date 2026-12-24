package net.pujakarya.pakaijalan.ui.components

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AddBusiness
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.TaskAlt
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import net.pujakarya.pakaijalan.BuildConfig
import net.pujakarya.pakaijalan.domain.BrandDraft
import net.pujakarya.pakaijalan.domain.BrandSuggest
import net.pujakarya.pakaijalan.domain.BrandSuggestionRow
import net.pujakarya.pakaijalan.domain.SuggestField
import net.pujakarya.pakaijalan.ui.MainViewModel
import net.pujakarya.pakaijalan.ui.UiState
import net.pujakarya.pakaijalan.ui.theme.MonoSmall
import net.pujakarya.pakaijalan.util.Links

/**
 * "Suggest a brand" + "My suggestions" chips. Suggestions go into the usual outbox and are sent to GitHub
 * in one batch; the crawler then checks each brand (shop + news) and reports back in brand_requests.json.
 */
@Composable
fun BrandSuggestChips(state: UiState, vm: MainViewModel, prefill: String = "", modifier: Modifier = Modifier) {
    var suggesting by remember { mutableStateOf(false) }
    var mine by remember { mutableStateOf(false) }
    var outbox by remember { mutableStateOf(false) }
    val sent by vm.sentBrands.collectAsState()
    val rows = remember(state.outbox, sent, state.snapshot.brandRequests) {
        BrandSuggest.rows(state.outbox, sent, state.snapshot.brandRequests)
    }
    val context = LocalContext.current
    Row(
        modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        AssistChip(
            onClick = { suggesting = true },
            label = { Text(if (prefill.isBlank()) "Suggest a brand" else "Suggest \"${prefill.trim().take(24)}\" as a brand") },
            leadingIcon = { Icon(Icons.Filled.AddBusiness, contentDescription = null, modifier = Modifier.size(18.dp)) },
        )
        if (rows.isNotEmpty()) {
            AssistChip(
                onClick = { mine = true },
                label = { Text("My suggestions (${rows.size})") },
                leadingIcon = { Icon(Icons.Filled.TaskAlt, contentDescription = null, modifier = Modifier.size(18.dp)) },
            )
        }
    }
    if (suggesting) {
        SuggestBrandDialog(
            prefill = prefill,
            onDismiss = { suggesting = false },
            onAdd = { d ->
                vm.suggest(BrandSuggest.suggestion(d, System.currentTimeMillis()))
                suggesting = false
                mine = true
            },
        )
    }
    if (mine) {
        MyBrandSuggestionsDialog(
            rows = rows,
            waiting = state.outbox.count { it.field == SuggestField.NEW_BRAND },
            onOpenBrand = { id -> mine = false; vm.openBrand(id) },
            onRemove = { id -> state.outbox.filter { it.field == SuggestField.NEW_BRAND && it.targetId == id }.forEach(vm::removeSuggestion) },
            onSend = { mine = false; outbox = true },
            onNew = { mine = false; suggesting = true },
            onDismiss = { mine = false },
        )
    }
    if (outbox) {
        OutboxDialog(
            items = state.outbox,
            repo = BuildConfig.GITHUB_REPO,
            onRemove = vm::removeSuggestion,
            onOpenIssue = { url -> Links.open(context, url) },
            onSent = vm::markSent,
            onDismiss = { outbox = false },
            onAdd = vm::suggest,
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SuggestBrandDialog(prefill: String, onDismiss: () -> Unit, onAdd: (BrandDraft) -> Unit) {
    var name by remember { mutableStateOf(prefill.trim()) }
    var link by remember { mutableStateOf("") }
    var city by remember { mutableStateOf("") }
    var category by remember { mutableStateOf("") }
    var note by remember { mutableStateOf("") }
    var trust by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Suggest a brand") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(
                    "An Indonesian footwear brand Pakai Jalan doesn't follow yet. The crawler checks its shop and the " +
                        "news, then tracks its releases, promos and events. Top 100 places are earned at the monthly re-rank.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                OutlinedTextField(
                    value = name, onValueChange = { name = it; error = null }, singleLine = true,
                    label = { Text("Brand name *") }, modifier = Modifier.fillMaxWidth(),
                    keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Words, imeAction = ImeAction.Next),
                )
                OutlinedTextField(
                    value = link, onValueChange = { link = it; error = null }, singleLine = true,
                    label = { Text("Website, shop or Instagram") }, placeholder = { Text("https://… or @handle") },
                    supportingText = { Text("A website or marketplace shop helps the most") },
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = city, onValueChange = { city = it }, singleLine = true,
                    label = { Text("City") }, placeholder = { Text("e.g. Bandung") }, modifier = Modifier.fillMaxWidth(),
                    keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Words),
                )
                Text("Main category", style = MaterialTheme.typography.labelLarge)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    FilterChip(selected = category.isBlank(), onClick = { category = "" }, label = { Text("Not sure") })
                    BrandSuggest.CATEGORIES.forEach { c ->
                        FilterChip(selected = category == c, onClick = { category = c }, label = { Text(c, maxLines = 1) })
                    }
                }
                OutlinedTextField(
                    value = note, onValueChange = { note = it.take(200) },
                    label = { Text("Note (optional)") }, modifier = Modifier.fillMaxWidth(), maxLines = 3,
                )
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Trust my pick", style = MaterialTheme.typography.titleSmall)
                        Text(
                            "Add it on your word if the crawler finds nothing against it (for Instagram-only brands). " +
                                "Marked \"Owner-added\". It still only shows footwear news about the brand.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    Spacer(Modifier.width(8.dp))
                    Switch(checked = trust, onCheckedChange = { trust = it })
                }
                error?.let { Text(it, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall) }
            }
        },
        confirmButton = {
            Button(onClick = {
                val d = BrandDraft(name.trim(), link.trim(), city.trim(), category, note.trim(), trust)
                val e = BrandSuggest.check(d)
                if (e != null) error = e else onAdd(d)
            }) { Text("Add to Suggestions") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}

@Composable
fun MyBrandSuggestionsDialog(
    rows: List<BrandSuggestionRow>,
    waiting: Int,
    onOpenBrand: (String) -> Unit,
    onRemove: (String) -> Unit,
    onSend: () -> Unit,
    onNew: () -> Unit,
    onDismiss: () -> Unit,
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("My brand suggestions") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (rows.isEmpty()) Text("Nothing yet.")
                LazyColumn(Modifier.fillMaxWidth().heightIn(max = 420.dp)) {
                    items(rows, key = { it.status + it.id }) { r ->
                        Row(Modifier.padding(vertical = 8.dp), verticalAlignment = Alignment.Top) {
                            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Text(r.name, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis,
                                        modifier = Modifier.weight(1f, fill = false))
                                    StatusPill(r)
                                }
                                if (r.detail.isNotBlank()) {
                                    Text(r.detail, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                }
                                if (r.brandId != null && (r.status == "added" || r.status == "tracked")) {
                                    TextButton(onClick = { onOpenBrand(r.brandId) }, modifier = Modifier.padding(0.dp)) { Text("Open brand page") }
                                }
                            }
                            if (r.status == "outbox") {
                                IconButton(onClick = { onRemove(r.id) }) { Icon(Icons.Filled.Delete, contentDescription = "Remove") }
                            }
                        }
                        HorizontalDivider()
                    }
                }
                Text("Checked a few at a time, every 2 hours. Not found after 14 days = Needs info.", style = MonoSmall)
            }
        },
        confirmButton = {
            if (waiting > 0) Button(onClick = onSend) { Text("Send now ($waiting)") }
            else Button(onClick = onNew) { Text("Suggest another") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Close") } },
    )
}

@Composable
private fun StatusPill(r: BrandSuggestionRow) {
    val cs = MaterialTheme.colorScheme
    val (bg, fg) = when (r.status) {
        "added", "tracked" -> cs.primaryContainer to cs.onPrimaryContainer
        "not_added" -> cs.errorContainer to cs.onErrorContainer
        "needs_info" -> cs.tertiaryContainer to cs.onTertiaryContainer
        else -> cs.surfaceVariant to cs.onSurfaceVariant
    }
    Surface(color = bg, contentColor = fg, shape = MaterialTheme.shapes.small) {
        Text(
            (if (r.rank != null) "#${r.rank} · " else "") + r.label.uppercase(),
            style = MonoSmall, modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
        )
    }
}
