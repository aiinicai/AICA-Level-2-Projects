package com.ghabga.app.sms

/** Pulls the employer's name out of a salary credit SMS. */
object SalaryDetector {
    private val I = RegexOption.IGNORE_CASE
    private val patterns = listOf(
        // "NEFT Cr-CITI0000001-ACME TECHNOLOGIES PVT LTD-SALARY"
        Regex("(?:NEFT|IMPS|RTGS|ACH|NACH)[\\s:-]*(?:CR)?[-/: ]+(?:[A-Z]{4}0[A-Z0-9]{6}[-/: ]+)?([A-Z][A-Z0-9&.,' ]{2,60}?)[-/: ]+(?:SAL\\b|SALARY|PAYROLL)", I),
        // "Salary for Nov from ACME LTD" / "salary credited by ACME"
        Regex("salary\\s+(?:for\\s+\\w+\\s+)?(?:credited\\s+)?(?:from|by)\\s+([A-Z][A-Za-z0-9&.' ]{2,50}?)(?=[.,;]|\\s+(?:on|to|in|ref|avl)\\b|$)", I),
        // "by ACME LTD - Salary"
        Regex("(?:from|by)\\s+([A-Z][A-Za-z0-9&.' ]{2,50}?)\\s*[-/]?\\s*(?:salary|sal\\b|payroll)", I),
    )
    private val noise = Regex("\\b(salary|sal|payroll|neft|imps|rtgs|cr|credit|your|a/c|account)\\b", I)

    fun employer(body: String, merchant: String?): String? {
        for (rx in patterns) {
            val name = rx.find(body)?.groupValues?.get(1)?.let(::clean)
            if (!name.isNullOrBlank()) return name
        }
        return merchant?.let(::clean)?.takeIf { it.isNotBlank() && it.any(Char::isLetter) }
    }

    private fun clean(s: String): String {
        val t = s.replace(noise, " ").replace(Regex("[^A-Za-z0-9&.' ]"), " ").replace(Regex("\\s+"), " ").trim().trim('.', '-')
        // Drop legal suffixes so the name reads naturally ("Acme Technologies", not "Acme Technologies Pvt Ltd").
        val short = t.replace(Regex("\\s+(?:pvt\\.?|private|ltd\\.?|limited|llp|inc\\.?|llc|corp\\.?|co\\.?)(?=\\s|$)", RegexOption.IGNORE_CASE), "").trim()
        if (short.length < 3) return ""
        return short.lowercase().split(' ').joinToString(" ") { w -> if (w.length <= 3 && w.all { it.isLetter() } && w in setOf("ibm", "tcs", "hcl", "ltts", "lic", "sbi")) w.uppercase() else w.replaceFirstChar { it.uppercase() } }
    }
}
