package net.pujakarya.pakaijalan.ui.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.InputChip
import androidx.compose.runtime.LaunchedEffect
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
import net.pujakarya.pakaijalan.domain.PhotoLinks
import net.pujakarya.pakaijalan.domain.SiteRule
import net.pujakarya.pakaijalan.domain.SpotType
import net.pujakarya.pakaijalan.domain.SuggestField
import net.pujakarya.pakaijalan.domain.Suggestion
import net.pujakarya.pakaijalan.domain.Suggestions
import net.pujakarya.pakaijalan.ui.theme.MonoSmall

/** Suggest missing info for a card (price, official link, sizes) or its brand (website, size range). */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SuggestInfoDialog(item: FeedItem, onDismiss: () -> Unit, onAdd: (Suggestion) -> Unit) {
    val fields = listOf(
        SuggestField.PRICE, SuggestField.LINK, SuggestField.SIZES, SuggestField.REFERENCE,
        SuggestField.WEBSITE, SuggestField.BRAND_SIZES, SuggestField.BRAND_SOURCE, SuggestField.BRAND_LOGO,
    )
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
                        SuggestField.REFERENCE -> "Another article or post about this shoe (counts towards Reported)."
                        SuggestField.BRAND_SOURCE -> "A page to watch for ${item.brandName}: store collection, blog/RSS feed, sitemap, " +
                            "or their Instagram / TikTok / Shopee profile (kept as a profile link)."
                        SuggestField.BRAND_LOGO -> "Square logo image for ${item.brandName}: https image link or Google Drive link."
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
                    placeholder = { Text(if (field in setOf(SuggestField.PRICE, SuggestField.SIZES, SuggestField.BRAND_SIZES)) "" else "https://…") },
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
    onAdd: (Suggestion) -> Unit = {},
) {
    val batches = remember(items, repo) { Suggestions.issueBatches(repo, items) }
    var addingSite by remember { mutableStateOf(false) }
    if (addingSite) {
        SourceSiteDialog(onAdd = { onAdd(it); addingSite = false }, onDismiss = { addingSite = false })
        return
    }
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
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        "Nothing waiting. Open a card and use Suggest info (price, links, sizes, references, brand " +
                            "website / source / logo) or Fix photos, share posts to Pakai Jalan from Instagram or TikTok, " +
                            "or add a source site. Everything collects here and goes to GitHub together in one batch.",
                    )
                    TextButton(onClick = { addingSite = true }) { Text("+ Add source site") }
                }
            } else {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    LazyColumn(Modifier.fillMaxWidth().heightIn(max = 380.dp)) {
                        items(items, key = { it.key + it.value }) { s ->
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) {
                                    Text(s.label.ifBlank { s.targetId }, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    Text(
                                        "${s.field.label}: " + when (s.field) {
                                            SuggestField.HIDE_PHOTOS -> "remove all"
                                            SuggestField.SPOTTED -> s.value.split('|').getOrElse(2) { "" }
                                            SuggestField.SOURCE_SITE -> SiteRule.entries.firstOrNull { it.value == s.value }?.label ?: s.value
                                            else -> s.value
                                        },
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
                    TextButton(onClick = { addingSite = true }) { Text("+ Add source site") }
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

/** First link in shared text ("Check this out https://www.instagram.com/p/abc/ …"). */
fun firstLink(text: String?): String? = Regex("""https?://\S+""").find(text ?: "")?.value?.trimEnd('.', ',', ')', '"')

/** Where a shared link comes from, for the dialog title. */
fun platformOf(url: String?): String = when {
    url == null -> "Link"
    "instagram.com" in url -> "Instagram"
    "tiktok.com" in url -> "TikTok"
    "shopee" in url -> "Shopee"
    "tokopedia" in url -> "Tokopedia"
    "youtube" in url || "youtu.be" in url -> "YouTube"
    "x.com" in url || "twitter.com" in url -> "X"
    else -> Regex("""https?://(?:www\.)?([^/]+)""").find(url)?.groupValues?.get(1) ?: "Link"
}

/**
 * Something shared to Pakai Jalan from Instagram / TikTok / Shopee / a website: pick the brand, say what it is,
 * name the shoe (or event) and it goes into the Suggestions batch as a "Spotted" card.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SpottedDialog(
    sharedText: String,
    brands: List<Pair<String, String>>,
    onAdd: (Suggestion) -> Unit,
    onDismiss: () -> Unit,
) {
    val link = remember(sharedText) { firstLink(sharedText) }
    var query by remember { mutableStateOf("") }
    var brand by remember { mutableStateOf<Pair<String, String>?>(null) }
    var type by remember { mutableStateOf(SpotType.RELEASE) }
    var model by remember { mutableStateOf("") }
    var photo by remember { mutableStateOf("") }
    var note by remember(sharedText) { mutableStateOf(sharedText.replace(link ?: "", "").trim().take(160)) }
    var error by remember { mutableStateOf<String?>(null) }
    // a brand name in the shared caption → preselect it
    LaunchedEffect(sharedText, brands) {
        if (brand == null) {
            val low = sharedText.lowercase()
            brand = brands.firstOrNull { (_, name) -> name.length >= 3 && Regex("(?<![a-z])${Regex.escape(name.lowercase())}(?![a-z])").containsMatchIn(low) }
        }
    }
    val matches = remember(query, brands) {
        val q = query.trim().lowercase()
        if (q.length < 2) emptyList() else brands.filter { it.second.lowercase().contains(q) || it.first.contains(q) }.take(6)
    }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Spotted on ${platformOf(link)}") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                if (link == null) {
                    Text("No link found in what was shared. Share the post's link (⋯ → Copy link / Share).",
                        color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
                } else {
                    Text(link, style = MonoSmall, maxLines = 2, overflow = TextOverflow.Ellipsis,
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                Text("Brand", style = MaterialTheme.typography.labelLarge)
                val b = brand
                if (b != null) {
                    InputChip(selected = true, onClick = { brand = null }, label = { Text(b.second) },
                        trailingIcon = { Icon(Icons.Filled.Delete, contentDescription = "Change brand", modifier = Modifier.size(16.dp)) })
                } else {
                    OutlinedTextField(value = query, onValueChange = { query = it }, singleLine = true,
                        modifier = Modifier.fillMaxWidth(), placeholder = { Text("Type the brand name") })
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        matches.forEach { m -> AssistChip(onClick = { brand = m; query = "" }, label = { Text(m.second) }) }
                    }
                }
                Text("What is it?", style = MaterialTheme.typography.labelLarge)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    SpotType.entries.forEach { t -> FilterChip(selected = type == t, onClick = { type = t }, label = { Text(t.label) }) }
                }
                OutlinedTextField(
                    value = model, onValueChange = { model = it; error = null }, singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                    label = { Text(if (type == SpotType.EVENT) "Event (e.g. NXT launch at PIM)" else "Shoe model (e.g. NXT SPD 02)") },
                    isError = error != null, supportingText = { error?.let { Text(it) } },
                )
                OutlinedTextField(value = photo, onValueChange = { photo = it }, singleLine = true, modifier = Modifier.fillMaxWidth(),
                    label = { Text("Photo link (optional)") }, placeholder = { Text("https://… or Drive link") })
                OutlinedTextField(value = note, onValueChange = { note = it.take(200) }, modifier = Modifier.fillMaxWidth(),
                    label = { Text("Note (optional: date, price, place)") }, maxLines = 3)
            }
        },
        confirmButton = {
            Button(enabled = link != null, onClick = {
                val br = brand
                when {
                    br == null -> error = "Pick the brand first"
                    model.isBlank() -> error = if (type == SpotType.EVENT) "Name the event" else "Name the shoe"
                    else -> {
                        val photoRef = photo.takeIf { it.isNotBlank() }?.let { PhotoLinks.normalize(it) } ?: ""
                        val value = listOf(type.name, model.trim().replace("|", "/"), link!!, photoRef,
                            note.replace("|", "/").replace("\n", " ").trim()).joinToString("|")
                        onAdd(Suggestion(br.first, SuggestField.SPOTTED, value, "${br.second} ${model.trim()} (${type.label})", System.currentTimeMillis()))
                    }
                }
            }) { Text("Add to Suggestions") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}

/** Mark a news site as trusted / low quality / blocked, or ask the crawler to watch it. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SourceSiteDialog(onAdd: (Suggestion) -> Unit, onDismiss: () -> Unit) {
    var site by remember { mutableStateOf("") }
    var rule by remember { mutableStateOf(SiteRule.WATCH) }
    var error by remember { mutableStateOf<String?>(null) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Add source site") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(value = site, onValueChange = { site = it; error = null }, singleLine = true,
                    modifier = Modifier.fillMaxWidth(), label = { Text("Website") }, placeholder = { Text("e.g. hypebeast.com") },
                    isError = error != null, supportingText = { error?.let { Text(it) } })
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    SiteRule.entries.forEach { r -> FilterChip(selected = rule == r, onClick = { rule = r }, label = { Text(r.label) }) }
                }
                Text(
                    when (rule) {
                        SiteRule.WATCH -> "Searched directly for local shoe news every crawl."
                        SiteRule.TRUSTED -> "Its articles count as a good source."
                        SiteRule.LOW -> "Can't create a card on its own; only supports cards confirmed elsewhere."
                        SiteRule.BLOCKED -> "Ignored completely."
                    },
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        },
        confirmButton = {
            Button(onClick = {
                val host = Regex("""^(?:https?://)?(?:www\.)?([a-z0-9.-]+\.[a-z]{2,})""", RegexOption.IGNORE_CASE)
                    .find(site.trim())?.groupValues?.get(1)?.lowercase()
                if (host == null) error = "Type a website like example.com"
                else onAdd(Suggestion(host, SuggestField.SOURCE_SITE, rule.value, "$host · ${rule.label}", System.currentTimeMillis()))
            }) { Text("Add to Suggestions") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}
