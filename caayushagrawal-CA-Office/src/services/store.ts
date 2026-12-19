import { 
  User, AttendanceLog, LeaveRequest, AttendanceCorrection, 
  Task, ChatMessage, Client, ComplianceItem, DSCItem, 
  UDINItem, VaultItem, ArticleshipItem, OfficeConfig 
} from '../types';

const STORAGE_KEYS = {
  CURRENT_USER: 'ca_office_current_user',
  USERS: 'ca_office_users',
  ATTENDANCE: 'ca_office_attendance',
  LEAVES: 'ca_office_leaves',
  CORRECTIONS: 'ca_office_corrections',
  TASKS: 'ca_office_tasks',
  CHATS: 'ca_office_chats',
  CLIENTS: 'ca_office_clients',
  COMPLIANCE: 'ca_office_compliance',
  DSC: 'ca_office_dsc',
  UDIN: 'ca_office_udin',
  VAULT: 'ca_office_vault',
  ARTICLESHIP: 'ca_office_articleship',
  CONFIG: 'ca_office_config',
  OFFLINE_QUEUE: 'ca_office_offline_queue'
};

const DEFAULT_CONFIG: OfficeConfig = {
  officeLat: 28.6139, // Connaught Place, New Delhi
  officeLng: 77.2090,
  allowedRadiusMeters: 500, // 500m radius
  officeStartTime: '09:30',
  graceMinutes: 15,
  halfDayHours: 4,
  weeklyOffDay: 'Sunday',
  googleAppsScriptUrl: '',
  emailNotificationsEnabled: true
};

export function getStoredConfig(): OfficeConfig {
  const data = localStorage.getItem(STORAGE_KEYS.CONFIG);
  return data ? JSON.parse(data) : DEFAULT_CONFIG;
}

export function saveStoredConfig(config: OfficeConfig): void {
  localStorage.setItem(STORAGE_KEYS.CONFIG, JSON.stringify(config));
}

export function getStoredUsers(): User[] {
  const data = localStorage.getItem(STORAGE_KEYS.USERS);
  if (!data) {
    return [];
  }
  return JSON.parse(data);
}

export function saveStoredUsers(users: User[]): void {
  localStorage.setItem(STORAGE_KEYS.USERS, JSON.stringify(users));
}

export function getStoredCurrentUser(): User | null {
  const data = localStorage.getItem(STORAGE_KEYS.CURRENT_USER);
  return data ? JSON.parse(data) : null;
}

export function setStoredCurrentUser(user: User | null): void {
  if (user) {
    localStorage.setItem(STORAGE_KEYS.CURRENT_USER, JSON.stringify(user));
  } else {
    localStorage.removeItem(STORAGE_KEYS.CURRENT_USER);
  }
}

// Attendance
export function getStoredAttendance(): AttendanceLog[] {
  const data = localStorage.getItem(STORAGE_KEYS.ATTENDANCE);
  return data ? JSON.parse(data) : [
    {
      id: 'att_1',
      userId: 'user_emp_1',
      userEmail: 'priya@caoffice.com',
      userName: 'Priya Verma (Article)',
      type: 'CHECK_IN',
      timestamp: new Date(Date.now() - 3600000 * 3).toISOString(),
      photoUrl: 'https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?w=150',
      lat: 28.6140,
      lng: 77.2091,
      distanceMeters: 15,
      status: 'ON_TIME',
      biometricVerified: true,
      isOffline: false
    }
  ];
}

export function saveStoredAttendance(logs: AttendanceLog[]): void {
  localStorage.setItem(STORAGE_KEYS.ATTENDANCE, JSON.stringify(logs));
}

// Leaves
export function getStoredLeaves(): LeaveRequest[] {
  const data = localStorage.getItem(STORAGE_KEYS.LEAVES);
  return data ? JSON.parse(data) : [];
}

export function saveStoredLeaves(leaves: LeaveRequest[]): void {
  localStorage.setItem(STORAGE_KEYS.LEAVES, JSON.stringify(leaves));
}

// Corrections
export function getStoredCorrections(): AttendanceCorrection[] {
  const data = localStorage.getItem(STORAGE_KEYS.CORRECTIONS);
  return data ? JSON.parse(data) : [];
}

