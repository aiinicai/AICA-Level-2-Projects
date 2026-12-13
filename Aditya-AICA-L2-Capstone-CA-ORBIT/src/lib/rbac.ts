import "server-only";

export type Role = "PARTNER" | "MANAGER" | "SENIOR" | "STAFF" | "CLIENT";

// Higher number = more authority. Used for simple hierarchy checks
// (e.g. "can this role approve partner-review items").
const ROLE_RANK: Record<Role, number> = {
  CLIENT: 0,
  STAFF: 1,
  SENIOR: 2,
  MANAGER: 3,
  PARTNER: 4,
};

export type Action =
  | "client:create"
  | "client:delete"
  | "compliance:create"
  | "compliance:advance" // move a ComplianceItem forward in the pipeline
  | "compliance:partner-review" // approve the PARTNER_REVIEW stage
  | "task:assign"
  | "user:manage" // invite/deactivate firm users
  | "settings:manage"
  | "fee:manage" // add/edit fees, tick fees received
  | "gst:review" // record GST filing status/date/ARN and trigger its AI review note
  | "itr:review"; // record ITR filing status (Yes/No) and trigger its AI review note

type MinimalUser = { role: Role };

/**
 * Central RBAC gate. Every Server Action / Route Handler that mutates
 * tenant data should call this instead of re-deriving role logic inline.
 */
export function can(user: MinimalUser, action: Action): boolean {
  switch (action) {
    case "client:create":
    case "compliance:create":
    case "task:assign":
    case "gst:review":
    case "itr:review":
      return ROLE_RANK[user.role] >= ROLE_RANK.SENIOR;
    case "client:delete":
    case "user:manage":
    case "settings:manage":
      return user.role === "PARTNER";
    case "compliance:advance":
      return ROLE_RANK[user.role] >= ROLE_RANK.STAFF;
    case "compliance:partner-review":
    case "fee:manage":
      return ROLE_RANK[user.role] >= ROLE_RANK.MANAGER;
    default:
      return false;
  }
}

export function requireCan(user: MinimalUser, action: Action) {
  if (!can(user, action)) {
    throw new Error(`Forbidden: role ${user.role} cannot perform ${action}`);
  }
}
