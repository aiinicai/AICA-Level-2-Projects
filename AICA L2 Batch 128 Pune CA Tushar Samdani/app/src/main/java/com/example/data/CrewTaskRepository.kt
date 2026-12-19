package com.example.data

import android.content.Context
import android.util.Log
import com.example.R
import com.example.model.ClientSyncSnapshot
import com.example.model.CompletionTimeliness
import com.example.model.CrewTask
import com.example.model.PointsCalculator
import com.example.model.RepeatInterval
import com.example.model.TaskFrequency
import com.example.model.TaskPriority
import com.example.model.TaskStatus
import com.example.model.TaskSyncSnapshot
import com.example.model.UserProfile
import com.example.model.UserRole
import com.example.model.Workspace
import com.example.model.WorkspaceClient
import com.example.model.WorkspaceSyncSnapshot
import com.example.model.WriteOutcome
import com.example.model.nextCycleWindowMs
import com.google.android.gms.tasks.Task
import com.google.firebase.Firebase
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.auth
import com.google.firebase.firestore.DocumentSnapshot
import com.google.firebase.firestore.FieldValue
import com.google.firebase.firestore.FirebaseFirestore
import com.google.firebase.firestore.FirebaseFirestoreException
import com.google.firebase.firestore.FirebaseFirestoreSettings
import com.google.firebase.firestore.MetadataChanges
import com.google.firebase.firestore.PersistentCacheSettings
import com.google.firebase.firestore.Source
import com.google.firebase.firestore.snapshots
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.emitAll
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.tasks.await
import kotlinx.coroutines.withTimeoutOrNull
import kotlin.random.Random

object FirestoreProvider {
  @Volatile
  private var configured = false

  fun getDatabase(context: Context): FirebaseFirestore {
    val appContext = context.applicationContext
    val db = FirebaseFirestore.getInstance(appContext.getString(R.string.firestore_database_id))
    if (!configured) {
      synchronized(this) {
        if (!configured) {
          try {
            val persistentCache = PersistentCacheSettings.newBuilder()
              .setSizeBytes(100L * 1024L * 1024L)
              .build()
            val settings = FirebaseFirestoreSettings.Builder()
              .setLocalCacheSettings(persistentCache)
              .build()
            db.firestoreSettings = settings
          } catch (_: IllegalStateException) {
            // Firestore already started; default persistent cache remains active on Android
          }
          configured = true
        }
      }
    }
    return db
  }
}

