package net.pujakarya.pakaijalan.ui.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import net.pujakarya.pakaijalan.domain.FeedItem
import net.pujakarya.pakaijalan.domain.SuggestField
import net.pujakarya.pakaijalan.domain.Suggestion
import net.pujakarya.pakaijalan.domain.Suggestions
import net.pujakarya.pakaijalan.ui.theme.MonoSmall

/** Suggest missing info for a card (price, official link, sizes) or its brand (website, size range). */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SuggestInfoDialog(item: FeedItem, onDismiss: () -> Unit, onAdd: (Suggestion) -> Unit) {
    val fields = listOf(SuggestField.PRICE, SuggestField.LINK, SuggestField.SIZES, SuggestField.WEBSITE, SuggestField.BRAND_SIZES)
    var field by remember { mutableStateOf(
        when {
            item.priceIdr.isNullOrBlank() -> SuggestField.PRICE
            item.sizesAvailable.isNullOrBlank() -> SuggestField.SIZES
            item.officialUrl.isNullOrBlank() -> SuggestField.LINK
            else -> SuggestField.PRICE
        }
    ) }
    var value by remember(field) { mutableStateOf("") }
    var error by remember(field) { mutableStateOf<String?>(null) }
    val current = when (field) {
        SuggestField.PRICE -> item.priceIdr
        SuggestField.LINK -> item.officialUrl
        SuggestField.SIZES -> item.sizesAvailable
        else -> null
    }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Suggest info") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                TaggedTitle(item, MaterialTheme.typography.titleSmall)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    fields.forEach { f ->
                        FilterChip(selected = field == f, onClick = { field = f }, label = { Text(f.label, maxLines = 1) })
                    }
                }
                Text(
                    when (field) {
                        SuggestField.PRICE -> "Price in rupiah, e.g. 499000."
                        SuggestField.LINK -> "Link to this shoe on the brand's own website."
                        SuggestField.SIZES -> "Size range for this shoe, e.g. 39-44."
                        SuggestField.WEBSITE -> "${item.brandName}'s official website (used for every card of this brand)."
                        SuggestField.BRAND_SIZES -> "Usual size range for ${item.brandName} (fills cards with no sizes)."
                        else -> ""
                    } + (current?.let { "\nNow: $it" } ?: ""),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                OutlinedTextField(
                    value = value,
                    onValueChange = { value = it; error = null },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                    isError = error != null,
                    supportingText = { error?.let { Text(it) } },
                    placeholder = { Text(if (field == SuggestField.LINK || field == SuggestField.WEBSITE) "https://…" else "") },
                )
            }
        },
        confirmButton = {
            Button(onClick = {
                val (ok, err) = Suggestions.normalize(field, value)
                if (ok == null) {
                    error = err
                } else {
                    val target = if (field.forBrand) item.brandId else item.id
                    val label = if (field.forBrand) item.brandName else item.headline
                    onAdd(Suggestion(target, field, ok, label, System.currentTimeMillis()))
                }
            }) { Text("Add to Suggestions") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}

/**
 * The outbox: everything collected on this phone. "Send all" opens ONE prefilled GitHub issue
 * (split only if it gets very long); submitting it updates the feed in one go.
 */
@Composable
fun OutboxDialog(
    items: List<Suggestion>,
    repo: String,
    onRemove: (Suggestion) -> Unit,
    onOpenIssue: (String) -> Unit,
    onSent: (List<Suggestion>) -> Unit,
    onDismiss: () -> Unit,
) {
    val batches = remember(items, repo) { Suggestions.issueBatches(repo, items) }
    var awaiting by remember { mutableStateOf<List<Suggestion>?>(null) }
    var batchIndex by remember { mutableIntStateOf(0) }
    val pending = awaiting
    if (pending != null) {
        AlertDialog(
            onDismissRequest = { awaiting = null },
            title = { Text("Did you tap Submit?") },
            text = {
                Text(
                    "If you submitted the issue on GitHub, the feed updates in about 2 minutes and these " +
                        "${pending.size} suggestion(s) can leave the outbox. Pull to refresh later to see them.",
                )
            },
            confirmButton = { Button(onClick = { onSent(pending); awaiting = null; batchIndex = 0 }) { Text("Yes, clear sent") } },
            dismissButton = { TextButton(onClick = { awaiting = null }) { Text("Not yet") } },
        )
        return
    }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Suggestions (${items.size})") },
        text = {
            if (items.isEmpty()) {
                Text(
                    "Nothing waiting. Open a card and use Suggest info (price, official link, sizes, brand website) " +
                        "or Fix photos. They collect here and go to GitHub together in one batch.",
                )
            } else {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    LazyColumn(Modifier.fillMaxWidth().heightIn(max = 380.dp)) {
                        items(items, key = { it.key + it.value }) { s ->
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) {
                                    Text(s.label.ifBlank { s.targetId }, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    Text(
                                        "${s.field.label}: ${if (s.field == SuggestField.HIDE_PHOTOS) "remove all" else s.value}",
                                        style = MaterialTheme.typography.bodySmall, maxLines = 2, overflow = TextOverflow.Ellipsis,
                                    )
                                }
                                IconButton(onClick = { onRemove(s) }) {
                                    Icon(Icons.Filled.Delete, contentDescription = "Remove suggestion")
                                }
                            }
                            HorizontalDivider()
                        }
                    }
                    if (batches.size > 1) {
                        Text("Long list: sent in ${batches.size} parts (part ${batchIndex + 1} next).", style = MonoSmall)
                    }
                }
            }
        },
        confirmButton = {
            if (items.isNotEmpty()) {
                Button(onClick = {
                    val (url, batch) = batches[batchIndex.coerceIn(0, batches.lastIndex)]
                    onOpenIssue(url)
                    awaiting = batch
                    batchIndex = (batchIndex + 1).coerceAtMost(batches.lastIndex)
                }) { Text(if (batches.size > 1) "Send part ${batchIndex + 1}" else "Send all (${items.size})") }
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Close") } },
    )
}
