const {
  initializeTestEnvironment,
  assertFails,
  assertSucceeds,
} = require("@firebase/rules-unit-testing");
const { test, before, after, beforeEach } = require("node:test");
const fs = require("node:fs");

let testEnv;
const PROJECT_ID = process.env.GCP_PROJECT || "demo-no-project";
const ADMIN_UID = "admin_alice";
const SUPERVISOR_UID = "supervisor_sam";
const WORKER_UID = "worker_bob";
const OUTSIDER_UID = "outsider_eve";
const WORKSPACE_ID = "ws_ops_01";
const INVITE_CODE = "CREW7492";

const [emulatorHost, emulatorPortStr] = (process.env.FIRESTORE_EMULATOR_HOST || "127.0.0.1:8085").split(":");
const emulatorPort = parseInt(emulatorPortStr, 10);

before(async () => {
  const rules = fs.readFileSync("./firestore.rules", "utf8");
  testEnv = await initializeTestEnvironment({
    projectId: PROJECT_ID,
    firestore: {
      rules,
      host: emulatorHost,
      port: emulatorPort,
    },
  });
});

after(async () => {
  if (testEnv) {
    await testEnv.cleanup();
  }
});

beforeEach(async () => {
  if (testEnv) {
    await testEnv.clearFirestore();
  }
});

async function seedWorkspaceAndTasks() {
  const now = new Date(Date.now() - 5000);
  await testEnv.withSecurityRulesDisabled(async (ctx) => {
    const db = ctx.firestore();
    await db.collection("workspaces").doc(WORKSPACE_ID).set({
      name: "Field Ops Alpha",
      inviteCode: INVITE_CODE,
      ownerId: ADMIN_UID,
      memberUids: [ADMIN_UID, SUPERVISOR_UID, WORKER_UID],
      adminUids: [ADMIN_UID],
      supervisorUids: [SUPERVISOR_UID],
      memberDirectory: {
        [ADMIN_UID]: { name: "Alice Admin", role: "ADMIN", dept: "Operations" },
        [SUPERVISOR_UID]: { name: "Sam Supervisor", role: "SUPERVISOR", dept: "Field Lead" },
        [WORKER_UID]: { name: "Bob Worker", role: "WORKER", dept: "Technician" },
      },
      createdAt: now,
      updatedAt: now,
    });

    await db.collection("invite_codes").doc(INVITE_CODE).set({
      code: INVITE_CODE,
      workspaceId: WORKSPACE_ID,
      workspaceName: "Field Ops Alpha",
      ownerId: ADMIN_UID,
      createdAt: now,
    });

    await db.collection("workspaces").doc(WORKSPACE_ID).collection("tasks").doc("task_1").set({
      workspaceId: WORKSPACE_ID,
      title: "GSTR-1 Filing",
      description: "File monthly return for A Ltd.",
      category: "Filing",
      priority: "HIGH",
      status: "TODO",
      progressPercent: 0,
      assigneeUid: WORKER_UID,
      assigneeName: "Bob Associate",
      createdByUid: SUPERVISOR_UID,
      createdByName: "Sam Manager",
      workerNote: "",
      reviewNote: "",
      clientId: "client_a_ltd",
      clientName: "A Ltd",
      frequency: "REPEATING",
      repeatInterval: "MONTHLY",
      repeatActive: true,
      seriesId: "task_1",
      assignedAtEpochMs: Date.now() - 4000,
      pointsAwarded: 0,
      completionTimeliness: "NONE",
      activityLog: [{ at: Date.now() - 4000, actor: "Sam Manager", action: "Created monthly task for A Ltd" }],
      visibleToUids: [ADMIN_UID, SUPERVISOR_UID, WORKER_UID],
      createdAt: now,
      updatedAt: now,
    });

    await db.collection("workspaces").doc(WORKSPACE_ID).collection("tasks").doc("task_other").set({
      workspaceId: WORKSPACE_ID,
      title: "Audit Review",
      description: "Assigned to manager only.",
      category: "Audit",
      priority: "MEDIUM",
      status: "TODO",
      progressPercent: 0,
      assigneeUid: ADMIN_UID,
      assigneeName: "Alice Manager",
      createdByUid: SUPERVISOR_UID,
      createdByName: "Sam Manager",
      workerNote: "",
      reviewNote: "",
      visibleToUids: [ADMIN_UID, SUPERVISOR_UID],
      createdAt: now,
      updatedAt: now,
    });
  });
}

