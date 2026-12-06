package net.pujakarya.pakaijalan.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import net.pujakarya.pakaijalan.domain.FeedItem
import net.pujakarya.pakaijalan.domain.PhotoLinks

/**
 * Replace or remove a card's photos. "Save on this phone" applies instantly; "Save & publish"
 * also opens a prefilled GitHub issue — submitting it updates the feed for everyone.
 */
@Composable
fun PhotoFixDialog(
    item: FeedItem,
    hasLocalFix: Boolean,
    onDismiss: () -> Unit,
    onSaveLocal: (refs: List<String>) -> Unit,
    onPublish: (refs: List<String>, removed: List<String>) -> Unit,
    onReset: () -> Unit,
) {
    val original = remember(item.id) { item.images }
    var photos by remember(item.id) { mutableStateOf(item.images) }
    var link by remember { mutableStateOf("") }
    var error by remember { mutableStateOf<String?>(null) }

    fun refs(): List<String> = photos.map { PhotoLinks.normalize(it) ?: it }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Fix photos") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                TaggedTitle(item, MaterialTheme.typography.titleSmall)
                if (photos.isEmpty()) {
                    Text(
                        "No photos — the card will show the brand logo.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                } else {
                    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(photos, key = { it }) { url ->
                            Box(Modifier.size(92.dp).clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surfaceVariant)) {
                                AsyncImage(
                                    model = url,
                                    contentDescription = "Current photo",
                                    contentScale = ContentScale.Crop,
                                    modifier = Modifier.size(92.dp),
                                )
                                IconButton(
                                    onClick = { photos = photos - url },
                                    modifier = Modifier
                                        .align(Alignment.TopEnd)
                                        .padding(4.dp)
                                        .size(26.dp)
                                        .background(Color.Black.copy(alpha = 0.6f), CircleShape),
                                ) {
                                    Icon(Icons.Filled.Close, contentDescription = "Remove photo", tint = Color.White, modifier = Modifier.size(16.dp))
                                }
                            }
                        }
                    }
                }
                Text(
                    "Find the right photo in Chrome, long-press it → Copy image address, and paste it here. " +
                        "Google Drive share links work too (file shared \"Anyone with the link\"). Max 3 photos.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                OutlinedTextField(
                    value = link,
                    onValueChange = { link = it; error = null },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true,
                    placeholder = { Text("https://… or Drive link") },
                    isError = error != null,
                    supportingText = { error?.let { Text(it) } },
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilledTonalButton(onClick = {
                        val ref = PhotoLinks.normalize(link)
                        when {
                            ref == null -> error = "Paste a https:// image link or a Google Drive link"
                            photos.size >= 3 -> error = "Max 3 photos — remove one first"
                            else -> {
                                photos = photos + PhotoLinks.displayUrl(ref)
                                link = ""
                            }
                        }
                    }) { Text(if (photos.isEmpty()) "Add photo" else "Add as photo ${photos.size + 1}") }
                    if (photos.isNotEmpty()) {
                        TextButton(onClick = { photos = emptyList() }) { Text("Remove all") }
                    }
                }
                Button(onClick = { onPublish(refs(), original.filter { it !in photos }) }, modifier = Modifier.fillMaxWidth()) {
                    Text("Save & add to Suggestions")
                }
                Text(
                    "Suggestions are sent to the feed together in one batch from Radar → Suggestions.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                OutlinedButton(onClick = { onSaveLocal(refs()) }, modifier = Modifier.fillMaxWidth()) {
                    Text("Save on this phone only")
                }
                if (hasLocalFix) {
                    TextButton(onClick = onReset, modifier = Modifier.fillMaxWidth()) { Text("Reset to feed photos") }
                }
            }
        },
        confirmButton = {},
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
    )
}
