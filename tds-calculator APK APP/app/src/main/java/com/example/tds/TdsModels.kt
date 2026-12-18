package com.example.tds

import java.math.BigDecimal

enum class TdsSectionId(
  val title: String,
  val shortTitle: String,
  val legalReference: String,
  val thresholdPeriodLabel: String,
  val thresholdPeriodType: ThresholdPeriodType,
  val taxApplicationBasis: TaxApplicationBasis,
) {
  CONTRACT_PAYMENT(
    title = "Contract Payment",
    shortTitle = "Contract",
    legalReference = "Section 393(1), Table, Sl. No. 6(i)",
    thresholdPeriodLabel = "Single-Payment or Annual",
    thresholdPeriodType = ThresholdPeriodType.SINGLE_PAYMENT_OR_ANNUAL,
    taxApplicationBasis = TaxApplicationBasis.FULL_AMOUNT,
  ),
  COMMISSION_BROKERAGE(
    title = "Commission/Brokerage",
    shortTitle = "Commission",
    legalReference = "Section 393(1), Table, Sl. No. 1(ii)",
    thresholdPeriodLabel = "Annual",
    thresholdPeriodType = ThresholdPeriodType.ANNUAL,
    taxApplicationBasis = TaxApplicationBasis.FULL_AMOUNT,
  ),
  RENT(
    title = "Rent",
    shortTitle = "Rent",
    legalReference = "Section 393(1), Table, Sl. No. 2(ii)",
    thresholdPeriodLabel = "Monthly",
    thresholdPeriodType = ThresholdPeriodType.MONTHLY,
    taxApplicationBasis = TaxApplicationBasis.FULL_AMOUNT,
  ),
  PROFESSIONAL_TECHNICAL(
    title = "Professional/Technical Services",
    shortTitle = "Prof. / Tech.",
    legalReference = "Section 393(1), Table, Sl. No. 6(iii)",
    thresholdPeriodLabel = "Annual",
    thresholdPeriodType = ThresholdPeriodType.ANNUAL,
    taxApplicationBasis = TaxApplicationBasis.FULL_AMOUNT,
  ),
  CASH_WITHDRAWAL(
    title = "Cash Withdrawal",
    shortTitle = "Cash Withdrawal",
    legalReference = "Section 393(3), Table, Sl. No. 5",
    thresholdPeriodLabel = "Annual (Excess Only)",
    thresholdPeriodType = ThresholdPeriodType.ANNUAL,
    taxApplicationBasis = TaxApplicationBasis.EXCESS_ONLY,
  ),
  PURCHASE_OF_GOODS(
    title = "Purchase of Goods",
    shortTitle = "Goods Purchase",
    legalReference = "Section 393(1), Table, Sl. No. 8(ii)",
    thresholdPeriodLabel = "Annual (Excess Only)",
    thresholdPeriodType = ThresholdPeriodType.ANNUAL,
    taxApplicationBasis = TaxApplicationBasis.EXCESS_ONLY,
  ),
}

enum class ThresholdPeriodType {
  SINGLE_PAYMENT_OR_ANNUAL,
  MONTHLY,
  ANNUAL,
}

enum class TaxApplicationBasis {
  FULL_AMOUNT,
  EXCESS_ONLY,
}

data class TdsRuleVariant(
  val id: String,
  val section: TdsSectionId,
  val subtypeLabel: String,
  val hasSelectableSubtype: Boolean,
  val ratePercent: BigDecimal,
  val rateDisplay: String,
  val thresholdRuleDisplay: String,
  val singlePaymentThreshold: BigDecimal? = null,
  val aggregateThreshold: BigDecimal,
)

data class SimpleDate(val year: Int, val month: Int, val day: Int) {
  init {
    require(month in 1..12) { "Month must be 1..12" }
    require(day in 1..31) { "Day must be 1..31" }
  }

  val isMarch: Boolean
    get() = month == 3

  val isWithinFy2026_27: Boolean
    get() = (year == 2026 && month >= 4) || (year == 2027 && month <= 3)

  fun formatDisplay(): String {
    val monthName = MONTH_SHORT_NAMES[month - 1]
    return "%02d %s %04d".format(day, monthName, year)
  }

  companion object {
    private val MONTH_SHORT_NAMES =
      listOf("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
  }
}

data class DueDateInfo(
  val deductionDate: SimpleDate,
  val dueDate: SimpleDate,
  val ruleExplanation: String,
  val isWithinFy2026_27: Boolean,
)

data class TdsCalculationResult(
  val rule: TdsRuleVariant,
  val paymentAmount: BigDecimal,
  val priorCumulativeAmount: BigDecimal,
  val totalConsideredAmount: BigDecimal,
  val isThresholdCrossed: Boolean,
  val thresholdStatusReason: String,
  val taxableAmount: BigDecimal,
  val tdsAmount: BigDecimal,
  val netPayableAmount: BigDecimal,
  val dueDateInfo: DueDateInfo,
)
