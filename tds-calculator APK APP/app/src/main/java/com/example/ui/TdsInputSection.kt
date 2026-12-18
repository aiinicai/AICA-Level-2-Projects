package com.example.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AccountBalance
import androidx.compose.material.icons.outlined.Apartment
import androidx.compose.material.icons.outlined.CalendarMonth
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Engineering
import androidx.compose.material.icons.outlined.ExpandLess
import androidx.compose.material.icons.outlined.ExpandMore
import androidx.compose.material.icons.outlined.Handshake
import androidx.compose.material.icons.outlined.Inventory2
import androidx.compose.material.icons.outlined.Percent
import androidx.compose.material3.AssistChip
import androidx.compose.material3.AssistChipDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedCard
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.example.tds.IndianCurrencyFormatter
import com.example.tds.SimpleDate
import com.example.tds.TdsCalculatorEngine
import com.example.tds.TdsRuleVariant
import com.example.tds.TdsSectionId
import com.example.tds.TdsUiState
import com.example.tds.ThresholdPeriodType
import com.example.ui.theme.NumericTextStyles
import java.math.BigDecimal

@OptIn(ExperimentalLayoutApi::class, ExperimentalMaterial3Api::class)
@Composable
fun TdsInputSection(
  uiState: TdsUiState,
  onSelectSection: (TdsSectionId) -> Unit,
  onSelectVariant: (TdsRuleVariant) -> Unit,
  onPaymentAmountChange: (String) -> Unit,
  onQuickAmountClick: (String) -> Unit,
  onTogglePriorField: (Boolean) -> Unit,
  onPriorAmountChange: (String) -> Unit,
  onSelectDate: (SimpleDate) -> Unit,
  modifier: Modifier = Modifier,
) {
  val focusManager = LocalFocusManager.current
  var showDatePicker by remember { mutableStateOf(false) }

  Column(
    modifier = modifier.fillMaxWidth(),
    verticalArrangement = Arrangement.spacedBy(16.dp),
  ) {
    // 1. TDS Section Selection Card
    Card(
      shape = RoundedCornerShape(20.dp),
      colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
      border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
      modifier = Modifier.fillMaxWidth(),
    ) {
      Column(
        modifier = Modifier.padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
      ) {
        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically,
        ) {
          Text(
            text = "1. Select TDS Section",
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurface,
          )
          Surface(
            shape = RoundedCornerShape(8.dp),
            color = MaterialTheme.colorScheme.primaryContainer,
          ) {
            Text(
              text = uiState.selectedSection.thresholdPeriodLabel,
              style = MaterialTheme.typography.labelSmall,
              color = MaterialTheme.colorScheme.onPrimaryContainer,
              modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
            )
          }
        }

        val sections = TdsSectionId.entries
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
          for (rowIndex in sections.indices step 2) {
            Row(
              modifier = Modifier.fillMaxWidth(),
              horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
              SectionTile(
                section = sections[rowIndex],
                selected = uiState.selectedSection == sections[rowIndex],
                onClick = { onSelectSection(sections[rowIndex]) },
                modifier = Modifier.weight(1f),
              )
              if (rowIndex + 1 < sections.size) {
                SectionTile(
                  section = sections[rowIndex + 1],
                  selected = uiState.selectedSection == sections[rowIndex + 1],
                  onClick = { onSelectSection(sections[rowIndex + 1]) },
                  modifier = Modifier.weight(1f),
                )
              } else {
                Spacer(modifier = Modifier.weight(1f))
              }
            }
          }
        }

        // 2. Category / Subtype Selector (where applicable)
        Spacer(modifier = Modifier.height(4.dp))
        Text(
          text =
            if (uiState.availableSubtypes.size > 1) {
              "2. Select Category / Subtype"
            } else {
              "2. Applicable Category"
            },
          style = MaterialTheme.typography.titleSmall,
          color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        if (uiState.availableSubtypes.size > 1) {
          Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            uiState.availableSubtypes.forEach { variant ->
              SubtypeRadioCard(
                variant = variant,
                selected = uiState.selectedRule.id == variant.id,
                onClick = { onSelectVariant(variant) },
              )
            }
          }
        } else {
          val onlyRule = uiState.selectedRule
          Surface(
            shape = RoundedCornerShape(12.dp),
            color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.65f),
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
            modifier = Modifier.fillMaxWidth(),
          ) {
            Row(
              modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp),
              horizontalArrangement = Arrangement.SpaceBetween,
              verticalAlignment = Alignment.CenterVertically,
            ) {
              Text(
                text = onlyRule.subtypeLabel,
                style = MaterialTheme.typography.bodyMedium,
                fontWeight = FontWeight.Medium,
                color = MaterialTheme.colorScheme.onSurface,
              )
              Surface(
                shape = RoundedCornerShape(8.dp),
                color = MaterialTheme.colorScheme.primaryContainer,
              ) {
                Text(
                  text = "TDS ${onlyRule.rateDisplay}",
                  style = NumericTextStyles.InlineValue,
                  color = MaterialTheme.colorScheme.onPrimaryContainer,
                  modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                )
              }
            }
          }
        }
      }
    }

    // 3. Payment Amount & Date Card
    Card(
      shape = RoundedCornerShape(20.dp),
      colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
      border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
      modifier = Modifier.fillMaxWidth(),
    ) {
      Column(
        modifier = Modifier.padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
      ) {
        Text(
          text = "3. Payment & Deduction Date",
          style = MaterialTheme.typography.titleMedium,
          color = MaterialTheme.colorScheme.onSurface,
        )

        val parsedAmount = uiState.paymentAmountInput.toBigDecimalOrNull() ?: BigDecimal.ZERO
        val compactScale = IndianCurrencyFormatter.formatCompactWords(parsedAmount)

        OutlinedTextField(
          value = uiState.paymentAmountInput,
          onValueChange = onPaymentAmountChange,
          modifier = Modifier.fillMaxWidth().testTag("payment_amount_input"),
          label = { Text("Payment Amount (₹)") },
          placeholder = { Text("Enter gross amount, e.g. 75000") },
          prefix = {
            Text(
              text = "₹ ",
              style = NumericTextStyles.InputAmount,
              color = MaterialTheme.colorScheme.primary,
            )
          },
          trailingIcon = {
            if (uiState.paymentAmountInput.isNotEmpty()) {
              IconButton(
                onClick = { onPaymentAmountChange("") },
                modifier = Modifier.testTag("clear_amount_button"),
              ) {
                Icon(
                  imageVector = Icons.Outlined.Close,
                  contentDescription = "Clear payment amount",
                )
              }
            }
          },
          textStyle = NumericTextStyles.InputAmount,
          singleLine = true,
          keyboardOptions =
            KeyboardOptions(keyboardType = KeyboardType.Decimal, imeAction = ImeAction.Done),
          keyboardActions = KeyboardActions(onDone = { focusManager.clearFocus() }),
          supportingText = {
            if (compactScale != null) {
              Text(
                text = "= ${IndianCurrencyFormatter.formatCurrency(parsedAmount)} ($compactScale)",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.primary,
              )
            } else {
              Text(
                text = "Threshold: ${uiState.selectedRule.thresholdRuleDisplay}",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
              )
            }
          },
          shape = RoundedCornerShape(14.dp),
          colors =
            OutlinedTextFieldDefaults.colors(
              focusedBorderColor = MaterialTheme.colorScheme.primary,
              unfocusedBorderColor = MaterialTheme.colorScheme.outline,
            ),
        )

        // Section-tailored quick amount presets
        val presets = quickPresetsFor(uiState.selectedSection, uiState.selectedRule)
        FlowRow(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.spacedBy(8.dp),
          verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
          presets.forEach { (label, raw) ->
            AssistChip(
              onClick = { onQuickAmountClick(raw) },
              label = { Text(text = label, style = MaterialTheme.typography.labelMedium) },
              colors =
                AssistChipDefaults.assistChipColors(
                  containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.6f)
                ),
              modifier = Modifier.heightIn(min = 40.dp).testTag("preset_chip_$raw"),
            )
          }
        }

        // Optional prior cumulative payments toggle (useful for annual/monthly thresholds)
        val priorPrompt =
          when (uiState.selectedSection.thresholdPeriodType) {
            ThresholdPeriodType.MONTHLY -> "Add prior rent in same month (optional)"
            ThresholdPeriodType.SINGLE_PAYMENT_OR_ANNUAL ->
              "Add prior contract payments in FY (optional)"
            ThresholdPeriodType.ANNUAL -> "Add prior payments/withdrawals in FY (optional)"
          }

        Row(
          modifier =
            Modifier.fillMaxWidth()
              .clip(RoundedCornerShape(10.dp))
              .clickable { onTogglePriorField(!uiState.showPriorField) }
              .minimumInteractiveComponentSize()
              .padding(horizontal = 4.dp, vertical = 6.dp)
              .testTag("toggle_prior_amount"),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically,
        ) {
          Text(
            text = priorPrompt,
            style = MaterialTheme.typography.bodySmall,
            fontWeight = FontWeight.Medium,
            color = MaterialTheme.colorScheme.primary,
            modifier = Modifier.weight(1f),
          )
          Icon(
            imageVector =
              if (uiState.showPriorField) Icons.Outlined.ExpandLess else Icons.Outlined.ExpandMore,
            contentDescription = if (uiState.showPriorField) "Collapse prior payments" else "Expand prior payments",
            tint = MaterialTheme.colorScheme.primary,
          )
        }

        AnimatedVisibility(
          visible = uiState.showPriorField,
          enter = expandVertically() + fadeIn(),
          exit = shrinkVertically() + fadeOut(),
        ) {
          OutlinedTextField(
            value = uiState.priorAmountInput,
            onValueChange = onPriorAmountChange,
            modifier = Modifier.fillMaxWidth().testTag("prior_amount_input"),
            label = { Text("Prior Cumulative Amount (₹)") },
            placeholder = { Text("0") },
            prefix = { Text("₹ ", style = NumericTextStyles.InlineValue) },
            textStyle = NumericTextStyles.InlineValue,
            singleLine = true,
            keyboardOptions =
              KeyboardOptions(keyboardType = KeyboardType.Decimal, imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { focusManager.clearFocus() }),
            supportingText = {
              Text(
                text = "Used to check whether aggregate crosses the threshold limit.",
                style = MaterialTheme.typography.bodySmall,
              )
            },
            shape = RoundedCornerShape(14.dp),
          )
        }

        // Date of TDS Deduction Selector
        OutlinedCard(
          shape = RoundedCornerShape(14.dp),
          border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
          colors = CardDefaults.outlinedCardColors(containerColor = MaterialTheme.colorScheme.surface),
          modifier =
            Modifier.fillMaxWidth()
              .clip(RoundedCornerShape(14.dp))
              .clickable { showDatePicker = true }
              .minimumInteractiveComponentSize()
              .testTag("deduction_date_picker_field"),
        ) {
          Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 14.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Row(
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
              Icon(
                imageVector = Icons.Outlined.CalendarMonth,
                contentDescription = "Date of TDS Deduction",
                tint = MaterialTheme.colorScheme.primary,
              )
              Column {
                Text(
                  text = "Date of TDS Deduction",
                  style = MaterialTheme.typography.labelSmall,
                  color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Text(
                  text = uiState.deductionDate.formatDisplay(),
                  style = NumericTextStyles.SecondaryAmount,
                  color = MaterialTheme.colorScheme.onSurface,
                )
              }
            }
            Surface(
              shape = RoundedCornerShape(8.dp),
              color = MaterialTheme.colorScheme.primaryContainer,
            ) {
              Text(
                text = "Change",
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onPrimaryContainer,
                modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
              )
            }
          }
        }
      }
    }
  }

  if (showDatePicker) {
    val initialMillis = TdsCalculatorEngine.simpleDateToUtcMillis(uiState.deductionDate)
    val datePickerState = rememberDatePickerState(initialSelectedDateMillis = initialMillis)
    DatePickerDialog(
      onDismissRequest = { showDatePicker = false },
      confirmButton = {
        TextButton(
          onClick = {
            datePickerState.selectedDateMillis?.let { millis ->
              onSelectDate(TdsCalculatorEngine.utcMillisToSimpleDate(millis))
            }
            showDatePicker = false
          },
          modifier = Modifier.testTag("confirm_date_button"),
        ) {
          Text("Select")
        }
      },
      dismissButton = {
        TextButton(onClick = { showDatePicker = false }) { Text("Cancel") }
      },
    ) {
      DatePicker(state = datePickerState)
    }
  }
}

