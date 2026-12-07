# AttendBox Firestore Security Specification (Phase 0)

## 1. Data Invariants

1. **Verified Identity Gate**: Every read and write operation requires a verified Google Firebase Auth user (`request.auth != null && request.auth.token.email_verified == true`). Unauthenticated or unverified-email requests are denied globally.
2. **Admin Authority Isolation**: Only users listed in `/admins/{uid}` or the one-time first-run owner (the first verified user to sign in on a fresh database, recorded in `/config/setup`) can create, update, or delete master records (`employees`, `sites`, `shifts`, `loginLookups`), list all employees/sites/shifts/punches/requests, or approve/reject correction requests.
3. **Zero-Leak Employee Credential Lookup**: `/loginLookups/{pinHash}` is strictly `get`-only (`allow list: if false`) and contains no PII. A user can only bind `/userBindings/{uid}` to an `empId` by providing a valid `pinHash` whose `/loginLookups/{pinHash}` document exists, matches `empId`, and has `active == true`.
4. **PII Isolation**: `/employees/{empId}` contains `phone` and `pinHash`. Only admins or the single authenticated user bound to `empId` may `get` that document; `list` is restricted to admins only.
5. **Least-Privilege Site & Shift Access**: Employees may `get` only sites listed in their own `employee.siteIds` and only their own assigned `employee.shiftId`. Collection-wide `list` on `sites` and `shifts` is admin-only.
6. **Punch Integrity & Immutability**: An employee punch must reference an existing employee matching their bound `empId`, an existing assigned `siteId`, set `ownerUid == request.auth.uid`, use server timestamp `serverTs == request.time`, and cannot use `mode == 'REGULARISED'`. Once created, punches cannot be updated.
7. **Regularisation Maker-Checker & Terminal State Lock**: Employees may create `PENDING` requests only for their own `empId` and `ownerUid` with `createdAt == request.time`. Only admins may update requests, strictly transitioning `PENDING` -> `APPROVED` or `REJECTED` via `affectedKeys().hasOnly(['status', 'decidedBy', 'decidedAt'])`, setting `decidedAt == request.time`, and never approving their own bound employee's request.
8. **Strict Schema & Bounds**: Every write enforces `hasAll` + `hasOnly` keys, `isValidId` path/ID matching, string `.size()` caps, bounded arrays, and strict value enums.

## 2. The "Dirty Dozen" Adversarial Payloads

1. **Unverified Email Access**: Token with `email_verified: false` attempts to read `/employees`. -> MUST be `PERMISSION_DENIED`.
2. **Blanket Employee PII Scrape**: Non-admin authenticated user attempts `list` on `/employees` or `get` on another employee's `/employees/{otherEmpId}`. -> MUST be `PERMISSION_DENIED`.
3. **Credential Hash Enumeration**: Non-admin authenticated user attempts `list` on `/loginLookups`. -> MUST be `PERMISSION_DENIED`.
4. **Forged User Binding**: Non-admin user tries to create `/userBindings/{uid}` pointing to an `empId` with a bogus `pinHash` not in `/loginLookups`. -> MUST be `PERMISSION_DENIED`.
5. **Self-Privilege Escalation**: Non-admin user tries to create `/admins/{uid}` or update `/employees/{empId}` to `role: 'admin'`. -> MUST be `PERMISSION_DENIED`.
6. **Shadow Field Injection**: Authenticated user attempts to create `/punches/{id}` containing an extra undeclared field `isVerified: true`. -> MUST be `PERMISSION_DENIED`.
7. **Punch Owner Spoofing**: Employee tries to create `/punches/{id}` with `ownerUid` set to another user's UID or `empId` set to another employee. -> MUST be `PERMISSION_DENIED`.
8. **Fake Regularised Punch by Employee**: Employee tries to create `/punches/{id}` directly with `mode: 'REGULARISED'`. -> MUST be `PERMISSION_DENIED`.
9. **Client Timestamp Forgery**: Employee tries to create `/punches/{id}` with a forged `serverTs` (client date instead of `request.time`) or `/requests/{id}` with backdated `createdAt`. -> MUST be `PERMISSION_DENIED`.
10. **Terminal State Bypass on Requests**: Admin attempts to re-open or alter a request whose `status` is already `'APPROVED'` or `'REJECTED'`. -> MUST be `PERMISSION_DENIED`.
11. **Maker-Checker Self-Approval**: Admin bound to `emp-admin` attempts to update their own `PENDING` request to `'APPROVED'`. -> MUST be `PERMISSION_DENIED`.
12. **Resource Exhaustion / ID Poisoning**: Attacker attempts to write a document with a 300-character ID or a 200KB `note` / `selfie` string exceeding schema bounds. -> MUST be `PERMISSION_DENIED`.
