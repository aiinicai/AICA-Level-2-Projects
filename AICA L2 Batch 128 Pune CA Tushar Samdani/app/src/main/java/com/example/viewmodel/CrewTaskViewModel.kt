package com.example.viewmodel

import android.util.Log
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.data.ConnectivityObserver
import com.example.data.CrewTaskRepository
import com.example.model.ClientSyncSnapshot
import com.example.model.CrewTask
import com.example.model.NetworkSyncStatus
import com.example.model.RepeatInterval
import com.example.model.TaskFrequency
import com.example.model.TaskPriority
import com.example.model.TaskStatus
import com.example.model.TaskSyncSnapshot
import com.example.model.UiState
import com.example.model.UserProfile
import com.example.model.UserRole
import com.example.model.Workspace
import com.example.model.WorkspaceClient
import com.example.model.WorkspaceSyncSnapshot
import com.example.model.WriteOutcome
import com.google.firebase.firestore.FirebaseFirestoreException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

data class TaskFilterState(
  val searchQuery: String = "",
  val statusFilter: TaskStatus? = null,
  val priorityFilter: TaskPriority? = null,
  val clientIdFilter: String? = null,
  val personScopeUid: String = "",
  val onlyDueTodayOrOverdue: Boolean = false,
) {
  companion object {
    const val ALL_TEAM_KEY = "__ALL_TEAM__"
    const val ASSIGNED_BY_ME_KEY = "__ASSIGNED_BY_ME__"
    const val UNASSIGNED_PERSON_KEY = "__UNASSIGNED__"
  }
}

