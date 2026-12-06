// Cloud data layer backed by Firebase Firestore with hardened security rules compliance.
import type { User } from 'firebase/auth';
import {
  collection,
  deleteDoc,
  doc,
  getDoc,
  getDocFromServer,
  getDocs,
  query,
  serverTimestamp,
  setDoc,
  updateDoc,
  where,
  writeBatch,
} from 'firebase/firestore';
import { DEFAULT_GPS_RADIUS_M } from '../config';
import { auth, firestore, handleFirestoreError, OperationType } from '../firebase';
import type { Employee, Punch, RegRequest, Shift, Site } from '../types';
import { hashPin } from './utils';

export type Coll = 'employees' | 'sites' | 'shifts' | 'punches' | 'requests';

export const CLOUD = true;

// Strip undefined keys before Firestore writes.
const clean = <T,>(d: T): T => JSON.parse(JSON.stringify(d));
const clamp = (s: string, max: number) => s.trim().slice(0, max);

function toIso(val: any): string {
  if (!val) return '';
  if (typeof val === 'string') return val;
  if (typeof val?.toDate === 'function') return val.toDate().toISOString();
  return '';
}

function mapPunch(raw: any): Punch {
  return {
    ...raw,
    serverTs: raw.serverTs ? toIso(raw.serverTs) : undefined,
  } as Punch;
}

function mapRequest(raw: any): RegRequest {
  return {
    ...raw,
    createdAt: toIso(raw.createdAt),
    decidedAt: raw.decidedAt ? toIso(raw.decidedAt) : undefined,
  } as RegRequest;
}

