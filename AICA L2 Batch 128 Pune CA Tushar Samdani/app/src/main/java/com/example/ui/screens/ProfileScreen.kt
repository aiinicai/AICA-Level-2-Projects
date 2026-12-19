package com.example.ui.screens

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.Logout
import androidx.compose.material.icons.rounded.AddBusiness
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.GroupAdd
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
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
import com.example.model.NetworkSyncStatus
import com.example.model.UserProfile
import com.example.model.UserRole
import com.example.model.Workspace
import com.example.ui.components.RoleBadge
import com.example.ui.components.SyncStatusPill
import com.example.ui.theme.LocalCrewColors

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ProfileScreen(
  userProfile: UserProfile?,
  fallbackDisplayName: String,
  fallbackEmail: String,
  workspaces: List<Workspace>,
  activeWorkspace: Workspace?,
  currentUserId: String,
  currentUserRole: UserRole,
  syncStatus: NetworkSyncStatus,
  pendingWriteCount: Int,
  isOnline: Boolean,
  isMutating: Boolean,
  onSelectWorkspace: (String) -> Unit,
  onCreateWorkspace: (name: String, department: String, onSuccess: () -> Unit) -> Unit,
  onJoinWorkspace: (code: String, department: String, onSuccess: () -> Unit) -> Unit,
  onSignOut: () -> Unit,
  modifier: Modifier = Modifier,
) {
  val crewColors = LocalCrewColors.current
  var showAddWorkspaceSheet by remember { mutableStateOf(false) }

  if (showAddWorkspaceSheet) {
    BackHandler { showAddWorkspaceSheet = false }
    var tab by remember { mutableIntStateOf(0) }
    var wsName by remember { mutableStateOf("") }
    var inviteCode by remember { mutableStateOf("") }
    var dept by remember { mutableStateOf("") }

    ModalBottomSheet(onDismissRequest = { showAddWorkspaceSheet = false }) {
      Column(
        modifier = Modifier
          .fillMaxWidth()
          .padding(horizontal = 20.dp)
          .padding(bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
      ) {
        Text(
          text = "Add or Join Workspace",
          style = MaterialTheme.typography.titleLarge,
          fontWeight = FontWeight.Bold,
        )
        SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
          SegmentedButton(
            selected = tab == 0,
            onClick = { tab = 0 },
            shape = SegmentedButtonDefaults.itemShape(0, 2),
          ) {
            Text("Create Team")
          }
          SegmentedButton(
            selected = tab == 1,
            onClick = { tab = 1 },
            shape = SegmentedButtonDefaults.itemShape(1, 2),
          ) {
            Text("Join Code")
          }
        }
        if (tab == 0) {
          OutlinedTextField(
            value = wsName,
            onValueChange = { if (it.length <= 60) wsName = it },
            label = { Text("Workspace Name") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
          )
          OutlinedTextField(
            value = dept,
            onValueChange = { if (it.length <= 40) dept = it },
            label = { Text("Department") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
          )
          Button(
            onClick = {
              onCreateWorkspace(wsName, dept) { showAddWorkspaceSheet = false }
            },
            enabled = !isMutating && wsName.trim().length >= 2,
            modifier = Modifier.fillMaxWidth(),
          ) {
            Text("Create Workspace (Manager)")
          }
        } else {
          OutlinedTextField(
            value = inviteCode,
            onValueChange = { if (it.length <= 16) inviteCode = it.uppercase() },
            label = { Text("Invite Code") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
          )
          OutlinedTextField(
            value = dept,
            onValueChange = { if (it.length <= 40) dept = it },
            label = { Text("Specialty / Department") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
          )
          Button(
            onClick = {
              onJoinWorkspace(inviteCode, dept) { showAddWorkspaceSheet = false }
            },
            enabled = !isMutating && isOnline && inviteCode.trim().length >= 4,
            modifier = Modifier.fillMaxWidth(),
          ) {
            Text("Join Workspace")
          }
        }
      }
    }
  }

  LazyColumn(
    modifier = modifier.fillMaxSize(),
    contentPadding = PaddingValues(16.dp),
    verticalArrangement = Arrangement.spacedBy(14.dp),
  ) {
    item {
      Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.dp, crewColors.cardBorder),
        shape = MaterialTheme.shapes.large,
        modifier = Modifier.fillMaxWidth(),
      ) {
        Column(
          modifier = Modifier.padding(18.dp),
          verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
              Text(
                text = userProfile?.displayName?.ifBlank { fallbackDisplayName } ?: fallbackDisplayName,
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.Bold,
              )
              Text(
                text = userProfile?.email?.ifBlank { fallbackEmail } ?: fallbackEmail,
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
              )
            }
            RoleBadge(role = currentUserRole)
          }

          SyncStatusPill(status = syncStatus, pendingCount = pendingWriteCount)
        }
      }
    }

    item {
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
      ) {
        Text(
          text = "Your Workspaces (${workspaces.size})",
          style = MaterialTheme.typography.titleMedium,
          fontWeight = FontWeight.Bold,
        )
        OutlinedButton(
          onClick = { showAddWorkspaceSheet = true },
          modifier = Modifier.testTag("add_or_join_workspace_button"),
        ) {
          Icon(Icons.Rounded.AddBusiness, contentDescription = null, modifier = Modifier.size(16.dp))
          Spacer(Modifier.width(6.dp))
          Text("Create / Join")
        }
      }
    }

    items(workspaces, key = { it.id }) { ws ->
      val isSelected = ws.id == activeWorkspace?.id
      val myRole = ws.roleForUser(currentUserId)
      Card(
        onClick = { onSelectWorkspace(ws.id) },
        colors = CardDefaults.cardColors(
          containerColor = if (isSelected) MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.45f)
          else MaterialTheme.colorScheme.surface,
        ),
        border = BorderStroke(
          width = if (isSelected) 1.5.dp else 1.dp,
          color = if (isSelected) MaterialTheme.colorScheme.primary else crewColors.cardBorder,
        ),
        shape = MaterialTheme.shapes.medium,
        modifier = Modifier
          .fillMaxWidth()
          .testTag("workspace_item_${ws.id}"),
      ) {
        Row(
          modifier = Modifier
            .fillMaxWidth()
            .padding(14.dp),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically,
        ) {
          Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Row(
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
              Text(
                text = ws.name,
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.SemiBold,
              )
              if (isSelected) {
                Icon(
                  imageVector = Icons.Rounded.CheckCircle,
                  contentDescription = "Active workspace",
                  tint = MaterialTheme.colorScheme.primary,
                  modifier = Modifier.size(16.dp),
                )
              }
            }
            Text(
              text = if (myRole == UserRole.MANAGER) {
                "${ws.memberUids.size} members • Code: ${ws.inviteCode}"
              } else {
                "${ws.memberUids.size} members"
              },
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
          }
          RoleBadge(role = myRole)
        }
      }
    }

    item {
      OutlinedButton(
        onClick = onSignOut,
        colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error),
        modifier = Modifier
          .fillMaxWidth()
          .padding(top = 8.dp)
          .testTag("sign_out_button"),
      ) {
        Icon(Icons.AutoMirrored.Rounded.Logout, contentDescription = null, modifier = Modifier.size(18.dp))
        Spacer(Modifier.width(8.dp))
        Text("Sign Out")
      }
    }
  }
}
