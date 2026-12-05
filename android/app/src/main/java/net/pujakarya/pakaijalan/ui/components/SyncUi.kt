package net.pujakarya.pakaijalan.ui.components

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import net.pujakarya.pakaijalan.data.local.SyncLogEntry
import net.pujakarya.pakaijalan.domain.DateFormats
import net.pujakarya.pakaijalan.domain.SyncReport
import net.pujakarya.pakaijalan.ui.theme.MonoSmall

/** Refresh log pop-up: appears after every refresh, stays one second, then fades out. */
@Composable
fun SyncToast(report: SyncReport?, onDone: () -> Unit, modifier: Modifier = Modifier) {
    var visible by remember { mutableStateOf(false) }
    var shown by remember { mutableStateOf<SyncReport?>(null) }
    LaunchedEffect(report?.atMillis) {
        if (report != null) {
            shown = report
            visible = true
            delay(1_000)
            visible = false
            delay(450)
            onDone()
        }
    }
    AnimatedVisibility(
        visible = visible,
        enter = fadeIn(tween(120)),
        exit = fadeOut(tween(400)),
        modifier = modifier.statusBarsPadding().padding(top = 64.dp, start = 16.dp, end = 16.dp),
    ) {
        Surface(
            shape = RoundedCornerShape(16.dp),
            color = MaterialTheme.colorScheme.inverseSurface,
            contentColor = MaterialTheme.colorScheme.inverseOnSurface,
            shadowElevation = 6.dp,
        ) {
            Column(
                Modifier.widthIn(max = 520.dp).padding(horizontal = 16.dp, vertical = 12.dp),
                verticalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                shown?.lines()?.forEachIndexed { i, line ->
                    Text(
                        line,
                        style = if (i == 0) MaterialTheme.typography.titleSmall else MaterialTheme.typography.bodySmall,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
        }
    }
}

/** History of the last 20 refresh logs (the pop-up is brief, this is where to read it again). */
@Composable
fun SyncLogDialog(entries: List<SyncLogEntry>, onDismiss: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        confirmButton = { TextButton(onClick = onDismiss) { Text("Close") } },
        title = { Text("Sync log") },
        text = {
            if (entries.isEmpty()) {
                Text("No refreshes yet. Pull down on Radar to refresh.")
            } else {
                LazyColumn(Modifier.fillMaxWidth().heightIn(max = 440.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    items(entries, key = { it.atMillis }) { e ->
                        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Text(DateFormats.syncStampMillis(e.atMillis) ?: "", style = MonoSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            e.lines.forEach { Text(it, style = MaterialTheme.typography.bodySmall) }
                            HorizontalDivider(Modifier.padding(top = 6.dp), color = MaterialTheme.colorScheme.outlineVariant)
                        }
                    }
                }
            }
        },
    )
}