@Composable
private fun SectionTile(
  section: TdsSectionId,
  selected: Boolean,
  onClick: () -> Unit,
  modifier: Modifier = Modifier,
) {
  val containerColor =
    if (selected) MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.72f)
    else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f)
  val borderColor =
    if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant
  val contentColor =
    if (selected) MaterialTheme.colorScheme.onPrimaryContainer else MaterialTheme.colorScheme.onSurface

  Surface(
    shape = RoundedCornerShape(14.dp),
    color = containerColor,
    border = BorderStroke(if (selected) 1.5.dp else 1.dp, borderColor),
    modifier =
      modifier
        .heightIn(min = 68.dp)
        .clip(RoundedCornerShape(14.dp))
        .clickable(role = Role.RadioButton, onClick = onClick)
        .testTag("section_tile_${section.name.lowercase()}"),
  ) {
    Column(
      modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
      verticalArrangement = Arrangement.SpaceBetween,
    ) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
      ) {
        Icon(
          imageVector = iconForSection(section),
          contentDescription = null,
          tint = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
          modifier = Modifier.size(18.dp),
        )
        Text(
          text = rateSummaryForSection(section),
          style = MaterialTheme.typography.labelSmall,
          fontWeight = FontWeight.Bold,
          color = if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
        )
      }
      Spacer(modifier = Modifier.height(6.dp))
      Text(
        text = section.title,
        style = MaterialTheme.typography.labelLarge,
        color = contentColor,
        maxLines = 2,
        overflow = TextOverflow.Ellipsis,
      )
    }
  }
}

