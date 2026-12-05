package net.pujakarya.pakaijalan.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

/** Semantic accents: magenta/coral for HOT & RUMOR, emerald for CONFIRMED RELEASE. */
@Immutable
data class AccentColors(
    val hot: Color,
    val hotContainer: Color,
    val rumor: Color,
    val rumorContainer: Color,
    val confirmed: Color,
    val confirmedContainer: Color,
    val onAccent: Color,
    val scrim: Color,
)

private val LightAccents = AccentColors(
    hot = Color(0xFFE11D63),
    hotContainer = Color(0xFFFFE4EE),
    rumor = Color(0xFFF0484E),
    rumorContainer = Color(0xFFFFE8E6),
    confirmed = Color(0xFF0E8F65),
    confirmedContainer = Color(0xFFDCF4EA),
    onAccent = Color.White,
    scrim = Color(0x99000000),
)

private val DarkAccents = AccentColors(
    hot = Color(0xFFFF4D8D),
    hotContainer = Color(0xFF4A1028),
    rumor = Color(0xFFFF7A70),
    rumorContainer = Color(0xFF4A1A17),
    confirmed = Color(0xFF34D399),
    confirmedContainer = Color(0xFF0B3B2B),
    onAccent = Color(0xFF0B0F14),
    scrim = Color(0xB3000000),
)

val LocalAccents = staticCompositionLocalOf { LightAccents }

private val LightColors = lightColorScheme(
    primary = Color(0xFF0F172A),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFE2E8F0),
    onPrimaryContainer = Color(0xFF0F172A),
    secondary = Color(0xFFE11D63),
    onSecondary = Color.White,
    secondaryContainer = Color(0xFFFFE4EE),
    onSecondaryContainer = Color(0xFF5C0A26),
    tertiary = Color(0xFF0E8F65),
    onTertiary = Color.White,
    tertiaryContainer = Color(0xFFDCF4EA),
    onTertiaryContainer = Color(0xFF053B2A),
    background = Color(0xFFF5F6F8),
    onBackground = Color(0xFF0F172A),
    surface = Color(0xFFFFFFFF),
    onSurface = Color(0xFF0F172A),
    surfaceVariant = Color(0xFFEEF1F5),
    onSurfaceVariant = Color(0xFF475569),
    outline = Color(0xFFCBD5E1),
    outlineVariant = Color(0xFFE2E8F0),
    surfaceContainerLowest = Color(0xFFFFFFFF),
    surfaceContainerLow = Color(0xFFF8FAFC),
    surfaceContainer = Color(0xFFF1F4F8),
    surfaceContainerHigh = Color(0xFFEAEEF3),
    surfaceContainerHighest = Color(0xFFE2E8F0),
)

private val DarkColors = darkColorScheme(
    primary = Color(0xFFE6EAF0),
    onPrimary = Color(0xFF0B0F14),
    primaryContainer = Color(0xFF1E293B),
    onPrimaryContainer = Color(0xFFE6EAF0),
    secondary = Color(0xFFFF4D8D),
    onSecondary = Color(0xFF0B0F14),
    secondaryContainer = Color(0xFF4A1028),
    onSecondaryContainer = Color(0xFFFFD9E6),
    tertiary = Color(0xFF34D399),
    onTertiary = Color(0xFF0B0F14),
    tertiaryContainer = Color(0xFF0B3B2B),
    onTertiaryContainer = Color(0xFFC9F7E4),
    background = Color(0xFF0B0F14),
    onBackground = Color(0xFFE6EAF0),
    surface = Color(0xFF111821),
    onSurface = Color(0xFFE6EAF0),
    surfaceVariant = Color(0xFF1C2532),
    onSurfaceVariant = Color(0xFF94A3B8),
    outline = Color(0xFF334155),
    outlineVariant = Color(0xFF1E293B),
    surfaceContainerLowest = Color(0xFF080B10),
    surfaceContainerLow = Color(0xFF0F151D),
    surfaceContainer = Color(0xFF141B25),
    surfaceContainerHigh = Color(0xFF19212D),
    surfaceContainerHighest = Color(0xFF212A37),
)

// Two families only: geometric-leaning sans for text, monospace for dates & badges.
private val Sans = FontFamily.SansSerif
val MonoFamily = FontFamily.Monospace

val AppTypography = Typography(
    displaySmall = TextStyle(fontFamily = Sans, fontWeight = FontWeight.Bold, fontSize = 34.sp, lineHeight = 40.sp, letterSpacing = (-0.6).sp),
    headlineMedium = TextStyle(fontFamily = Sans, fontWeight = FontWeight.Bold, fontSize = 28.sp, lineHeight = 34.sp, letterSpacing = (-0.4).sp),
    headlineSmall = TextStyle(fontFamily = Sans, fontWeight = FontWeight.Bold, fontSize = 24.sp, lineHeight = 30.sp, letterSpacing = (-0.3).sp),
    titleLarge = TextStyle(fontFamily = Sans, fontWeight = FontWeight.Bold, fontSize = 20.sp, lineHeight = 26.sp, letterSpacing = (-0.2).sp),
    titleMedium = TextStyle(fontFamily = Sans, fontWeight = FontWeight.SemiBold, fontSize = 16.sp, lineHeight = 22.sp),
    titleSmall = TextStyle(fontFamily = Sans, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, lineHeight = 20.sp),
    bodyLarge = TextStyle(fontFamily = Sans, fontWeight = FontWeight.Normal, fontSize = 16.sp, lineHeight = 24.sp),
    bodyMedium = TextStyle(fontFamily = Sans, fontWeight = FontWeight.Normal, fontSize = 14.sp, lineHeight = 20.sp),
    bodySmall = TextStyle(fontFamily = Sans, fontWeight = FontWeight.Normal, fontSize = 12.sp, lineHeight = 16.sp),
    labelLarge = TextStyle(fontFamily = Sans, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, lineHeight = 20.sp),
    labelMedium = TextStyle(fontFamily = Sans, fontWeight = FontWeight.SemiBold, fontSize = 12.sp, lineHeight = 16.sp),
    labelSmall = TextStyle(fontFamily = Sans, fontWeight = FontWeight.SemiBold, fontSize = 11.sp, lineHeight = 14.sp, letterSpacing = 0.3.sp),
)

val MonoBadge = TextStyle(fontFamily = MonoFamily, fontWeight = FontWeight.SemiBold, fontSize = 11.sp, lineHeight = 14.sp, letterSpacing = 0.3.sp)
val MonoSmall = TextStyle(fontFamily = MonoFamily, fontWeight = FontWeight.Normal, fontSize = 12.sp, lineHeight = 16.sp)

@Composable
fun PakaiJalanTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    val colors = if (darkTheme) DarkColors else LightColors
    val accents = if (darkTheme) DarkAccents else LightAccents
    CompositionLocalProvider(LocalAccents provides accents) {
        MaterialTheme(colorScheme = colors, typography = AppTypography, content = content)
    }
}
