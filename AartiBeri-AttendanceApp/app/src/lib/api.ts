export interface ApiResponse {
  ok: boolean;
  code?: string;
  message?: string;
}

export class ApiError extends Error {
  readonly code: string;

  constructor(code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.code = code;
  }
}

const webhookUrl =
  import.meta.env["VITE_N8N_WEBHOOK_URL"] ||
  "https://YOUR-N8N-INSTANCE/webhook/ab-attendance";

export async function post<T extends ApiResponse>(body: Record<string, unknown>): Promise<T> {
  let response: Response;
  try {
    response = await fetch(webhookUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error("Could not connect. Please try again.");
  }

  let data: T;
  try {
    data = (await response.json()) as T;
  } catch {
    throw new Error("Could not connect. Please try again.");
  }

  if (!response.ok || !data.ok) {
    throw new ApiError(data.code ?? "REQUEST_FAILED", data.message ?? "Please try again.");
  }

  return data;
}

export interface Session {
  employeeId: string;
  name: string;
  role: "Staff" | "Admin";
  shiftStart: string;
  token: string;
}

export interface StatusResponse extends ApiResponse {
  state: "NOT_IN" | "IN" | "DONE";
  inTime?: string | null;
  outTime?: string | null;
  hours?: string | number | null;
  dayType?: string;
  holidayName?: string | null;
  isOffDay?: boolean;
}

export interface HistoryRecord {
  date: string;
  inTime: string | null;
  outTime: string | null;
  hours: string | number | null;
  status: string;
}

export interface DashboardResponse extends ApiResponse {
  date: string;
  dayType: "WORKING" | "WEEKLY_OFF" | "HOLIDAY" | "OFFICE_CLOSED";
  isOffDay: boolean;
  holidayName: string | null;
  summary: { present: number; late: number; absent: number; notYet: number; onLeave?: number };
  rows: Array<{
    id: string;
    name: string;
    shiftStart: string;
    inTime: string | null;
    outTime: string | null;
    hours: string | number | null;
    status: string;
    lateByMin: number | null;
    distanceM: number | null;
  }>;
}

export interface Holiday {
  date: string;
  name: string;
  type: "Gazetted" | "Office closed" | "Working";
  originalType: string | null;
}

export interface OfficeConfig extends ApiResponse {
  officeLat: number | null;
  officeLng: number | null;
  radiusM: number;
  graceMin: number;
}

export interface StaffMember {
  id: string;
  name: string;
  mobile: string;
  shiftStart: string;
  hasDevice: boolean;
}

export interface PendingMember {
  id: string;
  name: string;
  mobile: string;
  registeredOn: string;
}

export interface AdminBody {
  employeeId: string;
  token: string;
  deviceId: string;
}
export type RunRequest = <T>(operation: () => Promise<T>, onSuccess: (result: T) => void) => Promise<void>;

export type LeaveStatus = "Pending" | "Approved" | "Rejected" | "Cancelled";

export interface LeaveRequest {
  requestId: string;
  employeeId: string;
  name: string;
  fromDate: string;
  toDate: string;
  days: number;
  halfDay: boolean;
  reason: string;
  status: LeaveStatus;
  appliedOn: string;
  decidedOn: string;
  note: string;
}

export interface LeaveMineResponse extends ApiResponse {
  balance: number;
  pendingDays: number;
  requests: LeaveRequest[];
}

export interface AdminLeaveRequest extends LeaveRequest {
  balance: number;
}

export interface AdminLeaveResponse extends ApiResponse {
  requests: AdminLeaveRequest[];
}

export interface LeaveBalanceRow {
  id: string;
  name: string;
  balance: number;
  pendingDays: number;
}

export interface LeaveBalancesResponse extends ApiResponse {
  staff: LeaveBalanceRow[];
}

export interface ReportRow {
  id: string;
  name: string;
  workingDays: number;
  present: number;
  late: number;
  halfDay: number;
  holidayWorked: number;
  leave: number;
  absent: number;
  hours: number;
  leaveBalance: number;
}

export interface MonthlyReportResponse extends ApiResponse {
  month: string;
  from: string;
  to: string;
  totalWorkingDays: number;
  rows: ReportRow[];
}
