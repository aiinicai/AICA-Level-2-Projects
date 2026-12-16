package com.ghabga.app

import com.ghabga.app.i18n.L10n
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** Translation files stay aligned with en.txt and keep every {0} placeholder. */
class I18nFilesTest {
    private val dir = listOf(File("src/main/assets/i18n"), File("app/src/main/assets/i18n")).first { it.isDirectory }
    private fun lines(tag: String) = File(dir, "$tag.txt").takeIf { it.exists() }?.readLines(Charsets.UTF_8) ?: emptyList()
    private val ph = Regex("\\{\\d+\\}")

    @Test fun keysAreUnique() {
        val en = lines("en")
        assertTrue(en.isNotEmpty())
        val dupes = en.groupBy { it }.filter { it.value.size > 1 && it.key.isNotBlank() }.keys
        assertTrue("duplicate keys: $dupes", dupes.isEmpty())
    }

    @Test fun everyLanguageIsAlignedAndKeepsPlaceholders() {
        val en = lines("en")
        L10n.languages.filter { it.tag != "en" }.forEach { lang ->
            val tr = lines(lang.tag)
            assertTrue("${lang.tag}.txt has ${tr.size} lines, more than en.txt (${en.size})", tr.size <= en.size)
            tr.forEachIndexed { i, t ->
                if (t.isBlank()) return@forEachIndexed
                assertEquals("${lang.tag}.txt line ${i + 1} placeholders (\"${en[i]}\" → \"$t\")",
                    ph.findAll(en[i]).map { it.value }.sorted().toList(), ph.findAll(t).map { it.value }.sorted().toList())
            }
        }
    }
}
