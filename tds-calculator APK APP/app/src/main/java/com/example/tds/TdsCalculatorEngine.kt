package com.example.tds

import java.math.BigDecimal
import java.math.RoundingMode
import java.util.Calendar
import java.util.TimeZone

object TdsCatalog {

  val rules: List<TdsRuleVariant> =
    listOf(
      TdsRuleVariant(
        id = "contract_individual_huf",
        section = TdsSectionId.CONTRACT_PAYMENT,
        subtypeLabel = "Individual/HUF",
        hasSelectableSubtype = true,
        ratePercent = BigDecimal("1"),
        rateDisplay = "1%",
        thresholdRuleDisplay = "₹30,000 per payment or ₹1,00,000 per year",
        singlePaymentThreshold = BigDecimal("30000"),
        aggregateThreshold = BigDecimal("100000"),
      ),
      TdsRuleVariant(
        id = "contract_others",
        section = TdsSectionId.CONTRACT_PAYMENT,
        subtypeLabel = "Others (Company/Firm)",
        hasSelectableSubtype = true,
        ratePercent = BigDecimal("2"),
        rateDisplay = "2%",
        thresholdRuleDisplay = "₹30,000 per payment or ₹1,00,000 per year",
        singlePaymentThreshold = BigDecimal("30000"),
        aggregateThreshold = BigDecimal("100000"),
      ),
      TdsRuleVariant(
        id = "commission_everyone",
        section = TdsSectionId.COMMISSION_BROKERAGE,
        subtypeLabel = "Everyone",
        hasSelectableSubtype = false,
        ratePercent = BigDecimal("2"),
        rateDisplay = "2%",
        thresholdRuleDisplay = "₹20,000 per year",
        aggregateThreshold = BigDecimal("20000"),
      ),
      TdsRuleVariant(
        id = "rent_plant_machinery",
        section = TdsSectionId.RENT,
        subtypeLabel = "Plant & Machinery/Equipment",
        hasSelectableSubtype = true,
        ratePercent = BigDecimal("2"),
        rateDisplay = "2%",
        thresholdRuleDisplay = "₹50,000 per month or part of a month",
        aggregateThreshold = BigDecimal("50000"),
      ),
      TdsRuleVariant(
        id = "rent_land_building",
        section = TdsSectionId.RENT,
        subtypeLabel = "Land/Building/Furniture/Fittings",
        hasSelectableSubtype = true,
        ratePercent = BigDecimal("10"),
        rateDisplay = "10%",
        thresholdRuleDisplay = "₹50,000 per month or part of a month",
        aggregateThreshold = BigDecimal("50000"),
      ),
      TdsRuleVariant(
        id = "prof_technical",
        section = TdsSectionId.PROFESSIONAL_TECHNICAL,
        subtypeLabel = "Technical Services/Call Centre",
        hasSelectableSubtype = true,
        ratePercent = BigDecimal("2"),
        rateDisplay = "2%",
        thresholdRuleDisplay = "₹50,000 per year",
        aggregateThreshold = BigDecimal("50000"),
      ),
      TdsRuleVariant(
        id = "prof_professional",
        section = TdsSectionId.PROFESSIONAL_TECHNICAL,
        subtypeLabel = "Professional Services",
        hasSelectableSubtype = true,
        ratePercent = BigDecimal("10"),
        rateDisplay = "10%",
        thresholdRuleDisplay = "₹50,000 per year",
        aggregateThreshold = BigDecimal("50000"),
      ),
      TdsRuleVariant(
        id = "cash_other_than_coop",
        section = TdsSectionId.CASH_WITHDRAWAL,
        subtypeLabel = "Person other than Co-operative Society",
        hasSelectableSubtype = true,
        ratePercent = BigDecimal("2"),
        rateDisplay = "2%",
        thresholdRuleDisplay = "Above ₹1 Crore",
        aggregateThreshold = BigDecimal("10000000"),
      ),
      TdsRuleVariant(
        id = "cash_coop_society",
        section = TdsSectionId.CASH_WITHDRAWAL,
        subtypeLabel = "Co-operative Society",
        hasSelectableSubtype = true,
        ratePercent = BigDecimal("2"),
        rateDisplay = "2%",
        thresholdRuleDisplay = "Above ₹3 Crore",
        aggregateThreshold = BigDecimal("30000000"),
      ),
      TdsRuleVariant(
        id = "purchase_of_goods",
        section = TdsSectionId.PURCHASE_OF_GOODS,
        subtypeLabel = "All Payees",
        hasSelectableSubtype = false,
        ratePercent = BigDecimal("0.1"),
        rateDisplay = "0.1%",
        thresholdRuleDisplay = "Above ₹50 Lakhs",
        aggregateThreshold = BigDecimal("5000000"),
      ),
    )

