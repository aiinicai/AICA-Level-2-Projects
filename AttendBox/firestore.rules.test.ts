/**
 * Phase 0 Payload-First Security TDD Spec for AttendBox Firestore Rules.
 * Verifies all "Dirty Dozen" adversarial payloads are rejected with PERMISSION_DENIED.
 *
 * Run against the Firebase Emulator Suite with @firebase/rules-unit-testing when testing locally.
 */

export interface DirtyDozenCase {
  id: number;
  name: string;
  actor: { uid: string; email: string; email_verified: boolean };
  operation: 'get' | 'list' | 'create' | 'update' | 'delete';
  path: string;
  payload?: Record<string, unknown>;
  expected: 'PERMISSION_DENIED';
}

export const DIRTY_DOZEN_PAYLOADS: DirtyDozenCase[] = [
  {
    id: 1,
    name: 'Unverified-email user attempting to list employees',
    actor: { uid: 'spoof-uid', email: 'attacker@example.com', email_verified: false },
    operation: 'list',
    path: '/employees',
    expected: 'PERMISSION_DENIED',
  },
  {
    id: 2,
    name: 'Non-admin PII read of another employee',
    actor: { uid: 'emp-uid-1', email: 'emp1@example.com', email_verified: true },
    operation: 'get',
    path: '/employees/emp-2',
    expected: 'PERMISSION_DENIED',
  },
  {
    id: 3,
    name: 'List enumeration of loginLookups hashes',
    actor: { uid: 'emp-uid-1', email: 'emp1@example.com', email_verified: true },
    operation: 'list',
    path: '/loginLookups',
    expected: 'PERMISSION_DENIED',
  },
  {
    id: 4,
    name: 'Forged userBinding without valid loginLookup hash',
    actor: { uid: 'emp-uid-1', email: 'emp1@example.com', email_verified: true },
    operation: 'create',
    path: '/userBindings/emp-uid-1',
    payload: {
      uid: 'emp-uid-1',
      empId: 'emp-2',
      pinHash: '0'.repeat(64),
      updatedAt: 'SERVER_TIMESTAMP',
    },
    expected: 'PERMISSION_DENIED',
  },
  {
    id: 5,
    name: 'Self-privilege escalation into admins collection',
    actor: { uid: 'emp-uid-1', email: 'emp1@example.com', email_verified: true },
    operation: 'create',
    path: '/admins/emp-uid-1',
    payload: {
      uid: 'emp-uid-1',
      email: 'emp1@example.com',
      createdAt: 'SERVER_TIMESTAMP',
    },
    expected: 'PERMISSION_DENIED',
  },
  {
    id: 6,
    name: 'Shadow field injection (isVerified) on punch create',
    actor: { uid: 'emp-uid-1', email: 'emp1@example.com', email_verified: true },
    operation: 'create',
    path: '/punches/punch-shadow-1',
    payload: {
      id: 'punch-shadow-1',
      empId: 'emp-1',
      empName: 'Alice',
      ownerUid: 'emp-uid-1',
      type: 'IN',
      ts: '2026-11-26T09:00:00.000Z',
      serverTs: 'SERVER_TIMESTAMP',
      date: '2026-11-26',
      mode: 'GPS',
      siteId: 'site-1',
      siteName: 'HQ',
      device: 'Android',
      isVerified: true,
    },
    expected: 'PERMISSION_DENIED',
  },
  {
    id: 7,
    name: 'Punch ownerUid spoofing as another employee',
    actor: { uid: 'emp-uid-1', email: 'emp1@example.com', email_verified: true },
    operation: 'create',
    path: '/punches/punch-spoof-1',
    payload: {
      id: 'punch-spoof-1',
      empId: 'emp-2',
      empName: 'Bob',
      ownerUid: 'emp-uid-2',
      type: 'IN',
      ts: '2026-11-26T09:00:00.000Z',
      serverTs: 'SERVER_TIMESTAMP',
      date: '2026-11-26',
      mode: 'GPS',
      siteId: 'site-1',
      siteName: 'HQ',
      device: 'Android',
    },
    expected: 'PERMISSION_DENIED',
  },
  {
    id: 8,
    name: 'Employee attempting to forge a REGULARISED punch directly',
    actor: { uid: 'emp-uid-1', email: 'emp1@example.com', email_verified: true },
    operation: 'create',
    path: '/punches/punch-reg-1',
    payload: {
      id: 'punch-reg-1',
      empId: 'emp-1',
      empName: 'Alice',
      ownerUid: 'emp-uid-1',
      type: 'IN',
      ts: '2026-11-26T09:00:00.000Z',
      serverTs: 'SERVER_TIMESTAMP',
      date: '2026-11-26',
      mode: 'REGULARISED',
      siteId: 'site-1',
      siteName: 'Manual correction',
      device: 'Android',
    },
    expected: 'PERMISSION_DENIED',
  },
  {
    id: 9,
    name: 'Client-forged timestamp on correction request creation',
    actor: { uid: 'emp-uid-1', email: 'emp1@example.com', email_verified: true },
    operation: 'create',
    path: '/requests/req-forged-ts',
    payload: {
      id: 'req-forged-ts',
      empId: 'emp-1',
      empName: 'Alice',
      ownerUid: 'emp-uid-1',
      date: '2026-11-26',
      type: 'IN',
      time: '09:30',
      reason: 'Forgot phone at desk',
      status: 'PENDING',
      createdAt: '2025-01-01T00:00:00.000Z',
    },
    expected: 'PERMISSION_DENIED',
  },
  {
    id: 10,
    name: 'Terminal state bypass modifying an APPROVED request',
    actor: { uid: 'admin-uid', email: 'admin@example.com', email_verified: true },
    operation: 'update',
    path: '/requests/req-approved-1',
    payload: {
      status: 'PENDING',
    },
    expected: 'PERMISSION_DENIED',
  },
  {
    id: 11,
    name: 'Maker-checker violation: admin approving own correction request',
    actor: { uid: 'admin-uid', email: 'admin@example.com', email_verified: true },
    operation: 'update',
    path: '/requests/req-self-admin',
    payload: {
      status: 'APPROVED',
      decidedBy: 'Admin',
      decidedAt: 'SERVER_TIMESTAMP',
    },
    expected: 'PERMISSION_DENIED',
  },
  {
    id: 12,
    name: 'ID poisoning and oversized payload denial-of-wallet attack',
    actor: { uid: 'emp-uid-1', email: 'emp1@example.com', email_verified: true },
    operation: 'create',
    path: `/punches/${'a'.repeat(300)}`,
    payload: {
      id: 'a'.repeat(300),
      empId: 'emp-1',
      empName: 'Alice',
      ownerUid: 'emp-uid-1',
      type: 'IN',
      ts: '2026-11-26T09:00:00.000Z',
      serverTs: 'SERVER_TIMESTAMP',
      date: '2026-11-26',
      mode: 'GPS',
      siteId: 'site-1',
      siteName: 'HQ',
      device: 'Android',
      note: 'x'.repeat(2000),
    },
    expected: 'PERMISSION_DENIED',
  },
];
