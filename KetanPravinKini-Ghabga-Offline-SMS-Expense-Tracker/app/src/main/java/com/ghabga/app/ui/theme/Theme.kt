package com.ghabga.app.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ghabga.app.R
import com.ghabga.app.data.ThemeMode

// Brand palette (derived from the reference design: forest green on warm cream)
val Forest = Color(0xFF1F5A43)
val ForestDeep = Color(0xFF0E3326)
val ForestMid = Color(0xFF2E7A58)
val Lime = Color(0xFFB5E36B)
val Mint = Color(0xFFDCEBDD)
val Cream = Color(0xFFF6F5EE)
val Ink = Color(0xFF16211C)
val Danger = Color(0xFFC2412D)
val Warning = Color(0xFFD9922A)

/** Extra semantic colours Material doesn't cover. */
@Immutable
data class GhabgaColors(
    val positive: Color,
    val negative: Color,
    val warning: Color,
    val muted: Color,
    val card: Color,
    val cardAlt: Color,
    val hero: Color,
    val heroDeep: Color,
    val onHero: Color,
    val track: Color,
    val chartSeq: List<Color>,
    /** Bright highlight used on dark hero surfaces (lime in Forest). */
    val accent: Color = Lime,
)

private val LightExtra = GhabgaColors(
    positive = Color(0xFF1F7A4D), negative = Ink, warning = Warning, muted = Color(0xFF79847E),
    card = Color(0xFFFFFFFF), cardAlt = Color(0xFFEEF2EC), hero = Forest, heroDeep = ForestDeep, onHero = Color.White,
    track = Color(0xFFE3E8E2),
    chartSeq = listOf(Color(0xFF1F5A43), Color(0xFF3F8D68), Color(0xFF6CB38A), Color(0xFF9FD0AE), Color(0xFFC9E5CF), Color(0xFFB9C4BD)),
)
private val DarkExtra = GhabgaColors(
    positive = Color(0xFF7FD3A2), negative = Color(0xFFE9EFEA), warning = Color(0xFFF0B45A), muted = Color(0xFF8E9A93),
    card = Color(0xFF18211C), cardAlt = Color(0xFF1F2A24), hero = Color(0xFF1F5A43), heroDeep = Color(0xFF123D2D), onHero = Color.White,
    track = Color(0xFF2A352F),
    chartSeq = listOf(Color(0xFF9FD8B4), Color(0xFF6CB38A), Color(0xFF3F8D68), Color(0xFF2B6B4E), Color(0xFF1F4F3B), Color(0xFF55615A)),
)

val LocalGhabga = staticCompositionLocalOf { LightExtra }

internal val LightScheme = lightColorScheme(
    primary = Forest, onPrimary = Color.White, primaryContainer = Mint, onPrimaryContainer = ForestDeep,
    secondary = ForestMid, onSecondary = Color.White, secondaryContainer = Color(0xFFE6EFE4), onSecondaryContainer = ForestDeep,
    tertiary = Color(0xFF6E9F2F), tertiaryContainer = Color(0xFFEAF6D6),
    background = Cream, onBackground = Ink, surface = Cream, onSurface = Ink,
    surfaceVariant = Color(0xFFEDEEE6), onSurfaceVariant = Color(0xFF58635D),
    surfaceContainerLowest = Color.White, surfaceContainerLow = Color(0xFFFBFAF6), surfaceContainer = Color(0xFFF1F1EA),
    surfaceContainerHigh = Color(0xFFECECE4), surfaceContainerHighest = Color(0xFFE6E7DF),
    outline = Color(0xFFC6CCC6), outlineVariant = Color(0xFFE1E4DE), error = Danger,
)
internal val DarkScheme = darkColorScheme(
    primary = Color(0xFF8FD3A8), onPrimary = Color(0xFF003822), primaryContainer = Color(0xFF1F5A43), onPrimaryContainer = Color(0xFFD5F2DE),
    secondary = Color(0xFFA9CFB6), secondaryContainer = Color(0xFF26392F), onSecondaryContainer = Color(0xFFD5F2DE),
    tertiary = Lime,
    background = Color(0xFF0F1613), onBackground = Color(0xFFE6ECE8), surface = Color(0xFF0F1613), onSurface = Color(0xFFE6ECE8),
    surfaceVariant = Color(0xFF1F2A24), onSurfaceVariant = Color(0xFFB4C0B9),
    surfaceContainerLowest = Color(0xFF0B110E), surfaceContainerLow = Color(0xFF141C18), surfaceContainer = Color(0xFF18211C),
    surfaceContainerHigh = Color(0xFF1F2A24), surfaceContainerHighest = Color(0xFF26322B),
    outline = Color(0xFF3B4741), outlineVariant = Color(0xFF2A352F), error = Color(0xFFFF8A75),
)

@OptIn(androidx.compose.ui.text.ExperimentalTextApi::class)
private fun outfit(w: Int) = Font(R.font.outfit, FontWeight(w), variationSettings = FontVariation.Settings(FontVariation.weight(w)))

@OptIn(androidx.compose.ui.text.ExperimentalTextApi::class)
val Outfit = FontFamily(outfit(300), outfit(400), outfit(500), outfit(600), outfit(700))

private fun t(size: Int, weight: Int, line: Int = (size * 1.3).toInt(), spacing: Double = 0.0) =
    TextStyle(fontFamily = Outfit, fontWeight = FontWeight(weight), fontSize = size.sp, lineHeight = line.sp, letterSpacing = spacing.sp)