  fun variantsForSection(section: TdsSectionId): List<TdsRuleVariant> =
    rules.filter { it.section == section }

  fun defaultVariantForSection(section: TdsSectionId): TdsRuleVariant =
    variantsForSection(section).first()
}

object TdsCalculatorEngine {

  private val HUNDRED = BigDecimal("100")

  fun calculate(
    rule: TdsRuleVariant,
    paymentAmount: BigDecimal,
    priorCumulativeAmount: BigDecimal = BigDecimal.ZERO,
    deductionDate: SimpleDate,
  ): TdsCalculationResult {
    val safePayment = paymentAmount.max(BigDecimal.ZERO)
    val safePrior = priorCumulativeAmount.max(BigDecimal.ZERO)
    val totalConsidered = safePayment + safePrior
    val dueDateInfo = calculateDueDate(deductionDate)

    if (safePayment <= BigDecimal.ZERO) {
      return TdsCalculationResult(
        rule = rule,
        paymentAmount = BigDecimal.ZERO,
        priorCumulativeAmount = safePrior,
        totalConsideredAmount = safePrior,
        isThresholdCrossed = false,
        thresholdStatusReason = "Enter a payment amount greater than ₹0 to evaluate threshold.",
        taxableAmount = BigDecimal.ZERO,
        tdsAmount = BigDecimal.ZERO,
        netPayableAmount = BigDecimal.ZERO,
        dueDateInfo = dueDateInfo,
      )
    }

    val singleLimit = rule.singlePaymentThreshold
    val singleCrossed = singleLimit != null && safePayment > singleLimit
    val aggregateCrossed = totalConsidered > rule.aggregateThreshold
    val isCrossed = singleCrossed || aggregateCrossed

    val reason =
      buildThresholdReason(
        rule = rule,
        safePayment = safePayment,
        totalConsidered = totalConsidered,
        singleCrossed = singleCrossed,
        aggregateCrossed = aggregateCrossed,
      )

    if (!isCrossed) {
      return TdsCalculationResult(
        rule = rule,
        paymentAmount = safePayment,
        priorCumulativeAmount = safePrior,
        totalConsideredAmount = totalConsidered,
        isThresholdCrossed = false,
        thresholdStatusReason = reason,
        taxableAmount = BigDecimal.ZERO,
        tdsAmount = BigDecimal.ZERO,
        netPayableAmount = safePayment,
        dueDateInfo = dueDateInfo,
      )
    }

    val taxableAmount =
      when (rule.section.taxApplicationBasis) {
        TaxApplicationBasis.FULL_AMOUNT -> safePayment
        TaxApplicationBasis.EXCESS_ONLY -> {
          if (safePrior >= rule.aggregateThreshold) {
            safePayment
          } else {
            (totalConsidered - rule.aggregateThreshold).max(BigDecimal.ZERO)
          }
        }
      }

    val tdsAmount =
      taxableAmount
        .multiply(rule.ratePercent)
        .divide(HUNDRED, 2, RoundingMode.HALF_UP)
        .stripTrailingZerosIfWhole()

    val netPayable = (safePayment - tdsAmount).max(BigDecimal.ZERO)

    return TdsCalculationResult(
      rule = rule,
      paymentAmount = safePayment,
      priorCumulativeAmount = safePrior,
      totalConsideredAmount = totalConsidered,
      isThresholdCrossed = true,
      thresholdStatusReason = reason,
      taxableAmount = taxableAmount,
      tdsAmount = tdsAmount,
      netPayableAmount = netPayable,
      dueDateInfo = dueDateInfo,
    )
  }

