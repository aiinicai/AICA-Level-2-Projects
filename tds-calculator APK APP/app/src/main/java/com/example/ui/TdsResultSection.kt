package com.example.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Balance
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.EventAvailable
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.ReceiptLong
import androidx.compose.material.icons.outlined.Rule
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.example.R
import com.example.tds.IndianCurrencyFormatter
import com.example.tds.TaxApplicationBasis
import com.example.tds.TdsCalculationResult
import com.example.ui.theme.NumericTextStyles
import com.example.ui.theme.StatusCrossedAmber
import com.example.ui.theme.StatusCrossedAmberContainer
import com.example.ui.theme.StatusSafeGreen
import com.example.ui.theme.StatusSafeGreenContainer
import java.math.BigDecimal

@Composable
fun TdsResultSection(
  result: TdsCalculationResult,
  modifier: Modifier = Modifier,
) {
  val hasAmount = result.paymentAmount > BigDecimal.ZERO

  Column(
    modifier = modifier.fillMaxWidth(),
    verticalArrangement = Arrangement.spacedBy(16.dp),
  ) {
    // 1. Primary TDS Result Hero Card
    Card(
      shape = RoundedCornerShape(20.dp),
      colors =
        CardDefaults.cardColors(
          containerColor = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.36f)
        ),
      border = BorderStroke(1.5.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.45f)),
      modifier = Modifier.fillMaxWidth().testTag("result_hero_card"),
    ) {
      Column(
        modifier = Modifier.padding(18.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
      ) {
        // Threshold status pill
        ThresholdStatusBadge(
          hasAmount = hasAmount,
          isCrossed = result.isThresholdCrossed,
        )

        // Key metrics: TDS Deducted + Net Payable
        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
          Surface(
            shape = RoundedCornerShape(14.dp),
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
            modifier = Modifier.weight(1f),
          ) {
            Column(modifier = Modifier.padding(14.dp)) {
              Text(
                text = "TDS to Deduct",
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
              )
              Spacer(modifier = Modifier.height(6.dp))
              Text(
                text = IndianCurrencyFormatter.formatCurrency(result.tdsAmount),
                style = NumericTextStyles.HeroAmount,
                color =
                  if (result.isThresholdCrossed) MaterialTheme.colorScheme.primary
                  else MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.testTag("tds_amount_value"),
              )
              Spacer(modifier = Modifier.height(4.dp))
              Text(
                text =
                  if (result.isThresholdCrossed) "Rate: ${result.rule.rateDisplay}"
                  else "Rate: ${result.rule.rateDisplay} (Not triggered)",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.testTag("tds_rate_value"),
              )
            }
          }

          Surface(
            shape = RoundedCornerShape(14.dp),
            color = MaterialTheme.colorScheme.surface,
            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
            modifier = Modifier.weight(1f),
          ) {
            Column(modifier = Modifier.padding(14.dp)) {
              Text(
                text = "Net Payable",
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
              )
              Spacer(modifier = Modifier.height(6.dp))
              Text(
                text = IndianCurrencyFormatter.formatCurrency(result.netPayableAmount),
                style = NumericTextStyles.HeroAmount,
                color = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.testTag("net_payable_value"),
              )
              Spacer(modifier = Modifier.height(4.dp))
              Text(
                text = "After TDS deduction",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
              )
            }
          }
        }

        // Calculation breakdown
        Surface(
          shape = RoundedCornerShape(12.dp),
          color = MaterialTheme.colorScheme.surface.copy(alpha = 0.9f),
          border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
          modifier = Modifier.fillMaxWidth(),
        ) {
          Column(
            modifier = Modifier.padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
          ) {
            BreakdownRow(
              label = "Gross Payment Amount",
              value = IndianCurrencyFormatter.formatCurrency(result.paymentAmount),
            )
            if (result.priorCumulativeAmount > BigDecimal.ZERO) {
              BreakdownRow(
                label = "Prior Cumulative Amount",
                value = IndianCurrencyFormatter.formatCurrency(result.priorCumulativeAmount),
              )
              BreakdownRow(
                label = "Total Considered",
                value = IndianCurrencyFormatter.formatCurrency(result.totalConsideredAmount),
              )
            }
            if (
              result.isThresholdCrossed &&
                result.rule.section.taxApplicationBasis == TaxApplicationBasis.EXCESS_ONLY
            ) {
              BreakdownRow(
                label = "Exempt Threshold Limit",
                value = IndianCurrencyFormatter.formatCurrency(result.rule.aggregateThreshold),
              )
              BreakdownRow(
                label = "Taxable Excess Amount",
                value = IndianCurrencyFormatter.formatCurrency(result.taxableAmount),
                emphasize = true,
              )
            }
            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
            BreakdownRow(
              label =
                if (result.isThresholdCrossed) {
                  "TDS @ ${result.rule.rateDisplay} on ${IndianCurrencyFormatter.formatCurrency(result.taxableAmount)}"
                } else {
                  "Applicable TDS Rate (${result.rule.rateDisplay})"
                },
              value = IndianCurrencyFormatter.formatCurrency(result.tdsAmount),
              emphasize = true,
            )
          }
        }
      }
    }

    // 2. Threshold Rule & Legal Reference Card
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
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
          Icon(
            imageVector = Icons.Outlined.Balance,
            contentDescription = null,
            tint = MaterialTheme.colorScheme.primary,
            modifier = Modifier.size(20.dp),
          )
          Text(
            text = "Legal Reference & Threshold Rule",
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurface,
          )
        }

        InfoLine(
          label = "Income Tax Act, 2025",
          value = result.rule.section.legalReference,
          testTag = "legal_reference_value",
        )
        InfoLine(
          label = "Section & Category",
          value = "${result.rule.section.title} — ${result.rule.subtypeLabel}",
        )
        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically,
        ) {
          Column(modifier = Modifier.weight(1f)) {
            Text(
              text = "Threshold Limit",
              style = MaterialTheme.typography.labelSmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(modifier = Modifier.height(2.dp))
            Text(
              text = result.rule.thresholdRuleDisplay,
              style = MaterialTheme.typography.bodyMedium,
              fontWeight = FontWeight.SemiBold,
              color = MaterialTheme.colorScheme.onSurface,
              modifier = Modifier.testTag("threshold_rule_value"),
            )
          }
          Spacer(modifier = Modifier.width(8.dp))
          Surface(
            shape = RoundedCornerShape(8.dp),
            color = MaterialTheme.colorScheme.secondaryContainer,
          ) {
            Text(
              text = result.rule.section.thresholdPeriodLabel,
              style = MaterialTheme.typography.labelSmall,
              color = MaterialTheme.colorScheme.onSecondaryContainer,
              modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
            )
          }
        }

        Surface(
          shape = RoundedCornerShape(10.dp),
          color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
          modifier = Modifier.fillMaxWidth(),
        ) {
          Row(
            modifier = Modifier.padding(10.dp),
            verticalAlignment = Alignment.Top,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
          ) {
            Icon(
              imageVector = Icons.Outlined.Rule,
              contentDescription = null,
              tint = MaterialTheme.colorScheme.onSurfaceVariant,
              modifier = Modifier.size(16.dp).padding(top = 2.dp),
            )
            Text(
              text = result.thresholdStatusReason,
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
              modifier = Modifier.testTag("threshold_reason_text"),
            )
          }
        }
      }
    }

    // 3. TDS Deposit Due Date Card
    Card(
      shape = RoundedCornerShape(20.dp),
      colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
      border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
      modifier = Modifier.fillMaxWidth().testTag("due_date_card"),
    ) {
      Column(
        modifier = Modifier.padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
      ) {
        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically,
        ) {
          Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
          ) {
            Icon(
              imageVector = Icons.Outlined.EventAvailable,
              contentDescription = null,
              tint = MaterialTheme.colorScheme.primary,
              modifier = Modifier.size(20.dp),
            )
            Text(
              text = "TDS Deposit Due Date",
              style = MaterialTheme.typography.titleMedium,
              color = MaterialTheme.colorScheme.onSurface,
            )
          }
          Surface(
            shape = RoundedCornerShape(8.dp),
            color = MaterialTheme.colorScheme.tertiaryContainer,
          ) {
            Text(
              text =
                if (result.dueDateInfo.deductionDate.isMarch) "March Rule"
                else "Apr–Feb Rule",
              style = MaterialTheme.typography.labelSmall,
              color = MaterialTheme.colorScheme.onTertiaryContainer,
              modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
            )
          }
        }

        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically,
        ) {
          Column {
            Text(
              text = "Due Date for Deposit",
              style = MaterialTheme.typography.labelSmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(modifier = Modifier.height(2.dp))
            Text(
              text = result.dueDateInfo.dueDate.formatDisplay(),
              style = NumericTextStyles.HeroAmount,
              color = MaterialTheme.colorScheme.primary,
              modifier = Modifier.testTag("due_date_value"),
            )
          }
          Column(horizontalAlignment = Alignment.End) {
            Text(
              text = "Deduction Date",
              style = MaterialTheme.typography.labelSmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(modifier = Modifier.height(2.dp))
            Text(
              text = result.dueDateInfo.deductionDate.formatDisplay(),
              style = NumericTextStyles.InlineValue,
              color = MaterialTheme.colorScheme.onSurface,
            )
          }
        }

        Text(
          text = result.dueDateInfo.ruleExplanation,
          style = MaterialTheme.typography.bodySmall,
          color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        if (!result.dueDateInfo.isWithinFy2026_27) {
          Surface(
            shape = RoundedCornerShape(8.dp),
            color = StatusCrossedAmberContainer,
            modifier = Modifier.fillMaxWidth(),
          ) {
            Text(
              text = "Note: Selected date falls outside FY 2026–27 (01 Apr 2026 – 31 Mar 2027).",
              style = MaterialTheme.typography.bodySmall,
              color = StatusCrossedAmber,
              modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
            )
          }
        }
      }
    }

    // 4. Compliance Disclaimer Card (Exact verbatim text)
    Surface(
      shape = RoundedCornerShape(16.dp),
      color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f),
      border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
      modifier = Modifier.fillMaxWidth().testTag("disclaimer_card"),
    ) {
      Row(
        modifier = Modifier.padding(14.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.Top,
      ) {
        Icon(
          imageVector = Icons.Outlined.Info,
          contentDescription = "Disclaimer",
          tint = MaterialTheme.colorScheme.onSurfaceVariant,
          modifier = Modifier.size(18.dp).padding(top = 2.dp),
        )
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
          Text(
            text = stringResource(R.string.disclaimer_title),
            style = MaterialTheme.typography.labelMedium,
            fontWeight = FontWeight.SemiBold,
            color = MaterialTheme.colorScheme.onSurface,
          )
          Text(
            text = stringResource(R.string.disclaimer_body),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.testTag("disclaimer_text"),
          )
        }
      }
    }
  }
}

