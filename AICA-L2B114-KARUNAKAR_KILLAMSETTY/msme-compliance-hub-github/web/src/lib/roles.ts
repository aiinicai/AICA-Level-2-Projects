import type { Role } from '@/api/types';

// UI-only hints mirroring the "Who" column of the contract. The server enforces.
export const PERMS = {
  refresh: ['ADMIN', 'AP'],
  import: ['ADMIN', 'AP', 'MDM'],
  rateSave: ['ADMIN'],
  rateApprove: ['APPROVER'],
  settingUpdate: ['ADMIN'],
  runCreate: ['ADMIN', 'AP'],
  runDecide: ['APPROVER'],
  taskUpdate: ['ADMIN', 'APPROVER', 'AP', 'MDM', 'PLANT'],
  vendorEdit: ['ADMIN', 'MDM'],
  reportFreeze: ['APPROVER'],
  reportDraft: ['ADMIN'],
  calendarUpdate: ['ADMIN', 'AP'],
  admin: ['ADMIN'],
  audit: ['ADMIN', 'APPROVER', 'VIEWER'],
} satisfies Record<string, Role[]>;
export type Perm = keyof typeof PERMS;

export function can(role: Role | null | undefined, perm: Perm): boolean {
  return !!role && (PERMS[perm] as Role[]).includes(role);
}

/** MDM may only upload vendor feeds. */
export const MDM_FEEDS = ['VENDOR_IDS', 'UDYAM_BATCH'];
