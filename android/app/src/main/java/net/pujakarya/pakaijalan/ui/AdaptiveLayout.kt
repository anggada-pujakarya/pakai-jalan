package net.pujakarya.pakaijalan.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.width
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.VerticalDivider
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInWindow
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlin.math.roundToInt
import net.pujakarya.pakaijalan.domain.FoldInfo

enum class WidthClass { COMPACT, MEDIUM, EXPANDED }

/**
 * Layout decisions for every screen size the Galaxy Z Fold8 can present:
 *  - 10:16 cover screen (~470dp wide)        → COMPACT: bottom bar, 1-column cards, full-screen detail
 *  - 4:3 inner screen, rotated portrait     → MEDIUM: navigation rail, 2-column grid, full-screen detail
 *  - 4:3 inner screen, natural landscape    → EXPANDED: rail + list | detail split exactly at the hinge
 *  - book posture (vertical hinge, half open) → split at the hinge even on MEDIUM widths
 *  - tabletop posture (horizontal hinge)      → detail gallery above the fold, specs below
 */
data class AdaptiveLayout(
    val widthClass: WidthClass,
    val useRail: Boolean,
    val twoPane: Boolean,
    val fold: FoldInfo?,
    val tabletopHingePx: Int?,
) {
    companion object {
        fun from(width: Dp, fold: FoldInfo?): AdaptiveLayout {
            val wc = when {
                width < 600.dp -> WidthClass.COMPACT
                width < 840.dp -> WidthClass.MEDIUM
                else -> WidthClass.EXPANDED
            }
            val bookPosture = fold != null && fold.isVertical && (fold.isHalfOpened || fold.isSeparating)
            val tabletop = fold != null && !fold.isVertical && fold.isHalfOpened
            return AdaptiveLayout(
                widthClass = wc,
                useRail = wc != WidthClass.COMPACT,
                twoPane = wc == WidthClass.EXPANDED || (bookPosture && width >= 560.dp),
                fold = fold,
                tabletopHingePx = if (tabletop) fold?.top else null,
            )
        }
    }
}

/**
 * List | detail host. In two-pane mode the split follows a vertical hinge when one exists
 * (so nothing is drawn across the Fold8's crease); otherwise 44/56.
 * Single-pane mode swaps the list for the detail (screens hoist their scroll state).
 */
@Composable
fun ListDetailLayout(
    layout: AdaptiveLayout,
    hasSelection: Boolean,
    list: @Composable () -> Unit,
    detail: @Composable () -> Unit,
    emptyDetail: @Composable () -> Unit,
) {
    var originX by remember { mutableIntStateOf(0) }
    BoxWithConstraints(
        Modifier
            .fillMaxSize()
            .onGloballyPositioned { originX = it.positionInWindow().x.roundToInt() }
    ) {
        val density = LocalDensity.current
        val totalPx = constraints.maxWidth
        if (layout.twoPane && totalPx > 0) {
            val hinge = layout.fold?.takeIf { it.isVertical }
            val minPane = (totalPx * 0.30f).roundToInt()
            val leftPx: Int
            val gapPx: Int
            if (hinge != null) {
                leftPx = (hinge.left - originX).coerceIn(minPane, totalPx - minPane)
                gapPx = (hinge.right - hinge.left).coerceAtLeast(0)
            } else {
                leftPx = (totalPx * 0.44f).roundToInt()
                gapPx = 0
            }
            Row(Modifier.fillMaxSize()) {
                Box(Modifier.width(with(density) { leftPx.toDp() }).fillMaxHeight()) { list() }
                if (gapPx > 0) {
                    Spacer(Modifier.width(with(density) { gapPx.toDp() }))
                } else {
                    VerticalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                }
                Box(Modifier.weight(1f).fillMaxHeight()) {
                    if (hasSelection) detail() else emptyDetail()
                }
            }
        } else {
            // Scroll states are hoisted by the screens, so the list returns to the same spot.
            Box(Modifier.fillMaxSize()) {
                if (hasSelection) detail() else list()
            }
        }
    }
}
