package com.ghabga.app.ui.screens

import com.ghabga.app.i18n.tr
import android.os.Build
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Animation
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material.icons.rounded.Payments
import androidx.compose.material.icons.rounded.Restaurant
import androidx.compose.material.icons.rounded.ShoppingBag
import androidx.compose.material.icons.rounded.Wallpaper
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.navigation.NavHostController
import com.ghabga.app.data.ThemeMode
import com.ghabga.app.ui.AppViewModel
import com.ghabga.app.ui.components.ChipRow
import com.ghabga.app.ui.components.GCard
import com.ghabga.app.ui.components.SectionHeader
import com.ghabga.app.ui.components.SettingRow
import com.ghabga.app.ui.components.TopBar
import com.ghabga.app.ui.components.appear
import com.ghabga.app.ui.components.bouncyClick
import com.ghabga.app.ui.components.popIn
import com.ghabga.app.ui.theme.DarkScheme
import com.ghabga.app.ui.theme.G
import com.ghabga.app.ui.theme.GhabgaColors
import com.ghabga.app.ui.theme.LightScheme
import com.ghabga.app.ui.theme.LocalGhabga
import com.ghabga.app.ui.theme.Palette
import com.ghabga.app.ui.theme.Palettes

@Suppress("UNUSED_PARAMETER")
private fun previewColors(p: Palette, dark: Boolean, current: GhabgaColors): Pair<ColorScheme, GhabgaColors> =
    if (p.id == "forest") (if (dark) DarkScheme else LightScheme) to Palettes.extras(p, dark)
    else (if (dark) Palettes.dark(p) else Palettes.light(p)) to Palettes.extras(p, dark)

@Composable
fun ThemeScreen(vm: AppViewModel, nav: NavHostController) {
    val s by vm.settings.collectAsState()
    val sysDark = androidx.compose.foundation.isSystemInDarkTheme()
    val dark = when (s.themeMode) { ThemeMode.SYSTEM -> sysDark; ThemeMode.LIGHT -> false; ThemeMode.DARK -> true }
    val current = G.colors

    Column(Modifier.fillMaxSize()) {
        TopBar(tr("Themes & colours"), onBack = { nav.popBackStack() })
        LazyColumn(contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 40.dp)) {
            item {
                // Live preview of the chosen palette — swaps with a spring when you pick another.
                Box(Modifier.fillMaxWidth().padding(vertical = 8.dp), contentAlignment = Alignment.Center) {
                    AnimatedContent(
                        Triple(s.palette, dark, s.dynamicColor),
                        transitionSpec = {
                            (scaleIn(spring(dampingRatio = 0.6f, stiffness = Spring.StiffnessLow), initialScale = 0.85f) + fadeIn(tween(250))) togetherWith
                                (scaleOut(tween(200), targetScale = 1.08f) + fadeOut(tween(200)))
                        },
                        label = "preview",
                    ) { (id, d, dyn) ->
                        if (dyn) PhonePreview(MaterialTheme.colorScheme, G.colors)
                        else {
                            val (sc, ex) = previewColors(Palettes.byId(id), d, current)
                            PhonePreview(sc, ex)
                        }
                    }
                }
            }
            item {
                SectionHeader(tr("Mode"))
                ChipRow(listOf(tr("System"), tr("Light"), tr("Dark")), s.themeMode.ordinal, { i -> vm.updateSettings { it.copy(themeMode = ThemeMode.entries[i]) } })
            }
            item { SectionHeader(tr("Colour theme")) }
            Palettes.all.chunked(2).forEachIndexed { row, pair ->
                item(key = "row$row") {
                    Row(Modifier.fillMaxWidth().padding(bottom = 10.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        pair.forEachIndexed { j, p ->
                            PaletteCard(p, dark, selected = !s.dynamicColor && s.palette == p.id, index = row * 2 + j, modifier = Modifier.weight(1f)) {
                                vm.updateSettings { it.copy(palette = p.id, dynamicColor = false) }
                            }
                        }
                        if (pair.size == 1) Spacer(Modifier.weight(1f))
                    }
                }
            }
            item {
                SectionHeader(tr("More"))
                GCard(padding = PaddingValues(4.dp)) {
                    if (Build.VERSION.SDK_INT >= 31) SettingRow(Icons.Rounded.Wallpaper, tr("Match my wallpaper"), tr("Material You colours from your home screen"),
                        trailing = { Switch(s.dynamicColor, { v -> vm.updateSettings { it.copy(dynamicColor = v) } }) }, onClick = { vm.updateSettings { it.copy(dynamicColor = !it.dynamicColor) } })
                    SettingRow(Icons.Rounded.Animation, tr("Reduce motion"), tr("Fewer animations and quicker transitions"),
                        trailing = { Switch(s.reduceMotion, { v -> vm.updateSettings { it.copy(reduceMotion = v) } }) }, onClick = { vm.updateSettings { it.copy(reduceMotion = !it.reduceMotion) } })
                }
            }
        }
    }
}