@Composable
private fun SubtypeRadioCard(
  variant: TdsRuleVariant,
  selected: Boolean,
  onClick: () -> Unit,
) {
  val bg =
    if (selected) MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.45f)
    else MaterialTheme.colorScheme.surface
  val border =
    if (selected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant

  Surface(
    shape = RoundedCornerShape(12.dp),
    color = bg,
    border = BorderStroke(if (selected) 1.5.dp else 1.dp, border),
    modifier =
      Modifier.fillMaxWidth()
        .heightIn(min = 52.dp)
        .clip(RoundedCornerShape(12.dp))
        .clickable(role = Role.RadioButton, onClick = onClick)
        .testTag("subtype_option_${variant.id}"),
  ) {
    Row(
      modifier = Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 8.dp),
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = Arrangement.SpaceBetween,
    ) {
      Row(
        modifier = Modifier.weight(1f),
        verticalAlignment = Alignment.CenterVertically,
      ) {
        RadioButton(selected = selected, onClick = onClick)
        Spacer(modifier = Modifier.width(4.dp))
        Column {
          Text(
            text = variant.subtypeLabel,
            style = MaterialTheme.typography.bodyMedium,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
            color = MaterialTheme.colorScheme.onSurface,
          )
          Text(
            text = variant.thresholdRuleDisplay,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
          )
        }
      }
      Spacer(modifier = Modifier.width(8.dp))
      Surface(
        shape = RoundedCornerShape(8.dp),
        color =
          if (selected) MaterialTheme.colorScheme.primary
          else MaterialTheme.colorScheme.surfaceVariant,
      ) {
        Text(
          text = variant.rateDisplay,
          style = NumericTextStyles.InlineValue,
          color =
            if (selected) MaterialTheme.colorScheme.onPrimary
            else MaterialTheme.colorScheme.onSurfaceVariant,
          modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
        )
      }
    }
  }
}

