package com.ghabga.app.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ghabga.app.data.Account
import com.ghabga.app.model.AccountType
import com.ghabga.app.sms.Institutions
import com.ghabga.app.ui.icons.IconLibrary

/** Bank / issuer badge in the institution's brand colours, with its short name. Falls back to the account-type icon. */
@Composable
fun BrandBadge(account: Account, size: Dp = 40.dp) {
    val brand = if (account.type == AccountType.CASH) null else Institutions.brand(account.institution)
    if (brand == null) { IconBadge(IconLibrary.account(account.type), MaterialTheme.colorScheme.primary, size); return }
    BrandMark(brand.short, Color(brand.color), Color(brand.onColor), size)
}

@Composable
fun BrandMark(short: String, bg: Color, fg: Color, size: Dp = 40.dp, width: Dp = size) {
    // Sized in dp (ignores the system font scale) so names like "kotak" / "HDFC" never wrap mid-word inside the badge.
    val words = short.split(' ').filter { it.isNotBlank() }
    val lines = if (words.size > 1 && short.length > 6) 2 else 1
    val text = if (lines == 2) words.joinToString("\n") else short
    val longest = (if (lines == 2) words.maxOf { it.length } else short.length).coerceAtLeast(1)
    val inner = width.value - 6f
    val byWidth = inner / (longest * 0.66f)
    val byHeight = size.value * 0.78f / (lines * 1.1f)
    val fsDp = minOf(size.value * 0.36f, byWidth, byHeight)
    val fs = with(LocalDensity.current) { fsDp.dp.toSp() }
    Box(Modifier.size(width, size).clip(RoundedCornerShape(size * 0.28f)).background(bg), contentAlignment = Alignment.Center) {
        Text(text, color = fg, fontSize = fs, fontWeight = FontWeight.Bold, maxLines = lines, softWrap = false,
            overflow = TextOverflow.Clip, textAlign = TextAlign.Center, lineHeight = fs * 1.05f,
            letterSpacing = if (longest >= 5) (-0.2).sp else 0.sp)
    }
}

/** Badge colours for card visuals: brand colour as the card base. */
fun brandColors(institution: String): Pair<Color, Color>? = Institutions.brand(institution)?.let { Color(it.color) to Color(it.onColor) }
