package net.pujakarya.pakaijalan.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.FormatListNumbered
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Storefront
import androidx.compose.material.icons.filled.Straighten
import androidx.compose.material.icons.filled.TrackChanges
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.time.LocalDate
import net.pujakarya.pakaijalan.domain.FoldInfo
import net.pujakarya.pakaijalan.ui.components.LocalBigGuide
import net.pujakarya.pakaijalan.ui.components.LocalOpenBrand
import net.pujakarya.pakaijalan.ui.components.SizeAlertsDialog
import net.pujakarya.pakaijalan.ui.screens.BrandPage
import net.pujakarya.pakaijalan.ui.screens.DirectoryScreen
import net.pujakarya.pakaijalan.ui.screens.GetItBigScreen
import net.pujakarya.pakaijalan.ui.screens.OtherLocalScreen
import net.pujakarya.pakaijalan.ui.screens.RadarScreen
import net.pujakarya.pakaijalan.ui.screens.SearchScreen
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.lifecycle.compose.LifecycleResumeEffect
import android.widget.Toast
import androidx.compose.ui.platform.LocalContext
import net.pujakarya.pakaijalan.ui.components.SpottedDialog
import net.pujakarya.pakaijalan.ui.components.SyncToast
import net.pujakarya.pakaijalan.ui.components.UpdateDialog
import net.pujakarya.pakaijalan.ui.theme.LocalAccents
import net.pujakarya.pakaijalan.ui.theme.MonoBadge

private fun AppTab.icon(): ImageVector = when (this) {
    AppTab.RADAR -> Icons.Filled.TrackChanges
    AppTab.OTHER_LOCAL -> Icons.Filled.Storefront
    AppTab.DIRECTORY -> Icons.Filled.FormatListNumbered
    AppTab.BIG -> Icons.Filled.Straighten
    AppTab.SEARCH -> Icons.Filled.Search
}

@Composable
fun PakaiJalanRoot(viewModel: MainViewModel, fold: FoldInfo?) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val snackbar = remember { SnackbarHostState() }
    val today = remember { LocalDate.now() }

    LaunchedEffect(state.controls.message) {
        val msg = state.controls.message
        if (msg != null) {
            snackbar.showSnackbar(msg)
            viewModel.consumeMessage()
        }
    }
    BackHandler(enabled = state.controls.selectedItemId != null) { viewModel.closeDetail() }
    // Session continuity: away 15+ minutes → fresh start (page 1, default filters); otherwise everything stays
    LifecycleEventEffect(Lifecycle.Event.ON_STOP) { viewModel.onAppBackground() }
    LifecycleEventEffect(Lifecycle.Event.ON_START) { viewModel.onAppForeground() }
    // Back from Android's "Install unknown apps" setting → continue the update
    LifecycleResumeEffect(state.controls.update) {
        viewModel.recheckInstallPermission()
        onPauseOrDispose { }
    }

    BoxWithConstraints(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        val layout = AdaptiveLayout.from(maxWidth, fold)
        if (layout.useRail) {
            // Inner 4:3 screen: navigation rail keeps the limited height for content.
            val navBottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
            Row(Modifier.fillMaxSize()) {
                AppRail(current = state.controls.tab, onSelect = viewModel::selectTab)
                Box(Modifier.weight(1f).fillMaxHeight()) {
                    TabContent(state, viewModel, layout, bottomPadding = navBottom, today = today)
                    SnackbarHost(
                        hostState = snackbar,
                        modifier = Modifier.align(Alignment.BottomCenter).padding(bottom = navBottom + 12.dp),
                    )
                }
            }
        } else {
            // 10:16 cover screen: classic bottom navigation.
            Scaffold(
                bottomBar = { AppBottomBar(state.controls.tab, viewModel::selectTab) },
                snackbarHost = { SnackbarHost(snackbar) },
                contentWindowInsets = WindowInsets(0, 0, 0, 0),
                containerColor = MaterialTheme.colorScheme.background,
            ) { padding ->
                Box(Modifier.fillMaxSize().padding(padding).consumeWindowInsets(padding)) {
                    TabContent(state, viewModel, layout, bottomPadding = 0.dp, today = today)
                }
            }
        }
        state.controls.brandPageId?.let { id -> BrandPage(brandId = id, state = state, vm = viewModel) }
        if (state.controls.alertsOpen) {
            SizeAlertsDialog(
                current = state.controls.alerts,
                onSave = viewModel::saveAlerts,
                onDismiss = { viewModel.showAlerts(false) },
            )
        }
        state.controls.sharedText?.let { shared ->
            SpottedDialog(
                sharedText = shared,
                brands = state.snapshot.allBrandChoices,
                onAdd = { s ->
                    viewModel.suggest(s)
                    viewModel.consumeShared()
                    Toast.makeText(context, "Added to Suggestions — send them together from Radar", Toast.LENGTH_LONG).show()
                },
                onDismiss = viewModel::consumeShared,
            )
        }
        UpdateDialog(
            update = state.controls.update,
            onDownload = viewModel::downloadUpdate,
            installIntent = viewModel::installIntent,
            permissionIntent = viewModel::permissionIntent,
            onDismiss = viewModel::dismissUpdate,
        )
        SyncToast(
            report = state.controls.report,
            onDone = viewModel::consumeReport,
            modifier = Modifier.align(Alignment.TopCenter),
        )
    }
}

