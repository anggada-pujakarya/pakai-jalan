package net.pujakarya.pakaijalan.ui.components

import android.Manifest
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import net.pujakarya.pakaijalan.domain.SizeAlertSettings
import net.pujakarya.pakaijalan.ui.theme.MonoSmall

/** Opens a brand page from anywhere (Detail, guide...). */
val LocalOpenBrand = staticCompositionLocalOf<(String) -> Unit> { {} }

private val EU_SIZES = (36..50).map { it.toDouble() }
private val CM_SIZES = (0..22).map { 24.0 + it * 0.5 } // 24.0 – 35.0 cm

/** Pick EU sizes and/or foot lengths; new cards that list them send a notification after each update. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SizeAlertsDialog(current: SizeAlertSettings, onSave: (SizeAlertSettings) -> Unit, onDismiss: () -> Unit) {
    var enabled by remember { mutableStateOf(current.enabled || (current.eu.isEmpty() && current.cm.isEmpty())) }
    var eu by remember { mutableStateOf(current.eu) }
    var cm by remember { mutableStateOf(current.cm) }
    val askPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Size alerts") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Notify me about new drops in my sizes", Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                    Switch(checked = enabled, onCheckedChange = { enabled = it })
                }
                Text(
                    "Checked after the automatic updates at 07:00 and 19:00. Only cards that list sizes can match.",
                    style = MonoSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Text("EU sizes", style = MaterialTheme.typography.titleSmall)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    EU_SIZES.forEach { v ->
                        FilterChip(
                            selected = v in eu,
                            onClick = { eu = if (v in eu) eu - v else eu + v },
                            label = { Text(SizeAlertSettings.fmt(v)) },
                        )
                    }
                }
                Text("Foot length (cm)", style = MaterialTheme.typography.titleSmall)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    CM_SIZES.forEach { v ->
                        FilterChip(
                            selected = v in cm,
                            onClick = { cm = if (v in cm) cm - v else cm + v },
                            label = { Text(SizeAlertSettings.fmt(v)) },
                        )
                    }
                }
                Text(
                    "Foot length is matched as the usual EU size for it (29 cm ≈ EU 45.5); see GET IT BIG → My size " +
                        "for brand-by-brand sizing.",
                    style = MonoSmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        },
        confirmButton = {
            TextButton(onClick = {
                val s = SizeAlertSettings(enabled, eu, cm)
                if (s.isActive && Build.VERSION.SDK_INT >= 33) askPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
                onSave(s)
                onDismiss()
            }) { Text("Save") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
        modifier = Modifier.fillMaxWidth(),
    )
}
