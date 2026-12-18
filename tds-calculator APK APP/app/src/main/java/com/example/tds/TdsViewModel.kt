package com.example.tds

import androidx.lifecycle.ViewModel
import java.math.BigDecimal
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

data class TdsUiState(
  val selectedSection: TdsSectionId = TdsSectionId.CONTRACT_PAYMENT,
  val selectedRule: TdsRuleVariant = TdsCatalog.defaultVariantForSection(TdsSectionId.CONTRACT_PAYMENT),
  val availableSubtypes: List<TdsRuleVariant> =
    TdsCatalog.variantsForSection(TdsSectionId.CONTRACT_PAYMENT),
  val paymentAmountInput: String = "",
  val priorAmountInput: String = "",
  val showPriorField: Boolean = false,
  val deductionDate: SimpleDate = defaultFyDate(),
  val result: TdsCalculationResult =
    TdsCalculatorEngine.calculate(
      rule = TdsCatalog.defaultVariantForSection(TdsSectionId.CONTRACT_PAYMENT),
      paymentAmount = BigDecimal.ZERO,
      priorCumulativeAmount = BigDecimal.ZERO,
      deductionDate = defaultFyDate(),
    ),
) {
  companion object {
    private fun defaultFyDate(): SimpleDate {
      val today = TdsCalculatorEngine.todaySimpleDate()
      return if (today.isWithinFy2026_27) today else SimpleDate(2026, 12, 8)
    }
  }
}

class TdsViewModel : ViewModel() {

  private val _uiState = MutableStateFlow(TdsUiState())
  val uiState: StateFlow<TdsUiState> = _uiState.asStateFlow()

  fun selectSection(section: TdsSectionId) {
    val variants = TdsCatalog.variantsForSection(section)
    val defaultRule = variants.first()
    _uiState.update { state ->
      val updated =
        state.copy(
          selectedSection = section,
          availableSubtypes = variants,
          selectedRule = defaultRule,
        )
      recompute(updated)
    }
  }

  fun selectRuleVariant(rule: TdsRuleVariant) {
    val variants = TdsCatalog.variantsForSection(rule.section)
    _uiState.update { state ->
      val updated =
        state.copy(
          selectedSection = rule.section,
          availableSubtypes = variants,
          selectedRule = rule,
        )
      recompute(updated)
    }
  }

  fun updatePaymentAmount(rawInput: String) {
    val sanitized = sanitizeDecimalInput(rawInput) ?: return
    _uiState.update { state ->
      val updated = state.copy(paymentAmountInput = sanitized)
      recompute(updated)
    }
  }

  fun setQuickAmount(amount: String) {
    _uiState.update { state ->
      val updated = state.copy(paymentAmountInput = amount)
      recompute(updated)
    }
  }

  fun togglePriorField(expanded: Boolean) {
    _uiState.update { state ->
      val updated =
        if (!expanded) {
          state.copy(showPriorField = false, priorAmountInput = "")
        } else {
          state.copy(showPriorField = true)
        }
      recompute(updated)
    }
  }

  fun updatePriorAmount(rawInput: String) {
    val sanitized = sanitizeDecimalInput(rawInput) ?: return
    _uiState.update { state ->
      val updated = state.copy(priorAmountInput = sanitized)
      recompute(updated)
    }
  }

  fun selectDeductionDate(date: SimpleDate) {
    _uiState.update { state ->
      val updated = state.copy(deductionDate = date)
      recompute(updated)
    }
  }

  fun clearInputs() {
    _uiState.update { state ->
      val updated =
        state.copy(
          paymentAmountInput = "",
          priorAmountInput = "",
          showPriorField = false,
        )
      recompute(updated)
    }
  }

  private fun recompute(state: TdsUiState): TdsUiState {
    val payment = parseAmount(state.paymentAmountInput)
    val prior = if (state.showPriorField) parseAmount(state.priorAmountInput) else BigDecimal.ZERO
    val calcResult =
      TdsCalculatorEngine.calculate(
        rule = state.selectedRule,
        paymentAmount = payment,
        priorCumulativeAmount = prior,
        deductionDate = state.deductionDate,
      )
    return state.copy(result = calcResult)
  }

  private fun parseAmount(text: String): BigDecimal {
    if (text.isBlank()) return BigDecimal.ZERO
    return text.toBigDecimalOrNull() ?: BigDecimal.ZERO
  }

  private fun sanitizeDecimalInput(input: String): String? {
    if (input.isEmpty()) return ""
    val filtered = input.filter { it.isDigit() || it == '.' }
    if (filtered.count { it == '.' } > 1) return null
    val dotIdx = filtered.indexOf('.')
    if (dotIdx >= 0 && filtered.length - dotIdx - 1 > 2) return null
    if (filtered.length > 13) return null
    return filtered
  }
}
