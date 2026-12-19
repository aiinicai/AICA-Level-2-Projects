export type UserRole = 'admin' | 'employee';

export interface User {
  id: string;
  email: string;
  name: string;
  role: UserRole;
  joinCode?: string;
  active: boolean;
  createdAt: string;
}

export interface AttendanceLog {
  id: string;
  userId: string;
  userEmail: string;
  userName: string;
  type: 'CHECK_IN' | 'CHECK_OUT';
  timestamp: string;
  photoUrl: string; // base64 or Drive URL
  lat: number;
  lng: number;
  distanceMeters: number;
  status: 'ON_TIME' | 'LATE' | 'HALF_DAY' | 'OFFLINE_SYNCED';
  biometricVerified: boolean;
  isOffline: boolean;
}

export interface LeaveRequest {
  id: string;
  userId: string;
  userName: string;
  startDate: string;
  endDate: string;
  reason: string;
  type: 'CASUAL' | 'SICK' | 'EARNED' | 'STUDY';
  status: 'PENDING' | 'APPROVED' | 'REJECTED';
  appliedAt: string;
}

export interface AttendanceCorrection {
  id: string;
  userId: string;
  userName: string;
  originalTime?: string;
  requestedTime: string;
  reason: string;
  status: 'PENDING' | 'APPROVED' | 'REJECTED';
  createdAt: string;
}

export type WorkType = 'GST' | 'Income Tax' | 'TDS' | 'Audit' | 'ROC' | 'Accounts' | 'Other';
export type TaskStatus = 'Not started' | 'In progress' | 'Submitted for review' | 'Completed';
export type PriorityLevel = 'High' | 'Moderate' | 'Low';

export interface Task {
  id: string;
  title: string;
  details: string;
  clientName: string;
  workType: WorkType;
  assigneeId: string;
  assigneeName: string;
  assignerId: string;
  assignerName: string;
  dueDate: string;
  priority: PriorityLevel;
  status: TaskStatus;
  risk: 'High' | 'Moderate' | 'Low';
  completionRating?: number; // 1-5
  assignerQualityRating?: number; // 1-5
  comments: {
    id: string;
    userId: string;
    userName: string;
    text: string;
    timestamp: string;
  }[];
  isRepeating?: boolean;
  repeatFrequency?: 'MONTHLY' | 'QUARTERLY' | 'YEARLY';
  createdAt: string;
}

export interface ChatMessage {
  id: string;
  senderId: string;
  receiverId: string;
  encryptedContent: string; // AES-GCM encrypted
  iv: string;
  timestamp: string;
  read: boolean;
}

export interface Client {
  id: string;
  name: string;
  pan: string;
  gstin: string;
  contactPerson: string;
  phone: string;
  email: string;
  personResponsibleId: string;
  personResponsibleName: string;
  outstandingFees: number;
  createdAt: string;
}

export interface ComplianceItem {
  id: string;
  title: string;
  act: string; // e.g. CGST Act, Income Tax Act
  dueDate: string;
  clientId: string;
  clientName: string;
  workType: WorkType;
  autoCreated: boolean;
  verifiedWithGovt: boolean;
}

export interface DSCItem {
  id: string;
  holderName: string;
  clientName: string;
  serialNumber: string;
  expiryDate: string;
  status: 'Active' | 'Expiring Soon' | 'Expired';
}

export interface UDINItem {
  id: string;
  udinNumber: string;
  clientName: string;
  documentType: string;
  dateGenerated: string;
  amount: number;
}

export interface VaultItem {
  id: string;
  title: string;
  clientName: string;
  username: string;
  encryptedPassword: string; // Browser encrypted
  iv: string;
  authorizedUserIds: string[];
  createdAt: string;
}

export interface ArticleshipItem {
  id: string;
  articleName: string;
  startDate: string;
  endDate: string;
  studyLeaveDaysTaken: number;
  stipend: number;
  workDiarySummary: string;
}

export interface OfficeConfig {
  officeLat: number;
  officeLng: number;
  allowedRadiusMeters: number;
  officeStartTime: string; // e.g. "09:30"
  graceMinutes: number; // e.g. 15
  halfDayHours: number; // e.g. 4
  weeklyOffDay: string; // e.g. "Sunday"
  googleAppsScriptUrl: string;
  emailNotificationsEnabled: boolean;
}
