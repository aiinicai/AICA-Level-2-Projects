package com.example

import android.Manifest
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Apartment
import androidx.compose.material.icons.outlined.Business
import androidx.compose.material.icons.outlined.Groups
import androidx.compose.material.icons.outlined.Insights
import androidx.compose.material.icons.outlined.TaskAlt
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Apartment
import androidx.compose.material.icons.rounded.Business
import androidx.compose.material.icons.rounded.Groups
import androidx.compose.material.icons.rounded.Insights
import androidx.compose.material.icons.rounded.TaskAlt
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.credentials.CredentialManager
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.ViewModelProvider.AndroidViewModelFactory.Companion.APPLICATION_KEY
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.example.auth.signOut
import com.example.data.ConnectivityObserver
import com.example.data.CrewTaskRepository
import com.example.data.FirestoreProvider
import com.example.model.ClientSyncSnapshot
import com.example.model.CrewTask
import com.example.model.TaskSyncSnapshot
import com.example.model.UiState
import com.example.model.UserRole
import com.example.notifications.TaskNotificationHelper
import com.example.ui.components.RoleBadge
import com.example.ui.components.SyncStatusPill
import com.example.ui.screens.AuthScreen
import com.example.ui.screens.ClientsScreen
import com.example.ui.screens.OverviewScreen
import com.example.ui.screens.ProfileScreen
import com.example.ui.screens.TaskDetailSheet
import com.example.ui.screens.TaskEditorModal
import com.example.ui.screens.TasksScreen
import com.example.ui.screens.TeamScreen
import com.example.ui.screens.WorkspaceOnboardingScreen
import com.example.ui.theme.CrewTaskTheme
import com.example.viewmodel.CrewTaskViewModel
import com.google.firebase.Firebase
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.FirebaseUser
import com.google.firebase.auth.auth
import kotlinx.coroutines.launch

private enum class CrewTab(
  val label: String,
  val selectedIcon: ImageVector,
  val unselectedIcon: ImageVector,
) {
  OVERVIEW("Overview", Icons.Rounded.Insights, Icons.Outlined.Insights),
  TASKS("Tasks", Icons.Rounded.TaskAlt, Icons.Outlined.TaskAlt),
  CLIENTS("Clients", Icons.Rounded.Business, Icons.Outlined.Business),
  TEAM("Team", Icons.Rounded.Groups, Icons.Outlined.Groups),
  WORKSPACE("Workspace", Icons.Rounded.Apartment, Icons.Outlined.Apartment),
}

class MainActivity : ComponentActivity() {
  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    enableEdgeToEdge()
    setContent {
      CrewTaskTheme {
        AppContent()
      }
    }
  }
}

