package net.pujakarya.pakaijalan.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import net.pujakarya.pakaijalan.ui.theme.MonoFamily

/** Round brand logo on a light chip (logos are designed for light backgrounds in both themes);
 *  falls back to a monogram when there is no logo or it fails to load. */
@Composable
fun BrandLogo(name: String, logoUrl: String?, size: Dp, modifier: Modifier = Modifier) {
    var failed by remember(logoUrl) { mutableStateOf(logoUrl == null) }
    Surface(
        shape = CircleShape,
        color = Color(0xFFF4F6F9),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        modifier = modifier.size(size),
    ) {
        Box(contentAlignment = Alignment.Center) {
            if (failed) {
                Text(
                    text = monogram(name),
                    color = Color(0xFF0F172A),
                    fontFamily = MonoFamily,
                    fontWeight = FontWeight.Bold,
                    fontSize = (size.value * 0.34f).sp,
                )
            } else {
                AsyncImage(
                    model = logoUrl,
                    contentDescription = "$name logo",
                    contentScale = ContentScale.Fit,
                    onError = { failed = true },
                    modifier = Modifier.fillMaxSize().padding(size * 0.16f),
                )
            }
        }
    }
}

fun monogram(name: String): String {
    val words = name.split(' ', '-', '&').filter { it.isNotBlank() && it.first().isLetterOrDigit() }
    return when {
        words.isEmpty() -> "?"
        words.size == 1 -> words[0].take(2).uppercase()
        else -> (words[0].take(1) + words[1].take(1)).uppercase()
    }
}
