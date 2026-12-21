# Permissions

Version 0.1 (draft) · 15-12-2026

Access is decided in three layers, all of which must allow an action:

1. **Role** decides what kind of action a user can take.
2. **Visibility** decides which groups, assessees and cases a user can see.
3. **Restricted-case flag** narrows a single case to a named list of users.

## 1. Roles

| Role | Who | Purpose |
|---|---|---|
| Admin (capability flag on a Partner) | One designated partner | Users, settings, sources, No-Read Zones, sender allow-list, AI modes, masters, backups. Not a substitute for partner sign-off. |
| Partner | 4 partners | Full view of their visible cases, allot owners, confirm limitation dates, approve, authorise closure |
| Senior | 2 seniors | Work tasks, review juniors, verify notices (if granted), upload documents |
| Junior | 2 juniors | Work assigned tasks, upload drafts and evidence |

A user has exactly one role (Partner, Senior, Junior). Admin is an `is_admin` flag on a Partner account (decided 15-12-2026). Admin actions are always audited separately.

**Per-user overrides (decided 15-12-2026):** when creating or editing a user, the Admin sees the role's default permissions as checkboxes and can switch any of them on or off for that user. Overrides are audit-logged. Download is on for every role by default, within visibility.

## 2. Role permission matrix

Read-only column is kept for reference only; no Read-only users at go-live, and Junior download is "V" (decided 15-12-2026).

Legend: ✓ allowed · V = only within visible cases · O = only on tasks where the user is executor, senior, junior or reviewer · — not allowed

| Action | Admin | Partner | Senior | Junior | Read-only |
|---|---|---|---|---|---|
| Manage users, roles, unlock accounts | ✓ | — | — | — | — |
| Configure sources, No-Read Zones, sender allow-list | ✓ | — | — | — | — |
| Configure AI providers and per-category mode | ✓ | view | — | — | — |
| Enter or rotate App Passwords and API keys | ✓ | — | — | — | — |
| Edit masters (manual and bulk upload) | ✓ | ✓ | Assessee, Authority only | — | — |
| Create or edit Section master contents | ✓ | ✓ | — | — | — |
| View dashboards | own data only | V | V | V | V |
| View Verification Inbox | ✓ (metadata only) | V | V if "verifier" flag | — | — |
| Approve / correct / reject a notice proposal | — | V | V if "verifier" flag | — | — |
| Create assessee from Unclassified queue | — | ✓ | V if "verifier" flag | — | — |
| Create or edit case | — | V | V | — | — |
| Set or clear restricted-case flag | — | V (accountable partner) | — | — | — |
| Allot owner / executor / reviewer | — | V | — | — | — |
| Create task or subtask | — | V | V | O (subtasks only) | — |
| Change task status | — | V | V or O | O | — |
| Move to Partner Review → Approved | — | V | — | — | — |
| Confirm statutory limitation date | — | V | — | — | — |
| Record adjournment request | — | V | V | O | — |
| Record adjournment approval | — | V | V | — | — |
| Close compliance task with acknowledgement | — | V | V | — | — |
| Partner-authorised closure (with reason) | — | V | — | — | — |
| Reopen closed task | — | V | — | — | — |
| Upload document / evidence | — | V | V | O | — |
| View / download vault document | — | V | V | O | view only if granted |
| View audit log | ✓ | V (their cases) | — | — | — |
| Edit or delete audit log | — | — | — | — | — |
| Run reports (Phase 6) | ✓ | V | V | own | V |
| Trigger backup / view health page | ✓ | view | — | — | — |

Notes:

- Admin sees the Verification Inbox metadata (file name, source, gate result) to troubleshoot intake, but cannot open notice content unless also granted Partner visibility. This keeps the technical role separate from client confidentiality.
- The "verifier" flag lets selected seniors approve notice proposals. Default: off.
- No role, including Admin, can make the system open a No-Read Zone file, call AI on it, or delete originals.

## 3. Visibility (group and assessee)

A user sees a case if any one of these is true (and the restricted flag does not exclude them):

1. User is a Partner with **all-groups** visibility (default for partners; configurable).
2. User holds a `VisibilityGrant` for the case's group.
3. User holds a `VisibilityGrant` for the case's assessee.
4. User is named on a task in the case (executor, senior, junior, reviewer) — task-level access only, not other tasks in the case unless granted.
5. User is an active substitute for someone who has access, within the substitute date range.

Groups have an **accountable partner**. That partner always sees all cases in the group. Assessees in several groups are visible through any of their groups.

Implementation: one queryset helper `visible_cases(user)` used by every list, dashboard, search, report and download view. Tests cover each rule and confirm no view bypasses it.

## 4. Restricted-case flag

- Set by the case's accountable partner (or any partner if the accountable partner is a substitute's principal and away).
- When set, only users listed in `CASE_ACCESS`, plus the accountable partner and their active substitute, can see the case, its notices, tasks and documents. Group-level and all-groups visibility no longer apply.
- Restricted cases do not appear in counts on dashboards of users without access (counts are computed through `visible_cases`).
- Daily emails to users without access never mention the case.
- Viewing a restricted case is audit-logged even for read access.
- Search results and Verification Inbox duplicate warnings for restricted cases show only "Matches a restricted case; ask <partner>", without details.

## 5. Substitutes

- A substitute is defined per person with a date range, optionally limited to one group.
- During the range, the substitute receives the principal's daily email items and escalations, and gains their visibility.
- Actions taken by a substitute are logged as "X on behalf of Y".
- Partner-only actions (confirm limitation, authorise closure) can be taken by a substitute only if the substitute is also a Partner.

## 6. Session and account rules

- Idle timeout 30 min, absolute 10 h (configurable by Admin).
- Lockout after 5 failed logins for 15 min; Admin can unlock.
- Deactivated users cannot log in; their history remains.
- Downloads are permitted per the matrix and logged in `ACCESS_LOG`.
