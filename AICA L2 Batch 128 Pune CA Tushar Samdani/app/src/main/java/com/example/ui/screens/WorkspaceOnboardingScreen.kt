package com.example.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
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
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.Logout
import androidx.compose.material.icons.rounded.AddBusiness
import androidx.compose.material.icons.rounded.GroupAdd
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.example.ui.theme.LocalCrewColors

@Composable
fun WorkspaceOnboardingScreen(
  userDisplayName: String,
  isMutating: Boolean,
  isOnline: Boolean,
  onCreateWorkspace: (name: String, department: String) -> Unit,
  onJoinWorkspace: (code: String, department: String) -> Unit,
  onSignOut: () -> Unit,
  modifier: Modifier = Modifier,
) {
  var selectedTab by remember { mutableIntStateOf(0) }
  var workspaceName by remember { mutableStateOf("") }
  var inviteCode by remember { mutableStateOf("") }
  var department by remember { mutableStateOf("") }
  val crewColors = LocalCrewColors.current

  Box(
    modifier = modifier
      .fillMaxSize()
      .windowInsetsPadding(WindowInsets.safeDrawing),
    contentAlignment = Alignment.Center,
  ) {
    Column(
      modifier = Modifier
        .widthIn(max = 560.dp)
        .fillMaxSize()
        .verticalScroll(rememberScrollState())
        .padding(24.dp),
      verticalArrangement = Arrangement.spacedBy(20.dp),
    ) {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
      ) {
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
          Text(
            text = "Welcome, $userDisplayName",
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = FontWeight.Bold,
          )
          Text(
            text = "Set up or join a team workspace",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
          )
        }
        IconButton(
          onClick = onSignOut,
          modifier = Modifier.testTag("onboarding_sign_out_button"),
        ) {
          Icon(
            imageVector = Icons.AutoMirrored.Rounded.Logout,
            contentDescription = "Sign out",
          )
        }
      }

      SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
        SegmentedButton(
          selected = selectedTab == 0,
          onClick = { selectedTab = 0 },
          shape = SegmentedButtonDefaults.itemShape(index = 0, count = 2),
          icon = {
            Icon(
              imageVector = Icons.Rounded.AddBusiness,
              contentDescription = null,
              modifier = Modifier.size(18.dp),
            )
          },
          modifier = Modifier.testTag("tab_create_workspace"),
        ) {
          Text("Create Team")
        }
        SegmentedButton(
          selected = selectedTab == 1,
          onClick = { selectedTab = 1 },
          shape = SegmentedButtonDefaults.itemShape(index = 1, count = 2),
          icon = {
            Icon(
              imageVector = Icons.Rounded.GroupAdd,
              contentDescription = null,
              modifier = Modifier.size(18.dp),
            )
          },
          modifier = Modifier.testTag("tab_join_workspace"),
        ) {
          Text("Join with Code")
        }
      }

      Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.dp, crewColors.cardBorder),
        shape = MaterialTheme.shapes.large,
        modifier = Modifier.fillMaxWidth(),
      ) {
        Column(
          modifier = Modifier.padding(20.dp),
          verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
          if (selectedTab == 0) {
            Text(
              text = "Create an Organization Workspace",
              style = MaterialTheme.typography.titleLarge,
            )
            Text(
              text = "You will start as the Workspace Manager (Team Lead) and receive an invite code to onboard Associates.",
              style = MaterialTheme.typography.bodyMedium,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            OutlinedTextField(
              value = workspaceName,
              onValueChange = { if (it.length <= 60) workspaceName = it },
              label = { Text("Workspace Name") },
              placeholder = { Text("e.g., Tax & Audit Practice") },
              singleLine = true,
              modifier = Modifier
                .fillMaxWidth()
                .testTag("workspace_name_input"),
            )
            OutlinedTextField(
              value = department,
              onValueChange = { if (it.length <= 40) department = it },
              label = { Text("Your Department / Title") },
              placeholder = { Text("e.g., Practice Lead") },
              singleLine = true,
              modifier = Modifier
                .fillMaxWidth()
                .testTag("department_input"),
            )
            Button(
              onClick = { onCreateWorkspace(workspaceName, department) },
              enabled = !isMutating && workspaceName.trim().length >= 2,
              modifier = Modifier
                .fillMaxWidth()
                .height(50.dp)
                .testTag("create_workspace_button"),
            ) {
              if (isMutating) {
                CircularProgressIndicator(
                  modifier = Modifier.size(20.dp),
                  color = MaterialTheme.colorScheme.onPrimary,
                  strokeWidth = 2.dp,
                )
              } else {
                Text("Create Workspace as Manager")
              }
            }
          } else {
            Text(
              text = "Join an Existing Team",
              style = MaterialTheme.typography.titleLarge,
            )
            Text(
              text = "Enter the invite code shared by your Manager / Team Lead. You will join as an Associate and see tasks & clients assigned to you.",
              style = MaterialTheme.typography.bodyMedium,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            OutlinedTextField(
              value = inviteCode,
              onValueChange = { if (it.length <= 16) inviteCode = it.uppercase() },
              label = { Text("Invite Code") },
              placeholder = { Text("e.g., CREW-7K4M92") },
              singleLine = true,
              modifier = Modifier
                .fillMaxWidth()
                .testTag("invite_code_input"),
            )
            OutlinedTextField(
              value = department,
              onValueChange = { if (it.length <= 40) department = it },
              label = { Text("Your Role / Specialty") },
              placeholder = { Text("e.g., Senior Associate") },
              singleLine = true,
              modifier = Modifier
                .fillMaxWidth()
                .testTag("join_department_input"),
            )
            if (!isOnline) {
              Text(
                text = "An internet connection is required once to verify an invite code.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.error,
              )
            }
            OutlinedButton(
              onClick = { onJoinWorkspace(inviteCode, department) },
              enabled = !isMutating && isOnline && inviteCode.trim().length >= 4,
              modifier = Modifier
                .fillMaxWidth()
                .height(50.dp)
                .testTag("join_workspace_button"),
            ) {
              if (isMutating) {
                CircularProgressIndicator(modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
              } else {
                Text("Join Workspace")
              }
            }
          }
        }
      }

      Spacer(modifier = Modifier.height(8.dp))
    }
  }
}