export function saveStoredCorrections(corrections: AttendanceCorrection[]): void {
  localStorage.setItem(STORAGE_KEYS.CORRECTIONS, JSON.stringify(corrections));
}

// Tasks
export function getStoredTasks(): Task[] {
  const data = localStorage.getItem(STORAGE_KEYS.TASKS);
  return data ? JSON.parse(data) : [
    {
      id: 'task_1',
      title: 'GSTR-3B Filing for Q3',
      details: 'File GSTR-3B for M/s Apex Enterprises including ITC reconciliation.',
      clientName: 'M/s Apex Enterprises',
      workType: 'GST',
      assigneeId: 'user_emp_2',
      assigneeName: 'Amit Gupta (Senior Accountant)',
      assignerId: 'user_admin_1',
      assignerName: 'CA Rajesh Sharma (Admin)',
      dueDate: new Date(Date.now() + 86400000 * 2).toISOString().split('T')[0],
      priority: 'High',
      status: 'In progress',
      risk: 'High',
      comments: [
        {
          id: 'c_1',
          userId: 'user_admin_1',
          userName: 'CA Rajesh Sharma (Admin)',
          text: 'Please verify GSTR-2B matching before submission.',
          timestamp: new Date().toISOString()
        }
      ],
      isRepeating: true,
      repeatFrequency: 'MONTHLY',
      createdAt: new Date().toISOString()
    },
    {
      id: 'task_2',
      title: 'Income Tax Return Audit - XYZ Ltd',
      details: 'Tax audit report under section 44AB and ITR-6 filing.',
      clientName: 'XYZ Technologies Pvt Ltd',
      workType: 'Income Tax',
      assigneeId: 'user_emp_1',
      assigneeName: 'Priya Verma (Article)',
      assignerId: 'user_admin_1',
      assignerName: 'CA Rajesh Sharma (Admin)',
      dueDate: new Date(Date.now() + 86400000 * 5).toISOString().split('T')[0],
      priority: 'High',
      status: 'Not started',
      risk: 'Moderate',
      comments: [],
      isRepeating: false,
      createdAt: new Date().toISOString()
    }
  ];
}

export function saveStoredTasks(tasks: Task[]): void {
  localStorage.setItem(STORAGE_KEYS.TASKS, JSON.stringify(tasks));
}

// Chats
export function getStoredChats(): ChatMessage[] {
  const data = localStorage.getItem(STORAGE_KEYS.CHATS);
  return data ? JSON.parse(data) : [];
}

export function saveStoredChats(chats: ChatMessage[]): void {
  localStorage.setItem(STORAGE_KEYS.CHATS, JSON.stringify(chats));
}

// Clients
export function getStoredClients(): Client[] {
  const data = localStorage.getItem(STORAGE_KEYS.CLIENTS);
  return data ? JSON.parse(data) : [
    {
      id: 'cli_1',
      name: 'M/s Apex Enterprises',
      pan: 'AABCA1234F',
      gstin: '07AABCA1234F1Z8',
      contactPerson: 'Mr. Ramesh Apex',
      phone: '+91 98765 43210',
      email: 'ramesh@apex.com',
      personResponsibleId: 'user_emp_2',
      personResponsibleName: 'Amit Gupta (Senior Accountant)',
      outstandingFees: 15000,
      createdAt: new Date().toISOString()
    },
    {
      id: 'cli_2',
      name: 'XYZ Technologies Pvt Ltd',
      pan: 'AACXZ5678G',
      gstin: '27AACXZ5678G1Z9',
      contactPerson: 'Ms. Neha Tech',
      phone: '+91 91234 56789',
      email: 'neha@xyztech.com',
      personResponsibleId: 'user_emp_1',
      personResponsibleName: 'Priya Verma (Article)',
      outstandingFees: 45000,
      createdAt: new Date().toISOString()
    }
  ];
}

export function saveStoredClients(clients: Client[]): void {
  localStorage.setItem(STORAGE_KEYS.CLIENTS, JSON.stringify(clients));
}

