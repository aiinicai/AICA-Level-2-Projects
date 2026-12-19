package com.example.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

@Immutable
data class CrewSemanticColors(
  val syncedBg: Color,
  val syncedFg: Color,
  val pendingBg: Color,
  val pendingFg: Color,
  val offlineBg: Color,
  val offlineFg: Color,
  val adminBg: Color,
  val adminFg: Color,
  val supervisorBg: Color,
  val supervisorFg: Color,
  val workerBg: Color,
  val workerFg: Color,
  val urgentBg: Color,
  val urgentFg: Color,
  val cardBorder: Color,
)

private val LightCrewColors = CrewSemanticColors(
  syncedBg = Emerald100,
  syncedFg = Emerald900,
  pendingBg = Amber100,
  pendingFg = Amber900,
  offlineBg = Slate200,
  offlineFg = Slate700,
  adminBg = Violet100,
  adminFg = Violet900,
  supervisorBg = Cobalt100,
  supervisorFg = Cobalt900,
  workerBg = Emerald100,
  workerFg = Emerald900,
  urgentBg = Crimson100,
  urgentFg = Crimson900,
  cardBorder = Slate200,
)

private val DarkCrewColors = CrewSemanticColors(
  syncedBg = Emerald900,
  syncedFg = Emerald100,
  pendingBg = Amber900,
  pendingFg = Amber100,
  offlineBg = Slate800,
  offlineFg = Slate300,
  adminBg = Violet900,
  adminFg = Violet100,
  supervisorBg = Cobalt900,
  supervisorFg = Cobalt100,
  workerBg = Emerald900,
  workerFg = Emerald100,
  urgentBg = Crimson900,
  urgentFg = Crimson100,
  cardBorder = Slate700,
)

val LocalCrewColors = staticCompositionLocalOf { LightCrewColors }

private val DarkColorScheme = darkColorScheme(
  primary = Cobalt500,
  onPrimary = Color.White,
  primaryContainer = Cobalt900,
  onPrimaryContainer = Cobalt100,
  secondary = Amber500,
  onSecondary = Slate950,
  secondaryContainer = Amber900,
  onSecondaryContainer = Amber100,
  tertiary = Emerald500,
  onTertiary = Slate950,
  tertiaryContainer = Emerald900,
  onTertiaryContainer = Emerald100,
  background = Slate950,
  onBackground = Slate100,
  surface = Slate900,
  onSurface = Slate100,
  surfaceVariant = Slate800,
  onSurfaceVariant = Slate300,
  outline = Slate700,
  outlineVariant = Slate800,
  error = Crimson500,
  onError = Color.White,
  errorContainer = Crimson900,
  onErrorContainer = Crimson100,
)

private val LightColorScheme = lightColorScheme(
  primary = Cobalt600,
  onPrimary = Color.White,
  primaryContainer = Cobalt100,
  onPrimaryContainer = Cobalt900,
  secondary = Amber600,
  onSecondary = Color.White,
  secondaryContainer = Amber100,
  onSecondaryContainer = Amber900,
  tertiary = Emerald600,
  onTertiary = Color.White,
  tertiaryContainer = Emerald100,
  onTertiaryContainer = Emerald900,
  background = Alabaster50,
  onBackground = Slate900,
  surface = Color.White,
  onSurface = Slate900,
  surfaceVariant = Slate100,
  onSurfaceVariant = Slate600,
  outline = Slate300,
  outlineVariant = Slate200,
  error = Crimson600,
  onError = Color.White,
  errorContainer = Crimson100,
  onErrorContainer = Crimson900,
)

private val CrewShapes = Shapes(
  extraSmall = RoundedCornerShape(6.dp),
  small = RoundedCornerShape(10.dp),
  medium = RoundedCornerShape(14.dp),
  large = RoundedCornerShape(20.dp),
  extraLarge = RoundedCornerShape(28.dp),
)

@Composable
fun CrewTaskTheme(
  darkTheme: Boolean = isSystemInDarkTheme(),
  content: @Composable () -> Unit,
) {
  val colorScheme = if (darkTheme) DarkColorScheme else LightColorScheme
  val crewColors = if (darkTheme) DarkCrewColors else LightCrewColors

  CompositionLocalProvider(LocalCrewColors provides crewColors) {
    MaterialTheme(
      colorScheme = colorScheme,
      typography = CrewTypography,
      shapes = CrewShapes,
      content = content,
    )
  }
}