@Composable
private fun ThresholdStatusBadge(
  hasAmount: Boolean,
  isCrossed: Boolean,
) {
  val (bg, fg, icon, text) =
    when {
      !hasAmount ->
        Quadruple(
          MaterialTheme.colorScheme.surfaceVariant,
          MaterialTheme.colorScheme.onSurfaceVariant,
          Icons.Outlined.Info,
          "Enter a payment amount to compute TDS",
        )
      isCrossed ->
        Quadruple(
          StatusCrossedAmberContainer,
          StatusCrossedAmber,
          Icons.Outlined.ReceiptLong,
          "Threshold Crossed — TDS Deduction Required",
        )
      else ->
        Quadruple(
          StatusSafeGreenContainer,
          StatusSafeGreen,
          Icons.Outlined.CheckCircle,
          "Threshold Not Crossed — No TDS Applicable",
        )
    }

  Surface(
    shape = RoundedCornerShape(10.dp),
    color = bg,
    modifier = Modifier.fillMaxWidth().testTag("threshold_status_badge"),
  ) {
    Row(
      modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
      Icon(
        imageVector = icon,
        contentDescription = null,
        tint = fg,
        modifier = Modifier.size(18.dp),
      )
      Text(
        text = text,
        style = MaterialTheme.typography.labelLarge,
        color = fg,
      )
    }
  }
}

