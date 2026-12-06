package net.pujakarya.pakaijalan.ui.components

import android.content.ActivityNotFoundException
import android.content.Intent
import android.widget.Toast
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import java.io.File
import net.pujakarya.pakaijalan.domain.UpdateInfo
import net.pujakarya.pakaijalan.ui.UpdateUi

/** Check new version → download → Android installer (same flow as a manual APK install, minus the browser). */
@Composable
fun UpdateDialog(
    update: UpdateUi,
    onDownload: (UpdateInfo) -> Unit,
    installIntent: (File) -> Intent,
    permissionIntent: () -> Intent,
    onDismiss: () -> Unit,
) {
    if (update is UpdateUi.Hidden) return
    val context = LocalContext.current
    fun launch(intent: Intent) {
        try {
            context.startActivity(intent)
        } catch (e: ActivityNotFoundException) {
            Toast.makeText(context, "Couldn't open the installer on this phone", Toast.LENGTH_LONG).show()
        }
    }
    AlertDialog(
        onDismissRequest = { if (update !is UpdateUi.Downloading) onDismiss() },
        title = {
            Text(
                when (update) {
                    is UpdateUi.Checking -> "Checking for a new version…"
                    is UpdateUi.UpToDate -> "You're up to date"
                    is UpdateUi.Available -> "New version available"
                    is UpdateUi.Downloading -> "Downloading…"
                    is UpdateUi.NeedsPermission -> "One-time permission"
                    is UpdateUi.Ready -> "Ready to install"
                    is UpdateUi.Failed -> "Update check"
                    UpdateUi.Hidden -> ""
                }
            )
        },
        text = {
            Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                when (update) {
                    is UpdateUi.Checking -> CircularProgressIndicator()
                    is UpdateUi.UpToDate -> Text("Pakai Jalan ${update.versionName} is the latest version.")
                    is UpdateUi.Available -> {
                        Text("${update.info.versionName} is ready (you have ${update.currentName}).")
                        Text(
                            "It downloads here, then Android asks you to confirm the update. Your watchlist, " +
                                "suggestions and settings stay.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    is UpdateUi.Downloading -> {
                        if (update.progress < 0) LinearProgressIndicator(Modifier.fillMaxWidth())
                        else LinearProgressIndicator(progress = { update.progress }, modifier = Modifier.fillMaxWidth())
                        Text(if (update.progress < 0) update.info.versionName else "${(update.progress * 100).toInt()}% · ${update.info.versionName}")
                    }
                    is UpdateUi.NeedsPermission -> Text(
                        "Android needs your OK once: on the next screen turn on \"Allow from this source\" for " +
                            "Pakai Jalan, then come back here and tap Install.",
                    )
                    is UpdateUi.Ready -> Text("Tap Install, then Update on Android's screen. The app restarts on the new version.")
                    is UpdateUi.Failed -> Text(update.message)
                    UpdateUi.Hidden -> Unit
                }
            }
        },
        confirmButton = {
            when (update) {
                is UpdateUi.Available -> Button(onClick = { onDownload(update.info) }) { Text("Download & install") }
                is UpdateUi.NeedsPermission -> Button(onClick = { launch(permissionIntent()) }) { Text("Open setting") }
                is UpdateUi.Ready -> Button(onClick = { launch(installIntent(update.apk)) }) { Text("Install") }
                is UpdateUi.Downloading, is UpdateUi.Checking -> Unit
                else -> TextButton(onClick = onDismiss) { Text("OK") }
            }
        },
        dismissButton = {
            when (update) {
                is UpdateUi.Available, is UpdateUi.NeedsPermission, is UpdateUi.Ready ->
                    TextButton(onClick = onDismiss) { Text("Later") }
                else -> Unit
            }
        },
    )
}
