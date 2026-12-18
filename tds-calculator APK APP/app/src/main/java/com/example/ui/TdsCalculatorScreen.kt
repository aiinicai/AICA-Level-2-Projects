package com.example.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.MenuBook
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.example.R
import com.example.tds.TdsViewModel

@Composable
fun TdsCalculatorScreen(
  tdsViewModel: TdsViewModel = viewModel(),
) {
  val uiState by tdsViewModel.uiState.collectAsStateWithLifecycle()
  var showRateSchedule by remember { mutableStateOf(false) }

  BackHandler(enabled = showRateSchedule) { showRateSchedule = false }

  Scaffold(
    containerColor = MaterialTheme.colorScheme.background,
    contentWindowInsets = WindowInsets.safeDrawing,
    topBar = {
      TdsTopBar(onOpenRateSchedule = { showRateSchedule = true })
    },
  ) { innerPadding ->
    BoxWithConstraints(
      modifier = Modifier.fillMaxSize().padding(innerPadding),
      contentAlignment = Alignment.TopCenter,
    ) {
      val isWideLayout = maxWidth >= 760.dp

      if (isWideLayout) {
        Row(
          modifier =
            Modifier.widthIn(max = 1120.dp)
              .fillMaxSize()
              .padding(horizontal = 24.dp, vertical = 12.dp),
          horizontalArrangement = Arrangement.spacedBy(20.dp),
        ) {
          Column(
            modifier = Modifier.weight(1f).verticalScroll(rememberScrollState()),
          ) {
            TdsInputSection(
              uiState = uiState,
              onSelectSection = tdsViewModel::selectSection,
              onSelectVariant = tdsViewModel::selectRuleVariant,
              onPaymentAmountChange = tdsViewModel::updatePaymentAmount,
              onQuickAmountClick = tdsViewModel::setQuickAmount,
              onTogglePriorField = tdsViewModel::togglePriorField,
              onPriorAmountChange = tdsViewModel::updatePriorAmount,
              onSelectDate = tdsViewModel::selectDeductionDate,
            )
            Spacer(modifier = Modifier.height(24.dp))
          }
          Column(
            modifier = Modifier.weight(1f).verticalScroll(rememberScrollState()),
          ) {
            TdsResultSection(result = uiState.result)
            Spacer(modifier = Modifier.height(24.dp))
          }
        }
      } else {
        Column(
          modifier =
            Modifier.widthIn(max = 600.dp)
              .fillMaxSize()
              .verticalScroll(rememberScrollState())
              .padding(horizontal = 16.dp, vertical = 12.dp),
          verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
          TdsInputSection(
            uiState = uiState,
            onSelectSection = tdsViewModel::selectSection,
            onSelectVariant = tdsViewModel::selectRuleVariant,
            onPaymentAmountChange = tdsViewModel::updatePaymentAmount,
            onQuickAmountClick = tdsViewModel::setQuickAmount,
            onTogglePriorField = tdsViewModel::togglePriorField,
            onPriorAmountChange = tdsViewModel::updatePriorAmount,
            onSelectDate = tdsViewModel::selectDeductionDate,
          )
          TdsResultSection(result = uiState.result)
          Spacer(modifier = Modifier.height(16.dp))
        }
      }
    }
  }

  if (showRateSchedule) {
    TdsRateScheduleSheet(
      selectedRuleId = uiState.selectedRule.id,
      onSelectRule = tdsViewModel::selectRuleVariant,
      onDismiss = { showRateSchedule = false },
    )
  }
}

@Composable
private fun TdsTopBar(onOpenRateSchedule: () -> Unit) {
  Surface(
    color = MaterialTheme.colorScheme.background,
    modifier = Modifier.fillMaxWidth(),
  ) {
    Row(
      modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
      horizontalArrangement = Arrangement.SpaceBetween,
      verticalAlignment = Alignment.CenterVertically,
    ) {
      Column(modifier = Modifier.weight(1f)) {
        Row(
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
          Text(
            text = stringResource(R.string.app_name),
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = FontWeight.Bold,
            color = MaterialTheme.colorScheme.onBackground,
          )
          Surface(
            shape = RoundedCornerShape(6.dp),
            color = MaterialTheme.colorScheme.primary,
          ) {
            Text(
              text = stringResource(R.string.fy_badge),
              style = MaterialTheme.typography.labelSmall,
              color = MaterialTheme.colorScheme.onPrimary,
              modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
            )
          }
        }
        Spacer(modifier = Modifier.height(2.dp))
        Text(
          text = stringResource(R.string.act_subtitle),
          style = MaterialTheme.typography.bodySmall,
          color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
      }

      OutlinedButton(
        onClick = onOpenRateSchedule,
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
        modifier = Modifier.testTag("open_rate_schedule_button"),
      ) {
        Icon(
          imageVector = Icons.Outlined.MenuBook,
          contentDescription = "Open TDS Rate Schedule",
          modifier = Modifier.size(16.dp),
        )
        Text(
          text = stringResource(R.string.rate_card_action),
          style = MaterialTheme.typography.labelMedium,
          modifier = Modifier.padding(start = 6.dp),
        )
      }
    }
  }
}