export const db = {
  // Admin check with "first sign-in claims ownership" bootstrap.
  // No admin e-mail is hard-coded. On a brand-new database the first verified Google user
  // to sign in becomes the admin (config/setup + admins/{uid} are written in one atomic batch,
  // and firestore.rules lets only ONE such claim succeed). Everyone after that is a normal user
  // unless an existing admin adds them.
  async checkCloudAdmin(user: User): Promise<boolean> {
    if (!user.emailVerified || !user.email) return false;
    const adminRef = doc(firestore, 'admins', user.uid);
    const setupRef = doc(firestore, 'config', 'setup');
    try {
      const snap = await getDocFromServer(adminRef);
      if (snap.exists()) return true;
      const setup = await getDocFromServer(setupRef);
      if (setup.exists()) return false; // database already claimed by another admin
    } catch (error) {
      handleFirestoreError(error, OperationType.GET, `admins/${user.uid}`);
    }
    try {
      const batch = writeBatch(firestore);
      batch.set(setupRef, { ownerUid: user.uid, createdAt: serverTimestamp() });
      batch.set(adminRef, { uid: user.uid, email: user.email, createdAt: serverTimestamp() });
      await batch.commit();
      return true;
    } catch {
      return false; // someone else claimed it first
    }
  },

  async getBoundEmployee(): Promise<Employee | null> {
    const uid = auth.currentUser?.uid;
    if (!uid) return null;
    try {
      const bindSnap = await getDoc(doc(firestore, 'userBindings', uid));
      if (!bindSnap.exists()) return null;
      const { empId } = bindSnap.data() as { empId: string };
      const empSnap = await getDoc(doc(firestore, 'employees', empId));
      if (!empSnap.exists()) return null;
      const emp = empSnap.data() as Employee;
      return emp.active ? emp : null;
    } catch (error) {
      handleFirestoreError(error, OperationType.GET, `userBindings/${uid}`);
    }
  },

  async clearBinding(): Promise<void> {
    const uid = auth.currentUser?.uid;
    if (!uid) return;
    try {
      await deleteDoc(doc(firestore, 'userBindings', uid));
    } catch (error) {
      handleFirestoreError(error, OperationType.DELETE, `userBindings/${uid}`);
    }
  },

  async loginWithPin(code: string, pin: string): Promise<{ employee: Employee | null; inactive?: boolean }> {
    const uid = auth.currentUser?.uid;
    if (!uid) throw new Error('Please sign in with Google first.');
    const cleanCode = code.trim().toUpperCase();
    const cleanPin = pin.trim();
    const pinHash = await hashPin(cleanCode, cleanPin);

    let lookupSnap;
    try {
      lookupSnap = await getDocFromServer(doc(firestore, 'loginLookups', pinHash));
    } catch (error) {
      handleFirestoreError(error, OperationType.GET, `loginLookups/${pinHash}`);
    }

    if (!lookupSnap.exists()) return { employee: null };
    const lookup = lookupSnap.data() as { empId: string; code: string; active: boolean };
    if (lookup.code !== cleanCode) return { employee: null };
    if (!lookup.active) return { employee: null, inactive: true };

    try {
      await setDoc(doc(firestore, 'userBindings', uid), {
        uid,
        empId: lookup.empId,
        pinHash,
        updatedAt: serverTimestamp(),
      });
    } catch (error) {
      handleFirestoreError(error, OperationType.WRITE, `userBindings/${uid}`);
    }

    try {
      const empSnap = await getDocFromServer(doc(firestore, 'employees', lookup.empId));
      if (!empSnap.exists()) return { employee: null };
      const emp = empSnap.data() as Employee;
      if (!emp.active) return { employee: null, inactive: true };
      return { employee: emp };
    } catch (error) {
      handleFirestoreError(error, OperationType.GET, `employees/${lookup.empId}`);
    }
  },

  async syncAllLoginLookups(employees: Employee[]): Promise<number> {
    let synced = 0;
    for (const emp of employees) {
      if (!emp.id || !/^[a-f0-9]{64}$/.test(emp.pinHash)) continue;
      await this.saveEmployee(emp);
      synced++;
    }
    return synced;
  },

  getLegacyDemoSummary(): { employees: number; sites: number; shifts: number } {
    try {
      const read = (k: string) => {
        const raw = localStorage.getItem('ab_v1_' + k);
        if (!raw) return [];
        const parsed = JSON.parse(raw);
        return Array.isArray(parsed) ? parsed : [];
      };
      return {
        employees: read('employees').length,
        sites: read('sites').length,
        shifts: read('shifts').length,
      };
    } catch {
      return { employees: 0, sites: 0, shifts: 0 };
    }
  },

  async importLegacyDemoData(existingCodes: string[] = []): Promise<{ employees: number; sites: number; shifts: number }> {
    const read = <T,>(k: string): T[] => {
      try {
        const raw = localStorage.getItem('ab_v1_' + k);
        const parsed = raw ? JSON.parse(raw) : [];
        return Array.isArray(parsed) ? parsed : [];
      } catch {
        return [];
      }
    };

    const validId = (id: unknown) => typeof id === 'string' && /^[a-zA-Z0-9_\-]{1,128}$/.test(id);
    const validTime = (t: unknown) => typeof t === 'string' && /^[0-2][0-9]:[0-5][0-9]$/.test(t);

    const legacyShifts = read<Shift>('shifts');
    const legacySites = read<Site>('sites');
    const legacyEmps = read<Employee>('employees');

    let shiftsCount = 0;
    for (const sh of legacyShifts) {
      if (!validId(sh.id) || !sh.name?.trim()) continue;
      await this.saveShift({
        id: sh.id,
        name: sh.name.trim(),
        start: validTime(sh.start) ? sh.start : '09:30',
        end: validTime(sh.end) ? sh.end : '18:30',
        graceMin: Number(sh.graceMin) || 0,
      });
      shiftsCount++;
    }

    let sitesCount = 0;
    for (const s of legacySites) {
      if (!validId(s.id) || !s.name?.trim()) continue;
      await this.saveSite({
        id: s.id,
        name: s.name.trim(),
        lat: Number(s.lat) || 0,
        lng: Number(s.lng) || 0,
        radiusM: Math.max(DEFAULT_GPS_RADIUS_M, Number(s.radiusM) || DEFAULT_GPS_RADIUS_M),
        officeIps: Array.isArray(s.officeIps) ? s.officeIps : [],
      });
      sitesCount++;
    }

    const usedCodes = new Set(existingCodes.map((c) => c.trim().toUpperCase()));
    let empsCount = 0;
    for (const e of legacyEmps) {
      const code = (e.code || '').trim().toUpperCase();
      if (!validId(e.id) || !code || !e.name?.trim() || !/^[a-f0-9]{64}$/.test(e.pinHash || '')) continue;
      if (usedCodes.has(code)) continue;
      await this.saveEmployee({
        id: e.id,
        code,
        name: e.name.trim(),
        phone: e.phone || '',
        pinHash: e.pinHash,
        role: e.role === 'admin' ? 'admin' : 'employee',
        siteIds: Array.isArray(e.siteIds) ? e.siteIds.filter(validId) : [],
        shiftId: validId(e.shiftId) ? e.shiftId : '',
        allowGps: Boolean(e.allowGps),
        allowWifi: Boolean(e.allowWifi),
        active: Boolean(e.active),
      });
      usedCodes.add(code);
      empsCount++;
    }

    ['employees', 'sites', 'shifts', 'punches', 'requests'].forEach((k) => localStorage.removeItem('ab_v1_' + k));
    return { employees: empsCount, sites: sitesCount, shifts: shiftsCount };
  },

  async loadEmployeeWorkspace(emp: Employee): Promise<{ sites: Site[]; shifts: Shift[] }> {
    const siteSnaps = await Promise.all(
      (emp.siteIds || []).slice(0, 50).map(async (siteId) => {
        try {
          return await getDoc(doc(firestore, 'sites', siteId));
        } catch (error) {
          handleFirestoreError(error, OperationType.GET, `sites/${siteId}`);
        }
      })
    );
    const sites = siteSnaps.filter((s) => s.exists()).map((s) => s.data() as Site);

    const shifts: Shift[] = [];
    if (emp.shiftId) {
      try {
        const shiftSnap = await getDoc(doc(firestore, 'shifts', emp.shiftId));
        if (shiftSnap.exists()) shifts.push(shiftSnap.data() as Shift);
      } catch (error) {
        handleFirestoreError(error, OperationType.GET, `shifts/${emp.shiftId}`);
      }
    }
    return { sites, shifts };
  },

  async list<T>(c: Coll): Promise<T[]> {
    try {
      const snap = await getDocs(collection(firestore, c));
      if (c === 'punches') return snap.docs.map((d) => mapPunch(d.data())) as unknown as T[];
      if (c === 'requests') return snap.docs.map((d) => mapRequest(d.data())) as unknown as T[];
      return snap.docs.map((d) => d.data() as T);
    } catch (error) {
      handleFirestoreError(error, OperationType.LIST, c);
    }
  },

  async listMyRequests(): Promise<RegRequest[]> {
    const uid = auth.currentUser?.uid;
    if (!uid) return [];
    try {
      const q = query(collection(firestore, 'requests'), where('ownerUid', '==', uid));
      const snap = await getDocs(q);
      return snap.docs.map((d) => mapRequest(d.data()));
    } catch (error) {
      handleFirestoreError(error, OperationType.LIST, 'requests');
    }
  },

  async saveEmployee(emp: Employee, oldPinHash?: string): Promise<void> {
    const sanitized: Employee = {
      id: emp.id,
      code: clamp(emp.code, 32).toUpperCase(),
      name: clamp(emp.name, 120),
      phone: clamp(emp.phone || '', 32),
      pinHash: emp.pinHash,
      role: emp.role,
      siteIds: (emp.siteIds || []).slice(0, 50),
      shiftId: (emp.shiftId || '').slice(0, 128),
      allowGps: Boolean(emp.allowGps),
      allowWifi: Boolean(emp.allowWifi),
      active: Boolean(emp.active),
    };

    try {
      const batch = writeBatch(firestore);
      batch.set(doc(firestore, 'employees', sanitized.id), sanitized);
      batch.set(doc(firestore, 'loginLookups', sanitized.pinHash), {
        empId: sanitized.id,
        code: sanitized.code,
        active: sanitized.active,
      });
      if (oldPinHash && oldPinHash !== sanitized.pinHash) {
        batch.delete(doc(firestore, 'loginLookups', oldPinHash));
      }
      await batch.commit();
    } catch (error) {
      handleFirestoreError(error, OperationType.WRITE, `employees/${sanitized.id}`);
    }
  },

  async saveSite(site: Site): Promise<void> {
    const sanitized: Site = {
      id: site.id,
      name: clamp(site.name, 120),
      lat: Math.max(-90, Math.min(90, Number(site.lat) || 0)),
      lng: Math.max(-180, Math.min(180, Number(site.lng) || 0)),
      radiusM: Math.max(20, Math.min(50000, Number(site.radiusM) || DEFAULT_GPS_RADIUS_M)),
      officeIps: (site.officeIps || [])
        .map((ip) => clamp(ip, 64))
        .filter(Boolean)
        .slice(0, 20),
    };
    try {
      await setDoc(doc(firestore, 'sites', sanitized.id), sanitized);
    } catch (error) {
      handleFirestoreError(error, OperationType.WRITE, `sites/${sanitized.id}`);
    }
  },

  async saveShift(shift: Shift): Promise<void> {
    const sanitized: Shift = {
      id: shift.id,
      name: clamp(shift.name, 80),
      start: shift.start.slice(0, 5),
      end: shift.end.slice(0, 5),
      graceMin: Math.max(0, Math.min(240, Number(shift.graceMin) || 0)),
    };
    try {
      await setDoc(doc(firestore, 'shifts', sanitized.id), sanitized);
    } catch (error) {
      handleFirestoreError(error, OperationType.WRITE, `shifts/${sanitized.id}`);
    }
  },

  async savePunch(punch: Punch): Promise<void> {
    const uid = auth.currentUser?.uid;
    if (!uid) throw new Error('Not signed in.');
    const d: any = clean({
      ...punch,
      empName: clamp(punch.empName, 120),
      ownerUid: punch.ownerUid || uid,
      siteId: (punch.siteId || '').slice(0, 128),
      siteName: clamp(punch.siteName || 'Office', 120),
      device: clamp(punch.device || 'Web', 120),
      ip: punch.ip ? clamp(punch.ip, 64) : undefined,
      selfie: punch.selfie ? punch.selfie.slice(0, 100000) : undefined,
      note: punch.note ? clamp(punch.note, 500) : undefined,
    });
    try {
      await setDoc(doc(firestore, 'punches', d.id), { ...d, serverTs: serverTimestamp() });
    } catch (error) {
      handleFirestoreError(error, OperationType.CREATE, `punches/${d.id}`);
    }
  },

  async createRequest(req: RegRequest): Promise<void> {
    const uid = auth.currentUser?.uid;
    if (!uid) throw new Error('Not signed in.');
    const payload = {
      id: req.id,
      empId: req.empId,
      empName: clamp(req.empName, 120),
      ownerUid: uid,
      date: req.date,
      type: req.type,
      time: req.time.slice(0, 5),
      reason: clamp(req.reason, 500),
      status: 'PENDING' as const,
      createdAt: serverTimestamp(),
    };
    try {
      await setDoc(doc(firestore, 'requests', payload.id), payload);
    } catch (error) {
      handleFirestoreError(error, OperationType.CREATE, `requests/${payload.id}`);
    }
  },

  async decideRequest(requestId: string, status: 'APPROVED' | 'REJECTED', decidedBy: string): Promise<void> {
    try {
      await updateDoc(doc(firestore, 'requests', requestId), {
        status,
        decidedBy: clamp(decidedBy, 120),
        decidedAt: serverTimestamp(),
      });
    } catch (error) {
      handleFirestoreError(error, OperationType.UPDATE, `requests/${requestId}`);
    }
  },

  async findBoundUidForEmployee(empId: string): Promise<string | undefined> {
    try {
      const q = query(collection(firestore, 'userBindings'), where('empId', '==', empId));
      const snap = await getDocs(q);
      if (snap.empty) return undefined;
      return (snap.docs[0].data() as { uid: string }).uid;
    } catch {
      return undefined;
    }
  },

  async save<T extends { id: string }>(c: Coll, docData: T): Promise<void> {
    if (c === 'employees') return this.saveEmployee(docData as unknown as Employee);
    if (c === 'sites') return this.saveSite(docData as unknown as Site);
    if (c === 'shifts') return this.saveShift(docData as unknown as Shift);
    if (c === 'punches') return this.savePunch(docData as unknown as Punch);
    if (c === 'requests') return this.createRequest(docData as unknown as RegRequest);
  },

  async remove(c: Coll, id: string): Promise<void> {
    try {
      await deleteDoc(doc(firestore, c, id));
    } catch (error) {
      handleFirestoreError(error, OperationType.DELETE, `${c}/${id}`);
    }
  },

  // Punches between two dates (YYYY-MM-DD, inclusive)
  async punches(from: string, to: string, options?: { isAdmin?: boolean }): Promise<Punch[]> {
    const uid = auth.currentUser?.uid;
    if (!uid) return [];
    try {
      if (options?.isAdmin) {
        const q = query(collection(firestore, 'punches'), where('date', '>=', from), where('date', '<=', to));
        const snap = await getDocs(q);
        return snap.docs.map((d) => mapPunch(d.data()));
      }
      // Single-field equality query on ownerUid avoids composite index requirement and satisfies Query Enforcer rule
      const q = query(collection(firestore, 'punches'), where('ownerUid', '==', uid));
      const snap = await getDocs(q);
      return snap.docs.map((d) => mapPunch(d.data())).filter((p) => p.date >= from && p.date <= to);
    } catch (error) {
      handleFirestoreError(error, OperationType.LIST, 'punches');
    }
  },
};