@OptIn(ExperimentalCoroutinesApi::class)
class CrewTaskViewModel(
  private val repository: CrewTaskRepository,
  connectivityObserver: ConnectivityObserver,
  val currentUserId: String,
) : ViewModel() {

  val isOnline: StateFlow<Boolean> = connectivityObserver.observeIsOnline()
    .stateIn(
      scope = viewModelScope,
      started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MILLIS),
      initialValue = connectivityObserver.isCurrentlyOnline(),
    )

  val userProfile: StateFlow<UserProfile?> = repository.observeUserProfile(currentUserId)
    .catch { error ->
      val firestoreError = generateSequence(error) { it.cause }
        .filterIsInstance<FirebaseFirestoreException>()
        .firstOrNull()
      if (firestoreError == null && error is CancellationException) throw error
      Log.w(TAG, "Error observing user profile", firestoreError ?: error)
    }
    .stateIn(
      scope = viewModelScope,
      started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MILLIS),
      initialValue = null,
    )

  val workspacesState: StateFlow<UiState<WorkspaceSyncSnapshot>> = repository.observeWorkspaces(currentUserId)
    .map<WorkspaceSyncSnapshot, UiState<WorkspaceSyncSnapshot>> { UiState.Success(it) }
    .catch { error ->
      val firestoreError = generateSequence(error) { it.cause }
        .filterIsInstance<FirebaseFirestoreException>()
        .firstOrNull()
      if (firestoreError == null && error is CancellationException) throw error
      val rootError = firestoreError ?: error
      Log.w(TAG, "Error observing workspaces", rootError)
      emit(UiState.Error(rootError.localizedMessage ?: "Failed to load workspaces"))
    }
    .stateIn(
      scope = viewModelScope,
      started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MILLIS),
      initialValue = UiState.Loading,
    )

  private val _localSelectedWorkspaceId = MutableStateFlow<String?>(null)

  val activeWorkspace: StateFlow<Workspace?> = combine(
    workspacesState,
    userProfile,
    _localSelectedWorkspaceId,
  ) { wsState, profile, localId ->
    val list = (wsState as? UiState.Success)?.data?.workspaces.orEmpty()
    if (list.isEmpty()) return@combine null
    val targetId = localId ?: profile?.activeWorkspaceId
    list.firstOrNull { it.id == targetId } ?: list.first()
  }.stateIn(
    scope = viewModelScope,
    started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MILLIS),
    initialValue = null,
  )

  val currentUserRole: StateFlow<UserRole> = activeWorkspace
    .map { workspace -> workspace?.roleForUser(currentUserId) ?: UserRole.ASSOCIATE }
    .stateIn(
      scope = viewModelScope,
      started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MILLIS),
      initialValue = UserRole.ASSOCIATE,
    )

  private val rawTasksState: StateFlow<UiState<TaskSyncSnapshot>> = activeWorkspace
    .map { it?.id }
    .distinctUntilChanged()
    .flatMapLatest { workspaceId ->
      if (workspaceId.isNullOrBlank()) {
        flowOf<UiState<TaskSyncSnapshot>>(
          UiState.Success(TaskSyncSnapshot(emptyList(), isFromCache = true, hasPendingWrites = false, pendingWriteCount = 0))
        )
      } else {
        repository.observeTasks(workspaceId, currentUserId)
          .map<TaskSyncSnapshot, UiState<TaskSyncSnapshot>> { UiState.Success(it) }
          .catch { error ->
            val firestoreError = generateSequence(error) { it.cause }
              .filterIsInstance<FirebaseFirestoreException>()
              .firstOrNull()
            if (firestoreError == null && error is CancellationException) throw error
            val rootError = firestoreError ?: error
            Log.w(TAG, "Error observing tasks", rootError)
            emit(UiState.Error(rootError.localizedMessage ?: "Failed to load tasks"))
          }
      }
    }
    .stateIn(
      scope = viewModelScope,
      started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MILLIS),
      initialValue = UiState.Loading,
    )

  val tasksState: StateFlow<UiState<TaskSyncSnapshot>> = combine(
    rawTasksState,
    currentUserRole,
  ) { tState, role ->
    when (tState) {
      is UiState.Success -> {
        if (role == UserRole.MANAGER) {
          tState
        } else {
          // Associates strictly see only tasks assigned to them
          val isolated = tState.data.tasks.filter { it.assigneeUid == currentUserId }
          UiState.Success(tState.data.copy(tasks = isolated))
        }
      }
      else -> tState
    }
  }.stateIn(
    scope = viewModelScope,
    started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MILLIS),
    initialValue = UiState.Loading,
  )

  private val rawClientsState: StateFlow<UiState<ClientSyncSnapshot>> = activeWorkspace
    .map { it?.id }
    .distinctUntilChanged()
    .flatMapLatest { workspaceId ->
      if (workspaceId.isNullOrBlank()) {
        flowOf<UiState<ClientSyncSnapshot>>(
          UiState.Success(ClientSyncSnapshot(emptyList(), isFromCache = true, hasPendingWrites = false))
        )
      } else {
        repository.observeClients(workspaceId, currentUserId)
          .map<ClientSyncSnapshot, UiState<ClientSyncSnapshot>> { UiState.Success(it) }
          .catch { error ->
            val firestoreError = generateSequence(error) { it.cause }
              .filterIsInstance<FirebaseFirestoreException>()
              .firstOrNull()
            if (firestoreError == null && error is CancellationException) throw error
            val rootError = firestoreError ?: error
            Log.w(TAG, "Error observing clients", rootError)
            emit(UiState.Error(rootError.localizedMessage ?: "Failed to load clients"))
          }
      }
    }
    .stateIn(
      scope = viewModelScope,
      started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MILLIS),
      initialValue = UiState.Loading,
    )

  val clientsState: StateFlow<UiState<ClientSyncSnapshot>> = combine(
    rawClientsState,
    tasksState,
    currentUserRole,
  ) { cState, tState, role ->
    when (cState) {
      is UiState.Success -> {
        if (role == UserRole.MANAGER) {
          cState
        } else {
          val myTasks = (tState as? UiState.Success)?.data?.tasks.orEmpty()
          val assignedClientIds = myTasks.mapNotNull { it.clientId.takeIf { id -> id.isNotBlank() } }.toSet()
          val filtered = cState.data.clients.filter { client ->
            client.approved && (currentUserId in client.assignedMemberUids || client.id in assignedClientIds)
          }
          UiState.Success(cState.data.copy(clients = filtered))
        }
      }
      else -> cState
    }
  }.stateIn(
    scope = viewModelScope,
    started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MILLIS),
    initialValue = UiState.Loading,
  )

  val networkSyncStatus: StateFlow<NetworkSyncStatus> = combine(
    isOnline,
    workspacesState,
    tasksState,
    clientsState,
  ) { online, wsState, tState, cState ->
    val wsPending = (wsState as? UiState.Success)?.data?.hasPendingWrites == true
    val tasksPending = (tState as? UiState.Success)?.data?.hasPendingWrites == true
    val clientsPending = (cState as? UiState.Success)?.data?.hasPendingWrites == true
    when {
      !online -> NetworkSyncStatus.OFFLINE
      wsPending || tasksPending || clientsPending -> NetworkSyncStatus.SYNCING
      else -> NetworkSyncStatus.SYNCED
    }
  }.stateIn(
    scope = viewModelScope,
    started = SharingStarted.WhileSubscribed(STOP_TIMEOUT_MILLIS),
    initialValue = NetworkSyncStatus.SYNCED,
  )

  private val _filterState = MutableStateFlow(TaskFilterState())
  val filterState: StateFlow<TaskFilterState> = _filterState.asStateFlow()

  private val _isMutating = MutableStateFlow(false)
  val isMutating: StateFlow<Boolean> = _isMutating.asStateFlow()

  private val _snackbarEvents = MutableSharedFlow<String>(extraBufferCapacity = 8)
  val snackbarEvents: SharedFlow<String> = _snackbarEvents.asSharedFlow()

  init {
    viewModelScope.launch {
      repository.ensureUserProfile()
    }
    viewModelScope.launch {
      combine(activeWorkspace, rawTasksState) { ws, tState ->
        val tasks = (tState as? UiState.Success)?.data?.tasks
        if (ws != null && tasks != null) ws to tasks else null
      }.collect { pair ->
        if (pair != null) {
          repository.syncTaskVisibilityIfNeeded(pair.first, pair.second)
        }
      }
    }
    viewModelScope.launch {
      combine(activeWorkspace, rawClientsState, rawTasksState) { ws, cState, tState ->
        val clients = (cState as? UiState.Success)?.data?.clients
        val tasks = (tState as? UiState.Success)?.data?.tasks
        if (ws != null && clients != null && tasks != null) Triple(ws, clients, tasks) else null
      }.collect { triple ->
        if (triple != null) {
          repository.syncClientVisibilityIfNeeded(triple.first, triple.second, triple.third)
        }
      }
    }
  }

  fun updateSearchQuery(query: String) {
    _filterState.value = _filterState.value.copy(searchQuery = query)
  }

  fun selectStatusFilter(status: TaskStatus?) {
    _filterState.value = _filterState.value.copy(statusFilter = status)
  }

  fun selectClientFilter(clientId: String?) {
    _filterState.value = _filterState.value.copy(clientIdFilter = clientId)
  }

  fun selectPersonScope(uid: String) {
    val target = uid.ifBlank { "" }
    _filterState.value = _filterState.value.copy(personScopeUid = target)
  }

  fun toggleOnlyDueTodayOrOverdue(forceValue: Boolean? = null) {
    val next = forceValue ?: !_filterState.value.onlyDueTodayOrOverdue
    _filterState.value = _filterState.value.copy(onlyDueTodayOrOverdue = next)
  }

  fun clearAllFilters() {
    _filterState.value = TaskFilterState()
  }

  fun selectWorkspace(workspaceId: String) {
    _localSelectedWorkspaceId.value = workspaceId
    _filterState.value = TaskFilterState()
    viewModelScope.launch {
      repository.setActiveWorkspace(workspaceId)
        .onFailure { err ->
          _snackbarEvents.tryEmit(err.localizedMessage ?: "Failed to switch workspace")
        }
    }
  }

  fun createWorkspace(name: String, department: String, onSuccess: () -> Unit = {}) {
    viewModelScope.launch {
      _isMutating.value = true
      repository.createWorkspace(name, department)
        .onSuccess { (wsId, outcome) ->
          _localSelectedWorkspaceId.value = wsId
          val msg = if (outcome == WriteOutcome.QUEUED_OFFLINE) {
            "Workspace created offline — will sync automatically"
          } else {
            "Workspace created and synced"
          }
          _snackbarEvents.tryEmit(msg)
          onSuccess()
        }
        .onFailure { err ->
          _snackbarEvents.tryEmit(err.localizedMessage ?: "Unable to create workspace")
        }
      _isMutating.value = false
    }
  }

  fun joinWorkspace(code: String, department: String, onSuccess: () -> Unit = {}) {
    viewModelScope.launch {
      _isMutating.value = true
      repository.joinWorkspaceByCode(code, department)
        .onSuccess { wsId ->
          _localSelectedWorkspaceId.value = wsId
          _snackbarEvents.tryEmit("Joined workspace as Associate")
          onSuccess()
        }
        .onFailure { err ->
          _snackbarEvents.tryEmit(err.localizedMessage ?: "Unable to join workspace")
        }
      _isMutating.value = false
    }
  }

  fun changeMemberRole(targetUid: String, newRole: UserRole, newDepartment: String? = null) {
    val ws = activeWorkspace.value ?: return
    viewModelScope.launch {
      _isMutating.value = true
      repository.updateMemberRole(ws, targetUid, newRole, newDepartment)
        .onSuccess { outcome ->
          val suffix = if (outcome == WriteOutcome.QUEUED_OFFLINE) " (queued offline)" else ""
          _snackbarEvents.tryEmit("Updated member (${newRole.label})$suffix")
        }
        .onFailure { err ->
          _snackbarEvents.tryEmit(err.localizedMessage ?: "Failed to update member")
        }
      _isMutating.value = false
    }
  }

  fun removeMember(targetUid: String) {
    val ws = activeWorkspace.value ?: return
    viewModelScope.launch {
      _isMutating.value = true
      repository.removeMember(ws, targetUid)
        .onSuccess { outcome ->
          val suffix = if (outcome == WriteOutcome.QUEUED_OFFLINE) " (queued offline)" else ""
          _snackbarEvents.tryEmit("Removed member from workspace$suffix")
        }
        .onFailure { err ->
          _snackbarEvents.tryEmit(err.localizedMessage ?: "Failed to remove member")
        }
      _isMutating.value = false
    }
  }

  fun createClient(
    name: String,
    referenceCode: String,
    contactNote: String,
    approved: Boolean = true,
    assignedMemberUids: List<String> = emptyList(),
    onCreated: (WorkspaceClient) -> Unit = {},
  ) {
    val ws = activeWorkspace.value ?: return
    viewModelScope.launch {
      _isMutating.value = true
      repository.createClient(ws, name, referenceCode, contactNote, approved, assignedMemberUids)
        .onSuccess { (client, outcome) ->
          val msg = if (outcome == WriteOutcome.QUEUED_OFFLINE) {
            "Client \"${client.name}\" saved offline"
          } else {
            "Client \"${client.name}\" added"
          }
          _snackbarEvents.tryEmit(msg)
          onCreated(client)
        }
        .onFailure { err ->
          _snackbarEvents.tryEmit(err.localizedMessage ?: "Could not add client")
        }
      _isMutating.value = false
    }
  }

  fun updateClient(
    client: WorkspaceClient,
    name: String,
    referenceCode: String,
    contactNote: String,
    approved: Boolean = client.approved,
    assignedMemberUids: List<String> = client.assignedMemberUids,
    onSuccess: () -> Unit = {},
  ) {
    val ws = activeWorkspace.value ?: return
    viewModelScope.launch {
      _isMutating.value = true
      repository.updateClient(ws, client, name, referenceCode, contactNote, approved, assignedMemberUids)
        .onSuccess { outcome ->
          val suffix = if (outcome == WriteOutcome.QUEUED_OFFLINE) " (queued offline)" else ""
          _snackbarEvents.tryEmit("Client updated$suffix")
          onSuccess()
        }
        .onFailure { err ->
          _snackbarEvents.tryEmit(err.localizedMessage ?: "Could not update client")
        }
      _isMutating.value = false
    }
  }

  fun deleteClient(client: WorkspaceClient, onSuccess: () -> Unit = {}) {
    val ws = activeWorkspace.value ?: return
    viewModelScope.launch {
      _isMutating.value = true
      repository.deleteClient(ws.id, client.id)
        .onSuccess { outcome ->
          val suffix = if (outcome == WriteOutcome.QUEUED_OFFLINE) " (queued offline)" else ""
          _snackbarEvents.tryEmit("Client removed$suffix")
          onSuccess()
        }
        .onFailure { err ->
          _snackbarEvents.tryEmit(err.localizedMessage ?: "Could not delete client")
        }
      _isMutating.value = false
    }
  }

  fun createTasks(
    title: String,
    description: String,
    category: String,
    priority: TaskPriority,
    frequency: TaskFrequency,
    repeatInterval: RepeatInterval,
    assigneeUid: String,
    assigneeName: String,
    dueDateEpochMs: Long?,
    selectedClients: List<WorkspaceClient>,
    onSuccess: () -> Unit = {},
  ) {
    val ws = activeWorkspace.value ?: return
    viewModelScope.launch {
      _isMutating.value = true
      repository.createTasks(
        workspace = ws,
        rawTitle = title,
        rawDescription = description,
        rawCategory = category,
        priority = priority,
        frequency = frequency,
        repeatInterval = repeatInterval,
        assigneeUid = assigneeUid,
        assigneeName = assigneeName,
        dueDateEpochMs = dueDateEpochMs,
        clients = selectedClients,
      ).onSuccess { outcome ->
        val count = selectedClients.size.coerceAtLeast(1)
        val noun = if (count > 1) "$count client tasks" else "Task"
        val msg = if (outcome == WriteOutcome.QUEUED_OFFLINE) {
          "$noun saved offline — pending cloud sync"
        } else {
          "$noun created and synced"
        }
        _snackbarEvents.tryEmit(msg)
        onSuccess()
      }.onFailure { err ->
        _snackbarEvents.tryEmit(err.localizedMessage ?: "Could not create task")
      }
      _isMutating.value = false
    }
  }

  fun updateTaskByLeader(
    task: CrewTask,
    title: String,
    description: String,
    category: String,
    priority: TaskPriority,
    status: TaskStatus,
    progressPercent: Int,
    assigneeUid: String,
    assigneeName: String,
    reviewNote: String,
    dueDateEpochMs: Long?,
    clientId: String,
    clientName: String,
    frequency: TaskFrequency = task.taskFrequency,
    repeatInterval: RepeatInterval = task.taskRepeatInterval,
    repeatActive: Boolean = task.repeatActive,
    onSuccess: () -> Unit = {},
  ) {
    val ws = activeWorkspace.value ?: return
    viewModelScope.launch {
      _isMutating.value = true
      repository.updateTaskBySupervisorOrAdmin(
        workspace = ws,
        task = task,
        rawTitle = title,
        rawDescription = description,
        rawCategory = category,
        priority = priority,
        status = status,
        progressPercent = progressPercent,
        assigneeUid = assigneeUid,
        assigneeName = assigneeName,
        reviewNote = reviewNote,
        dueDateEpochMs = dueDateEpochMs,
        clientId = clientId,
        clientName = clientName,
        frequency = frequency,
        repeatInterval = repeatInterval,
        repeatActive = repeatActive,
      ).onSuccess { outcome ->
        val msg = when {
          outcome == WriteOutcome.QUEUED_OFFLINE -> "Update saved offline — queued for sync"
          status == TaskStatus.COMPLETED && frequency == TaskFrequency.REPEATING && repeatActive ->
            "Completed! Points awarded & next ${repeatInterval.label.lowercase()} cycle scheduled"
          status == TaskStatus.COMPLETED -> "Task approved & points awarded"
          else -> "Task updated"
        }
        _snackbarEvents.tryEmit(msg)
        onSuccess()
      }.onFailure { err ->
        _snackbarEvents.tryEmit(err.localizedMessage ?: "Could not update task")
      }
      _isMutating.value = false
    }
  }

  fun cancelRepeatingSeries(task: CrewTask, onSuccess: () -> Unit = {}) {
    val ws = activeWorkspace.value ?: return
    viewModelScope.launch {
      _isMutating.value = true
      repository.cancelRepeatingSeries(ws.id, task)
        .onSuccess { outcome ->
          val suffix = if (outcome == WriteOutcome.QUEUED_OFFLINE) " (queued offline)" else ""
          _snackbarEvents.tryEmit("Repeating schedule cancelled$suffix")
          onSuccess()
        }
        .onFailure { err ->
          _snackbarEvents.tryEmit(err.localizedMessage ?: "Could not cancel schedule")
        }
      _isMutating.value = false
    }
  }

  fun updateTaskAsWorker(
    task: CrewTask,
    newStatus: TaskStatus,
    progressPercent: Int,
    workerNote: String,
    onSuccess: () -> Unit = {},
  ) {
    val ws = activeWorkspace.value ?: return
    viewModelScope.launch {
      _isMutating.value = true
      repository.updateTaskByWorker(
        workspaceId = ws.id,
        task = task,
        newStatus = newStatus,
        progressPercent = progressPercent,
        workerNote = workerNote,
      ).onSuccess { outcome ->
        val msg = if (outcome == WriteOutcome.QUEUED_OFFLINE) {
          "Progress saved offline — queued for sync"
        } else {
          when (newStatus) {
            TaskStatus.IN_REVIEW -> "Submitted for Manager review"
            TaskStatus.IN_PROGRESS -> "Task progress updated"
            else -> "Task updated"
          }
        }
        _snackbarEvents.tryEmit(msg)
        onSuccess()
      }.onFailure { err ->
        _snackbarEvents.tryEmit(err.localizedMessage ?: "Could not update task")
      }
      _isMutating.value = false
    }
  }

  fun deleteTask(task: CrewTask, onSuccess: () -> Unit = {}) {
    val ws = activeWorkspace.value ?: return
    viewModelScope.launch {
      _isMutating.value = true
      repository.deleteTask(ws.id, task.id)
        .onSuccess { outcome ->
          val msg = if (outcome == WriteOutcome.QUEUED_OFFLINE) {
            "Deletion queued offline"
          } else {
            "Task deleted"
          }
          _snackbarEvents.tryEmit(msg)
          onSuccess()
        }
        .onFailure { err ->
          _snackbarEvents.tryEmit(err.localizedMessage ?: "Could not delete task")
        }
      _isMutating.value = false
    }
  }

  private companion object {
    const val TAG = "CrewTaskVM"
    const val STOP_TIMEOUT_MILLIS = 5000L
  }
}
