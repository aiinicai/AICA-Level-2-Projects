package com.example.tds

import java.math.BigDecimal
import java.math.RoundingMode

object IndianCurrencyFormatter {

  fun formatCurrency(amount: BigDecimal): String {
    val isNegative = amount < BigDecimal.ZERO
    val absAmount = amount.abs().setScale(2, RoundingMode.HALF_UP)
    val plain = absAmount.toPlainString()
    val dotIndex = plain.indexOf('.')
    val integerPart = if (dotIndex >= 0) plain.substring(0, dotIndex) else plain
    val fractionPart = if (dotIndex >= 0) plain.substring(dotIndex + 1) else "00"

    val groupedInteger = groupIndianDigits(integerPart)
    val formattedFraction =
      if (fractionPart == "00") {
        ""
      } else {
        ".$fractionPart"
      }
    val prefix = if (isNegative) "-₹" else "₹"
    return "$prefix$groupedInteger$formattedFraction"
  }

  fun formatCompactWords(amount: BigDecimal): String? {
    if (amount < BigDecimal("1000")) return null
    val crore = BigDecimal("10000000")
    val lakh = BigDecimal("100000")
    val thousand = BigDecimal("1000")

    return when {
      amount >= crore -> {
        val v = amount.divide(crore, 2, RoundingMode.HALF_UP).stripTrailingZeros().toPlainString()
        "$v Crore"
      }
      amount >= lakh -> {
        val v = amount.divide(lakh, 2, RoundingMode.HALF_UP).stripTrailingZeros().toPlainString()
        "$v Lakhs"
      }
      else -> {
        val v = amount.divide(thousand, 2, RoundingMode.HALF_UP).stripTrailingZeros().toPlainString()
        "$v Thousand"
      }
    }
  }

  private fun groupIndianDigits(digits: String): String {
    if (digits.length <= 3) return digits
    val lastThree = digits.takeLast(3)
    val remaining = digits.dropLast(3)
    val sb = StringBuilder()
    var count = 0
    for (i in remaining.length - 1 downTo 0) {
      sb.append(remaining[i])
      count++
      if (count % 2 == 0 && i != 0) {
        sb.append(',')
      }
    }
    return sb.reverse().toString() + "," + lastThree
  }
}