@Composable
private fun PaletteCard(p: Palette, dark: Boolean, selected: Boolean, index: Int, modifier: Modifier, onClick: () -> Unit) {
    val (sc, ex) = previewColors(p, dark, G.colors)
    val border by animateColorAsState(if (selected) MaterialTheme.colorScheme.primary else Color.Transparent, label = "b")
    val width by animateDpAsState(if (selected) 2.5.dp else 0.dp, label = "w")
    val lift by animateFloatAsState(if (selected) 1.03f else 1f, spring(dampingRatio = 0.5f), label = "lift")
    Column(
        modifier.appear(index).graphicsLayer { scaleX = lift; scaleY = lift }.clip(RoundedCornerShape(20.dp)).border(width, border, RoundedCornerShape(20.dp))
            .background(sc.background).bouncyClick(onClick = onClick).padding(10.dp),
    ) {
        Box(Modifier.fillMaxWidth().height(64.dp).clip(RoundedCornerShape(14.dp)).background(Brush.linearGradient(listOf(ex.hero, ex.heroDeep)))) {
            Text(com.ghabga.app.model.Money.format(48_279_00, decimals = false), color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 16.sp, modifier = Modifier.padding(10.dp))
            Box(Modifier.align(Alignment.BottomEnd).padding(8.dp).size(18.dp).clip(CircleShape).background(ex.accent))
            if (selected) Box(Modifier.align(Alignment.TopEnd).padding(6.dp).size(22.dp).clip(CircleShape).background(Color.White), contentAlignment = Alignment.Center) {
                Icon(Icons.Rounded.Check, tr("Selected"), Modifier.size(16.dp).popIn(), tint = ex.hero)
            }
        }
        Row(Modifier.padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            ex.chartSeq.take(4).forEach { c -> Box(Modifier.size(12.dp).clip(CircleShape).background(c)) }
        }
        Text(p.name, style = MaterialTheme.typography.titleSmall, color = sc.onBackground, modifier = Modifier.padding(top = 6.dp))
        Text(p.mood, style = MaterialTheme.typography.labelSmall, color = sc.onSurfaceVariant, maxLines = 1)
    }
}

/** A tiny, faithful mock of the Home screen in the given colours. */
@Composable
private fun PhonePreview(scheme: ColorScheme, extra: GhabgaColors) {
    MaterialTheme(colorScheme = scheme, typography = MaterialTheme.typography, shapes = MaterialTheme.shapes) {
        CompositionLocalProvider(LocalGhabga provides extra) {
            Box(
                Modifier.width(220.dp).height(380.dp).clip(RoundedCornerShape(32.dp)).border(6.dp, Color(0xFF1B1F1D), RoundedCornerShape(32.dp))
                    .background(scheme.background).padding(14.dp),
            ) {
                Column {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.size(26.dp).clip(CircleShape).background(scheme.primary))
                        Spacer(Modifier.width(8.dp))
                        Column {
                            Text(tr("Good evening"), fontSize = 8.sp, color = extra.muted)
                            Text(tr("Arjun"), fontSize = 11.sp, fontWeight = FontWeight.SemiBold, color = scheme.onBackground)
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(Brush.linearGradient(listOf(extra.hero, extra.heroDeep))).padding(12.dp)) {
                        Text(tr("Net balance"), fontSize = 8.sp, color = Color.White.copy(alpha = 0.8f))
                        Text(com.ghabga.app.model.Money.format(4_48_279_00, decimals = false), fontSize = 20.sp, fontWeight = FontWeight.Bold, color = Color.White)
                        Spacer(Modifier.height(6.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            listOf(tr("In ") + com.ghabga.app.model.Money.compact(1_40_000_00), tr("Out ") + com.ghabga.app.model.Money.compact(45_000_00)).forEach {
                                Text(it, fontSize = 8.sp, color = Color.White, modifier = Modifier.clip(RoundedCornerShape(8.dp)).background(Color.White.copy(alpha = 0.12f)).padding(horizontal = 8.dp, vertical = 4.dp))
                            }
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        listOf(Icons.Rounded.Payments, Icons.Rounded.Restaurant, Icons.Rounded.ShoppingBag, Icons.Rounded.Home).forEach { ic ->
                            Box(Modifier.size(34.dp).clip(CircleShape).background(scheme.surfaceContainerLowest), contentAlignment = Alignment.Center) {
                                Icon(ic, null, Modifier.size(16.dp), tint = scheme.primary)
                            }
                        }
                    }
                    Spacer(Modifier.height(10.dp))
                    listOf(Triple(tr("Swiggy"), tr("Food"), "- " + com.ghabga.app.model.Money.format(452_00, decimals = false)), Triple(tr("Salary"), tr("Income"), "+ " + com.ghabga.app.model.Money.format(85_000_00, decimals = false)), Triple(tr("Croma"), tr("Electronics"), "- " + com.ghabga.app.model.Money.format(38_990_00, decimals = false))).forEachIndexed { i, (m, c, a) ->
                        Row(Modifier.fillMaxWidth().padding(vertical = 4.dp).clip(RoundedCornerShape(10.dp)).background(extra.card).padding(6.dp), verticalAlignment = Alignment.CenterVertically) {
                            Box(Modifier.size(20.dp).clip(RoundedCornerShape(6.dp)).background(extra.chartSeq[i].copy(alpha = 0.35f)))
                            Spacer(Modifier.width(6.dp))
                            Column(Modifier.weight(1f)) {
                                Text(m, fontSize = 9.sp, fontWeight = FontWeight.SemiBold, color = scheme.onSurface)
                                Text(c, fontSize = 7.sp, color = extra.muted)
                            }
                            Text(a, fontSize = 9.sp, color = if (a.startsWith("+")) extra.positive else scheme.onSurface)
                        }
                    }
                }
                Row(Modifier.align(Alignment.BottomCenter).fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Row(Modifier.weight(1f).height(32.dp).clip(CircleShape).background(scheme.surfaceContainerLowest).padding(4.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                        Box(Modifier.width(52.dp).height(24.dp).clip(CircleShape).background(scheme.primaryContainer))
                        repeat(3) { Box(Modifier.padding(top = 6.dp).size(12.dp).clip(CircleShape).background(extra.muted.copy(alpha = 0.4f))) }
                    }
                    Spacer(Modifier.width(6.dp))
                    Box(Modifier.size(32.dp).clip(CircleShape).background(scheme.primary))
                }
            }
        }
    }
}
