package com.ghabga.app.i18n

import android.content.res.AssetManager
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import java.util.Locale

/**
 * In-app languages. Text in code stays English and is looked up with [tr]; a missing translation shows the English.
 *
 * Files (assets/i18n): `en.txt` holds every English string, one per line (append-only, so lines never move);
 * `<tag>.txt` holds the translation on the same line number. A blank line = not translated yet.
 * `\n` in a line is a line break. `{0}`, `{1}` … are values filled in at run time and must be kept.
 */
object L10n {
    data class Language(val tag: String, val english: String, val native: String, val rtl: Boolean = false)

    val languages = listOf(
        Language("en", "English", "English"),
        Language("hi", "Hindi", "हिन्दी"),
        Language("mr", "Marathi", "मराठी"),
        Language("bn", "Bengali", "বাংলা"),
        Language("gu", "Gujarati", "ગુજરાતી"),
        Language("ta", "Tamil", "தமிழ்"),
        Language("te", "Telugu", "తెలుగు"),
        Language("kn", "Kannada", "ಕನ್ನಡ"),
        Language("ar", "Arabic", "العربية", rtl = true),
        Language("es", "Spanish", "Español"),
        Language("pt", "Portuguese", "Português"),
        Language("fr", "French", "Français"),
        Language("de", "German", "Deutsch"),
    )

    private class Table(val tag: String, val lines: List<String>)

    private var assets: AssetManager? = null
    private var keys: Map<String, Int> = emptyMap()
    /** Compose state: anything that called [tr] redraws when the language changes. */
    private var table by mutableStateOf(Table("en", emptyList()))

    val current: Language get() = languages.firstOrNull { it.tag == table.tag } ?: languages[0]
    val isRtl: Boolean get() = current.rtl
    val locale: Locale get() = Locale.forLanguageTag(table.tag)

    /** "" = follow the phone; anything unsupported falls back to English. */
    fun resolve(pref: String): String {
        val want = pref.ifBlank { Locale.getDefault().language }.lowercase()
        return languages.firstOrNull { it.tag == want }?.tag ?: "en"
    }

    fun init(assets: AssetManager, pref: String) {
        this.assets = assets
        if (keys.isEmpty()) keys = read("en").withIndex().associate { (i, s) -> s to i }
        apply(pref)
    }

    fun apply(pref: String) {
        val tag = resolve(pref)
        if (tag == table.tag && (tag == "en" || table.lines.isNotEmpty())) return
        table = Table(tag, if (tag == "en") emptyList() else read(tag))
    }

    private fun read(tag: String): List<String> = runCatching {
        assets?.open("i18n/$tag.txt")?.bufferedReader(Charsets.UTF_8)?.use { r -> r.readLines().map { it.replace("\\n", "\n") } }
    }.getOrNull() ?: emptyList()

    fun t(en: String): String {
        val lines = table.lines
        if (lines.isEmpty()) return en
        val i = keys[en] ?: return en
        return lines.getOrNull(i)?.takeIf { it.isNotBlank() } ?: en
    }

    fun t(en: String, vararg args: Any?): String {
        var out = t(en)
        args.forEachIndexed { i, a -> out = out.replace("{$i}", a.toString()) }
        return out
    }
}

/** Translate a fixed English UI string. */
fun tr(en: String): String = L10n.t(en)

/** Count phrase: [one] when count is 1, else [other]; `{0}` is the count, `{1}`… are [args]. */
fun trn(count: Int, one: String, other: String, vararg args: Any?): String = L10n.t(if (count == 1) one else other, count, *args)

/** Translate a string with `{0}`, `{1}` … placeholders, then fill them in. */
fun tr(en: String, vararg args: Any?): String = L10n.t(en, *args)

/** Lower-case a label for use mid-sentence; German keeps its capitalised nouns. */
fun String.lc(): String = if (L10n.locale.language == "de") this else lowercase(L10n.locale)
