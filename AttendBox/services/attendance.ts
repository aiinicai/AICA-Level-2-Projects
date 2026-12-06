// Attendance rules: location checks, late mark, next punch, daily summary.
import { DEFAULT_GPS_RADIUS_M, MAX_GPS_ACCURACY_M } from '../config';
import type { Employee, Punch, PunchType, Shift, Site, VerifyResult } from '../types';
import { db } from './db';
import { distanceM, getPosition, getPublicIp, minutesOf, todayStr } from './utils';

const mySites = (emp: Employee, sites: Site[]) => {
  const list = sites.filter((s) => emp.siteIds.includes(s.id));
  if (!list.length) throw new Error('No work site is assigned to you. Please contact admin.');
  return list;
};

export const effectiveSiteRadiusM = (site: Site) => Math.max(site.radiusM || 0, DEFAULT_GPS_RADIUS_M);

export interface GpsEvaluation {
  valid: boolean;
  site?: Site;
  lat: number;
  lng: number;
  accuracyM: number;
  distanceM?: number;
  allowedRadiusM?: number;
  reason?: string;
  result?: VerifyResult;
}

// Compare current coordinates against assigned sites' geofence radius
export function evaluateGpsPosition(
  emp: Employee,
  sites: Site[],
  coords: { latitude: number; longitude: number; accuracy: number }
): GpsEvaluation {
  const { latitude, longitude, accuracy } = coords;
  const accuracyM = Math.round(accuracy);
  const allowed = sites.filter((s) => emp.siteIds.includes(s.id));

  if (!allowed.length) {
    return {
      valid: false,
      lat: latitude,
      lng: longitude,
      accuracyM,
      reason: 'No work site is assigned to you. Please contact admin.',
    };
  }

  const gpsSites = allowed.filter((s) => s.lat !== 0 || s.lng !== 0);
  if (!gpsSites.length) {
    return {
      valid: false,
      lat: latitude,
      lng: longitude,
      accuracyM,
      reason: 'GPS location is not configured for your assigned site(s). Contact admin.',
    };
  }

  let best = gpsSites[0];
  let bestD = Infinity;
  let matched: Site | null = null;
  let matchedD = Infinity;

  for (const s of gpsSites) {
    const d = distanceM(latitude, longitude, s.lat, s.lng);
    const allowedRadius = effectiveSiteRadiusM(s);
    if (d < bestD) {
      bestD = d;
      best = s;
    }
    if (d <= allowedRadius && d < matchedD) {
      matchedD = d;
      matched = s;
    }
  }

  const targetSite = matched ?? best;
  const targetDistanceM = Math.round(matched ? matchedD : bestD);
  const allowedRadiusM = effectiveSiteRadiusM(targetSite);

  if (accuracy > MAX_GPS_ACCURACY_M) {
    return {
      valid: false,
      site: targetSite,
      lat: latitude,
      lng: longitude,
      accuracyM,
      distanceM: targetDistanceM,
      allowedRadiusM,
      reason: `GPS signal is weak (±${accuracyM} m). Move to an open area and try again.`,
    };
  }

  if (!matched) {
    return {
      valid: false,
      site: targetSite,
      lat: latitude,
      lng: longitude,
      accuracyM,
      distanceM: targetDistanceM,
      allowedRadiusM,
      reason: `You are ${targetDistanceM} m away from ${targetSite.name}. Allowed distance is ${allowedRadiusM} m.`,
    };
  }

  return {
    valid: true,
    site: matched,
    lat: latitude,
    lng: longitude,
    accuracyM,
    distanceM: targetDistanceM,
    allowedRadiusM,
    result: {
      site: matched,
      lat: latitude,
      lng: longitude,
      accuracyM,
      distanceM: targetDistanceM,
      verifiedAt: Date.now(),
    },
  };
}

// GPS check: must be inside the geofence of one of the assigned sites
export async function verifyGps(emp: Employee, sites: Site[]): Promise<VerifyResult> {
  mySites(emp, sites);
  const pos = await getPosition();
  const evaluation = evaluateGpsPosition(emp, sites, pos.coords);
  if (!evaluation.valid || !evaluation.result) {
    throw new Error(evaluation.reason || 'GPS location check failed.');
  }
  return evaluation.result;
}

// Wi-Fi check: device must be on the office network (matched by public IP)
export async function verifyWifi(emp: Employee, sites: Site[]): Promise<VerifyResult> {
  const allowed = mySites(emp, sites);
  const ip = await getPublicIp();
  const site = allowed.find((s) => s.officeIps.includes(ip));
  if (!site) {
    throw new Error(`You are not on the office Wi-Fi (network IP ${ip}). Connect to office Wi-Fi and try again.`);
  }
  return { site, ip, verifiedAt: Date.now() };
}

export function isLate(emp: Employee, shifts: Shift[], when: Date) {
  const shift = shifts.find((s) => s.id === emp.shiftId);
  if (!shift) return false;
  return when.getHours() * 60 + when.getMinutes() > minutesOf(shift.start) + shift.graceMin;
}

export async function todaysPunches(empId: string, isAdmin = false) {
  const t = todayStr();
  return (await db.punches(t, t, { isAdmin })).filter((p) => p.empId === empId).sort((a, b) => a.ts.localeCompare(b.ts));
}

export const nextType = (today: Punch[]): PunchType =>
  today.length && today[today.length - 1].type === 'IN' ? 'OUT' : 'IN';

export interface DayRow {
  empId: string;
  empName: string;
  date: string;
  firstIn?: string;
  lastOut?: string;
  hours: number;
  late: boolean;
  missingOut: boolean;
  modes: string;
  punches: number;
}

// One row per employee per day: first IN, last OUT, hours worked
export function summarise(punches: Punch[]): DayRow[] {
  const groups = new Map<string, Punch[]>();
  for (const p of punches) {
    const k = p.empId + '|' + p.date;
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k)!.push(p);
  }
  const rows: DayRow[] = [];
  groups.forEach((list) => {
    list.sort((a, b) => a.ts.localeCompare(b.ts));
    const firstIn = list.find((p) => p.type === 'IN');
    const outs = list.filter((p) => p.type === 'OUT');
    const lastOut = outs[outs.length - 1];
    const validPair = firstIn && lastOut && lastOut.ts > firstIn.ts;
    rows.push({
      empId: list[0].empId,
      empName: list[0].empName,
      date: list[0].date,
      firstIn: firstIn?.ts,
      lastOut: lastOut?.ts,
      hours: validPair ? (new Date(lastOut!.ts).getTime() - new Date(firstIn!.ts).getTime()) / 3600000 : 0,
      late: !!firstIn?.late,
      missingOut: !validPair,
      modes: Array.from(new Set(list.map((p) => p.mode))).join(' / '),
      punches: list.length,
    });
  });
  return rows.sort((a, b) => a.date.localeCompare(b.date) || a.empName.localeCompare(b.empName));
}