private fun iconForSection(section: TdsSectionId): ImageVector =
  when (section) {
    TdsSectionId.CONTRACT_PAYMENT -> Icons.Outlined.Handshake
    TdsSectionId.COMMISSION_BROKERAGE -> Icons.Outlined.Percent
    TdsSectionId.RENT -> Icons.Outlined.Apartment
    TdsSectionId.PROFESSIONAL_TECHNICAL -> Icons.Outlined.Engineering
    TdsSectionId.CASH_WITHDRAWAL -> Icons.Outlined.AccountBalance
    TdsSectionId.PURCHASE_OF_GOODS -> Icons.Outlined.Inventory2
  }

private fun rateSummaryForSection(section: TdsSectionId): String =
  when (section) {
    TdsSectionId.CONTRACT_PAYMENT -> "1% / 2%"
    TdsSectionId.COMMISSION_BROKERAGE -> "2%"
    TdsSectionId.RENT -> "2% / 10%"
    TdsSectionId.PROFESSIONAL_TECHNICAL -> "2% / 10%"
    TdsSectionId.CASH_WITHDRAWAL -> "2%"
    TdsSectionId.PURCHASE_OF_GOODS -> "0.1%"
  }

private fun quickPresetsFor(
  section: TdsSectionId,
  rule: TdsRuleVariant,
): List<Pair<String, String>> =
  when (section) {
    TdsSectionId.CONTRACT_PAYMENT ->
      listOf("₹25,000" to "25000", "₹45,000" to "45000", "₹1,20,000" to "120000")
    TdsSectionId.COMMISSION_BROKERAGE ->
      listOf("₹15,000" to "15000", "₹25,000" to "25000", "₹1,00,000" to "100000")
    TdsSectionId.RENT ->
      listOf("₹40,000" to "40000", "₹60,000" to "60000", "₹1,50,000" to "150000")
    TdsSectionId.PROFESSIONAL_TECHNICAL ->
      listOf("₹35,000" to "35000", "₹75,000" to "75000", "₹2,00,000" to "200000")
    TdsSectionId.CASH_WITHDRAWAL ->
      if (rule.id == "cash_coop_society") {
        listOf("₹2.5 Cr" to "25000000", "₹3.5 Cr" to "35000000", "₹5 Cr" to "50000000")
      } else {
        listOf("₹80 L" to "8000000", "₹1.2 Cr" to "12000000", "₹2 Cr" to "20000000")
      }
    TdsSectionId.PURCHASE_OF_GOODS ->
      listOf("₹40 L" to "4000000", "₹65 L" to "6500000", "₹1 Cr" to "10000000")
  }
