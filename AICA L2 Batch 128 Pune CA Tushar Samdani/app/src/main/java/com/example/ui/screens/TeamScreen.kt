package com.example.ui.screens

import android.content.Intent
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AdminPanelSettings
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.ManageAccounts
import androidx.compose.material.icons.rounded.PersonRemove
import androidx.compose.material.icons.rounded.Share
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.example.model.UserRole
import com.example.model.Workspace
import com.example.model.WorkspaceMember
import com.example.ui.components.RoleBadge
import com.example.ui.theme.LocalCrewColors

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TeamScreen(
  workspace: Workspace,
  currentUserId: String,
  currentUserRole: UserRole,
  isMutating: Boolean,
  onChangeMemberRole: (targetUid: String, newRole: UserRole, newDepartment: String?) -> Unit,
  onRemoveMember: (targetUid: String) -> Unit,
  onCopiedCode: () -> Unit,
  modifier: Modifier = Modifier,
) {
  val context = LocalContext.current
  val clipboardManager = LocalClipboardManager.current
  val crewColors = LocalCrewColors.current
  val members = remember(workspace) { workspace.membersList() }
  var editingMember by remember { mutableStateOf<WorkspaceMember?>(null) }
  var removingMember by remember { mutableStateOf<WorkspaceMember?>(null) }

  if (removingMember != null) {
    val target = removingMember!!
    AlertDialog(
      onDismissRequest = { removingMember = null },
      title = { Text("Remove Team Member?") },
      text = { Text("Remove ${target.name} from \"${workspace.name}\"? Only Managers can manage team membership.") },
      confirmButton = {
        Button(
          onClick = {
            onRemoveMember(target.uid)
            removingMember = null
          },
          colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error),
        ) {
          Text("Remove")
        }
      },
      dismissButton = {
        TextButton(onClick = { removingMember = null }) {
          Text("Cancel")
        }
      },
    )
  }

  if (editingMember != null) {
    val member = editingMember!!
    BackHandler { editingMember = null }
    var selectedRole by remember(member) { mutableStateOf(member.role) }
    var teamGroup by remember(member) { mutableStateOf(member.displayDepartment) }

    ModalBottomSheet(onDismissRequest = { editingMember = null }) {
      Column(
        modifier = Modifier
          .fillMaxWidth()
          .padding(horizontal = 20.dp)
          .padding(bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
      ) {
        Text(
          text = "Manage ${member.name}",
          style = MaterialTheme.typography.titleLarge,
          fontWeight = FontWeight.Bold,
        )
        Text(
          text = "Assign a Team / Group inside \"${workspace.name}\" and choose whether they lead as a Manager or execute as an Associate.",
          style = MaterialTheme.typography.bodySmall,
          color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        OutlinedTextField(
          value = teamGroup,
          onValueChange = { if (it.length <= 40) teamGroup = it },
          label = { Text("Team / Group") },
          placeholder = { Text("e.g., GST Team, Audit Desk, Tax Advisory") },
          singleLine = true,
          modifier = Modifier
            .fillMaxWidth()
            .testTag("member_team_group_input"),
        )
        UserRole.entries.forEach { roleOption ->
          val enabled = !member.isOwner || roleOption == UserRole.MANAGER
          Surface(
            onClick = { if (enabled) selectedRole = roleOption },
            shape = MaterialTheme.shapes.medium,
            color = if (selectedRole == roleOption) MaterialTheme.colorScheme.primaryContainer
            else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f),
            modifier = Modifier
              .fillMaxWidth()
              .testTag("assign_role_${roleOption.name.lowercase()}"),
          ) {
            Row(
              modifier = Modifier.padding(14.dp),
              verticalAlignment = Alignment.CenterVertically,
            ) {
              RadioButton(
                selected = selectedRole == roleOption,
                onClick = null,
                enabled = enabled,
              )
              Spacer(Modifier.width(10.dp))
              Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                  text = roleOption.label + if (member.isOwner && roleOption == UserRole.MANAGER) " (Owner)" else "",
                  style = MaterialTheme.typography.titleSmall,
                  fontWeight = FontWeight.SemiBold,
                )
                Text(
                  text = roleOption.description,
                  style = MaterialTheme.typography.bodySmall,
                  color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
              }
            }
          }
        }
        Row(
          modifier = Modifier.fillMaxWidth(),
          horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
          OutlinedButton(
            onClick = { editingMember = null },
            modifier = Modifier.weight(1f),
          ) {
            Text("Cancel")
          }
          Button(
            onClick = {
              onChangeMemberRole(member.uid, selectedRole, teamGroup)
              editingMember = null
            },
            enabled = !isMutating,
            modifier = Modifier
              .weight(1.2f)
              .testTag("save_member_changes_button"),
          ) {
            Text("Save")
          }
        }
      }
    }
  }

  LazyColumn(
    modifier = modifier.fillMaxSize(),
    contentPadding = PaddingValues(16.dp),
    verticalArrangement = Arrangement.spacedBy(12.dp),
  ) {
    item {
      if (currentUserRole == UserRole.MANAGER) {
        Card(
          colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.45f)),
          border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.25f)),
          shape = MaterialTheme.shapes.large,
          modifier = Modifier.fillMaxWidth(),
        ) {
          Column(
            modifier = Modifier.padding(18.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
          ) {
            Text(
              text = "Add New People (Manager Only)",
              style = MaterialTheme.typography.titleMedium,
              fontWeight = FontWeight.Bold,
            )
            Text(
              text = "Only Managers can share this invite code to add new Associates or co-Managers to \"${workspace.name}\".",
              style = MaterialTheme.typography.bodySmall,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Surface(
              color = MaterialTheme.colorScheme.surface,
              shape = MaterialTheme.shapes.medium,
              modifier = Modifier.fillMaxWidth(),
            ) {
              Row(
                modifier = Modifier
                  .fillMaxWidth()
                  .padding(horizontal = 14.dp, vertical = 10.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
              ) {
                Text(
                  text = workspace.inviteCode,
                  style = MaterialTheme.typography.titleLarge,
                  fontWeight = FontWeight.Bold,
                  color = MaterialTheme.colorScheme.primary,
                  modifier = Modifier.testTag("workspace_invite_code_text"),
                )
                Row {
                  IconButton(
                    onClick = {
                      clipboardManager.setText(AnnotatedString(workspace.inviteCode))
                      onCopiedCode()
                    },
                    modifier = Modifier.testTag("copy_invite_code_button"),
                  ) {
                    Icon(Icons.Rounded.ContentCopy, contentDescription = "Copy invite code")
                  }
                  IconButton(
                    onClick = {
                      val shareIntent = Intent(Intent.ACTION_SEND).apply {
                        type = "text/plain"
                        putExtra(
                          Intent.EXTRA_TEXT,
                          "Join my EizyTask Pro workspace \"${workspace.name}\" with invite code: ${workspace.inviteCode}",
                        )
                      }
                      context.startActivity(Intent.createChooser(shareIntent, "Share EizyTask Pro Invite"))
                    },
                    modifier = Modifier.testTag("share_invite_code_button"),
                  ) {
                    Icon(Icons.Rounded.Share, contentDescription = "Share invite code")
                  }
                }
              }
            }
          }
        }
      } else {
        Card(
          colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f)),
          border = BorderStroke(1.dp, crewColors.cardBorder),
          shape = MaterialTheme.shapes.large,
          modifier = Modifier.fillMaxWidth(),
        ) {
          Row(
            modifier = Modifier.padding(16.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
          ) {
            Icon(
              imageVector = Icons.Rounded.AdminPanelSettings,
              contentDescription = null,
              tint = MaterialTheme.colorScheme.primary,
            )
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
              Text(
                text = "Manager-Controlled Roster",
                style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.Bold,
              )
              Text(
                text = "Only Managers can add new team members or change member roles.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
              )
            }
          }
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
          text = "Team Roster (${members.size})",
          style = MaterialTheme.typography.titleMedium,
          fontWeight = FontWeight.Bold,
        )
        if (currentUserRole == UserRole.MANAGER) {
          Text(
            text = "Manage roles & members",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.primary,
          )
        }
      }
    }

    items(members, key = { it.uid }) { member ->
      val initials = member.name
        .split(" ")
        .filter { it.isNotBlank() }
        .take(2)
        .joinToString("") { it.first().uppercase() }
        .ifBlank { "TM" }

      Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.dp, crewColors.cardBorder),
        shape = MaterialTheme.shapes.medium,
        modifier = Modifier.fillMaxWidth(),
      ) {
        Column(
          modifier = Modifier
            .fillMaxWidth()
            .padding(14.dp),
          verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Row(
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(12.dp),
              modifier = Modifier.weight(1f),
            ) {
              Box(
                modifier = Modifier
                  .size(42.dp)
                  .clip(CircleShape)
                  .background(MaterialTheme.colorScheme.primaryContainer),
                contentAlignment = Alignment.Center,
              ) {
                Text(
                  text = initials,
                  style = MaterialTheme.typography.titleSmall,
                  fontWeight = FontWeight.Bold,
                  color = MaterialTheme.colorScheme.onPrimaryContainer,
                )
              }
              Column(
                modifier = Modifier.padding(end = 8.dp),
                verticalArrangement = Arrangement.spacedBy(2.dp),
              ) {
                Text(
                  text = if (member.uid == currentUserId) "${member.name} (You)" else member.name,
                  style = MaterialTheme.typography.titleSmall,
                  fontWeight = FontWeight.SemiBold,
                )
                Text(
                  text = member.displayDepartment + if (member.isOwner) " • Owner" else "",
                  style = MaterialTheme.typography.bodySmall,
                  color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
              }
            }

            RoleBadge(role = member.role)
          }

          if (currentUserRole == UserRole.MANAGER) {
            Row(
              modifier = Modifier.fillMaxWidth(),
              horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.End),
              verticalAlignment = Alignment.CenterVertically,
            ) {
              OutlinedButton(
                onClick = { editingMember = member },
                enabled = !isMutating,
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                modifier = Modifier.testTag("manage_role_${member.uid}"),
              ) {
                Icon(
                  imageVector = Icons.Rounded.ManageAccounts,
                  contentDescription = null,
                  modifier = Modifier.size(16.dp),
                )
                Spacer(Modifier.width(6.dp))
                Text(if (member.isOwner) "Edit Team" else "Manage", style = MaterialTheme.typography.labelMedium)
              }
              if (!member.isOwner) {
                OutlinedButton(
                  onClick = { removingMember = member },
                  enabled = !isMutating,
                  colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.error),
                  contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                  modifier = Modifier.testTag("remove_member_${member.uid}"),
                ) {
                  Icon(
                    imageVector = Icons.Rounded.PersonRemove,
                    contentDescription = null,
                    modifier = Modifier.size(16.dp),
                  )
                  Spacer(Modifier.width(6.dp))
                  Text("Remove", style = MaterialTheme.typography.labelMedium)
                }
              }
            }
          }
        }
      }
    }
  }
}