@Composable
private fun BreakdownRow(
  label: String,
  value: String,
  emphasize: Boolean = false,
) {
  Row(
    modifier = Modifier.fillMaxWidth(),
    horizontalArrangement = Arrangement.SpaceBetween,
    verticalAlignment = Alignment.CenterVertically,
  ) {
    Text(
      text = label,
      style = MaterialTheme.typography.bodySmall,
      fontWeight = if (emphasize) FontWeight.SemiBold else FontWeight.Normal,
      color =
        if (emphasize) MaterialTheme.colorScheme.onSurface
        else MaterialTheme.colorScheme.onSurfaceVariant,
      modifier = Modifier.weight(1f),
    )
    Spacer(modifier = Modifier.width(8.dp))
    Text(
      text = value,
      style = NumericTextStyles.InlineValue,
      fontWeight = if (emphasize) FontWeight.Bold else FontWeight.Medium,
      color =
        if (emphasize) MaterialTheme.colorScheme.primary
        else MaterialTheme.colorScheme.onSurface,
    )
  }
}

@Composable
private fun InfoLine(
  label: String,
  value: String,
  testTag: String? = null,
) {
  Column {
    Text(
      text = label,
      style = MaterialTheme.typography.labelSmall,
      color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    Spacer(modifier = Modifier.height(2.dp))
    Text(
      text = value,
      style = MaterialTheme.typography.bodyMedium,
      fontWeight = FontWeight.Medium,
      color = MaterialTheme.colorScheme.onSurface,
      modifier = if (testTag != null) Modifier.testTag(testTag) else Modifier,
    )
  }
}

private data class Quadruple<A, B, C, D>(
  val first: A,
  val second: B,
  val third: C,
  val fourth: D,
)
