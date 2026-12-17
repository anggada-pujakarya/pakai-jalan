package net.pujakarya.pakaijalan.ui.components

import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.util.Locale
import net.pujakarya.pakaijalan.domain.BigFit

private val FOOT_BG = Color(0xFF0B0B0C)
private val FOOT_LINE = Color(0xFFF7F5EE)
private val FOOT_ACID = Color(0xFFD7FF1F)

/** Top view of a right foot, heel at y=100, longest toe at y≈0, ~39 wide (units = % of foot length). */
private const val OUTLINE = "M20,100 C27.5,100 32,96.5 32.8,89.5 C33.6,82 33.8,74 35,66 C35.6,62.5 36.6,61 37,58 " +
    "C38.2,50 39,40 39.3,33 C39.6,28.5 39.2,24.5 38.3,21.8 C37.7,19.2 36.3,17.3 35.2,17.6 C34.2,17.9 33.9,19.4 33.6,20.4 " +
    "C33.4,17 33,12.8 31.6,11 C30.6,9.8 29.4,10.4 29.1,12 C28.9,13.4 28.8,14.6 28.7,15.4 C28.6,12 28,8.2 26.6,7 " +
    "C25.4,6 24.1,6.8 23.8,8.6 C23.6,10.2 23.6,11.6 23.5,12.8 C23.4,9 22.6,5.2 20.8,4.3 C19.2,3.6 17.9,4.8 17.5,6.8 " +
    "C17.1,8.8 16.9,10.9 16.7,12.6 C16.4,7 14.6,1 9.8,0.4 C5.2,-0.2 2.4,4 1.9,9.5 C1.5,14 1.4,19 1.2,24 C0.8,29 0.4,33 0.8,37 " +
    "C1.4,44 3.6,50 4.4,57 C5.2,64 5.6,72 6.6,80 C7.4,87 8.2,93 11,97 C13.4,99.4 16.6,100 20,100 Z"
private val NAILS = listOf(
    "M6.4,5 C6.6,2.6 8.4,1.6 10,1.7 C12,1.8 13.4,3 13.5,5.2 C13.5,7.6 11.8,8.4 10,8.4 C8,8.4 6.3,7.6 6.4,5 Z",
    "M19,6.6 C19,5.2 19.8,4.8 20.6,4.9 C21.5,5 22,5.7 21.9,6.9 C21.8,8 21,8.4 20.4,8.4 C19.6,8.4 19,7.9 19,6.6 Z",
    "M25.1,9.2 C25.1,8 25.8,7.6 26.5,7.7 C27.2,7.8 27.6,8.5 27.5,9.4 C27.4,10.3 26.8,10.6 26.3,10.6 C25.6,10.6 25.1,10.2 25.1,9.2 Z",
    "M30.2,13 C30.2,12 30.8,11.6 31.4,11.7 C32,11.8 32.3,12.4 32.2,13.2 C32.1,14 31.6,14.2 31.2,14.2 C30.6,14.2 30.2,13.8 30.2,13 Z",
    "M35,19.8 C35,19.1 35.5,18.8 36,18.9 C36.5,19 36.7,19.5 36.6,20.1 C36.5,20.6 36.1,20.8 35.8,20.8 C35.3,20.8 35,20.4 35,19.8 Z",
)
private val CREASES = listOf(
    "M3.2,12.6 C6.5,14 11,14.2 15,12.8", "M17.6,11.2 C19.2,11.9 21.2,12 22.8,11.4", "M24,13.2 C25.4,13.8 27,13.9 28.2,13.4",
    "M29.4,16.4 C30.6,16.9 32,17 33.1,16.6", "M34.1,21.6 C35.2,22 36.4,22 37.4,21.6",
)
private val TENDONS = listOf(
    "M9.5,17 C10.8,32 12.6,48 14.6,64", "M20.2,15 C19.6,30 18.6,46 17.6,62", "M26,17 C24.6,31 22.6,46 20.6,61",
    "M31.2,20 C29.2,33 26.6,47 23.6,61", "M35.6,25 C33.2,37 29.8,49 26.4,61", "M2.6,33 C5,30.6 8.4,30 11,31.6",
)
private val ANKLES = listOf("M7.4,72 C9.4,73.4 9.8,77.2 8.2,79.4", "M33.2,76 C31.4,77.6 31.2,81.6 32.9,83.8")

private fun parse(d: String): Path = PathParser().parsePathString(d).toPath()

private fun cm(v: Double) = String.format(Locale.US, "%.1f cm", v)

/**
 * "My size": a bare foot in white strokes that grows and shrinks with the slider, on the app's black,
 * with length, ball width and heel width (average adult proportions: ball ≈ 38.5 %, heel ≈ 25 %,
 * heel-to-ball ≈ 73 % of foot length).
 */