// Compliance Calendar
export function getStoredCompliance(): ComplianceItem[] {
  const data = localStorage.getItem(STORAGE_KEYS.COMPLIANCE);
  return data ? JSON.parse(data) : [
    {
      id: 'comp_1',
      title: 'GSTR-3B Monthly Return',
      act: 'CGST Act, 2017',
      dueDate: '2026-01-20',
      clientId: 'cli_1',
      clientName: 'M/s Apex Enterprises',
      workType: 'GST',
      autoCreated: true,
      verifiedWithGovt: true
    },
    {
      id: 'comp_2',
      title: 'TDS Payment Q3',
      act: 'Income Tax Act, 1961',
      dueDate: '2026-01-07',
      clientId: 'cli_2',
      clientName: 'XYZ Technologies Pvt Ltd',
      workType: 'TDS',
      autoCreated: true,
      verifiedWithGovt: false
    }
  ];
}

export function saveStoredCompliance(items: ComplianceItem[]): void {
  localStorage.setItem(STORAGE_KEYS.COMPLIANCE, JSON.stringify(items));
}

// DSC Register
export function getStoredDSC(): DSCItem[] {
  const data = localStorage.getItem(STORAGE_KEYS.DSC);
  return data ? JSON.parse(data) : [
    {
      id: 'dsc_1',
      holderName: 'CA Rajesh Sharma',
      clientName: 'M/s Apex Enterprises',
      serialNumber: '5f83b210',
      expiryDate: '2026-06-15',
      status: 'Active'
    },
    {
      id: 'dsc_2',
      holderName: 'Ms. Neha Tech',
      clientName: 'XYZ Technologies Pvt Ltd',
      serialNumber: '9a71c432',
      expiryDate: '2026-01-10',
      status: 'Expiring Soon'
    }
  ];
}

export function saveStoredDSC(items: DSCItem[]): void {
  localStorage.setItem(STORAGE_KEYS.DSC, JSON.stringify(items));
}

// UDIN Register
export function getStoredUDIN(): UDINItem[] {
  const data = localStorage.getItem(STORAGE_KEYS.UDIN);
  return data ? JSON.parse(data) : [
    {
      id: 'udin_1',
      udinNumber: '26041555AAAAAB1234',
      clientName: 'M/s Apex Enterprises',
      documentType: 'Tax Audit Report 44AB',
      dateGenerated: '2026-01-05',
      amount: 25000
    }
  ];
}

export function saveStoredUDIN(items: UDINItem[]): void {
  localStorage.setItem(STORAGE_KEYS.UDIN, JSON.stringify(items));
}

// Password Vault
export function getStoredVault(): VaultItem[] {
  const data = localStorage.getItem(STORAGE_KEYS.VAULT);
  return data ? JSON.parse(data) : [];
}

export function saveStoredVault(items: VaultItem[]): void {
  localStorage.setItem(STORAGE_KEYS.VAULT, JSON.stringify(items));
}

// Articleship
export function getStoredArticleship(): ArticleshipItem[] {
  const data = localStorage.getItem(STORAGE_KEYS.ARTICLESHIP);
  return data ? JSON.parse(data) : [
    {
      id: 'art_1',
      articleName: 'Priya Verma',
      startDate: '2024-08-01',
      endDate: '2027-07-31',
      studyLeaveDaysTaken: 30,
      stipend: 12000,
      workDiarySummary: 'Completed 15 tax audits, 45 GST returns, and TDS quarterly filing.'
    }
  ];
}

export function saveStoredArticleship(items: ArticleshipItem[]): void {
  localStorage.setItem(STORAGE_KEYS.ARTICLESHIP, JSON.stringify(items));
}

// Sync with Google Apps Script
export async function syncWithAppsScript(sheetName: string, record: any): Promise<boolean> {
  const config = getStoredConfig();
  if (!config.googleAppsScriptUrl) {
    // No URL configured, store locally
    return false;
  }

  try {
    const response = await fetch(config.googleAppsScriptUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'text/plain',
      },
      body: JSON.stringify({
        action: 'SAVE_RECORD',
        payload: { sheetName, record }
      })
    });
    const result = await response.json();
    return result.success === true;
  } catch (e) {
    console.warn('Apps Script sync failed, stored locally:', e);
    return false;
  }
}
