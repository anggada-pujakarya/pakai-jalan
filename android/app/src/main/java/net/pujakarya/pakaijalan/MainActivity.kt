package net.pujakarya.pakaijalan

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.runtime.getValue
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import androidx.window.layout.FoldingFeature
import androidx.window.layout.WindowInfoTracker
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import net.pujakarya.pakaijalan.domain.FoldInfo
import net.pujakarya.pakaijalan.ui.MainViewModel
import net.pujakarya.pakaijalan.ui.PakaiJalanRoot
import net.pujakarya.pakaijalan.ui.theme.PakaiJalanTheme

class MainActivity : ComponentActivity() {

    private val viewModel: MainViewModel by viewModels { MainViewModel.Factory }

    /** Current hinge (Galaxy Z Fold8 inner screen) in window coordinates, or null when folded / no hinge. */
    private val foldState = MutableStateFlow<FoldInfo?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)

        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                WindowInfoTracker.getOrCreate(this@MainActivity)
                    .windowLayoutInfo(this@MainActivity)
                    .collect { info ->
                        foldState.value = info.displayFeatures
                            .filterIsInstance<FoldingFeature>()
                            .firstOrNull()
                            ?.toFoldInfo()
                    }
            }
        }

        handleShare(intent)
        setContent {
            PakaiJalanTheme {
                val fold by foldState.collectAsStateWithLifecycle()
                PakaiJalanRoot(viewModel = viewModel, fold = fold)
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleShare(intent)
    }

    /** Text/link shared from another app → the Spotted dialog; a size-alert notification → that card. */
    private fun handleShare(intent: Intent?) {
        intent?.getStringExtra(net.pujakarya.pakaijalan.data.sync.SizeAlertNotifier.EXTRA_ITEM)?.let { id ->
            viewModel.openItem(id)
            intent.removeExtra(net.pujakarya.pakaijalan.data.sync.SizeAlertNotifier.EXTRA_ITEM)
        }
        if (intent?.action == Intent.ACTION_SEND && intent.type?.startsWith("text/") == true) {
            val text = listOfNotNull(intent.getStringExtra(Intent.EXTRA_SUBJECT), intent.getStringExtra(Intent.EXTRA_TEXT))
                .joinToString(" ")
            viewModel.onShared(text)
            intent.action = null // handle once (not again after rotation)
        }
    }
}

private fun FoldingFeature.toFoldInfo(): FoldInfo = FoldInfo(
    left = bounds.left,
    top = bounds.top,
    right = bounds.right,
    bottom = bounds.bottom,
    isVertical = orientation == FoldingFeature.Orientation.VERTICAL,
    isHalfOpened = state == FoldingFeature.State.HALF_OPENED,
    isSeparating = isSeparating,
)
