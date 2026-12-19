# EizyTask Pro

**EizyTask Pro** is an offline-first, multi-user Android task, client, and team management application built with **Kotlin**, **Jetpack Compose (Material 3)**, and **Cloud Firestore**. Designed for accounting, tax, compliance, and client-service teams, it coordinates **Managers / Team Leads** and **Associates** with instant on-device persistence and automatic cloud synchronization.

---

## Core Features

### 1. Role-Based Access & Data Isolation
- **Manager / Team Lead**
  - Creates one-time and repeating tasks (and can assign multiple clients at once).
  - Views **All Team** tasks, **Assigned by Me** tasks, **My Tasks**, or filters by any individual team member.
  - Searches globally across all team tasks and clients (e.g., searching a client name shows total tasks and who is doing what).
  - Adds, approves, edits, and deletes clients, and controls which Associates have access to each client.
  - Reviews submitted tasks (`In Review` -> `Completed` or returned for revision), cancels repeating schedules, and manages team roles and Team/Group assignments.
- **Associate**
  - Strictly isolated view: sees **only** tasks assigned to themselves and clients that are both **approved** and **assigned** to them.
  - Updates task progress offline (`To Do` -> `In Progress` -> `In Review`) with completion notes.
  - Tracks personal KPIs, points earned, and appraisal tier progress in **My Impact Pulse**.

### 2. Client-Centric Task Tracking
- Create a client directory (e.g., *A Ltd*, *C Ltd*, with GSTIN/reference codes and filing notes).
- Select one or multiple clients from a dropdown when creating tasks (e.g., assigning *GSTR-1 Filing* across multiple clients simultaneously).
- Client cards and detail sheets display active, overdue, and completed counts plus an assignee breakdown showing who is handling each task.

### 3. One-Time & Repeating Tasks with Next-Cycle Deferral
- Supports **One-Time** and **Repeating** (`Weekly`, `Monthly`, `Quarterly`, `Yearly`) tasks.
- When a repeating task is completed, the next period's task is scheduled automatically with a deferred start window (`cycleStartEpochMs`) so upcoming cycles (such as January when December is completed early) stay out of active pending lists and notifications until the new period opens.
- Managers can preview upcoming scheduled cycles via the **Next Cycle** dialog or cancel a repeating series at any time.

### 4. Persistent Due & Overdue Reminders
- Tasks due today or overdue trigger persistent local Android notifications (`FLAG_NO_CLEAR`) that remain active until the task is completed or no longer overdue.
- Reminders automatically restore across device reboots via `TaskNotificationReceiver`.

### 5. Performance Points & Appraisal System
- Associates earn points upon Manager approval based on task priority (`Low` 10, `Medium` 15, `High` 20, `Urgent` 25), repeating compliance bonus (`+5 pts`), and submission timeliness:
  - **Before Time (24h+ early):** `+15 bonus pts`
  - **On Time (on due date):** `+10 bonus pts`
  - **After Due Date:** `50% base pts`
- Timeliness locks to the Associate's submission timestamp so Manager approval delays never penalize staff.
- Points map directly to appraisal/incentive tiers (**Bronze**, **Silver**, **Gold**, **Platinum**).

### 6. Offline-First Cache & Cloud Sync
- Powered by a **100 MB on-device Firestore persistent cache**.
- Tasks, progress updates, and notes work seamlessly without internet and queue automatically (`Pending local mutations`), syncing with Cloud Firestore as soon as connectivity returns.
- Live sync indicators (**Cloud Synced**, **Pending Sync**, **Offline Cache**) keep every user informed.

### 7. Multi-Workspace Teams & Sub-Groups
- Managers can create separate **Workspaces** (each acting as an independent team or practice with its own invite code, clients, and tasks) and switch between them.
- Within a workspace, Managers can assign **Team / Group** labels (e.g., *GST Team*, *Audit Desk*, *Tax Advisory*) to each member.

---

## Tech Stack