test("Unauthenticated requests are denied across all collections", async () => {
  await seedWorkspaceAndTasks();
  const unauthDb = testEnv.unauthenticatedContext().firestore();
  await assertFails(unauthDb.collection("users").doc(ADMIN_UID).get());
  await assertFails(unauthDb.collection("workspaces").where("memberUids", "array-contains", ADMIN_UID).get());
  await assertFails(unauthDb.collection("workspaces").doc(WORKSPACE_ID).collection("tasks").get());
  await assertFails(unauthDb.collection("invite_codes").doc(INVITE_CODE).get());
});

test("User profile enforces strict owner-only access and forbids listing", async () => {
  const adminDb = testEnv.authenticatedContext(ADMIN_UID).firestore();
  const workerDb = testEnv.authenticatedContext(WORKER_UID).firestore();
  const now = new Date(Date.now() - 1000);

  await assertSucceeds(
    adminDb.collection("users").doc(ADMIN_UID).set({
      userId: ADMIN_UID,
      displayName: "Alice Manager",
      email: "alice@example.com",
      activeWorkspaceId: WORKSPACE_ID,
      createdAt: now,
      updatedAt: now,
    })
  );

  await assertFails(workerDb.collection("users").doc(ADMIN_UID).get());
  await assertFails(adminDb.collection("users").get());
});

test("Invite code lookup allows single doc get, denies list, and allows safe self-join as ASSOCIATE", async () => {
  await seedWorkspaceAndTasks();
  const outsiderDb = testEnv.authenticatedContext(OUTSIDER_UID).firestore();
  const now = new Date(Date.now() - 1000);

  await assertSucceeds(outsiderDb.collection("invite_codes").doc(INVITE_CODE).get());
  await assertFails(outsiderDb.collection("invite_codes").get());

  await assertSucceeds(
    outsiderDb.collection("workspaces").doc(WORKSPACE_ID).update({
      memberUids: [ADMIN_UID, SUPERVISOR_UID, WORKER_UID, OUTSIDER_UID],
      [`memberDirectory.${OUTSIDER_UID}`]: { name: "Eve Joiner", role: "ASSOCIATE", dept: "Tax" },
      updatedAt: now,
    })
  );

  await testEnv.clearFirestore();
  await seedWorkspaceAndTasks();
  await assertFails(
    outsiderDb.collection("workspaces").doc(WORKSPACE_ID).update({
      memberUids: [ADMIN_UID, SUPERVISOR_UID, WORKER_UID, OUTSIDER_UID],
      [`memberDirectory.${OUTSIDER_UID}`]: { name: "Eve Joiner", role: "MANAGER", dept: "Tax" },
      updatedAt: now,
    })
  );
});