@Composable
fun FootScale(footCm: Double, modifier: Modifier = Modifier) {
    val length by animateFloatAsState(footCm.toFloat(), spring(stiffness = Spring.StiffnessMediumLow), label = "foot")
    val outline = remember { parse(OUTLINE) }
    val nails = remember { NAILS.map(::parse) }
    val creases = remember { CREASES.map(::parse) }
    val tendons = remember { TENDONS.map(::parse) }
    val ankles = remember { ANKLES.map(::parse) }
    val measurer = rememberTextMeasurer()
    val label = TextStyle(color = FOOT_ACID, fontSize = 12.sp)
    val tick = TextStyle(color = FOOT_LINE.copy(alpha = 0.6f), fontSize = 10.sp)
    Column(modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Canvas(
            Modifier.fillMaxWidth().height(300.dp).clip(RoundedCornerShape(18.dp)).background(FOOT_BG),
        ) {
            val base = size.height - 14.dp.toPx()
            val pxCm = (size.height - 28.dp.toPx()) / 35f
            val rulerX = 34.dp.toPx()
            // ruler (cm)
            drawLine(FOOT_LINE.copy(alpha = 0.35f), Offset(rulerX, base), Offset(rulerX, base - 35 * pxCm), 1.dp.toPx())
            for (c in 0..35) {
                val y = base - c * pxCm
                val big = c % 5 == 0
                drawLine(FOOT_LINE.copy(alpha = 0.35f), Offset(rulerX, y), Offset(rulerX + (if (big) 10 else 5).dp.toPx(), y), 1.dp.toPx())
                if (big) {
                    val t = measurer.measure("$c", tick)
                    drawText(t, topLeft = Offset(rulerX - t.size.width - 6.dp.toPx(), y - t.size.height / 2))
                }
            }
            val s = length * pxCm / 100f
            val ox = size.width * 0.52f - 20f * s
            val oy = base - 100f * s
            val main = Stroke(width = 2.dp.toPx() / s, cap = StrokeCap.Round, join = StrokeJoin.Round)
            fun thin(w: Float) = Stroke(width = w.dp.toPx() / s, cap = StrokeCap.Round, join = StrokeJoin.Round)
            withTransform({ translate(ox, oy); scale(s, s, pivot = Offset.Zero) }) {
                drawPath(outline, FOOT_LINE, style = main)
                nails.forEach { drawPath(it, FOOT_LINE.copy(alpha = 0.75f), style = thin(1.3f)) }
                creases.forEach { drawPath(it, FOOT_LINE.copy(alpha = 0.45f), style = thin(1f)) }
                tendons.forEach { drawPath(it, FOOT_LINE.copy(alpha = 0.28f), style = thin(1f)) }
                ankles.forEach { drawPath(it, FOOT_LINE.copy(alpha = 0.5f), style = thin(1.2f)) }
            }
            // measurements
            val dash = PathEffect.dashPathEffect(floatArrayOf(3.dp.toPx(), 3.dp.toPx()))
            val w = 1.dp.toPx()
            val lx = ox + 47f * s
            val top = oy + 0.4f * s
            drawLine(FOOT_ACID, Offset(lx, top), Offset(lx, base), w)
            drawLine(FOOT_ACID, Offset(lx - 5.dp.toPx(), top), Offset(lx + 5.dp.toPx(), top), w)
            drawLine(FOOT_ACID, Offset(lx - 5.dp.toPx(), base), Offset(lx + 5.dp.toPx(), base), w)
            val by = oy + 33f * s
            drawLine(FOOT_ACID, Offset(ox + 0.6f * s, by), Offset(ox + 39.3f * s, by), w, pathEffect = dash)
            val hy = oy + 88f * s
            drawLine(FOOT_ACID, Offset(ox + 8f * s, hy), Offset(ox + 33f * s, hy), w, pathEffect = dash)
            val L = length.toDouble()
            val tl = measurer.measure(cm(L), label)
            drawText(tl, topLeft = Offset(lx + 8.dp.toPx(), (top + base) / 2 - tl.size.height / 2))
            val tb = measurer.measure(cm(L * 0.385), label)
            drawText(tb, topLeft = Offset(ox + 20f * s - tb.size.width / 2, by - tb.size.height - 4.dp.toPx()))
            val th = measurer.measure(cm(L * 0.25), label)
            drawText(th, topLeft = Offset(ox + 20.5f * s - th.size.width / 2, hy - th.size.height - 4.dp.toPx()))
        }
        val L = footCm
        val eu = BigFit.estimateEu(L)
        Row(Modifier.fillMaxWidth().padding(horizontal = 4.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            Stat("Ball width", cm(L * 0.385))
            Stat("Heel width", cm(L * 0.25))
            Stat("Heel to ball", cm(L * 0.73))
            Stat("Usual size", "EU " + if (eu % 1.0 == 0.0) eu.toInt().toString() else eu.toString())
        }
        Text(
            "Average adult proportions; real widths vary about ±0.5 cm.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun Stat(label: String, value: String) {
    Column {
        Text(label, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(value, style = MaterialTheme.typography.titleSmall)
    }
}