- **Language:** Kotlin
- **UI:** Jetpack Compose, Material Design 3 (`CrewTaskTheme`), Adaptive layouts (`NavigationBar` / `NavigationRail`)
- **Architecture:** MVVM + Repository pattern (`ViewModel`, `StateFlow`, Kotlin Coroutines & Flow)
- **Authentication:** Firebase Authentication with Google Sign-In via Jetpack `CredentialManager`
- **Database & Sync:** Cloud Firestore (named database with 100 MB persistent local cache & offline queue)
- **Security:** Zero-trust Firestore Security Rules (`firestore.rules`) enforcing workspace membership, Manager vs. Associate isolation, and schema validation
- **Notifications:** Android `NotificationManager` + `BroadcastReceiver` (`BOOT_COMPLETED`, `MY_PACKAGE_REPLACED`)

---

## Project Structure

```text
├── app/src/main/
│   ├── AndroidManifest.xml
│   ├── res/values/strings.xml                # App name ("EizyTask Pro") & copy
│   └── java/com/example/
│       ├── MainActivity.kt                   # App shell, tabs (Overview landing, Tasks, Clients, Team, Workspace)
│       ├── auth/GoogleSignInHelper.kt        # Credential Manager Google Sign-In & Sign-Out
│       ├── data/
│       │   ├── CrewTaskRepository.kt         # Firestore offline cache, queries, batch writes, points & cycles
│       │   ├── ConnectivityObserver.kt       # Live network state monitoring
│       │   └── FirestoreErrorHandler.kt      # Structured Firestore error diagnostics
│       ├── model/CrewModels.kt               # UserRole, CrewTask, Workspace, WorkspaceClient, PointsCalculator
│       ├── notifications/
│       │   ├── TaskNotificationHelper.kt     # Non-clearable Due Today / Overdue notification engine
│       │   └── TaskNotificationReceiver.kt   # Boot & app-update reminder resync
│       ├── ui/
│       │   ├── components/CrewComponents.kt  # CompactSearchBar, TaskCard, badges, SyncStatusPill
│       │   ├── screens/
│       │   │   ├── AuthScreen.kt             # Google Sign-In landing screen
│       │   │   ├── WorkspaceOnboardingScreen.kt # Create Team or Join with Invite Code
│       │   │   ├── OverviewScreen.kt         # Landing dashboard: Rewards, Pulse, KPIs & Trackers
│       │   │   ├── TasksScreen.kt            # Scope/status filters, Manager team search, task board
│       │   │   ├── ClientsScreen.kt          # Client directory, approval/assignment, per-client hub
│       │   │   ├── TeamScreen.kt             # Invite sharing, Team/Group & role management
│       │   │   ├── ProfileScreen.kt          # Account info, workspace switcher & Create/Join
│       │   │   └── TaskModals.kt             # Create/Edit task modal & Task detail execution/review sheet
│       │   └── theme/                        # Color, Theme, Typography
│       └── viewmodel/CrewTaskViewModel.kt    # Reactive UI state, role isolation & filter management
├── firebase-blueprint.json                   # Firestore schema & data model blueprint
├── firebase.json                             # Named Firestore database & rules mapping
├── firestore.rules                           # Zero-trust Firestore security rules
├── firestore.test.js                         # Security rules test suite
└── metadata.json                             # AI Studio app metadata
```

---

## Setup & Deployment Guide

### Running in Google AI Studio
1. Open the app in the streaming Android emulator or export the APK/AAB via the AI Studio menu.
2. **Sign in with Google** as your first account—create a Workspace to become its **Manager (Team Lead)**.
3. Open the **Team** tab and share the generated invite code (e.g., `CREW-XXXXXX`) with Associates.
4. Once Associates join using the invite code, use **Team -> Manage** to confirm their role and assign their **Team / Group**.
5. Add clients in the **Clients** tab (mark as **Approved** and select assigned Associates), then tap **`+`** on the **Tasks** tab to assign one-time or repeating tasks.

### Exporting to Android Studio / GitHub
If you export the project to run locally or publish to Google Play:
1. Ensure `app/google-services.json` is configured for your Firebase project and **Google Sign-In** is enabled in Firebase Authentication (with your debug and release **SHA-1 / SHA-256** fingerprints registered in Firebase Console).
2. Confirm `app/src/main/res/values/strings.xml` contains your target `firestore_database_id` and `default_web_client_id` (generated by Google Services / Firebase setup).
3. Deploy Firestore security rules before production use:
   ```bash
   firebase deploy --only firestore:rules
   ```
4. Build a debug or release bundle using Gradle:
   ```bash
   ./gradlew :app:assembleDebug
   # or for Play Store release:
   ./gradlew :app:bundleRelease
   ```
