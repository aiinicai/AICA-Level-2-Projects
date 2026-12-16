package com.ghabga.app.ui.theme

import android.content.res.AssetManager
import android.graphics.Typeface
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import com.ghabga.app.ui.components.SvgArt

/**
 * "Wealth grows with every decision" — ivory, deep emerald, muted gold. Values from the onboarding design handoff
 * (design-tokens.json in ghabga-design.zip). Gold is decoration only: it fails contrast as text.
 */
object Lux {
    val Ivory = Color(0xFFF7F2E8)
    val Champagne = Color(0xFFEFE4CF)
    val Card = Color(0xFFFFFDF8)
    val Border = Color(0xFFE6DAC2)
    val Emerald = Color(0xFF0E4D3A)
    val EmeraldDeep = Color(0xFF0A3527)
    val Gold = Color(0xFFC9A14A)
    val GoldLight = Color(0xFFE9CF8A)
    val Text = Color(0xFF13241C)
    val Text2 = Color(0xFF4A574F)
    val Eyebrow = Color(0xFF7A5C1E)
    val OnEmerald = Color(0xFFF7F2E8)
    val DotOff = Color(0xFFD3C6AB)

    /** easeOutPremium. */
    val Premium = CubicBezierEasing(.2f, .8f, .2f, 1f)

    /** Always-light scheme for the onboarding/setup flow (the design is ivory in both themes). */
    val scheme = lightColorScheme(
        primary = Emerald, onPrimary = OnEmerald, primaryContainer = Champagne, onPrimaryContainer = EmeraldDeep,
        secondary = Emerald, onSecondary = OnEmerald, secondaryContainer = Champagne, onSecondaryContainer = EmeraldDeep,
        background = Ivory, onBackground = Text, surface = Ivory, onSurface = Text, surfaceVariant = Champagne, onSurfaceVariant = Text2,
        surfaceContainerHigh = Card, surfaceContainer = Card, surfaceContainerLow = Card, surfaceContainerHighest = Champagne,
        outline = Border, outlineVariant = Border,
    )
}

/** Fraunces (display) + Inter (UI), bundled in assets — no remote fonts, the app has no internet access. */
class BrandFonts(val display: FontFamily, val ui: FontFamily, val svg: SvgArt.Fonts)

@OptIn(ExperimentalTextApi::class)
private fun fraunces(assets: AssetManager, weight: Int, opsz: Float) = Font(
    "fonts/Fraunces.ttf", assets, FontWeight(weight),
    variationSettings = FontVariation.Settings(
        FontVariation.weight(weight), FontVariation.Setting("opsz", opsz),
        FontVariation.Setting("SOFT", 0f), FontVariation.Setting("WONK", 0f),
    ),
)

fun brandFonts(assets: AssetManager): BrandFonts {
    val display = FontFamily(fraunces(assets, 500, 32f), fraunces(assets, 600, 24f))
    val ui = FontFamily(
        Font("fonts/Inter-Regular.otf", assets, FontWeight.Normal),
        Font("fonts/Inter-Medium.otf", assets, FontWeight.Medium),
        Font("fonts/Inter-SemiBold.otf", assets, FontWeight.SemiBold),
    )
    val cache = HashMap<String, Typeface>()
    val svg = SvgArt.Fonts { serif, weight ->
        val key = "$serif$weight"
        cache.getOrPut(key) {
            runCatching {
                if (serif) Typeface.Builder(assets, "fonts/Fraunces.ttf")
                    .setFontVariationSettings("'wght' ${if (weight >= 600) 600 else 500}, 'opsz' 24, 'SOFT' 0, 'WONK' 0").build()
                else Typeface.createFromAsset(assets, when { weight >= 600 -> "fonts/Inter-SemiBold.otf"; weight >= 500 -> "fonts/Inter-Medium.otf"; else -> "fonts/Inter-Regular.otf" })
            }.getOrNull() ?: if (serif) Typeface.SERIF else Typeface.SANS_SERIF
        }
    }
    return BrandFonts(display, ui, svg)
}

@Composable
fun rememberBrandFonts(): BrandFonts {
    val ctx = LocalContext.current
    return remember { brandFonts(ctx.applicationContext.assets) }
}