  private fun buildThresholdReason(
    rule: TdsRuleVariant,
    safePayment: BigDecimal,
    totalConsidered: BigDecimal,
    singleCrossed: Boolean,
    aggregateCrossed: Boolean,
  ): String {
    val aggLimitStr = IndianCurrencyFormatter.formatCurrency(rule.aggregateThreshold)
    return when (rule.section.thresholdPeriodType) {
      ThresholdPeriodType.SINGLE_PAYMENT_OR_ANNUAL -> {
        val singleStr =
          IndianCurrencyFormatter.formatCurrency(rule.singlePaymentThreshold ?: BigDecimal.ZERO)
        when {
          singleCrossed && aggregateCrossed ->
            "Exceeds both $singleStr single-payment and $aggLimitStr annual limits."
          singleCrossed ->
            "Single payment (${IndianCurrencyFormatter.formatCurrency(safePayment)}) exceeds $singleStr."
          aggregateCrossed ->
            "Annual aggregate (${IndianCurrencyFormatter.formatCurrency(totalConsidered)}) exceeds $aggLimitStr."
          else ->
            "Neither $singleStr single-payment nor $aggLimitStr annual limit is crossed."
        }
      }
      ThresholdPeriodType.MONTHLY -> {
        if (aggregateCrossed) {
          "Monthly rent (${IndianCurrencyFormatter.formatCurrency(totalConsidered)}) exceeds $aggLimitStr per month."
        } else {
          "Monthly rent (${IndianCurrencyFormatter.formatCurrency(totalConsidered)}) does not exceed $aggLimitStr."
        }
      }
      ThresholdPeriodType.ANNUAL -> {
        val prefix =
          if (rule.section.taxApplicationBasis == TaxApplicationBasis.EXCESS_ONLY) {
            "Annual total"
          } else {
            "Annual aggregate"
          }
        if (aggregateCrossed) {
          if (rule.section.taxApplicationBasis == TaxApplicationBasis.EXCESS_ONLY) {
            "$prefix (${IndianCurrencyFormatter.formatCurrency(totalConsidered)}) exceeds $aggLimitStr; TDS applies only on excess."
          } else {
            "$prefix (${IndianCurrencyFormatter.formatCurrency(totalConsidered)}) exceeds $aggLimitStr."
          }
        } else {
          "$prefix (${IndianCurrencyFormatter.formatCurrency(totalConsidered)}) does not exceed $aggLimitStr."
        }
      }
    }
  }

  fun calculateDueDate(deductionDate: SimpleDate): DueDateInfo {
    val dueDate =
      if (deductionDate.isMarch) {
        SimpleDate(year = deductionDate.year, month = 4, day = 30)
      } else {
        if (deductionDate.month == 12) {
          SimpleDate(year = deductionDate.year + 1, month = 1, day = 7)
        } else {
          SimpleDate(year = deductionDate.year, month = deductionDate.month + 1, day = 7)
        }
      }

    val ruleExplanation =
      if (deductionDate.isMarch) {
        "March deduction: Deposit due on 30th April"
      } else {
        "April–February deduction: Deposit due on 7th of next month"
      }

    return DueDateInfo(
      deductionDate = deductionDate,
      dueDate = dueDate,
      ruleExplanation = ruleExplanation,
      isWithinFy2026_27 = deductionDate.isWithinFy2026_27,
    )
  }

  fun todaySimpleDate(): SimpleDate {
    val cal = Calendar.getInstance()
    return SimpleDate(
      year = cal.get(Calendar.YEAR),
      month = cal.get(Calendar.MONTH) + 1,
      day = cal.get(Calendar.DAY_OF_MONTH),
    )
  }

  fun simpleDateToUtcMillis(date: SimpleDate): Long {
    val cal = Calendar.getInstance(TimeZone.getTimeZone("UTC"))
    cal.clear()
    cal.set(date.year, date.month - 1, date.day, 0, 0, 0)
    return cal.timeInMillis
  }

  fun utcMillisToSimpleDate(millis: Long): SimpleDate {
    val cal = Calendar.getInstance(TimeZone.getTimeZone("UTC"))
    cal.timeInMillis = millis
    return SimpleDate(
      year = cal.get(Calendar.YEAR),
      month = cal.get(Calendar.MONTH) + 1,
      day = cal.get(Calendar.DAY_OF_MONTH),
    )
  }

  private fun BigDecimal.stripTrailingZerosIfWhole(): BigDecimal {
    val stripped = this.stripTrailingZeros()
    return if (stripped.scale() < 0) stripped.setScale(0) else stripped
  }
}
