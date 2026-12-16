package com.ghabga.app.ui.theme

import androidx.compose.material3.ColorScheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp

/** A colour theme the user can pick. Light and dark schemes are derived from a few brand colours. */
data class Palette(
    val id: String,
    val name: String,
    val mood: String,
    val primary: Color,
    val deep: Color,
    val accent: Color,
    val bgLight: Color,
    val bgDark: Color,
    /** Second gradient stop for hero cards (defaults to [deep]). */
    val heroEnd: Color? = null,
)

object Palettes {
    val all = listOf(
        Palette("forest", "Forest", "Calm green on warm cream", Forest, ForestDeep, Lime, Cream, Color(0xFF0F1613)),
        Palette("ocean", "Ocean", "Deep teal, fresh and focused", Color(0xFF145E74), Color(0xFF0A3342), Color(0xFF7DD3FC), Color(0xFFF1F6F7), Color(0xFF0C1417), heroEnd = Color(0xFF0E4A63)),
        Palette("royal", "Royal", "Indigo with a gold spark", Color(0xFF3E3BA0), Color(0xFF1F1C5E), Color(0xFFFFC857), Color(0xFFF5F4FB), Color(0xFF100F1E), heroEnd = Color(0xFF2A1F7A)),
        Palette("sunset", "Sunset", "Terracotta warmth", Color(0xFFAE4E25), Color(0xFF64260D), Color(0xFFFFD27A), Color(0xFFFBF5EF), Color(0xFF17110D), heroEnd = Color(0xFF8A2F1B)),
        Palette("plum", "Plum", "Rich berry tones", Color(0xFF7A2E6E), Color(0xFF43153C), Color(0xFFF9A8D4), Color(0xFFFAF4F8), Color(0xFF160F15)),
        Palette("saffron", "Saffron", "Festive marigold", Color(0xFF94600F), Color(0xFF5A3807), Color(0xFFFFE08A), Color(0xFFFCF8EE), Color(0xFF16120B), heroEnd = Color(0xFF7A3E06)),
        Palette("rose", "Rose", "Soft and confident", Color(0xFFAD2F4E), Color(0xFF5C1326), Color(0xFFFFC2CF), Color(0xFFFCF4F5), Color(0xFF170E10)),
        Palette("graphite", "Graphite", "Minimal mono with lime", Color(0xFF2E3336), Color(0xFF131618), Color(0xFFD4F25A), Color(0xFFF4F4F2), Color(0xFF0D0E0F), heroEnd = Color(0xFF22282B)),
    )

    fun byId(id: String) = all.firstOrNull { it.id == id } ?: all.first()

    private val InkC = Color(0xFF16211C)

    fun light(p: Palette): ColorScheme = lightColorScheme(
        primary = p.primary, onPrimary = Color.White, primaryContainer = lerp(p.primary, Color.White, 0.84f), onPrimaryContainer = p.deep,
        secondary = lerp(p.primary, Color.White, 0.18f), onSecondary = Color.White, secondaryContainer = lerp(p.primary, Color.White, 0.9f), onSecondaryContainer = p.deep,
        tertiary = lerp(p.accent, Color.Black, 0.35f), tertiaryContainer = lerp(p.accent, Color.White, 0.7f),
        background = p.bgLight, onBackground = InkC, surface = p.bgLight, onSurface = InkC,
        surfaceVariant = lerp(p.bgLight, p.primary, 0.06f), onSurfaceVariant = lerp(InkC, p.bgLight, 0.35f),
        surfaceContainerLowest = Color.White, surfaceContainerLow = lerp(p.bgLight, Color.White, 0.6f), surfaceContainer = lerp(p.bgLight, p.primary, 0.035f),
        surfaceContainerHigh = lerp(p.bgLight, p.primary, 0.055f), surfaceContainerHighest = lerp(p.bgLight, p.primary, 0.08f),
        outline = lerp(p.bgLight, InkC, 0.22f), outlineVariant = lerp(p.bgLight, InkC, 0.1f), error = Danger,
    )

    fun dark(p: Palette): ColorScheme {
        val onDark = Color(0xFFE6ECE8)
        val tone = lerp(p.primary, Color.White, 0.55f)
        return darkColorScheme(
            primary = tone, onPrimary = p.deep, primaryContainer = p.primary, onPrimaryContainer = lerp(p.primary, Color.White, 0.86f),
            secondary = lerp(p.primary, Color.White, 0.65f), secondaryContainer = lerp(p.bgDark, p.primary, 0.3f), onSecondaryContainer = lerp(p.primary, Color.White, 0.86f),
            tertiary = p.accent,
            background = p.bgDark, onBackground = onDark, surface = p.bgDark, onSurface = onDark,
            surfaceVariant = lerp(p.bgDark, p.primary, 0.16f), onSurfaceVariant = lerp(onDark, p.bgDark, 0.25f),
            surfaceContainerLowest = lerp(p.bgDark, Color.Black, 0.3f), surfaceContainerLow = lerp(p.bgDark, p.primary, 0.06f), surfaceContainer = lerp(p.bgDark, p.primary, 0.1f),
            surfaceContainerHigh = lerp(p.bgDark, p.primary, 0.16f), surfaceContainerHighest = lerp(p.bgDark, p.primary, 0.22f),
            outline = lerp(p.bgDark, onDark, 0.25f), outlineVariant = lerp(p.bgDark, onDark, 0.12f), error = Color(0xFFFF8A75),
        )
    }

    fun extras(p: Palette, dark: Boolean): GhabgaColors {
        val chart = (0 until 6).map { i -> if (dark) lerp(lerp(p.primary, Color.White, 0.65f), p.bgDark, i * 0.13f) else lerp(p.primary, Color.White, i * 0.16f) }
        return if (!dark) GhabgaColors(
            positive = Color(0xFF1F7A4D), negative = InkC, warning = Warning, muted = lerp(InkC, p.bgLight, 0.5f),
            card = Color.White, cardAlt = lerp(p.bgLight, p.primary, 0.06f), hero = p.primary, heroDeep = p.heroEnd ?: p.deep, onHero = Color.White,
            track = lerp(p.bgLight, p.primary, 0.1f), chartSeq = chart, accent = p.accent,
        ) else GhabgaColors(
            positive = Color(0xFF7FD3A2), negative = Color(0xFFE9EFEA), warning = Color(0xFFF0B45A), muted = lerp(Color(0xFFE6ECE8), p.bgDark, 0.42f),
            card = lerp(p.bgDark, p.primary, 0.09f), cardAlt = lerp(p.bgDark, p.primary, 0.14f), hero = p.primary, heroDeep = lerp(p.heroEnd ?: p.deep, Color.Black, 0.1f), onHero = Color.White,
            track = lerp(p.bgDark, p.primary, 0.2f), chartSeq = chart, accent = p.accent,
        )
    }
}
