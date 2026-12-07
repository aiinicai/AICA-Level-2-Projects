export type Role = 'admin' | 'employee';
export type PunchType = 'IN' | 'OUT';
export type PunchMode = 'GPS' | 'WIFI' | 'KIOSK' | 'REGULARISED';

export interface Employee {
  id: string;
  code: string; // login ID, e.g. EMP001
  name: string;
  phone: string;
  pinHash: string;
  role: Role;
  siteIds: string[]; // sites where this person may punch
  shiftId: string;
  allowGps: boolean; // may punch with phone GPS
  allowWifi: boolean; // may punch from office Wi-Fi (phone or laptop)
  active: boolean;
}

export interface Site {
  id: string;
  name: string;
  lat: number;
  lng: number;
  radiusM: number; // geofence radius
  officeIps: string[]; // public IP(s) of the office Wi-Fi / broadband
}

export interface Shift {
  id: string;
  name: string;
  start: string; // "09:30"
  end: string; // "18:30"
  graceMin: number; // late after start + grace
}

export interface Punch {
  id: string;
  empId: string;
  empName: string;
  ownerUid?: string;
  type: PunchType;
  ts: string; // device time (ISO)
  serverTs?: string; // server time (live mode only)
  date: string; // YYYY-MM-DD
  mode: PunchMode;
  siteId: string;
  siteName: string;
  lat?: number;
  lng?: number;
  accuracyM?: number;
  distanceM?: number;
  ip?: string;
  selfie?: string; // small JPEG data URL
  late?: boolean;
  device: string;
  note?: string;
}

export interface RegRequest {
  id: string;
  empId: string;
  empName: string;
  ownerUid?: string;
  date: string;
  type: PunchType;
  time: string; // "10:05"
  reason: string;
  status: 'PENDING' | 'APPROVED' | 'REJECTED';
  createdAt: string;
  decidedBy?: string;
  decidedAt?: string;
}

export interface VerifyResult {
  site: Site;
  lat?: number;
  lng?: number;
  accuracyM?: number;
  distanceM?: number;
  ip?: string;
  verifiedAt: number;
}