@Composable
fun AppContent() {
  val context = LocalContext.current
  var currentUser by remember { mutableStateOf(Firebase.auth.currentUser) }

  DisposableEffect(Unit) {
    val listener = FirebaseAuth.AuthStateListener { auth ->
      currentUser = auth.currentUser
    }
    Firebase.auth.addAuthStateListener(listener)
    onDispose {
      Firebase.auth.removeAuthStateListener(listener)
    }
  }

  val user = currentUser
  if (user == null) {
    LaunchedEffect(Unit) {
      TaskNotificationHelper.clearNotification(context)
    }
    AuthScreen(
      onAuthSuccess = { currentUser = Firebase.auth.currentUser },
    )
  } else {
    key(user.uid) {
      CrewWorkspaceShell(user = user)
    }
  }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun CrewWorkspaceShell(user: FirebaseUser) {
  val context = LocalContext.current
  val scope = rememberCoroutineScope()
  val credentialManager = remember(context) { CredentialManager.create(context) }

  val viewModel: CrewTaskViewModel = viewModel(
    key = user.uid,
    factory = viewModelFactory {
      initializer {
        val app = checkNotNull(this[APPLICATION_KEY]) {
          "APPLICATION_KEY missing from CreationExtras"
        }
        val db = FirestoreProvider.getDatabase(app)
        val connectivity = ConnectivityObserver(app)
        val repo = CrewTaskRepository(db = db, connectivityObserver = connectivity)
        CrewTaskViewModel(
          repository = repo,
          connectivityObserver = connectivity,
          currentUserId = user.uid,
        )
      }
    },
  )

  val workspacesState by viewModel.workspacesState.collectAsStateWithLifecycle()
  val activeWorkspace by viewModel.activeWorkspace.collectAsStateWithLifecycle()
  val tasksState by viewModel.tasksState.collectAsStateWithLifecycle()
  val clientsState by viewModel.clientsState.collectAsStateWithLifecycle()
  val userProfile by viewModel.userProfile.collectAsStateWithLifecycle()
  val currentRole by viewModel.currentUserRole.collectAsStateWithLifecycle()
  val syncStatus by viewModel.networkSyncStatus.collectAsStateWithLifecycle()
  val isOnline by viewModel.isOnline.collectAsStateWithLifecycle()
  val filterState by viewModel.filterState.collectAsStateWithLifecycle()
  val isMutating by viewModel.isMutating.collectAsStateWithLifecycle()

  var hasNotifPermission by remember {
    mutableStateOf(TaskNotificationHelper.hasNotificationPermission(context))
  }
  val notifPermissionLauncher = rememberLauncherForActivityResult(
    contract = ActivityResultContracts.RequestPermission(),
  ) { granted ->
    hasNotifPermission = granted || TaskNotificationHelper.hasNotificationPermission(context)
  }
  var askedNotifOnce by rememberSaveable { mutableStateOf(false) }

  val snackbarHostState = remember { SnackbarHostState() }
  LaunchedEffect(viewModel) {
    viewModel.snackbarEvents.collect { msg ->
      snackbarHostState.showSnackbar(msg)
    }
  }

  val handleSignOut = {
    TaskNotificationHelper.clearNotification(context)
    signOut(credentialManager = credentialManager, scope = scope)
  }

  when (val wsUi = workspacesState) {
    is UiState.Loading -> {
      Box(
        modifier = Modifier.fillMaxSize(),
        contentAlignment = Alignment.Center,
      ) {
        CircularProgressIndicator()
      }
    }

    is UiState.Error -> {
      Scaffold(snackbarHost = { SnackbarHost(snackbarHostState) }) { padding ->
        Box(
          modifier = Modifier
            .fillMaxSize()
            .padding(padding)
            .padding(24.dp),
          contentAlignment = Alignment.Center,
        ) {
          Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(12.dp),
          ) {
            Text(
              text = "Unable to load workspaces",
              style = MaterialTheme.typography.titleLarge,
              fontWeight = FontWeight.Bold,
            )
            Text(
              text = wsUi.message,
              style = MaterialTheme.typography.bodyMedium,
              color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
          }
        }
      }
    }

    is UiState.Success -> {
      val workspaces = wsUi.data.workspaces
      val workspace = activeWorkspace
      if (workspaces.isEmpty() || workspace == null) {
        LaunchedEffect(Unit) {
          TaskNotificationHelper.clearNotification(context)
        }
        Scaffold(snackbarHost = { SnackbarHost(snackbarHostState) }) { padding ->
          WorkspaceOnboardingScreen(
            userDisplayName = user.displayName ?: "Team Member",
            isMutating = isMutating,
            isOnline = isOnline,
            onCreateWorkspace = { name, dept -> viewModel.createWorkspace(name, dept) },
            onJoinWorkspace = { code, dept -> viewModel.joinWorkspace(code, dept) },
            onSignOut = handleSignOut,
            modifier = Modifier.padding(padding),
          )
        }
        return
      }

      LaunchedEffect(Unit) {
        if (!hasNotifPermission && !askedNotifOnce && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
          askedNotifOnce = true
          notifPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
      }

      var selectedTab by rememberSaveable { mutableStateOf(CrewTab.OVERVIEW) }
      var showCreateModal by remember { mutableStateOf(false) }
      var preselectedClientId by remember { mutableStateOf<String?>(null) }
      var editingTask by remember { mutableStateOf<CrewTask?>(null) }
      var selectedTaskId by remember { mutableStateOf<String?>(null) }

      if (selectedTab != CrewTab.OVERVIEW) {
        BackHandler { selectedTab = CrewTab.OVERVIEW }
      }

      val tasksSnapshot = (tasksState as? UiState.Success)?.data
        ?: TaskSyncSnapshot(emptyList(), isFromCache = true, hasPendingWrites = false, pendingWriteCount = 0)
      val clientSnapshot = (clientsState as? UiState.Success)?.data
        ?: ClientSyncSnapshot(emptyList(), isFromCache = true, hasPendingWrites = false)
      val selectedTask = selectedTaskId?.let { id -> tasksSnapshot.tasks.firstOrNull { it.id == id } }
      val members = remember(workspace) { workspace.membersList() }

      LaunchedEffect(tasksSnapshot.tasks, user.uid, currentRole, hasNotifPermission, workspace.id) {
        if (tasksState is UiState.Success) {
          TaskNotificationHelper.syncDueNotifications(
            context = context,
            tasks = tasksSnapshot.tasks,
            currentUserId = user.uid,
            currentUserRole = currentRole,
          )
        }
      }

      val lifecycleOwner = LocalLifecycleOwner.current
      DisposableEffect(lifecycleOwner, tasksSnapshot.tasks, user.uid, currentRole, tasksState) {
        val observer = LifecycleEventObserver { _, event ->
          if (event == Lifecycle.Event.ON_RESUME) {
            hasNotifPermission = TaskNotificationHelper.hasNotificationPermission(context)
            if (tasksState is UiState.Success) {
              TaskNotificationHelper.syncDueNotifications(
                context = context,
                tasks = tasksSnapshot.tasks,
                currentUserId = user.uid,
                currentUserRole = currentRole,
              )
            }
          }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
      }

      if (showCreateModal || editingTask != null) {
        TaskEditorModal(
          existingTask = editingTask,
          initialClientId = preselectedClientId,
          members = members,
          clients = clientSnapshot.clients,
          currentUserRole = currentRole,
          isMutating = isMutating,
          onQuickAddClient = { name, refCode, onCreated ->
            viewModel.createClient(
              name = name,
              referenceCode = refCode,
              contactNote = "",
              approved = true,
              assignedMemberUids = emptyList(),
              onCreated = onCreated,
            )
          },
          onDismiss = {
            showCreateModal = false
            preselectedClientId = null
            editingTask = null
          },
          onSaveCreate = { title, desc, cat, priority, freq, interval, assigneeUid, assigneeName, dueMs, selectedClients ->
            viewModel.createTasks(
              title = title,
              description = desc,
              category = cat,
              priority = priority,
              frequency = freq,
              repeatInterval = interval,
              assigneeUid = assigneeUid,
              assigneeName = assigneeName,
              dueDateEpochMs = dueMs,
              selectedClients = selectedClients,
              onSuccess = {
                showCreateModal = false
                preselectedClientId = null
              },
            )
          },
          onSaveEdit = { title, desc, cat, priority, freq, interval, repeatActive, assigneeUid, assigneeName, dueMs, clientId, clientName ->
            val target = editingTask ?: return@TaskEditorModal
            viewModel.updateTaskByLeader(
              task = target,
              title = title,
              description = desc,
              category = cat,
              priority = priority,
              status = target.taskStatus,
              progressPercent = target.safeProgress,
              assigneeUid = assigneeUid,
              assigneeName = assigneeName,
              reviewNote = target.reviewNote,
              dueDateEpochMs = dueMs,
              clientId = clientId,
              clientName = clientName,
              frequency = freq,
              repeatInterval = interval,
              repeatActive = repeatActive,
              onSuccess = { editingTask = null },
            )
          },
        )
      }

      if (selectedTask != null) {
        TaskDetailSheet(
          task = selectedTask,
          currentUserId = user.uid,
          currentUserRole = currentRole,
          isMutating = isMutating,
          onDismiss = { selectedTaskId = null },
          onEditClick = {
            editingTask = selectedTask
            selectedTaskId = null
          },
          onDeleteTask = {
            viewModel.deleteTask(selectedTask) {
              selectedTaskId = null
            }
          },
          onCancelSeries = {
            viewModel.cancelRepeatingSeries(selectedTask) {
              selectedTaskId = null
            }
          },
          onWorkerUpdate = { newStatus, progress, note ->
            viewModel.updateTaskAsWorker(
              task = selectedTask,
              newStatus = newStatus,
              progressPercent = progress,
              workerNote = note,
              onSuccess = { selectedTaskId = null },
            )
          },
          onLeaderStatusChange = { newStatus, progress, reviewNote ->
            viewModel.updateTaskByLeader(
              task = selectedTask,
              title = selectedTask.title,
              description = selectedTask.description,
              category = selectedTask.category,
              priority = selectedTask.taskPriority,
              status = newStatus,
              progressPercent = progress,
              assigneeUid = selectedTask.assigneeUid,
              assigneeName = selectedTask.assigneeName,
              reviewNote = reviewNote,
              dueDateEpochMs = selectedTask.dueDateEpochMs,
              clientId = selectedTask.clientId,
              clientName = selectedTask.clientName,
              frequency = selectedTask.taskFrequency,
              repeatInterval = selectedTask.taskRepeatInterval,
              repeatActive = selectedTask.repeatActive,
              onSuccess = { selectedTaskId = null },
            )
          },
        )
      }

      BoxWithConstraints(modifier = Modifier.fillMaxSize()) {
        val useNavigationRail = maxWidth >= 600.dp

        Row(modifier = Modifier.fillMaxSize()) {
          if (useNavigationRail) {
            NavigationRail(modifier = Modifier.fillMaxHeight()) {
              CrewTab.entries.forEach { tab ->
                NavigationRailItem(
                  selected = selectedTab == tab,
                  onClick = { selectedTab = tab },
                  icon = {
                    Icon(
                      imageVector = if (selectedTab == tab) tab.selectedIcon else tab.unselectedIcon,
                      contentDescription = tab.label,
                    )
                  },
                  label = { Text(tab.label) },
                  modifier = Modifier.testTag("nav_rail_${tab.name.lowercase()}"),
                )
              }
            }
          }

          Scaffold(
            modifier = Modifier.weight(1f),
            contentWindowInsets = WindowInsets.safeDrawing,
            snackbarHost = { SnackbarHost(snackbarHostState) },
            topBar = {
              TopAppBar(
                colors = TopAppBarDefaults.topAppBarColors(
                  containerColor = MaterialTheme.colorScheme.background,
                ),
                title = {
                  Column {
                    Text(
                      text = workspace.name,
                      style = MaterialTheme.typography.titleLarge,
                      fontWeight = FontWeight.Bold,
                      maxLines = 1,
                    )
                    Row(
                      verticalAlignment = Alignment.CenterVertically,
                      horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                      RoleBadge(role = currentRole)
                      SyncStatusPill(
                        status = syncStatus,
                        pendingCount = tasksSnapshot.pendingWriteCount,
                      )
                    }
                  }
                },
              )
            },
            floatingActionButton = {
              val canCreate = currentRole == UserRole.MANAGER
              if (canCreate && selectedTab == CrewTab.TASKS) {
                FloatingActionButton(
                  onClick = {
                    preselectedClientId = null
                    showCreateModal = true
                  },
                  containerColor = MaterialTheme.colorScheme.primary,
                  contentColor = MaterialTheme.colorScheme.onPrimary,
                  modifier = Modifier.testTag("create_task_fab"),
                ) {
                  Icon(Icons.Rounded.Add, contentDescription = "Create task")
                }
              }
            },
            bottomBar = {
              if (!useNavigationRail) {
                NavigationBar {
                  CrewTab.entries.forEach { tab ->
                    NavigationBarItem(
                      selected = selectedTab == tab,
                      onClick = { selectedTab = tab },
                      icon = {
                        Icon(
                          imageVector = if (selectedTab == tab) tab.selectedIcon else tab.unselectedIcon,
                          contentDescription = tab.label,
                        )
                      },
                      label = { Text(tab.label) },
                      modifier = Modifier.testTag("nav_bar_${tab.name.lowercase()}"),
                    )
                  }
                }
              }
            },
          ) { innerPadding ->
            val contentModifier = Modifier
              .fillMaxSize()
              .padding(innerPadding)

            when (selectedTab) {
              CrewTab.TASKS -> {
                when (tasksState) {
                  is UiState.Loading -> {
                    Box(contentModifier, contentAlignment = Alignment.Center) {
                      CircularProgressIndicator()
                    }
                  }
                  is UiState.Error -> {
                    val err = (tasksState as UiState.Error).message
                    Box(contentModifier.padding(24.dp), contentAlignment = Alignment.Center) {
                      Text(
                        text = err,
                        color = MaterialTheme.colorScheme.error,
                        style = MaterialTheme.typography.bodyMedium,
                      )
                    }
                  }
                  is UiState.Success -> {
                    TasksScreen(
                      snapshot = tasksSnapshot,
                      clients = clientSnapshot.clients,
                      members = members,
                      filterState = filterState,
                      currentUserId = user.uid,
                      currentUserRole = currentRole,
                      hasNotificationPermission = hasNotifPermission,
                      onRequestNotificationPermission = {
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                          notifPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                        }
                      },
                      onSearchChange = viewModel::updateSearchQuery,
                      onStatusFilterSelect = viewModel::selectStatusFilter,
                      onClientFilterSelect = viewModel::selectClientFilter,
                      onPersonScopeSelect = viewModel::selectPersonScope,
                      onToggleDueAlertFilter = { viewModel.toggleOnlyDueTodayOrOverdue() },
                      onTaskClick = { selectedTaskId = it.id },
                      modifier = contentModifier,
                    )
                  }
                }
              }

              CrewTab.CLIENTS -> {
                when (clientsState) {
                  is UiState.Loading -> {
                    Box(contentModifier, contentAlignment = Alignment.Center) {
                      CircularProgressIndicator()
                    }
                  }
                  is UiState.Error -> {
                    val err = (clientsState as UiState.Error).message
                    Box(contentModifier.padding(24.dp), contentAlignment = Alignment.Center) {
                      Text(
                        text = err,
                        color = MaterialTheme.colorScheme.error,
                        style = MaterialTheme.typography.bodyMedium,
                      )
                    }
                  }
                  is UiState.Success -> {
                    ClientsScreen(
                      clientSnapshot = clientSnapshot,
                      tasks = tasksSnapshot.tasks,
                      members = members,
                      currentUserId = user.uid,
                      currentUserRole = currentRole,
                      isMutating = isMutating,
                      onCreateClient = { name, refCode, note, approved, assignedUids, onDone ->
                        viewModel.createClient(name, refCode, note, approved, assignedUids) { onDone() }
                      },
                      onUpdateClient = { client, name, refCode, note, approved, assignedUids, onDone ->
                        viewModel.updateClient(
                          client = client,
                          name = name,
                          referenceCode = refCode,
                          contactNote = note,
                          approved = approved,
                          assignedMemberUids = assignedUids,
                          onSuccess = onDone,
                        )
                      },
                      onDeleteClient = { client ->
                        viewModel.deleteClient(client)
                      },
                      onTaskClick = { selectedTaskId = it.id },
                      onCreateTaskForClient = { client ->
                        preselectedClientId = client.id
                        showCreateModal = true
                      },
                      onOpenInTasksTab = { client ->
                        viewModel.clearAllFilters()
                        viewModel.selectClientFilter(client.id)
                        selectedTab = CrewTab.TASKS
                      },
                      modifier = contentModifier,
                    )
                  }
                }
              }

              CrewTab.OVERVIEW -> {
                OverviewScreen(
                  workspace = workspace,
                  snapshot = tasksSnapshot,
                  clients = clientSnapshot.clients,
                  currentUserId = user.uid,
                  currentUserRole = currentRole,
                  syncStatus = syncStatus,
                  onTaskClick = { selectedTaskId = it.id },
                  onFilterByPerson = { uid ->
                    viewModel.clearAllFilters()
                    viewModel.selectPersonScope(uid)
                    selectedTab = CrewTab.TASKS
                  },
                  onFilterByClient = { clientId ->
                    viewModel.clearAllFilters()
                    viewModel.selectClientFilter(clientId)
                    selectedTab = CrewTab.TASKS
                  },
                  modifier = contentModifier,
                )
              }

              CrewTab.TEAM -> {
                TeamScreen(
                  workspace = workspace,
                  currentUserId = user.uid,
                  currentUserRole = currentRole,
                  isMutating = isMutating,
                  onChangeMemberRole = viewModel::changeMemberRole,
                  onRemoveMember = viewModel::removeMember,
                  onCopiedCode = {
                    scope.launch {
                      snackbarHostState.showSnackbar("Invite code copied to clipboard")
                    }
                  },
                  modifier = contentModifier,
                )
              }

              CrewTab.WORKSPACE -> {
                ProfileScreen(
                  userProfile = userProfile,
                  fallbackDisplayName = user.displayName ?: "Team Member",
                  fallbackEmail = user.email ?: "",
                  workspaces = workspaces,
                  activeWorkspace = workspace,
                  currentUserId = user.uid,
                  currentUserRole = currentRole,
                  syncStatus = syncStatus,
                  pendingWriteCount = tasksSnapshot.pendingWriteCount,
                  isOnline = isOnline,
                  isMutating = isMutating,
                  onSelectWorkspace = viewModel::selectWorkspace,
                  onCreateWorkspace = viewModel::createWorkspace,
                  onJoinWorkspace = viewModel::joinWorkspace,
                  onSignOut = handleSignOut,
                  modifier = contentModifier,
                )
              }
            }
          }
        }
      }
    }
  }
}