val GhabgaType = Typography(
    displayLarge = t(44, 600, 50, -1.0), displayMedium = t(36, 600, 42, -0.8), displaySmall = t(30, 600, 36, -0.5),
    headlineLarge = t(28, 600, 34, -0.4), headlineMedium = t(24, 600, 30, -0.3), headlineSmall = t(21, 600, 27, -0.2),
    titleLarge = t(19, 600, 25), titleMedium = t(16, 600, 22), titleSmall = t(14, 600, 20),
    bodyLarge = t(16, 400, 23), bodyMedium = t(14, 400, 20), bodySmall = t(12, 400, 17),
    labelLarge = t(14, 500, 20), labelMedium = t(12, 500, 16), labelSmall = t(11, 500, 14),
)

val GhabgaShapes = Shapes(
    extraSmall = RoundedCornerShape(8.dp), small = RoundedCornerShape(12.dp), medium = RoundedCornerShape(16.dp),
    large = RoundedCornerShape(22.dp), extraLarge = RoundedCornerShape(28.dp),
)

/** True when the user asked for less motion — animations shorten or skip. */
val LocalReduceMotion = staticCompositionLocalOf { false }

@Composable
fun GhabgaTheme(
    mode: ThemeMode = ThemeMode.SYSTEM,
    palette: String = "forest",
    dynamic: Boolean = false,
    reduceMotion: Boolean = false,
    content: @Composable () -> Unit,
) {
    val dark = when (mode) { ThemeMode.SYSTEM -> isSystemInDarkTheme(); ThemeMode.LIGHT -> false; ThemeMode.DARK -> true }
    val p = Palettes.byId(palette)
    val context = androidx.compose.ui.platform.LocalContext.current
    val target = when {
        dynamic && android.os.Build.VERSION.SDK_INT >= 31 ->
            if (dark) androidx.compose.material3.dynamicDarkColorScheme(context) else androidx.compose.material3.dynamicLightColorScheme(context)
        p.id == "forest" -> if (dark) DarkScheme else LightScheme
        else -> if (dark) Palettes.dark(p) else Palettes.light(p)
    }
    val baseExtra = if (p.id == "forest") (if (dark) DarkExtra else LightExtra) else Palettes.extras(p, dark)
    val extraTarget = if (dynamic && android.os.Build.VERSION.SDK_INT >= 31)
        baseExtra.copy(hero = target.primary, heroDeep = androidx.compose.ui.graphics.lerp(target.primary, Color.Black, 0.45f), accent = target.tertiary,
            cardAlt = target.surfaceContainerHigh, track = target.surfaceContainerHighest, card = if (dark) target.surfaceContainer else Color.White)
    else baseExtra
    // Smoothly cross-fade the whole app when the theme or light/dark mode changes.
    val scheme = target.animated(if (reduceMotion) 0 else 550)
    val extra = extraTarget.animated(if (reduceMotion) 0 else 550)
    CompositionLocalProvider(LocalGhabga provides extra, LocalReduceMotion provides reduceMotion) {
        MaterialTheme(colorScheme = scheme, typography = GhabgaType, shapes = GhabgaShapes) {
            // Screens draw straight onto the background (no Surface), so set the default text/icon colour here.
            CompositionLocalProvider(androidx.compose.material3.LocalContentColor provides scheme.onBackground, content = content)
        }
    }
}

@Composable
private fun animC(c: Color, ms: Int, label: String) =
    androidx.compose.animation.animateColorAsState(c, androidx.compose.animation.core.tween(ms), label = label).value

@Composable
private fun androidx.compose.material3.ColorScheme.animated(ms: Int) = copy(
    primary = animC(primary, ms, "p"), onPrimary = animC(onPrimary, ms, "op"), primaryContainer = animC(primaryContainer, ms, "pc"),
    onPrimaryContainer = animC(onPrimaryContainer, ms, "opc"), secondary = animC(secondary, ms, "s"), secondaryContainer = animC(secondaryContainer, ms, "sc"),
    onSecondaryContainer = animC(onSecondaryContainer, ms, "osc"), tertiary = animC(tertiary, ms, "t"),
    background = animC(background, ms, "bg"), onBackground = animC(onBackground, ms, "obg"), surface = animC(surface, ms, "su"), onSurface = animC(onSurface, ms, "osu"),
    surfaceVariant = animC(surfaceVariant, ms, "sv"), onSurfaceVariant = animC(onSurfaceVariant, ms, "osv"),
    surfaceContainer = animC(surfaceContainer, ms, "scn"), surfaceContainerHigh = animC(surfaceContainerHigh, ms, "sch"),
    surfaceContainerHighest = animC(surfaceContainerHighest, ms, "schh"), surfaceContainerLow = animC(surfaceContainerLow, ms, "scl"),
    outline = animC(outline, ms, "o"), outlineVariant = animC(outlineVariant, ms, "ov"),
)

@Composable
private fun GhabgaColors.animated(ms: Int) = copy(
    muted = animC(muted, ms, "m"), card = animC(card, ms, "c"), cardAlt = animC(cardAlt, ms, "ca"), hero = animC(hero, ms, "h"),
    heroDeep = animC(heroDeep, ms, "hd"), track = animC(track, ms, "tr"), accent = animC(accent, ms, "ac"),
)

object G {
    val colors: GhabgaColors @Composable get() = LocalGhabga.current
}