test("Role-based repeating task workflow with strict Associate isolation, timestamps, and points", async () => {
  await seedWorkspaceAndTasks();
  const adminDb = testEnv.authenticatedContext(ADMIN_UID).firestore();
  const managerDb = testEnv.authenticatedContext(SUPERVISOR_UID).firestore();
  const associateDb = testEnv.authenticatedContext(WORKER_UID).firestore();
  const outsiderDb = testEnv.authenticatedContext(OUTSIDER_UID).firestore();
  const now = new Date(Date.now() - 1000);
  const ts = Date.now() - 1000;

  await assertSucceeds(
    associateDb.collection("workspaces").doc(WORKSPACE_ID).collection("tasks")
      .where("visibleToUids", "array-contains", WORKER_UID)
      .get()
  );
  // Associate cannot read another member's task directly
  await assertFails(
    associateDb.collection("workspaces").doc(WORKSPACE_ID).collection("tasks").doc("task_other").get()
  );
  await assertFails(outsiderDb.collection("workspaces").doc(WORKSPACE_ID).collection("tasks").get());

  // Associate starts and submits with timestamps (cannot self-award points)
  await assertSucceeds(
    associateDb.collection("workspaces").doc(WORKSPACE_ID).collection("tasks").doc("task_1").update({
      status: "IN_REVIEW",
      progressPercent: 100,
      workerNote: "Filed GSTR-1 on portal.",
      startedAtEpochMs: ts - 500,
      submittedAtEpochMs: ts,
      activityLog: [{ at: ts, actor: "Bob Associate", action: "Submitted for review" }],
      updatedAt: now,
    })
  );

  await assertFails(
    associateDb.collection("workspaces").doc(WORKSPACE_ID).collection("tasks").doc("task_1").update({
      pointsAwarded: 100,
      updatedAt: now,
    })
  );

  // Manager approves with points & completion timestamp
  await assertSucceeds(
    managerDb.collection("workspaces").doc(WORKSPACE_ID).collection("tasks").doc("task_1").update({
      status: "COMPLETED",
      reviewNote: "Verified ARN.",
      completedAtEpochMs: ts,
      pointsAwarded: 40,
      completionTimeliness: "EARLY",
      repeatActive: false,
      updatedAt: now,
    })
  );

  // Terminal lock for Associate after completion
  await assertFails(
    associateDb.collection("workspaces").doc(WORKSPACE_ID).collection("tasks").doc("task_1").update({
      status: "IN_PROGRESS",
      updatedAt: now,
    })
  );

  await assertSucceeds(managerDb.collection("workspaces").doc(WORKSPACE_ID).collection("tasks").doc("task_1").delete());
  await assertSucceeds(adminDb.collection("workspaces").doc(WORKSPACE_ID).collection("tasks").doc("task_other").delete());
});

test("Workspace clients: Managers create/manage; Associates only view approved and assigned clients", async () => {
  await seedWorkspaceAndTasks();
  const managerDb = testEnv.authenticatedContext(SUPERVISOR_UID).firestore();
  const associateDb = testEnv.authenticatedContext(WORKER_UID).firestore();
  const now = new Date(Date.now() - 1000);

  await assertSucceeds(
    managerDb.collection("workspaces").doc(WORKSPACE_ID).collection("clients").doc("client_1").set({
      workspaceId: WORKSPACE_ID,
      name: "A Ltd",
      referenceCode: "GST-001",
      contactNote: "GSTR-1 Filing",
      approved: true,
      assignedMemberUids: [WORKER_UID],
      createdByUid: SUPERVISOR_UID,
      visibleToUids: [ADMIN_UID, SUPERVISOR_UID, WORKER_UID],
      createdAt: now,
      updatedAt: now,
    })
  );

  await assertSucceeds(
    managerDb.collection("workspaces").doc(WORKSPACE_ID).collection("clients").doc("client_unapproved").set({
      workspaceId: WORKSPACE_ID,
      name: "Hidden Unapproved Ltd",
      referenceCode: "GST-999",
      contactNote: "",
      approved: false,
      assignedMemberUids: [WORKER_UID],
      createdByUid: SUPERVISOR_UID,
      visibleToUids: [ADMIN_UID, SUPERVISOR_UID],
      createdAt: now,
      updatedAt: now,
    })
  );

  await assertFails(
    associateDb.collection("workspaces").doc(WORKSPACE_ID).collection("clients").doc("client_unapproved").get()
  );

  await assertFails(
    associateDb.collection("workspaces").doc(WORKSPACE_ID).collection("clients").doc("client_2").set({
      workspaceId: WORKSPACE_ID,
      name: "B Ltd",
      referenceCode: "GST-002",
      contactNote: "",
      approved: true,
      assignedMemberUids: [WORKER_UID],
      createdByUid: WORKER_UID,
      visibleToUids: [ADMIN_UID, SUPERVISOR_UID, WORKER_UID],
      createdAt: now,
      updatedAt: now,
    })
  );

  await assertSucceeds(
    associateDb.collection("workspaces").doc(WORKSPACE_ID).collection("clients")
      .where("visibleToUids", "array-contains", WORKER_UID)
      .get()
  );

  await assertSucceeds(managerDb.collection("workspaces").doc(WORKSPACE_ID).collection("clients").doc("client_1").delete());
});