@Composable
private fun TabContent(state: UiState, vm: MainViewModel, layout: AdaptiveLayout, bottomPadding: Dp, today: LocalDate) {
    CompositionLocalProvider(LocalBigGuide provides state.snapshot.bigGuide, LocalOpenBrand provides vm::openBrand) {
        TabBody(state, vm, layout, bottomPadding, today)
    }
}

@Composable
private fun TabBody(state: UiState, vm: MainViewModel, layout: AdaptiveLayout, bottomPadding: Dp, today: LocalDate) {
    when (state.controls.tab) {
        AppTab.RADAR -> RadarScreen(state, vm, layout, bottomPadding, today)
        AppTab.OTHER_LOCAL -> OtherLocalScreen(state, vm, layout, bottomPadding, today)
        AppTab.DIRECTORY -> DirectoryScreen(state, vm, bottomPadding)
        AppTab.BIG -> GetItBigScreen(state, vm, layout, bottomPadding, today)
        AppTab.SEARCH -> SearchScreen(state, vm, layout, bottomPadding, today)
    }
}

/** Plain tab icons: no counters (the Search count was distracting). */
@Composable
private fun TabIcon(tab: AppTab) {
    Icon(tab.icon(), contentDescription = tab.label)
}

@Composable
private fun AppBottomBar(current: AppTab, onSelect: (AppTab) -> Unit) {
    NavigationBar(containerColor = MaterialTheme.colorScheme.surfaceContainer) {
        AppTab.entries.forEach { tab ->
            NavigationBarItem(
                selected = current == tab,
                onClick = { onSelect(tab) },
                icon = { TabIcon(tab) },
                label = { Text(tab.label, maxLines = 1) },
            )
        }
    }
}

@Composable
private fun AppRail(current: AppTab, onSelect: (AppTab) -> Unit) {
    NavigationRail(
        containerColor = MaterialTheme.colorScheme.surfaceContainer,
        header = { RailLogo() },
    ) {
        Spacer(Modifier.weight(1f))
        AppTab.entries.forEach { tab ->
            NavigationRailItem(
                selected = current == tab,
                onClick = { onSelect(tab) },
                icon = { TabIcon(tab) },
                label = { Text(tab.label, maxLines = 1) },
            )
            Spacer(Modifier.height(6.dp))
        }
        Spacer(Modifier.weight(1f))
    }
}

@Composable
private fun RailLogo() {
    val accents = LocalAccents.current
    Surface(
        shape = RoundedCornerShape(14.dp),
        color = MaterialTheme.colorScheme.primary,
        contentColor = MaterialTheme.colorScheme.onPrimary,
        modifier = Modifier.padding(top = 8.dp).size(44.dp),
    ) {
        Box(contentAlignment = Alignment.Center) {
            Text("PJ", style = MonoBadge, color = accents.hot)
        }
    }
}