class CrewTaskRepository(
  private val db: FirebaseFirestore,
  private val connectivityObserver: ConnectivityObserver,
  private val auth: FirebaseAuth = Firebase.auth,
) {
  constructor(context: Context) : this(
    db = FirestoreProvider.getDatabase(context),
    connectivityObserver = ConnectivityObserver(context),
  )

  private fun requireUserId(): String {
    return auth.currentUser?.uid
      ?: throw IllegalStateException("User must be signed in with Google before accessing Firestore.")
  }

  private fun currentDisplayName(): String {
    val user = auth.currentUser
    return user?.displayName?.takeIf { it.isNotBlank() }
      ?: user?.email?.substringBefore("@")?.takeIf { it.isNotBlank() }
      ?: "Team Member"
  }

  private fun managerUidsForWorkspace(workspace: Workspace): List<String> {
    return (workspace.adminUids + workspace.supervisorUids + workspace.ownerId)
      .filter { it.isNotBlank() }
      .distinct()
  }

  private fun taskVisibleToUids(
    workspace: Workspace,
    creatorUid: String,
    assigneeUid: String,
  ): List<String> {
    return (managerUidsForWorkspace(workspace) + creatorUid + assigneeUid)
      .filter { it.isNotBlank() }
      .distinct()
      .take(50)
  }

  private fun clientVisibleToUids(
    workspace: Workspace,
    creatorUid: String,
    approved: Boolean,
    assignedMemberUids: List<String>,
  ): List<String> {
    val base = managerUidsForWorkspace(workspace) + creatorUid
    val all = if (approved) base + assignedMemberUids else base
    return all.filter { it.isNotBlank() }.distinct().take(50)
  }

  private fun appendActivity(
    existing: List<Map<String, Any>>,
    actor: String,
    action: String,
    atMs: Long,
  ): List<Map<String, Any>> {
    val entry = mapOf<String, Any>(
      "at" to atMs,
      "actor" to actor.take(60),
      "action" to action.take(120),
    )
    return (existing + entry).takeLast(25)
  }

  private suspend fun awaitWriteOrQueued(
    task: Task<Void>,
    op: OperationType,
    path: String,
  ): Result<WriteOutcome> {
    task.addOnFailureListener { err ->
      handleFirestoreError(err, op, path)
    }

    if (!connectivityObserver.isCurrentlyOnline()) {
      return Result.success(WriteOutcome.QUEUED_OFFLINE)
    }

    return try {
      val completed = withTimeoutOrNull(3000L) {
        task.await()
        true
      }
      if (completed == true) {
        Result.success(WriteOutcome.SYNCED)
      } else {
        Result.success(WriteOutcome.QUEUED_OFFLINE)
      }
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      handleFirestoreError(e, op, path)
      Result.failure(e)
    }
  }

  fun observeUserProfile(userId: String): Flow<UserProfile?> = flow {
    if (userId.isBlank()) {
      emit(null)
      return@flow
    }
    val path = "users/$userId"
    emitAll(
      db.collection("users").document(userId)
        .snapshots(MetadataChanges.INCLUDE)
        .map { snapshot ->
          if (snapshot.exists()) {
            snapshot.toObject(UserProfile::class.java, DocumentSnapshot.ServerTimestampBehavior.ESTIMATE)
          } else {
            null
          }
        }
        .catch { error ->
          val firestoreError = generateSequence(error) { it.cause }
            .filterIsInstance<FirebaseFirestoreException>()
            .firstOrNull()
          if (firestoreError == null && error is CancellationException) throw error
          val exceptionToLog = firestoreError ?: (error as? Exception)
          if (exceptionToLog != null && auth.currentUser?.uid == userId) {
            handleFirestoreError(exceptionToLog, OperationType.GET, path)
          }
          throw error
        }
    )
  }

  suspend fun ensureUserProfile(): Result<Unit> {
    val uid = auth.currentUser?.uid
      ?: return Result.failure(IllegalStateException("Not signed in"))
    val path = "users/$uid"
    return try {
      val docRef = db.collection("users").document(uid)
      val existing = if (connectivityObserver.isCurrentlyOnline()) {
        withTimeoutOrNull(2500L) { docRef.get().await() }
      } else {
        null
      }
      val displayName = currentDisplayName().take(80)
      val email = (auth.currentUser?.email ?: "").take(120)

      if (existing != null && existing.exists()) {
        val currentName = existing.getString("displayName") ?: ""
        val currentEmail = existing.getString("email") ?: ""
        if (currentName != displayName || currentEmail != email) {
          docRef.update(
            mapOf(
              "displayName" to displayName,
              "email" to email,
              "updatedAt" to FieldValue.serverTimestamp(),
            )
          )
        }
      } else {
        val payload = mapOf(
          "userId" to uid,
          "displayName" to displayName,
          "email" to email,
          "createdAt" to FieldValue.serverTimestamp(),
          "updatedAt" to FieldValue.serverTimestamp(),
        )
        awaitWriteOrQueued(docRef.set(payload), OperationType.CREATE, path)
      }
      Result.success(Unit)
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.WRITE, path)
      Result.failure(e)
    }
  }

  suspend fun setActiveWorkspace(workspaceId: String): Result<WriteOutcome> {
    val uid = auth.currentUser?.uid
      ?: return Result.failure(IllegalStateException("Not signed in"))
    val path = "users/$uid"
    return try {
      require(workspaceId.isNotBlank() && workspaceId.length <= 128) { "Invalid workspace ID" }
      val task = db.collection("users").document(uid).update(
        mapOf(
          "activeWorkspaceId" to workspaceId,
          "updatedAt" to FieldValue.serverTimestamp(),
        )
      )
      awaitWriteOrQueued(task, OperationType.UPDATE, path)
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.UPDATE, path)
      Result.failure(e)
    }
  }

  fun observeWorkspaces(userId: String): Flow<WorkspaceSyncSnapshot> = flow {
    if (userId.isBlank()) {
      emit(WorkspaceSyncSnapshot(emptyList(), isFromCache = true, hasPendingWrites = false))
      return@flow
    }
    val path = "workspaces"
    emitAll(
      db.collection("workspaces")
        .whereArrayContains("memberUids", userId)
        .snapshots(MetadataChanges.INCLUDE)
        .map { snapshot ->
          val list = snapshot.documents.mapNotNull { doc ->
            doc.toObject(Workspace::class.java, DocumentSnapshot.ServerTimestampBehavior.ESTIMATE)
              ?.copy(hasPendingSync = doc.metadata.hasPendingWrites())
          }.sortedBy { it.name.lowercase() }
          WorkspaceSyncSnapshot(
            workspaces = list,
            isFromCache = snapshot.metadata.isFromCache,
            hasPendingWrites = snapshot.metadata.hasPendingWrites(),
          )
        }
        .catch { error ->
          val firestoreError = generateSequence(error) { it.cause }
            .filterIsInstance<FirebaseFirestoreException>()
            .firstOrNull()
          if (firestoreError == null && error is CancellationException) throw error
          val exceptionToLog = firestoreError ?: (error as? Exception)
          if (exceptionToLog != null && auth.currentUser?.uid == userId) {
            handleFirestoreError(exceptionToLog, OperationType.LIST, path)
          }
          throw error
        }
    )
  }

  suspend fun createWorkspace(rawName: String, rawDepartment: String): Result<Pair<String, WriteOutcome>> {
    var path = "workspaces"
    return try {
      val uid = requireUserId()
      val name = rawName.trim()
      require(name.length in 2..60) { "Workspace name must be 2 to 60 characters." }
      val dept = rawDepartment.trim().take(40).ifBlank { "Operations" }
      val displayName = currentDisplayName().take(80)

      val workspaceRef = db.collection("workspaces").document()
      val workspaceId = workspaceRef.id
      path = workspaceRef.path

      val inviteCode = generateInviteCode()
      val inviteRef = db.collection("invite_codes").document(inviteCode)
      val userRef = db.collection("users").document(uid)

      val workspacePayload = mapOf(
        "name" to name,
        "inviteCode" to inviteCode,
        "ownerId" to uid,
        "memberUids" to listOf(uid),
        "adminUids" to listOf(uid),
        "supervisorUids" to emptyList<String>(),
        "memberDirectory" to mapOf(
          uid to mapOf(
            "name" to displayName,
            "role" to UserRole.MANAGER.name,
            "dept" to dept,
          )
        ),
        "createdAt" to FieldValue.serverTimestamp(),
        "updatedAt" to FieldValue.serverTimestamp(),
      )

      val invitePayload = mapOf(
        "code" to inviteCode,
        "workspaceId" to workspaceId,
        "workspaceName" to name,
        "ownerId" to uid,
        "createdAt" to FieldValue.serverTimestamp(),
      )

      val userExists = try {
        val snap = if (connectivityObserver.isCurrentlyOnline()) {
          withTimeoutOrNull(2000L) { userRef.get().await() }
        } else {
          withTimeoutOrNull(500L) { userRef.get(Source.CACHE).await() }
        }
        snap?.exists() == true
      } catch (_: Exception) {
        false
      }

      val batch = db.batch()
      batch.set(workspaceRef, workspacePayload)
      batch.set(inviteRef, invitePayload)
      if (userExists) {
        batch.update(
          userRef,
          mapOf(
            "activeWorkspaceId" to workspaceId,
            "updatedAt" to FieldValue.serverTimestamp(),
          )
        )
      } else {
        batch.set(
          userRef,
          mapOf(
            "userId" to uid,
            "displayName" to displayName,
            "email" to (auth.currentUser?.email ?: "").take(120),
            "activeWorkspaceId" to workspaceId,
            "createdAt" to FieldValue.serverTimestamp(),
            "updatedAt" to FieldValue.serverTimestamp(),
          )
        )
      }

      val outcome = awaitWriteOrQueued(batch.commit(), OperationType.CREATE, path)
      outcome.map { workspaceId to it }
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.CREATE, path)
      Result.failure(e)
    }
  }

  suspend fun joinWorkspaceByCode(rawCode: String, rawDepartment: String): Result<String> {
    var path = "invite_codes"
    return try {
      val uid = requireUserId()
      val code = rawCode.trim().uppercase()
      require(code.matches(Regex("^[A-Z0-9\\-]{4,16}$"))) {
        "Invite code must be 4–16 letters, digits, or hyphens."
      }
      val dept = rawDepartment.trim().take(40).ifBlank { "Associate" }
      val displayName = currentDisplayName().take(80)

      path = "invite_codes/$code"
      val inviteSnap = db.collection("invite_codes").document(code).get().await()
      if (!inviteSnap.exists()) {
        return Result.failure(IllegalArgumentException("No workspace found for invite code $code."))
      }
      val workspaceId = inviteSnap.getString("workspaceId")
        ?: return Result.failure(IllegalStateException("Invalid invite record."))

      path = "workspaces/$workspaceId"
      db.collection("workspaces").document(workspaceId).update(
        mapOf(
          "memberUids" to FieldValue.arrayUnion(uid),
          "memberDirectory.$uid" to mapOf(
            "name" to displayName,
            "role" to UserRole.ASSOCIATE.name,
            "dept" to dept,
          ),
          "updatedAt" to FieldValue.serverTimestamp(),
        )
      ).await()

      db.collection("users").document(uid).update(
        mapOf(
          "activeWorkspaceId" to workspaceId,
          "updatedAt" to FieldValue.serverTimestamp(),
        )
      ).await()

      Result.success(workspaceId)
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.UPDATE, path)
      Result.failure(e)
    }
  }

  suspend fun updateMemberRole(
    workspace: Workspace,
    targetUid: String,
    newRole: UserRole,
    newDepartment: String? = null,
  ): Result<WriteOutcome> {
    val path = "workspaces/${workspace.id}"
    return try {
      requireUserId()
      require(workspace.id.isNotBlank()) { "Workspace ID cannot be blank" }
      require(targetUid != workspace.ownerId || newRole == UserRole.MANAGER) {
        "Workspace owner must remain a Manager."
      }
      val existingEntry = workspace.memberDirectory[targetUid] ?: emptyMap()
      val name = (existingEntry["name"] as? String) ?: "Team Member"
      val dept = newDepartment?.trim()?.take(40)
        ?: (existingEntry["dept"] as? String)
        ?: ""

      val newAdmins = workspace.adminUids.toMutableSet()
      val newSupervisors = workspace.supervisorUids.toMutableSet()
      when (newRole) {
        UserRole.MANAGER -> {
          newAdmins.add(targetUid)
          newSupervisors.remove(targetUid)
        }
        UserRole.ASSOCIATE -> {
          newAdmins.remove(targetUid)
          newSupervisors.remove(targetUid)
        }
      }
      if (workspace.ownerId.isNotBlank()) {
        newAdmins.add(workspace.ownerId)
      }

      val task = db.collection("workspaces").document(workspace.id).update(
        mapOf(
          "adminUids" to newAdmins.toList(),
          "supervisorUids" to newSupervisors.toList(),
          "memberDirectory.$targetUid" to mapOf(
            "name" to name,
            "role" to newRole.name,
            "dept" to dept,
          ),
          "updatedAt" to FieldValue.serverTimestamp(),
        )
      )
      awaitWriteOrQueued(task, OperationType.UPDATE, path)
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.UPDATE, path)
      Result.failure(e)
    }
  }

  suspend fun removeMember(
    workspace: Workspace,
    targetUid: String,
  ): Result<WriteOutcome> {
    val path = "workspaces/${workspace.id}"
    return try {
      requireUserId()
      require(workspace.id.isNotBlank()) { "Workspace ID cannot be blank" }
      require(targetUid != workspace.ownerId) { "Workspace owner cannot be removed." }

      val updatedMembers = workspace.memberUids.filter { it != targetUid }
      val updatedAdmins = workspace.adminUids.filter { it != targetUid }
      val updatedSupervisors = workspace.supervisorUids.filter { it != targetUid }
      val updatedDirectory = workspace.memberDirectory.filterKeys { it != targetUid }

      val task = db.collection("workspaces").document(workspace.id).update(
        mapOf(
          "memberUids" to updatedMembers,
          "adminUids" to updatedAdmins,
          "supervisorUids" to updatedSupervisors,
          "memberDirectory" to updatedDirectory,
          "updatedAt" to FieldValue.serverTimestamp(),
        )
      )
      awaitWriteOrQueued(task, OperationType.UPDATE, path)
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.UPDATE, path)
      Result.failure(e)
    }
  }

  fun observeClients(workspaceId: String, userId: String): Flow<ClientSyncSnapshot> = flow {
    if (workspaceId.isBlank() || userId.isBlank()) {
      emit(ClientSyncSnapshot(emptyList(), isFromCache = true, hasPendingWrites = false))
      return@flow
    }
    val path = "workspaces/$workspaceId/clients"
    emitAll(
      db.collection("workspaces").document(workspaceId).collection("clients")
        .whereArrayContains("visibleToUids", userId)
        .snapshots(MetadataChanges.INCLUDE)
        .map { snapshot ->
          val items = snapshot.documents.mapNotNull { doc ->
            doc.toObject(WorkspaceClient::class.java, DocumentSnapshot.ServerTimestampBehavior.ESTIMATE)
              ?.copy(hasPendingSync = doc.metadata.hasPendingWrites())
          }.sortedBy { it.name.lowercase() }
          ClientSyncSnapshot(
            clients = items,
            isFromCache = snapshot.metadata.isFromCache,
            hasPendingWrites = snapshot.metadata.hasPendingWrites(),
          )
        }
        .catch { error ->
          val firestoreError = generateSequence(error) { it.cause }
            .filterIsInstance<FirebaseFirestoreException>()
            .firstOrNull()
          if (firestoreError == null && error is CancellationException) throw error
          val exceptionToLog = firestoreError ?: (error as? Exception)
          if (exceptionToLog != null && auth.currentUser?.uid == userId) {
            handleFirestoreError(exceptionToLog, OperationType.LIST, path)
          }
          throw error
        }
    )
  }

  fun syncClientVisibilityIfNeeded(
    workspace: Workspace,
    clients: List<WorkspaceClient>,
    tasks: List<CrewTask>,
  ) {
    val uid = auth.currentUser?.uid ?: return
    val role = workspace.roleForUser(uid)
    if (role != UserRole.MANAGER) return

    val stale = clients.mapNotNull { client ->
      val taskAssignees = tasks
        .filter { it.clientId == client.id && it.assigneeUid.isNotBlank() }
        .map { it.assigneeUid }
      val effectiveAssigned = (client.assignedMemberUids + taskAssignees)
        .filter { it.isNotBlank() }
        .distinct()
        .take(50)
      val expectedVisible = clientVisibleToUids(
        workspace = workspace,
        creatorUid = client.createdByUid.ifBlank { uid },
        approved = client.approved,
        assignedMemberUids = effectiveAssigned,
      )
      val needsUpdate = client.visibleToUids.toSet() != expectedVisible.toSet() ||
        client.assignedMemberUids.toSet() != effectiveAssigned.toSet()
      if (needsUpdate) Triple(client, effectiveAssigned, expectedVisible) else null
    }
    if (stale.isEmpty()) return

    val batch = db.batch()
    stale.take(25).forEach { (client, effectiveAssigned, expectedVisible) ->
      val docRef = db.collection("workspaces").document(workspace.id)
        .collection("clients").document(client.id)
      batch.update(
        docRef,
        mapOf(
          "assignedMemberUids" to effectiveAssigned,
          "visibleToUids" to expectedVisible,
          "updatedAt" to FieldValue.serverTimestamp(),
        )
      )
    }
    batch.commit().addOnFailureListener { err ->
      Log.w("CrewTaskRepo", "Background client visibility sync skipped: ${err.message}")
    }
  }

  suspend fun createClient(
    workspace: Workspace,
    rawName: String,
    rawReferenceCode: String,
    rawContactNote: String,
    approved: Boolean = true,
    assignedMemberUids: List<String> = emptyList(),
  ): Result<Pair<WorkspaceClient, WriteOutcome>> {
    var path = "workspaces/${workspace.id}/clients"
    return try {
      val uid = requireUserId()
      val name = rawName.trim()
      require(name.length in 1..80) { "Client name must be 1 to 80 characters." }
      val refCode = rawReferenceCode.trim().take(32)
      val note = rawContactNote.trim().take(200)
      val cleanAssigned = assignedMemberUids.filter { it.isNotBlank() }.distinct().take(50)

      val docRef = db.collection("workspaces").document(workspace.id)
        .collection("clients").document()
      path = docRef.path

      val visibleSet = clientVisibleToUids(
        workspace = workspace,
        creatorUid = uid,
        approved = approved,
        assignedMemberUids = cleanAssigned,
      )

      val payload = mapOf(
        "workspaceId" to workspace.id,
        "name" to name,
        "referenceCode" to refCode,
        "contactNote" to note,
        "approved" to approved,
        "assignedMemberUids" to cleanAssigned,
        "createdByUid" to uid,
        "visibleToUids" to visibleSet,
        "createdAt" to FieldValue.serverTimestamp(),
        "updatedAt" to FieldValue.serverTimestamp(),
      )

      val outcome = awaitWriteOrQueued(docRef.set(payload), OperationType.CREATE, path)
      outcome.map {
        WorkspaceClient(
          id = docRef.id,
          workspaceId = workspace.id,
          name = name,
          referenceCode = refCode,
          contactNote = note,
          approved = approved,
          assignedMemberUids = cleanAssigned,
          createdByUid = uid,
          visibleToUids = visibleSet,
        ) to it
      }
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.CREATE, path)
      Result.failure(e)
    }
  }

  suspend fun updateClient(
    workspace: Workspace,
    client: WorkspaceClient,
    rawName: String,
    rawReferenceCode: String,
    rawContactNote: String,
    approved: Boolean = client.approved,
    assignedMemberUids: List<String> = client.assignedMemberUids,
  ): Result<WriteOutcome> {
    val path = "workspaces/${workspace.id}/clients/${client.id}"
    return try {
      val uid = requireUserId()
      require(client.id.isNotBlank()) { "Client ID must not be blank." }
      val name = rawName.trim()
      require(name.length in 1..80) { "Client name must be 1 to 80 characters." }
      val cleanAssigned = assignedMemberUids.filter { it.isNotBlank() }.distinct().take(50)

      val visibleSet = clientVisibleToUids(
        workspace = workspace,
        creatorUid = client.createdByUid.ifBlank { uid },
        approved = approved,
        assignedMemberUids = cleanAssigned,
      )

      val docRef = db.collection("workspaces").document(workspace.id)
        .collection("clients").document(client.id)
      val updates = mapOf(
        "name" to name,
        "referenceCode" to rawReferenceCode.trim().take(32),
        "contactNote" to rawContactNote.trim().take(200),
        "approved" to approved,
        "assignedMemberUids" to cleanAssigned,
        "visibleToUids" to visibleSet,
        "updatedAt" to FieldValue.serverTimestamp(),
      )
      awaitWriteOrQueued(docRef.update(updates), OperationType.UPDATE, path)
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.UPDATE, path)
      Result.failure(e)
    }
  }

  suspend fun deleteClient(workspaceId: String, clientId: String): Result<WriteOutcome> {
    val path = "workspaces/$workspaceId/clients/$clientId"
    return try {
      requireUserId()
      require(clientId.isNotBlank()) { "Client ID must not be blank." }
      val docRef = db.collection("workspaces").document(workspaceId)
        .collection("clients").document(clientId)
      awaitWriteOrQueued(docRef.delete(), OperationType.DELETE, path)
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.DELETE, path)
      Result.failure(e)
    }
  }

  fun observeTasks(workspaceId: String, userId: String): Flow<TaskSyncSnapshot> = flow {
    if (workspaceId.isBlank() || userId.isBlank()) {
      emit(TaskSyncSnapshot(emptyList(), isFromCache = true, hasPendingWrites = false, pendingWriteCount = 0))
      return@flow
    }
    val path = "workspaces/$workspaceId/tasks"
    emitAll(
      db.collection("workspaces").document(workspaceId).collection("tasks")
        .whereArrayContains("visibleToUids", userId)
        .snapshots(MetadataChanges.INCLUDE)
        .map { snapshot ->
          var pendingCount = 0
          val items = snapshot.documents.mapNotNull { doc ->
            val pending = doc.metadata.hasPendingWrites()
            if (pending) pendingCount++
            doc.toObject(CrewTask::class.java, DocumentSnapshot.ServerTimestampBehavior.ESTIMATE)
              ?.copy(hasPendingSync = pending)
          }.sortedWith(
            compareBy<CrewTask> {
              when (it.taskStatus) {
                TaskStatus.IN_REVIEW -> 0
                TaskStatus.IN_PROGRESS -> 1
                TaskStatus.TODO -> 2
                TaskStatus.COMPLETED -> 3
              }
            }.thenByDescending { it.taskPriority.weight }
              .thenByDescending { it.updatedAt?.seconds ?: 0L }
          )
          TaskSyncSnapshot(
            tasks = items,
            isFromCache = snapshot.metadata.isFromCache,
            hasPendingWrites = snapshot.metadata.hasPendingWrites(),
            pendingWriteCount = pendingCount,
          )
        }
        .catch { error ->
          val firestoreError = generateSequence(error) { it.cause }
            .filterIsInstance<FirebaseFirestoreException>()
            .firstOrNull()
          if (firestoreError == null && error is CancellationException) throw error
          val exceptionToLog = firestoreError ?: (error as? Exception)
          if (exceptionToLog != null && auth.currentUser?.uid == userId) {
            handleFirestoreError(exceptionToLog, OperationType.LIST, path)
          }
          throw error
        }
    )
  }

  fun syncTaskVisibilityIfNeeded(workspace: Workspace, tasks: List<CrewTask>) {
    val uid = auth.currentUser?.uid ?: return
    val role = workspace.roleForUser(uid)
    if (role != UserRole.MANAGER) return

    val staleTasks = tasks.mapNotNull { task ->
      val expectedVisible = taskVisibleToUids(
        workspace = workspace,
        creatorUid = task.createdByUid.ifBlank { uid },
        assigneeUid = task.assigneeUid,
      )
      if (task.visibleToUids.toSet() != expectedVisible.toSet()) task to expectedVisible else null
    }
    if (staleTasks.isEmpty()) return

    val batch = db.batch()
    staleTasks.take(25).forEach { (task, expectedVisible) ->
      val docRef = db.collection("workspaces").document(workspace.id)
        .collection("tasks").document(task.id)
      batch.update(
        docRef,
        mapOf(
          "visibleToUids" to expectedVisible,
          "updatedAt" to FieldValue.serverTimestamp(),
        )
      )
    }
    batch.commit().addOnFailureListener { err ->
      Log.w("CrewTaskRepo", "Background visibility sync skipped: ${err.message}")
    }
  }

  suspend fun createTasks(
    workspace: Workspace,
    rawTitle: String,
    rawDescription: String,
    rawCategory: String,
    priority: TaskPriority,
    frequency: TaskFrequency,
    repeatInterval: RepeatInterval,
    assigneeUid: String,
    assigneeName: String,
    dueDateEpochMs: Long?,
    clients: List<WorkspaceClient>,
  ): Result<WriteOutcome> {
    var path = "workspaces/${workspace.id}/tasks"
    return try {
      val uid = requireUserId()
      val title = rawTitle.trim()
      val description = rawDescription.trim().take(600)
      val category = rawCategory.trim().take(40).ifBlank { "Operations" }
      require(title.length in 2..100) { "Task title must be 2 to 100 characters." }

      val visibleSet = taskVisibleToUids(workspace, uid, assigneeUid)
      val creatorName = currentDisplayName().take(80)
      val nowMs = System.currentTimeMillis()
      val isRepeating = frequency == TaskFrequency.REPEATING

      val targets: List<Pair<String, String>> = if (clients.isEmpty()) {
        listOf("" to "")
      } else {
        clients.map { it.id to it.name.take(80) }
      }

      val batch = db.batch()
      val tasksCol = db.collection("workspaces").document(workspace.id).collection("tasks")
      targets.forEach { (clientId, clientName) ->
        val docRef = tasksCol.document()
        path = docRef.path
        val freqText = if (isRepeating) "${repeatInterval.label} Repeating" else "One-Time"
        val clientText = if (clientName.isNotBlank()) " for $clientName" else ""
        val assignText = if (assigneeName.isNotBlank()) " • Assigned to $assigneeName" else ""
        val initialLog = appendActivity(
          existing = emptyList(),
          actor = creatorName,
          action = "Created ($freqText)$clientText$assignText",
          atMs = nowMs,
        )

        val payload = mutableMapOf<String, Any?>(
          "workspaceId" to workspace.id,
          "title" to title,
          "description" to description,
          "category" to category,
          "priority" to priority.name,
          "status" to TaskStatus.TODO.name,
          "progressPercent" to 0L,
          "assigneeUid" to assigneeUid,
          "assigneeName" to assigneeName.take(80),
          "createdByUid" to uid,
          "createdByName" to creatorName,
          "workerNote" to "",
          "reviewNote" to "",
          "dueDateEpochMs" to dueDateEpochMs,
          "clientId" to clientId,
          "clientName" to clientName,
          "frequency" to frequency.name,
          "repeatInterval" to repeatInterval.name,
          "repeatActive" to isRepeating,
          "seriesId" to if (isRepeating) docRef.id else "",
          "assignedAtEpochMs" to if (assigneeUid.isNotBlank()) nowMs else null,
          "pointsAwarded" to 0L,
          "completionTimeliness" to CompletionTimeliness.NONE.name,
          "activityLog" to initialLog,
          "visibleToUids" to visibleSet,
          "createdAt" to FieldValue.serverTimestamp(),
          "updatedAt" to FieldValue.serverTimestamp(),
        ).filterValues { it != null }
        batch.set(docRef, payload)
      }

      if (assigneeUid.isNotBlank()) {
        clients.forEach { client ->
          val updatedAssigned = (client.assignedMemberUids + assigneeUid).filter { it.isNotBlank() }.distinct().take(50)
          val updatedVisible = clientVisibleToUids(
            workspace = workspace,
            creatorUid = client.createdByUid.ifBlank { uid },
            approved = client.approved,
            assignedMemberUids = updatedAssigned,
          )
          val clientRef = db.collection("workspaces").document(workspace.id).collection("clients").document(client.id)
          batch.update(
            clientRef,
            mapOf(
              "assignedMemberUids" to updatedAssigned,
              "visibleToUids" to updatedVisible,
              "updatedAt" to FieldValue.serverTimestamp(),
            )
          )
        }
      }

      awaitWriteOrQueued(batch.commit(), OperationType.CREATE, path)
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.CREATE, path)
      Result.failure(e)
    }
  }

  suspend fun updateTaskBySupervisorOrAdmin(
    workspace: Workspace,
    task: CrewTask,
    rawTitle: String,
    rawDescription: String,
    rawCategory: String,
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
  ): Result<WriteOutcome> {
    val path = "workspaces/${workspace.id}/tasks/${task.id}"
    return try {
      val uid = requireUserId()
      require(task.id.isNotBlank()) { "Task ID must not be blank." }
      val title = rawTitle.trim()
      require(title.length in 2..100) { "Task title must be 2 to 100 characters." }

      val visibleSet = taskVisibleToUids(
        workspace = workspace,
        creatorUid = task.createdByUid.ifBlank { uid },
        assigneeUid = assigneeUid,
      )
      val actorName = currentDisplayName().take(80)
      val nowMs = System.currentTimeMillis()
      val isRepeating = frequency == TaskFrequency.REPEATING
      val effectiveSeriesId = if (isRepeating) task.seriesId.ifBlank { task.id } else ""

      val newlyCompleted = status == TaskStatus.COMPLETED && task.taskStatus != TaskStatus.COMPLETED
      val reopenedFromCompleted = status != TaskStatus.COMPLETED && task.taskStatus == TaskStatus.COMPLETED

      var updatedLog = task.activityLog
      if (assigneeUid != task.assigneeUid && assigneeUid.isNotBlank()) {
        updatedLog = appendActivity(updatedLog, actorName, "Assigned to $assigneeName", nowMs)
      }

      val updates = mutableMapOf<String, Any?>(
        "title" to title,
        "description" to rawDescription.trim().take(600),
        "category" to rawCategory.trim().take(40).ifBlank { "Operations" },
        "priority" to priority.name,
        "status" to status.name,
        "progressPercent" to progressPercent.coerceIn(0, 100).toLong(),
        "assigneeUid" to assigneeUid,
        "assigneeName" to assigneeName.take(80),
        "reviewNote" to reviewNote.trim().take(400),
        "clientId" to clientId,
        "clientName" to clientName.take(80),
        "frequency" to frequency.name,
        "repeatInterval" to repeatInterval.name,
        "repeatActive" to (isRepeating && repeatActive),
        "seriesId" to effectiveSeriesId,
        "visibleToUids" to visibleSet,
        "updatedAt" to FieldValue.serverTimestamp(),
      )

      if (assigneeUid != task.assigneeUid && assigneeUid.isNotBlank()) {
        updates["assignedAtEpochMs"] = nowMs
      }

      if (dueDateEpochMs != null && dueDateEpochMs >= 0L) {
        updates["dueDateEpochMs"] = dueDateEpochMs
      } else if (task.dueDateEpochMs != null) {
        updates["dueDateEpochMs"] = FieldValue.delete()
      }

      val tasksCol = db.collection("workspaces").document(workspace.id).collection("tasks")
      val docRef = tasksCol.document(task.id)
      val batch = db.batch()

      if (newlyCompleted) {
        val effectiveDoneMs = task.submittedAtEpochMs ?: nowMs
        val eval = PointsCalculator.evaluate(
          priority = priority,
          frequency = frequency,
          dueDateEpochMs = dueDateEpochMs,
          effectiveCompletionMs = effectiveDoneMs,
        )
        updates["completedAtEpochMs"] = nowMs
        updates["pointsAwarded"] = eval.points.toLong()
        updates["completionTimeliness"] = eval.timeliness.name
        updatedLog = appendActivity(
          updatedLog,
          actorName,
          "Approved & completed (+${eval.points} pts • ${eval.timeliness.label})",
          nowMs,
        )

        if (isRepeating && repeatActive) {
          val nextRef = tasksCol.document()
          val (cycleStartMs, nextDueMs) = nextCycleWindowMs(dueDateEpochMs, repeatInterval, nowMs)
          val nextLog = appendActivity(
            existing = emptyList(),
            actor = actorName,
            action = "Scheduled next ${repeatInterval.label.lowercase()} cycle",
            atMs = nowMs,
          )
          val nextPayload = mutableMapOf<String, Any?>(
            "workspaceId" to workspace.id,
            "title" to title,
            "description" to rawDescription.trim().take(600),
            "category" to rawCategory.trim().take(40).ifBlank { "Operations" },
            "priority" to priority.name,
            "status" to TaskStatus.TODO.name,
            "progressPercent" to 0L,
            "assigneeUid" to assigneeUid,
            "assigneeName" to assigneeName.take(80),
            "createdByUid" to uid,
            "createdByName" to actorName,
            "workerNote" to "",
            "reviewNote" to "",
            "dueDateEpochMs" to nextDueMs,
            "cycleStartEpochMs" to cycleStartMs,
            "clientId" to clientId,
            "clientName" to clientName.take(80),
            "frequency" to TaskFrequency.REPEATING.name,
            "repeatInterval" to repeatInterval.name,
            "repeatActive" to true,
            "seriesId" to effectiveSeriesId,
            "assignedAtEpochMs" to if (assigneeUid.isNotBlank()) cycleStartMs else null,
            "pointsAwarded" to 0L,
            "completionTimeliness" to CompletionTimeliness.NONE.name,
            "activityLog" to nextLog,
            "visibleToUids" to visibleSet,
            "createdAt" to FieldValue.serverTimestamp(),
            "updatedAt" to FieldValue.serverTimestamp(),
          ).filterValues { it != null }
          batch.set(nextRef, nextPayload)
        }
      } else if (reopenedFromCompleted) {
        updates["completedAtEpochMs"] = FieldValue.delete()
        updates["pointsAwarded"] = 0L
        updates["completionTimeliness"] = CompletionTimeliness.NONE.name
        updatedLog = appendActivity(updatedLog, actorName, "Reopened task", nowMs)
      } else if (status == TaskStatus.IN_PROGRESS && task.taskStatus == TaskStatus.IN_REVIEW) {
        updatedLog = appendActivity(updatedLog, actorName, "Returned task for revision", nowMs)
      } else if (updatedLog.size == task.activityLog.size) {
        updatedLog = appendActivity(updatedLog, actorName, "Updated task details", nowMs)
      }

      updates["activityLog"] = updatedLog
      batch.update(docRef, updates.filterValues { it != null })

      val outcome = awaitWriteOrQueued(batch.commit(), OperationType.UPDATE, path)
      if (outcome.isSuccess && clientId.isNotBlank() && assigneeUid.isNotBlank()) {
        db.collection("workspaces").document(workspace.id)
          .collection("clients").document(clientId)
          .update(
            mapOf(
              "assignedMemberUids" to FieldValue.arrayUnion(assigneeUid),
              "updatedAt" to FieldValue.serverTimestamp(),
            )
          )
          .addOnFailureListener { err ->
            Log.w("CrewTaskRepo", "Skipped client assignment sync for $clientId: ${err.message}")
          }
      }
      outcome
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.UPDATE, path)
      Result.failure(e)
    }
  }

  suspend fun cancelRepeatingSeries(
    workspaceId: String,
    task: CrewTask,
  ): Result<WriteOutcome> {
    val path = "workspaces/$workspaceId/tasks/${task.id}"
    return try {
      requireUserId()
      require(task.id.isNotBlank()) { "Task ID must not be blank." }
      val actorName = currentDisplayName().take(80)
      val nowMs = System.currentTimeMillis()
      val updatedLog = appendActivity(
        task.activityLog,
        actorName,
        "Cancelled repeating schedule — no further cycles will auto-create",
        nowMs,
      )
      val docRef = db.collection("workspaces").document(workspaceId)
        .collection("tasks").document(task.id)
      awaitWriteOrQueued(
        docRef.update(
          mapOf(
            "repeatActive" to false,
            "activityLog" to updatedLog,
            "updatedAt" to FieldValue.serverTimestamp(),
          )
        ),
        OperationType.UPDATE,
        path,
      )
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.UPDATE, path)
      Result.failure(e)
    }
  }

  suspend fun updateTaskByWorker(
    workspaceId: String,
    task: CrewTask,
    newStatus: TaskStatus,
    progressPercent: Int,
    workerNote: String,
  ): Result<WriteOutcome> {
    val path = "workspaces/$workspaceId/tasks/${task.id}"
    return try {
      requireUserId()
      require(task.id.isNotBlank()) { "Task ID must not be blank." }
      require(newStatus != TaskStatus.COMPLETED) {
        "Associates submit tasks for review; a Manager marks them Completed."
      }
      val actorName = currentDisplayName().take(80)
      val nowMs = System.currentTimeMillis()

      val actionText = when {
        newStatus == TaskStatus.IN_REVIEW -> "Submitted for review"
        task.taskStatus == TaskStatus.TODO && newStatus == TaskStatus.IN_PROGRESS -> "Started work"
        else -> "Updated progress to ${progressPercent.coerceIn(0, 100)}%"
      }
      val updatedLog = appendActivity(task.activityLog, actorName, actionText, nowMs)

      val updates = mutableMapOf<String, Any>(
        "status" to newStatus.name,
        "progressPercent" to progressPercent.coerceIn(0, 100).toLong(),
        "workerNote" to workerNote.trim().take(400),
        "activityLog" to updatedLog,
        "updatedAt" to FieldValue.serverTimestamp(),
      )

      if (task.startedAtEpochMs == null && (newStatus == TaskStatus.IN_PROGRESS || newStatus == TaskStatus.IN_REVIEW)) {
        updates["startedAtEpochMs"] = nowMs
      }
      if (newStatus == TaskStatus.IN_REVIEW) {
        updates["submittedAtEpochMs"] = nowMs
      }

      val docRef = db.collection("workspaces").document(workspaceId)
        .collection("tasks").document(task.id)
      awaitWriteOrQueued(docRef.update(updates), OperationType.UPDATE, path)
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.UPDATE, path)
      Result.failure(e)
    }
  }

  suspend fun deleteTask(workspaceId: String, taskId: String): Result<WriteOutcome> {
    val path = "workspaces/$workspaceId/tasks/$taskId"
    return try {
      requireUserId()
      require(taskId.isNotBlank()) { "Task ID must not be blank." }
      val docRef = db.collection("workspaces").document(workspaceId)
        .collection("tasks").document(taskId)
      awaitWriteOrQueued(docRef.delete(), OperationType.DELETE, path)
    } catch (e: CancellationException) {
      throw e
    } catch (e: Exception) {
      handleFirestoreError(e, OperationType.DELETE, path)
      Result.failure(e)
    }
  }

  private fun generateInviteCode(): String {
    val chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    val suffix = (1..6).map { chars[Random.nextInt(chars.length)] }.joinToString("")
    return "CREW-$suffix"
  }
}
