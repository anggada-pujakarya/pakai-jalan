package net.pujakarya.pakaijalan.ui.share

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.widget.Toast
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.core.content.FileProvider
import java.io.File
import net.pujakarya.pakaijalan.domain.FeedItem
import net.pujakarya.pakaijalan.ui.theme.MonoSmall

private const val INSTAGRAM = "com.instagram.android"

/** Sends a story card straight to Instagram Stories, or to any app through the share sheet. */
object Sharer {
    private fun prefs(context: Context) = context.getSharedPreferences("share", Context.MODE_PRIVATE)

    /** Optional free Meta (Facebook) App ID: with it, the card opens directly in Instagram's Story editor. */
    fun metaAppId(context: Context): String = prefs(context).getString("meta_app_id", "").orEmpty()

    fun saveMetaAppId(context: Context, id: String) {
        prefs(context).edit().putString("meta_app_id", id.filter(Char::isDigit)).apply()
    }

    private fun uriFor(context: Context, file: File): Uri =
        FileProvider.getUriForFile(context, context.packageName + ".updates", file)

    fun instagramInstalled(context: Context): Boolean =
        runCatching { context.packageManager.getPackageInfo(INSTAGRAM, 0); true }.getOrDefault(false)

    private fun copyLink(context: Context, link: String?) {
        if (link.isNullOrBlank()) return
        context.getSystemService(ClipboardManager::class.java)?.setPrimaryClip(ClipData.newPlainText("Pakai Jalan link", link))
    }

    /**
     * With a Meta App ID: Instagram's official ADD_TO_STORY intent opens the Story editor with the card.
     * Without one: Instagram's own share screen (pick Story there). The link is copied for the Link sticker.
     */
    fun toInstagramStory(context: Context, file: File, link: String?): Boolean {
        val uri = uriFor(context, file)
        context.grantUriPermission(INSTAGRAM, uri, Intent.FLAG_GRANT_READ_URI_PERMISSION)
        copyLink(context, link)
        val appId = metaAppId(context)
        val tries = buildList {
            if (appId.isNotBlank()) add(
                Intent("com.instagram.share.ADD_TO_STORY").apply {
                    putExtra("source_application", appId)
                    setDataAndType(uri, "image/png")
                    if (!link.isNullOrBlank()) putExtra("content_url", link)
                },
            )
            add(Intent(Intent.ACTION_SEND).apply { type = "image/png"; putExtra(Intent.EXTRA_STREAM, uri) })
        }
        for (i in tries) {
            i.setPackage(INSTAGRAM)
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
            if (runCatching { context.startActivity(i) }.isSuccess) return true
        }
        return false
    }

    /** Android share sheet: the picture + headline, credit and link (WhatsApp, X, Telegram, save to Files…). */
    fun toAnyApp(context: Context, file: File, item: FeedItem) {
        val uri = uriFor(context, file)
        val text = buildString {
            append(item.headline)
            StoryCard.credit(item).takeIf { it.isNotBlank() }?.let { append("\nSource: ").append(it) }
            StoryCard.link(item)?.let { append("\n").append(it) }
            append("\n— spotted on Pakai Jalan")
        }
        val send = Intent(Intent.ACTION_SEND).apply {
            type = "image/png"
            putExtra(Intent.EXTRA_STREAM, uri)
            putExtra(Intent.EXTRA_TEXT, text)
            clipData = ClipData.newRawUri("", uri)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        context.startActivity(Intent.createChooser(send, null))
    }
}

/** Full-screen preview of the story card with "Instagram Story" and "Other apps". */
@Composable
fun ShareStoryDialog(item: FeedItem, brandLine: String, onDismiss: () -> Unit) {
    val context = LocalContext.current
    var card by remember { mutableStateOf<Pair<Bitmap, File>?>(null) }
    var failed by remember { mutableStateOf(false) }
    var setup by remember { mutableStateOf(false) }
    var appId by remember { mutableStateOf(Sharer.metaAppId(context)) }
    val link = StoryCard.link(item)
    LaunchedEffect(item.id) {
        runCatching {
            val bmp = StoryCard.render(context, item, brandLine)
            bmp to StoryCard.save(context, bmp)
        }.onSuccess { card = it }.onFailure { failed = true }
    }
    Dialog(onDismissRequest = onDismiss, properties = DialogProperties(usePlatformDefaultWidth = false)) {
        Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).systemBarsPadding()) {
            Column(Modifier.fillMaxSize().padding(16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text("Share to Story", style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
                    IconButton(onClick = onDismiss) { Icon(Icons.Filled.Close, contentDescription = "Close") }
                }
                Box(Modifier.weight(1f).fillMaxWidth().padding(vertical = 8.dp), contentAlignment = Alignment.Center) {
                    val c = card
                    when {
                        c != null -> Image(
                            bitmap = c.first.asImageBitmap(),
                            contentDescription = "Story card preview",
                            modifier = Modifier.aspectRatio(9f / 16f).clip(RoundedCornerShape(14.dp)),
                        )
                        failed -> Text("Couldn't make the card.")
                        else -> CircularProgressIndicator(Modifier.size(40.dp))
                    }
                }
                Column(Modifier.widthIn(max = 480.dp).fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Button(
                        onClick = {
                            val f = card?.second ?: return@Button
                            when {
                                !Sharer.instagramInstalled(context) ->
                                    Toast.makeText(context, "Instagram isn't installed on this phone.", Toast.LENGTH_LONG).show()
                                Sharer.toInstagramStory(context, f, link) -> if (link != null) {
                                    Toast.makeText(context, "Link copied — in Instagram add a Link sticker and paste it.", Toast.LENGTH_LONG).show()
                                }
                                else -> Sharer.toAnyApp(context, f, item)
                            }
                        },
                        enabled = card != null,
                        modifier = Modifier.fillMaxWidth().height(52.dp),
                    ) { Text("Instagram Story") }
                    OutlinedButton(
                        onClick = { card?.second?.let { Sharer.toAnyApp(context, it, item) } },
                        enabled = card != null,
                        modifier = Modifier.fillMaxWidth().height(52.dp),
                    ) { Text("Other apps (WhatsApp, X, save…)") }
                    if (setup) {
                        OutlinedTextField(
                            value = appId,
                            onValueChange = { appId = it.filter(Char::isDigit) },
                            label = { Text("Meta App ID (optional)") },
                            singleLine = true,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                            modifier = Modifier.fillMaxWidth(),
                        )
                        Text(
                            "With a free Meta App ID the card opens straight in Instagram's Story editor; without it Instagram " +
                                "asks Story / Feed / Message first.",
                            style = MonoSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                        TextButton(onClick = {
                            Sharer.saveMetaAppId(context, appId)
                            setup = false
                            Toast.makeText(context, if (appId.isBlank()) "App ID removed" else "App ID saved", Toast.LENGTH_SHORT).show()
                        }) { Text("Save App ID") }
                    } else {
                        TextButton(onClick = { setup = true }) {
                            Text(if (Sharer.metaAppId(context).isBlank()) "Open Story editor directly (set up Meta App ID)" else "Meta App ID: set · change")
                        }
                    }
                    Text(
                        "The card credits the original source; photos and details belong to the brand and the source.",
                        style = MonoSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        }
    }
}
