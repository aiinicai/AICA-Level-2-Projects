import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { createFileRoute } from "@tanstack/react-router";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Clipboard,
  LoaderCircle,
  LogOut,
  MapPin,
  Plus,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { AdminLeave, AdminReport, LeaveScreen } from "@/components/leave";
import { ApiError, post } from "@/lib/api";
import type {
  AdminBody,
  DashboardResponse,
  HistoryRecord,
  Holiday,
  OfficeConfig,
  PendingMember,
  Session,
  StaffMember,
  StatusResponse,
} from "@/lib/api";
import { LocationError, useAttendanceDevice } from "@/hooks/use-attendance-device";

type Screen = "login" | "register" | "registered" | "home" | "history" | "leave" | "admin";
type AdminTab = "Today" | "Holidays" | "Office" | "Staff" | "Leave" | "Report";
type Notice = { message: string; tone: "error" | "success" | "info"; retry?: () => void };
type BulkRow = { date: string; name: string; valid: boolean; reason: string };

interface LoginResponse {
  ok: boolean;
  code?: string;
  message?: string;
  employeeId: string;
  name: string;
  role: "Staff" | "Admin";
  shiftStart: string;
  token: string;
}

interface RegisterResponse {
  ok: boolean;
  code?: string;
  message?: string;
  employeeId: string;
}

interface MarkResponse {
  ok: boolean;
  code?: string;
  message?: string;
  time: string;
}

interface HistoryResponse {
  ok: boolean;
  code?: string;
  message?: string;
  records: HistoryRecord[];
}

interface HolidaysResponse {
  ok: boolean;
  holidays: Holiday[];
}

interface StaffResponse {
  ok: boolean;
  staff: StaffMember[];
}

interface PendingResponse {
  ok: boolean;
  pending: PendingMember[];
}

interface MessageResponse {
  ok: boolean;
  code?: string;
  message?: string;
}

interface ApproveFields {
  shiftStart: string;
  role: "Staff" | "Admin";
}

export const Route = createFileRoute("/")({
  component: Index,
  head: () => ({
    meta: [
      { title: "AB Attendance" },
      {
        name: "description",
        content: "Staff attendance for Aarti Beri & Associates, Chartered Accountants.",
      },
      { property: "og:title", content: "AB Attendance" },
      {
        property: "og:description",
        content: "Staff attendance for Aarti Beri & Associates, Chartered Accountants.",
      },
      { property: "og:type", content: "website" },
      { property: "og:url", content: "/" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
    links: [{ rel: "canonical", href: "/" }],
  }),
});

function Index() {
  const { deviceId, locationState, requestLocation } = useAttendanceDevice();
  const [screen, setScreen] = useState<Screen>("login");
  const [authReady, setAuthReady] = useState(false);
  const [session, setSession] = useState<Session | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const [now, setNow] = useState(() => new Date());

  const [loginId, setLoginId] = useState("");
  const [loginPin, setLoginPin] = useState("");
  const [registerName, setRegisterName] = useState("");
  const [registerMobile, setRegisterMobile] = useState("");
  const [registerPin, setRegisterPin] = useState("");
  const [confirmPin, setConfirmPin] = useState("");
  const [registeredEmployeeId, setRegisteredEmployeeId] = useState("");

  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [history, setHistory] = useState<HistoryRecord[] | null>(null);
  const [adminTab, setAdminTab] = useState<AdminTab>("Today");
  const [adminDate, setAdminDate] = useState(localDate(new Date()));
  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null);
  const [dashboardUpdated, setDashboardUpdated] = useState("");
  const [holidaysYear, setHolidaysYear] = useState(String(new Date().getFullYear()));
  const [holidays, setHolidays] = useState<Holiday[]>([]);
  const [officeConfig, setOfficeConfig] = useState<OfficeConfig | null>(null);
  const [radiusInput, setRadiusInput] = useState("");
  const [graceInput, setGraceInput] = useState("");
  const [officeCandidate, setOfficeCandidate] = useState<{
    lat: number;
    lng: number;
    accuracy: number;
  } | null>(null);
  const [pending, setPending] = useState<PendingMember[]>([]);
  const [staff, setStaff] = useState<StaffMember[]>([]);
  const [approveFields, setApproveFields] = useState<Record<string, ApproveFields>>({});
  const [addHolidayOpen, setAddHolidayOpen] = useState(false);
  const [addHolidayMode, setAddHolidayMode] = useState<"choose" | "one" | "list">("choose");
  const [singleHolidayDate, setSingleHolidayDate] = useState("");
  const [singleHolidayName, setSingleHolidayName] = useState("");
  const [singleHolidayType, setSingleHolidayType] = useState<Holiday["type"]>("Gazetted");
  const [bulkHolidayText, setBulkHolidayText] = useState("");
  const pullStart = useRef<number | null>(null);

  const identity = useMemo<AdminBody | null>(() => {
    if (!session || !deviceId) return null;
    return { employeeId: session.employeeId, token: session.token, deviceId };
  }, [deviceId, session]);

  const clearSession = useCallback(() => {
    try {
      window.localStorage.removeItem("ab_session");
    } catch {
      // The session is still cleared from memory when browser storage is unavailable.
    }
    setSession(null);
    setStatus(null);
    setHistory(null);
    setScreen("login");
  }, []);

  const handleRequestError = useCallback(
    (error: unknown, retry?: () => void) => {
      if (error instanceof ApiError) {
        if (error.code === "BAD_TOKEN" || error.code === "DEVICE_MISMATCH") {
          clearSession();
          setNotice({ message: friendlyApiMessage(error), tone: "error" });
          return;
        }
        setNotice({ message: friendlyApiMessage(error), tone: "error" });
        return;
      }
      setNotice({
        message: "Could not connect. Please try again.",
        tone: "error",
        ...(retry ? { retry } : {}),
      });
    },
    [clearSession],
  );

  const runRequest = useCallback(
    async <T,>(operation: () => Promise<T>, onSuccess: (result: T) => void) => {
      if (busyRef.current) return;
      busyRef.current = true;
      setBusy(true);
      setNotice(null);
      try {
        onSuccess(await operation());
      } catch (error) {
        handleRequestError(error, () => {
          void runRequest(operation, onSuccess);
        });
      } finally {
        busyRef.current = false;
        setBusy(false);
      }
    },
    [handleRequestError],
  );

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("ab_session");
      if (saved) {
        const parsed: unknown = JSON.parse(saved);
        if (isSession(parsed)) {
          setSession(parsed);
          setScreen("home");
        } else {
          window.localStorage.removeItem("ab_session");
        }
      }
    } catch {
      setSession(null);
    } finally {
      setAuthReady(true);
    }
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    if (screen !== "home" || !identity) return;
    void runRequest(() => post<StatusResponse>({ op: "status", ...identity }), setStatus);
  }, [identity, runRequest, screen]);

  useEffect(() => {
    if (screen !== "history" || !identity) return;
    void runRequest(
      () => post<HistoryResponse>({ op: "history", ...identity }),
      (response) => setHistory(response.records.slice(0, 30)),
    );
  }, [identity, runRequest, screen]);

  useEffect(() => {
    if (screen !== "admin" || session?.role !== "Admin" || !identity) return;
    if (adminTab === "Today") {
      void runRequest(
        () => post<DashboardResponse>({ op: "admin_dashboard", ...identity, date: adminDate }),
        (response) => {
          setDashboard(response);
          setDashboardUpdated(clockTime(new Date()));
        },
      );
    } else if (adminTab === "Holidays") {
      void runRequest(
        () => post<HolidaysResponse>({ op: "admin_listHolidays", ...identity, year: Number(holidaysYear) }),
        (response) => setHolidays(sortHolidays(response.holidays)),
      );
    } else if (adminTab === "Office") {
      void runRequest(
        () => post<OfficeConfig>({ op: "admin_getConfig", ...identity }),
        (response) => {
          setOfficeConfig(response);
          setRadiusInput(String(response.radiusM));
          setGraceInput(String(response.graceMin));
        },
      );
    } else if (adminTab === "Staff") {
      void runRequest(
        async () => {
          const [pendingResponse, staffResponse] = await Promise.all([
            post<PendingResponse>({ op: "admin_listPending", ...identity }),
            post<StaffResponse>({ op: "admin_listStaff", ...identity }),
          ]);
          return { pendingResponse, staffResponse };
        },
        ({ pendingResponse, staffResponse }) => {
          setPending(pendingResponse.pending);
          setStaff(staffResponse.staff);
        },
      );
    }
  }, [adminDate, adminTab, holidaysYear, identity, runRequest, screen, session?.role]);

  const login = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!deviceId) {
      setNotice({ message: "This phone could not be prepared. Please reload and try again.", tone: "error" });
      return;
    }
    void runRequest(
      () =>
        post<LoginResponse>({
          op: "login",
          loginId: loginId.trim(),
          pin: loginPin,
          deviceId,
        }),
      (response) => {
        const nextSession: Session = {
          employeeId: response.employeeId,
          name: response.name,
          role: response.role,
          shiftStart: response.shiftStart,
          token: response.token,
        };
        setSession(nextSession);
        try {
          window.localStorage.setItem("ab_session", JSON.stringify(nextSession));
        } catch {
          setNotice({ message: "You are logged in, but this phone could not save your session.", tone: "info" });
        }
        setLoginPin("");
        setScreen("home");
      },
    );
  };

  const register = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!deviceId) {
      setNotice({ message: "This phone could not be prepared. Please reload and try again.", tone: "error" });
      return;
    }
    if (registerPin !== confirmPin) {
      setNotice({ message: "The PINs do not match. Please check and try again.", tone: "error" });
      return;
    }
    void runRequest(
      () =>
        post<RegisterResponse>({
          op: "register",
          name: registerName.trim(),
          mobile: registerMobile,
          pin: registerPin,
          deviceId,
        }),
      (response) => {
        setRegisteredEmployeeId(response.employeeId);
        setRegisterPin("");
        setConfirmPin("");
        setScreen("registered");
      },
    );
  };

  const logout = () => {
    clearSession();
    setNotice(null);
  };

  const refreshStatus = useCallback(() => {
    if (!identity) return;
    void runRequest(() => post<StatusResponse>({ op: "status", ...identity }), setStatus);
  }, [identity, runRequest]);

  const markAttendance = useCallback(
    async (action: "IN" | "OUT") => {
      if (!session || !deviceId || busyRef.current) return;
      busyRef.current = true;
      setBusy(true);
      setNotice(null);
      let sent = false;
      try {
        const location = await requestLocation();
        const result = await post<MarkResponse>({
          op: "mark",
          employeeId: session.employeeId,
          token: session.token,
          deviceId,
          action,
          ...location,
        });
        sent = true;
        setNotice({ message: result.message || (action === "IN" ? "Checked in successfully." : "Checked out successfully."), tone: "success" });
        try {
          setStatus(
            await post<StatusResponse>({
              op: "status",
              employeeId: session.employeeId,
              token: session.token,
              deviceId,
            }),
          );
        } catch (error) {
          handleRequestError(error, refreshStatus);
        }
      } catch (error) {
        if (error instanceof LocationError) {
          setNotice({
            message:
              error.reason === "denied"
                ? "Please allow location for this site in your browser settings, then try again."
                : "Your location is unavailable. Check your phone’s location setting and try again.",
            tone: "error",
          });
        } else {
          handleRequestError(error, sent ? refreshStatus : () => void markAttendance(action));
        }
      } finally {
        busyRef.current = false;
        setBusy(false);
      }
    },
    [deviceId, handleRequestError, refreshStatus, requestLocation, session],
  );

  const homeFirstName = session?.name.trim().split(/\s+/)[0] ?? "";
  const greeting = now.getHours() < 12 ? "Good morning" : now.getHours() < 17 ? "Good afternoon" : "Good evening";
  const dayStatus = status ? homeStatusText(status) : "Getting your attendance…";

  if (!authReady) {
    return <main className="app-shell grid min-h-svh place-items-center px-6 text-brand-navy"><LoaderCircle className="size-8 animate-spin" aria-label="Loading" /></main>;
  }

  return (
    <main className="app-shell pb-8 text-brand-navy">
      {notice && <NoticeBanner notice={notice} onDismiss={() => setNotice(null)} />}

      {screen === "login" && (
        <section className="app-content flex min-h-svh max-w-md flex-col justify-center py-10">
          <div className="mb-9 text-center">
            <img src="/logo.png" alt="Aarti Beri & Associates, Chartered Accountants" className="mx-auto mb-7 h-auto max-h-24 w-[min(100%,22rem)] object-contain" />
            <p className="text-sm font-semibold uppercase tracking-[0.12em] text-brand-green">Staff attendance</p>
            <h1 className="mt-2 text-3xl font-bold text-brand-navy">AB Attendance</h1>
          </div>
          <form onSubmit={login} className="space-y-5">
            <Field label="Employee ID or mobile number">
              <Input
                autoComplete="username"
                autoCapitalize="characters"
                className="field-control"
                value={loginId}
                onChange={(event) => setLoginId(event.target.value)}
                required
              />
            </Field>
            <Field label="4-digit PIN">
              <Input
                type="password"
                inputMode="numeric"
                pattern="[0-9]{4}"
                maxLength={4}
                autoComplete="current-password"
                className="field-control text-center text-xl tracking-[0.35em]"
                value={loginPin}
                onChange={(event) => setLoginPin(event.target.value.replace(/\D/g, "").slice(0, 4))}
                required
              />
            </Field>
            <Button type="submit" disabled={busy || !deviceId} className="min-h-14 w-full bg-brand-navy text-base text-primary-foreground hover:bg-brand-navy/90">
              {busy ? <LoaderCircle className="animate-spin" /> : null}
              Log in
            </Button>
          </form>
          <Button type="button" variant="ghost" onClick={() => { setNotice(null); setScreen("register"); }} className="mt-3 min-h-14 w-full text-base text-brand-navy">
            New here? Register
          </Button>
        </section>
      )}

      {screen === "register" && (
        <section className="app-content max-w-md py-10">
          <div className="mb-7 text-center">
            <img src="/logo.png" alt="Aarti Beri & Associates, Chartered Accountants" className="mx-auto mb-6 h-auto max-h-20 w-[min(100%,20rem)] object-contain" />
            <h1 className="text-2xl font-bold">New staff registration</h1>
          </div>
          <form onSubmit={register} className="space-y-4">
            <Field label="Full name">
              <Input autoComplete="name" className="field-control" value={registerName} onChange={(event) => setRegisterName(event.target.value)} required />
            </Field>
            <Field label="Mobile number">
              <Input
                type="tel"
                inputMode="numeric"
                autoComplete="tel-national"
                pattern="[0-9]{10}"
                maxLength={10}
                className="field-control"
                value={registerMobile}
                onChange={(event) => setRegisterMobile(event.target.value.replace(/\D/g, "").slice(0, 10))}
                required
              />
            </Field>
            <Field label="Create 4-digit PIN">
              <Input type="password" inputMode="numeric" pattern="[0-9]{4}" maxLength={4} autoComplete="new-password" className="field-control" value={registerPin} onChange={(event) => setRegisterPin(event.target.value.replace(/\D/g, "").slice(0, 4))} required />
            </Field>
            <Field label="Confirm PIN">
              <Input type="password" inputMode="numeric" pattern="[0-9]{4}" maxLength={4} autoComplete="new-password" className="field-control" value={confirmPin} onChange={(event) => setConfirmPin(event.target.value.replace(/\D/g, "").slice(0, 4))} required />
            </Field>
            <Button type="submit" disabled={busy || !deviceId} className="min-h-14 w-full bg-brand-navy text-base text-primary-foreground hover:bg-brand-navy/90">
              {busy ? <LoaderCircle className="animate-spin" /> : null}
              Register
            </Button>
          </form>
          <Button type="button" variant="ghost" onClick={() => { setNotice(null); setScreen("login"); }} className="mt-2 min-h-14 w-full">Back to login</Button>
        </section>
      )}

      {screen === "registered" && (
        <section className="app-content flex min-h-svh max-w-md flex-col justify-center py-10">
          <div className="rounded-lg border border-brand-green/25 bg-white p-6 text-center shadow-sm sm:p-8">
            <div className="mx-auto grid size-14 place-items-center rounded-full bg-brand-green/10 text-brand-green"><Check className="size-7" /></div>
            <h1 className="mt-5 text-2xl font-bold">You are registered.</h1>
            <p className="mt-3 text-lg">Your Employee ID is <strong className="text-brand-navy">{registeredEmployeeId}</strong>.</p>
            <Button type="button" variant="outline" onClick={() => void copyEmployeeId()} className="mt-4 min-h-14 w-full border-brand-navy/20 text-brand-navy">
              <Clipboard /> Copy Employee ID
            </Button>
            <p className="mt-5 text-sm leading-6 text-muted-foreground">Please wait for admin approval. You can log in once you are approved.</p>
            <Button type="button" onClick={() => { setNotice(null); setScreen("login"); }} className="mt-6 min-h-14 w-full bg-brand-navy text-primary-foreground hover:bg-brand-navy/90">Back to login</Button>
          </div>
        </section>
      )}

      {screen === "home" && session && (
        <>
          <header className="bg-brand-navy text-primary-foreground">
            <div className="app-content flex min-h-16 items-center justify-between gap-3 py-2">
              <img src="/logo.png" alt="Aarti Beri & Associates" className="h-9 w-36 object-contain object-left" />
              <Button type="button" variant="ghost" onClick={logout} className="min-h-14 px-3 text-primary-foreground hover:bg-white/10 hover:text-primary-foreground">
                <LogOut /> Log out
              </Button>
            </div>
          </header>
          <section className="app-content flex max-w-lg flex-col items-center py-7 text-center sm:py-10">
            <h1 className="text-2xl font-bold sm:text-3xl">{greeting}, {homeFirstName}</h1>
            <p className="mt-3 text-5xl font-semibold tabular-nums text-brand-navy">{clockTime(now)}</p>
            <p className="mt-1 text-base text-muted-foreground">{longDate(now)}</p>
            <p className="mt-3 text-sm font-medium text-brand-navy">Your shift starts at {session.shiftStart}</p>

            {status?.isOffDay && <div className="mt-6 w-full rounded-md border border-brand-blue/20 bg-brand-blue/10 px-4 py-3 text-left text-sm font-medium text-brand-blue">{offDayMessage(status)}</div>}
            {!status?.isOffDay && status && isWorkingDay(status.dayType) && <p className="mt-5 rounded-full bg-brand-green/10 px-4 py-2 text-sm font-semibold text-brand-green">Special working day</p>}

            <div className="mt-7 w-full rounded-lg border border-border bg-white px-5 py-5 shadow-sm">
              <p className="text-lg font-semibold">{dayStatus}</p>
            </div>

            <div className="mt-9 flex min-h-60 w-full items-center justify-center">
              {status?.state === "DONE" ? (
                <Button type="button" disabled className="size-56 rounded-full bg-muted text-xl font-bold text-muted-foreground">DONE FOR TODAY</Button>
              ) : (
                <Button
                  type="button"
                  disabled={!status || busy || !deviceId}
                  onClick={() => void markAttendance(status?.state === "IN" ? "OUT" : "IN")}
                  className={`size-56 rounded-full text-2xl font-extrabold text-white shadow-lg transition-transform active:scale-[0.98] ${status?.state === "IN" ? "bg-brand-red hover:bg-brand-red/90" : "bg-brand-green hover:bg-brand-green/90"}`}
                >
                  {busy ? <LoaderCircle className="size-8 animate-spin" /> : null}
                  {busy ? "PLEASE WAIT" : status?.state === "IN" ? "CHECK OUT" : "CHECK IN"}
                </Button>
              )}
            </div>
            <p className={`mt-2 flex min-h-8 items-center justify-center gap-2 text-sm ${locationState === "denied" || locationState === "unavailable" ? "text-brand-red" : "text-muted-foreground"}`}>
              <MapPin className="size-4" />
              {locationState === "requesting" ? "Getting location…" : locationState === "denied" ? "Please allow location" : locationState === "unavailable" ? "Location unavailable" : "Location ready"}
            </p>
            {locationState === "denied" && <p className="mt-1 max-w-sm text-xs leading-5 text-muted-foreground">Allow location for this site in your browser settings, then try again.</p>}

            <Button type="button" variant="ghost" onClick={() => { setHistory(null); setScreen("history"); }} className="mt-5 min-h-14 px-6 text-base font-semibold text-brand-navy">My attendance</Button>
            <Button type="button" variant="ghost" onClick={() => setScreen("leave")} className="min-h-14 px-6 text-base font-semibold text-brand-navy">My leave</Button>
            {session.role === "Admin" && <Button type="button" variant="outline" onClick={() => { setAdminTab("Today"); setScreen("admin"); }} className="mt-2 min-h-14 w-full max-w-xs border-brand-navy/20 text-brand-navy">Admin</Button>}
          </section>
        </>
      )}

      {screen === "history" && session && (
        <section className="app-content max-w-lg py-5">
          <div className="flex min-h-14 items-center gap-2">
            <Button type="button" variant="ghost" size="icon" aria-label="Back to Home" onClick={() => setScreen("home")} className="size-14 text-brand-navy"><ArrowLeft className="size-5" /></Button>
            <h1 className="text-2xl font-bold">My attendance</h1>
          </div>
          <div className="mt-5 space-y-3">
            {history === null && busy && <LoadingLine label="Loading your attendance…" />}
            {history?.length === 0 && <p className="py-10 text-center text-muted-foreground">No attendance records yet.</p>}
            {history?.map((record) => (
              <article key={`${record.date}-${record.inTime ?? "none"}`} className="admin-card px-4 py-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="font-semibold text-brand-navy">{displayDate(record.date, true)}</p>
                    <p className="mt-2 text-sm text-muted-foreground">In {record.inTime || "—"} <span className="px-1">·</span> Out {record.outTime || "—"}</p>
                  </div>
                  <StatusPill label={record.status} />
                </div>
                <p className="mt-2 text-sm font-medium">Hours: {record.hours ?? "—"}</p>
              </article>
            ))}
          </div>
        </section>
      )}

      {screen === "leave" && session && identity && (
        <LeaveScreen identity={identity} runRequest={runRequest} busy={busy} onBack={() => setScreen("home")} />
      )}

      {screen === "admin" && session?.role === "Admin" && identity && (
        <section
          className="app-content max-w-3xl py-4"
          onTouchStart={(event) => { pullStart.current = window.scrollY === 0 ? event.touches[0]?.clientY ?? null : null; }}
          onTouchEnd={(event) => {
            const start = pullStart.current;
            const end = event.changedTouches[0]?.clientY;
            pullStart.current = null;
            if (adminTab === "Today" && start !== null && end !== undefined && end - start > 85 && window.scrollY === 0) {
              void runRequest(
                () => post<DashboardResponse>({ op: "admin_dashboard", ...identity, date: adminDate }),
                (response) => { setDashboard(response); setDashboardUpdated(clockTime(new Date())); },
              );
            }
          }}
        >
          <div className="flex min-h-14 items-center justify-between gap-2 print:hidden">
            <div className="flex items-center gap-2">
              <Button type="button" variant="ghost" size="icon" aria-label="Back to Home" onClick={() => setScreen("home")} className="size-14 text-brand-navy"><ArrowLeft /></Button>
              <h1 className="text-2xl font-bold">Admin</h1>
            </div>
            {busy && <LoaderCircle className="mr-2 size-5 animate-spin text-brand-green" aria-label="Loading" />}
          </div>

          <div className="mt-3 grid grid-cols-6 border-b border-border print:hidden" role="tablist" aria-label="Admin sections">
            {(["Today", "Holidays", "Office", "Staff", "Leave", "Report"] as const).map((tab) => (
              <Button
                key={tab}
                type="button"
                role="tab"
                aria-selected={adminTab === tab}
                variant="ghost"
                onClick={() => { setNotice(null); setAdminTab(tab); }}
                className={`min-h-14 rounded-none border-b-2 px-0 text-[11px] font-semibold sm:px-1 sm:text-sm ${adminTab === tab ? "border-brand-green text-brand-navy" : "border-transparent text-muted-foreground"}`}
              >
                {tab}{tab === "Staff" && pending.length > 0 ? <span className="grid size-5 place-items-center rounded-full bg-brand-red text-[11px] text-white">{pending.length}</span> : null}
              </Button>
            ))}
          </div>

          {adminTab === "Today" && (
            <div className="pt-5">
              <div className="flex items-center gap-2">
                <Button type="button" variant="outline" size="icon" aria-label="Previous day" onClick={() => setAdminDate((date) => shiftDate(date, -1))} className="size-14 shrink-0 border-brand-navy/20"><ArrowLeft /></Button>
                <Input type="date" aria-label="Dashboard date" value={adminDate} onChange={(event) => setAdminDate(event.target.value)} className="field-control min-w-0 text-center font-semibold" />
                <Button type="button" variant="outline" size="icon" aria-label="Next day" onClick={() => setAdminDate((date) => shiftDate(date, 1))} className="size-14 shrink-0 border-brand-navy/20"><ArrowRight /></Button>
              </div>
              {dashboard?.isOffDay && <div className="mt-4 rounded-md border border-brand-blue/20 bg-brand-blue/10 p-3 text-sm text-brand-blue">{dashboard.holidayName || dashboard.dayType.replaceAll("_", " ")}</div>}
              <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-5">
                <SummaryTile label="Present" value={dashboard?.summary.present} tone="green" />
                <SummaryTile label="Late" value={dashboard?.summary.late} tone="amber" />
                <SummaryTile label="Absent" value={dashboard?.summary.absent} tone="red" />
                <SummaryTile label="On leave" value={dashboard?.summary.onLeave ?? 0} tone="blue" />
                <SummaryTile label="Not in yet" value={dashboard?.summary.notYet} tone="gray" />
              </div>
              <div className="mt-5 flex items-center justify-between gap-2 text-sm text-muted-foreground">
                <span>Updated at {dashboardUpdated || "—"}</span>
                <Button type="button" variant="ghost" onClick={() => void runRequest(() => post<DashboardResponse>({ op: "admin_dashboard", ...identity, date: adminDate }), (response) => { setDashboard(response); setDashboardUpdated(clockTime(new Date())); })} className="min-h-12 px-3 text-brand-navy"><RefreshCw /> Refresh</Button>
              </div>
              <div className="mt-2 space-y-3">
                {dashboard === null && busy && <LoadingLine label="Loading today’s attendance…" />}
                {dashboard?.rows.length === 0 && <p className="py-10 text-center text-muted-foreground">No staff attendance for this day.</p>}
                {sortedDashboardRows(dashboard?.rows ?? []).map((row) => (
                  <DashboardRow key={row.id} row={row} />
                ))}
              </div>
            </div>
          )}

          {adminTab === "Holidays" && (
            <div className="pt-5">
              <div className="flex items-center justify-between gap-3">
                <label className="flex items-center gap-3 text-sm font-semibold">
                  Year
                  <select aria-label="Holiday year" className="field-control min-h-14 w-32" value={holidaysYear} onChange={(event) => setHolidaysYear(event.target.value)}>
                    {[-1, 0, 1, 2].map((offset) => String(new Date().getFullYear() + offset)).map((year) => <option key={year} value={year}>{year}</option>)}
                  </select>
                </label>
                <Button type="button" onClick={() => { setAddHolidayMode("choose"); setAddHolidayOpen(true); }} className="min-h-14 min-w-24 bg-brand-navy text-primary-foreground hover:bg-brand-navy/90"><Plus /> Add</Button>
              </div>
              <div className="mt-4 space-y-3">
                {visibleHolidays(holidays).map((holiday) => (
                  <HolidayRow
                    key={holiday.date}
                    holiday={holiday}
                    identity={identity}
                    runRequest={runRequest}
                    onChange={(next) => setHolidays((current) => sortHolidays(current.map((item) => item.date === holiday.date ? next : item)))}
                    onDelete={() => setHolidays((current) => current.filter((item) => item.date !== holiday.date))}
                  />
                ))}
                {holidays.length === 0 && !busy && <p className="py-10 text-center text-muted-foreground">No holidays listed for {holidaysYear}.</p>}
              </div>
            </div>
          )}

          {adminTab === "Office" && (
            <div className="pt-5">
              {officeConfig && (
                <div className="space-y-4">
                  <div className="admin-card p-4">
                    <h2 className="text-lg font-bold">Office location</h2>
                    <p className="mt-3 text-sm text-muted-foreground">
                      {officeConfig.officeLat === null || officeConfig.officeLng === null
                        ? "Office location has not been set."
                        : `Latitude ${officeConfig.officeLat}, longitude ${officeConfig.officeLng}`}
                    </p>
                    <Button type="button" onClick={() => void prepareOfficeLocation()} disabled={busy} className="mt-4 min-h-14 w-full bg-brand-navy text-primary-foreground hover:bg-brand-navy/90"><MapPin /> Set office to my current location</Button>
                    {officeCandidate && (
                      <div className="mt-4 rounded-md border border-brand-green/25 bg-brand-green/10 p-4">
                        <p className="font-semibold">Accuracy: ±{Math.round(officeCandidate.accuracy)} m</p>
                        <p className="mt-1 text-sm">Save this as the office location?</p>
                        <div className="mt-3 flex gap-2">
                          <Button type="button" disabled={busy} onClick={() => saveOfficeLocation(officeCandidate.lat, officeCandidate.lng)} className="min-h-14 flex-1 bg-brand-green text-white hover:bg-brand-green/90">Save location</Button>
                          <Button type="button" variant="outline" onClick={() => setOfficeCandidate(null)} className="min-h-14 flex-1">Cancel</Button>
                        </div>
                      </div>
                    )}
                  </div>
                  <div className="admin-card space-y-4 p-4">
                    <Field label="Allowed distance (m)"><Input type="number" min="1" inputMode="numeric" className="field-control" value={radiusInput} onChange={(event) => setRadiusInput(event.target.value)} /></Field>
                    <Field label="Late grace (minutes)"><Input type="number" min="0" inputMode="numeric" className="field-control" value={graceInput} onChange={(event) => setGraceInput(event.target.value)} /></Field>
                    <Button type="button" disabled={busy || radiusInput === "" || graceInput === ""} onClick={() => void saveOfficeSettings()} className="min-h-14 w-full bg-brand-navy text-primary-foreground hover:bg-brand-navy/90">Save</Button>
                  </div>
                </div>
              )}
              {!officeConfig && busy && <LoadingLine label="Loading office settings…" />}
            </div>
          )}

          {adminTab === "Leave" && <AdminLeave identity={identity} runRequest={runRequest} busy={busy} />}

          {adminTab === "Report" && <AdminReport identity={identity} runRequest={runRequest} busy={busy} />}

          {adminTab === "Staff" && (
            <div className="pt-5">
              <section>
                <h2 className="text-lg font-bold">Pending approvals <span className="ml-1 rounded-full bg-brand-red px-2 py-1 text-sm text-white">{pending.length}</span></h2>
                <div className="mt-3 space-y-3">
                  {pending.map((person) => (
                    <PendingCard key={person.id} person={person} fields={approveFields[person.id] ?? { shiftStart: "", role: "Staff" }} onFields={(fields) => setApproveFields((current) => ({ ...current, [person.id]: fields }))} onApprove={() => approvePerson(person)} onReject={() => rejectPerson(person)} busy={busy} />
                  ))}
                  {pending.length === 0 && !busy && <p className="py-4 text-sm text-muted-foreground">No registrations waiting for approval.</p>}
                </div>
              </section>
              <section className="mt-8">
                <h2 className="text-lg font-bold">Staff timings</h2>
                <div className="mt-3 space-y-3">
                  {staff.map((person) => (
                    <article key={person.id} className="admin-card flex flex-wrap items-center justify-between gap-3 p-4">
                      <div className="min-w-0 flex-1">
                        <p className="font-semibold">{person.name}</p>
                        <label className="mt-2 flex items-center gap-2 text-sm text-muted-foreground">Shift start
                          <Input type="time" aria-label={`${person.name} shift start`} value={person.shiftStart} onChange={(event) => void setStaffShift(person, event.target.value)} className="field-control min-h-12 w-36 px-2" />
                        </label>
                      </div>
                      <Button type="button" variant="outline" disabled={busy || !person.hasDevice} onClick={() => resetStaffDevice(person)} className="min-h-12 border-brand-navy/20 px-3 text-sm text-brand-navy">Reset phone</Button>
                    </article>
                  ))}
                  {staff.length === 0 && !busy && <p className="py-4 text-sm text-muted-foreground">No active staff found.</p>}
                </div>
              </section>
            </div>
          )}

          {addHolidayOpen && (
            <AddHolidayDialog
              mode={addHolidayMode}
              setMode={setAddHolidayMode}
              year={holidaysYear}
              holidays={holidays}
              singleDate={singleHolidayDate}
              setSingleDate={setSingleHolidayDate}
              singleName={singleHolidayName}
              setSingleName={setSingleHolidayName}
              singleType={singleHolidayType}
              setSingleType={setSingleHolidayType}
              bulkText={bulkHolidayText}
              setBulkText={setBulkHolidayText}
              busy={busy}
              onClose={() => setAddHolidayOpen(false)}
              onSaveOne={saveOneHoliday}
              onSaveBulk={saveBulkHolidays}
            />
          )}
        </section>
      )}

      {!session && screen !== "login" && screen !== "register" && screen !== "registered" && (
        <section className="app-content py-16 text-center">
          <p className="text-muted-foreground">Please log in to continue.</p>
          <Button type="button" onClick={() => setScreen("login")} className="mt-5 min-h-14 bg-brand-navy text-primary-foreground">Back to login</Button>
        </section>
      )}
    </main>
  );

  async function copyEmployeeId() {
    try {
      await navigator.clipboard.writeText(registeredEmployeeId);
      setNotice({ message: "Employee ID copied.", tone: "success" });
    } catch {
      setNotice({ message: "Could not copy the Employee ID. Please select it and copy it manually.", tone: "error" });
    }
  }

  function adminCall<T extends { ok: boolean; code?: string; message?: string }>(
    op: string,
    extra: Record<string, unknown>,
  ) {
    if (!identity) return Promise.reject(new Error("Please log in again."));
    return post<T>({ op, ...identity, ...extra });
  }

  async function prepareOfficeLocation() {
    try {
      setNotice(null);
      setOfficeCandidate(await requestLocation());
    } catch (error) {
      if (error instanceof LocationError) {
        setNotice({
          message: error.reason === "denied" ? "Please allow location for this site in your browser settings, then try again." : "Your location is unavailable. Check your phone’s location setting and try again.",
          tone: "error",
        });
      }
    }
  }

  function saveOfficeLocation(lat: number, lng: number) {
    if (!officeConfig) return;
    void runRequest(
      () => adminCall<MessageResponse>("admin_setOffice", { officeLat: lat, officeLng: lng, radiusM: Number(radiusInput), graceMin: Number(graceInput) }),
      (response) => {
        setOfficeConfig((current) => current ? { ...current, officeLat: lat, officeLng: lng } : current);
        setOfficeCandidate(null);
        setNotice({ message: response.message || "Office location saved.", tone: "success" });
      },
    );
  }

  function saveOfficeSettings() {
    if (!officeConfig) return;
    const radiusM = Number(radiusInput);
    const graceMin = Number(graceInput);
    if (!Number.isFinite(radiusM) || radiusM < 1 || !Number.isFinite(graceMin) || graceMin < 0) {
      setNotice({ message: "Enter a valid distance and late grace time.", tone: "error" });
      return;
    }
    void runRequest(
      () => adminCall<MessageResponse>("admin_setOffice", { officeLat: officeConfig.officeLat, officeLng: officeConfig.officeLng, radiusM, graceMin }),
      (response) => {
        setOfficeConfig((current) => current ? { ...current, radiusM, graceMin } : current);
        setNotice({ message: response.message || "Office settings saved.", tone: "success" });
      },
    );
  }

  function approvePerson(person: PendingMember) {
    const fields = approveFields[person.id] ?? { shiftStart: "", role: "Staff" };
    if (!fields.shiftStart) {
      setNotice({ message: "Choose a shift start time before approving.", tone: "error" });
      return;
    }
    void runRequest(
      () => adminCall<MessageResponse>("admin_approve", { targetId: person.id, shiftStart: fields.shiftStart, role: fields.role }),
      (response) => {
        setPending((current) => current.filter((item) => item.id !== person.id));
        setStaff((current) => current.some((item) => item.id === person.id) ? current : [...current, { ...person, shiftStart: fields.shiftStart, hasDevice: false }]);
        setNotice({ message: response.message || `${person.name} approved.`, tone: "success" });
      },
    );
  }

  function rejectPerson(person: PendingMember) {
    if (!window.confirm(`Reject ${person.name}'s registration?`)) return;
    void runRequest(
      () => adminCall<MessageResponse>("admin_reject", { targetId: person.id }),
      (response) => {
        setPending((current) => current.filter((item) => item.id !== person.id));
        setNotice({ message: response.message || "Registration rejected.", tone: "success" });
      },
    );
  }

  function setStaffShift(person: StaffMember, shiftStart: string) {
    if (!shiftStart || shiftStart === person.shiftStart) return;
    void runRequest(
      () => adminCall<MessageResponse>("admin_setShift", { targetId: person.id, shiftStart }),
      (response) => {
        setStaff((current) => current.map((item) => item.id === person.id ? { ...item, shiftStart } : item));
        setNotice({ message: response.message || "Shift start updated.", tone: "success" });
      },
    );
  }

  function resetStaffDevice(person: StaffMember) {
    if (!window.confirm(`Reset the phone linked to ${person.name}'s account?`)) return;
    void runRequest(
      () => adminCall<MessageResponse>("admin_resetDevice", { targetId: person.id }),
      (response) => {
        setStaff((current) => current.map((item) => item.id === person.id ? { ...item, hasDevice: false } : item));
        setNotice({ message: response.message || "Phone reset.", tone: "success" });
      },
    );
  }

  function saveOneHoliday() {
    if (!singleHolidayDate || !singleHolidayName.trim()) {
      setNotice({ message: "Choose a date and enter a name.", tone: "error" });
      return;
    }
    const item = { date: singleHolidayDate, name: singleHolidayName.trim(), type: singleHolidayType };
    void runRequest(
      () => adminCall<MessageResponse>("admin_addHolidays", { items: [item] }),
      (response) => {
        setHolidays((current) => sortHolidays([...current.filter((holiday) => holiday.date !== item.date), { ...item, originalType: item.type === "Working" ? null : item.type }]));
        setAddHolidayOpen(false);
        setSingleHolidayDate("");
        setSingleHolidayName("");
        setNotice({ message: response.message || "Date added.", tone: "success" });
      },
    );
  }

  function saveBulkHolidays(rows: BulkRow[]) {
    const valid = rows.filter((row) => row.valid);
    if (valid.length === 0) return;
    void runRequest(
      () => adminCall<MessageResponse & { added?: number; skipped?: Array<{ date: string; reason: string }> }>("admin_addHolidays", {
        items: valid.map((row) => ({ date: row.date, name: row.name, type: "Gazetted" })),
      }),
      (response) => {
        setHolidays((current) => sortHolidays([...current, ...valid.map((row) => ({ date: row.date, name: row.name, type: "Gazetted" as const, originalType: "Gazetted" }))]));
        setAddHolidayOpen(false);
        setBulkHolidayText("");
        const skipped = response.skipped?.length ?? 0;
        setNotice({ message: response.message || `${response.added ?? valid.length} holidays saved${skipped ? `; ${skipped} skipped` : ""}.`, tone: "success" });
      },
    );
  }
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return <label className="block"><span className="field-label">{label}</span>{children}</label>;
}

function NoticeBanner({ notice, onDismiss }: { notice: Notice; onDismiss: () => void }) {
  const toneClass = notice.tone === "success" ? "border-brand-green/25 bg-brand-green/10 text-brand-green" : notice.tone === "info" ? "border-brand-blue/20 bg-brand-blue/10 text-brand-blue" : "border-brand-red/20 bg-brand-red/10 text-brand-red";
  return (
    <div role="alert" className={`app-content mt-3 flex min-h-14 max-w-3xl items-center justify-between gap-3 rounded-md border px-4 py-2 text-sm font-medium ${toneClass}`}>
      <span>{notice.message}</span>
      <div className="flex shrink-0 items-center gap-1">
        {notice.retry && <Button type="button" variant="outline" onClick={notice.retry} className="min-h-11 border-current px-3 text-current">Retry</Button>}
        <Button type="button" variant="ghost" size="icon" aria-label="Dismiss message" onClick={onDismiss} className="size-11 text-current"><X /></Button>
      </div>
    </div>
  );
}

function LoadingLine({ label }: { label: string }) {
  return <div className="flex min-h-20 items-center justify-center gap-2 text-sm text-muted-foreground"><LoaderCircle className="size-5 animate-spin" />{label}</div>;
}

function SummaryTile({ label, value, tone }: { label: string; value: number | undefined; tone: "green" | "amber" | "red" | "gray" | "blue" }) {
  const colors = {
    blue: "text-brand-blue bg-brand-blue/10",
    green: "text-brand-green bg-brand-green/10",
    amber: "text-brand-amber bg-brand-amber/15",
    red: "text-brand-red bg-brand-red/10",
    gray: "text-brand-gray bg-muted",
  };
  return <div className={`rounded-md px-3 py-3 text-center ${colors[tone]}`}><p className="text-2xl font-bold tabular-nums">{value ?? "—"}</p><p className="mt-1 text-xs font-semibold">{label}</p></div>;
}

function DashboardRow({ row }: { row: DashboardResponse["rows"][number] }) {
  const [expanded, setExpanded] = useState(false);
  const label = row.status.toLowerCase() === "late" && row.lateByMin !== null ? `Late by ${row.lateByMin} min` : row.status;
  return (
    <article className="admin-card overflow-hidden">
      <Button type="button" variant="ghost" aria-expanded={expanded} onClick={() => setExpanded((current) => !current)} className="h-auto min-h-20 w-full justify-start whitespace-normal p-4 text-left text-brand-navy hover:bg-soft-surface">
        <div className="w-full">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold">{row.name}</span>
            <StatusPill label={label} />
          </div>
          <div className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs text-muted-foreground sm:grid-cols-4">
            <span>Shift {row.shiftStart || "—"}</span><span>In {row.inTime || "—"}</span><span>Out {row.outTime || "—"}</span><span>Hours {row.hours ?? "—"}</span>
          </div>
        </div>
      </Button>
      {expanded && <p className="border-t border-border px-4 py-3 text-sm text-muted-foreground">Distance from office at check-in: {row.distanceM === null ? "Unavailable" : `${row.distanceM} m`}</p>}
    </article>
  );
}

function HolidayRow({ holiday, identity, runRequest, onChange, onDelete }: {
  holiday: Holiday;
  identity: AdminBody;
  runRequest: <T,>(operation: () => Promise<T>, onSuccess: (result: T) => void) => Promise<void>;
  onChange: (holiday: Holiday) => void;
  onDelete: () => void;
}) {
  const badgeClass = holiday.type === "Gazetted" ? "bg-brand-blue/10 text-brand-blue" : holiday.type === "Office closed" ? "bg-brand-purple/10 text-brand-purple" : "bg-brand-green/10 text-brand-green";
  const typeLabel = holiday.type === "Gazetted" ? "Gazetted holiday" : holiday.type === "Office closed" ? "Office closed" : "Working day";

  const setDayType = (type: "Working" | "Restore") => {
    const confirmText = type === "Working" ? `Make ${displayDate(holiday.date, true)} a working day?` : `Restore ${displayDate(holiday.date, true)} as a holiday?`;
    if (!window.confirm(confirmText)) return;
    void runRequest(
      () => post<MessageResponse>({ op: "admin_setDayType", ...identity, date: holiday.date, type }),
      (response) => {
        onChange(type === "Working"
          ? { ...holiday, type: "Working", originalType: holiday.originalType ?? holiday.type }
          : { ...holiday, type: holiday.originalType === "Office closed" ? "Office closed" : "Gazetted", originalType: null });
        announceSuccess(response.message || (type === "Working" ? "Working day saved." : "Holiday restored."));
      },
    );
  };

  const deleteHoliday = () => {
    if (!window.confirm(`Delete ${holiday.name} on ${displayDate(holiday.date, true)}?`)) return;
    void runRequest(
      () => post<MessageResponse>({ op: "admin_deleteHoliday", ...identity, date: holiday.date }),
      (response) => { onDelete(); announceSuccess(response.message || "Date deleted."); },
    );
  };

  return (
    <article className="admin-card flex flex-wrap items-start justify-between gap-3 p-4">
      <div className="min-w-0 flex-1">
        <p className="text-sm text-muted-foreground">{displayDate(holiday.date, true)}</p>
        <p className="mt-1 font-semibold">{holiday.name}</p>
        <span className={`mt-2 inline-flex min-h-7 items-center rounded-full px-3 text-xs font-semibold ${badgeClass}`}>{typeLabel}</span>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {holiday.type === "Working" && holiday.originalType && holiday.originalType !== "Working" && <Button type="button" variant="outline" onClick={() => setDayType("Restore")} className="min-h-12 border-brand-navy/20 px-3 text-xs text-brand-navy">Restore holiday</Button>}
        {holiday.type !== "Working" && <Button type="button" variant="outline" onClick={() => setDayType("Working")} className="min-h-12 border-brand-green/25 px-3 text-xs text-brand-green">Make working day</Button>}
        <Button type="button" variant="ghost" size="icon" aria-label={`Delete ${holiday.name}`} onClick={deleteHoliday} className="size-12 text-brand-red"><Trash2 /></Button>
      </div>
    </article>
  );
}

function PendingCard({ person, fields, onFields, onApprove, onReject, busy }: {
  person: PendingMember;
  fields: ApproveFields;
  onFields: (fields: ApproveFields) => void;
  onApprove: () => void;
  onReject: () => void;
  busy: boolean;
}) {
  return (
    <article className="admin-card space-y-3 p-4">
      <div>
        <p className="font-semibold">{person.name}</p>
        <p className="mt-1 text-sm text-muted-foreground">{person.mobile} <span className="px-1">·</span> {person.id}</p>
        <p className="mt-1 text-xs text-muted-foreground">Registered {person.registeredOn}</p>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Shift start time"><Input type="time" value={fields.shiftStart} onChange={(event) => onFields({ ...fields, shiftStart: event.target.value })} className="field-control min-h-14" required /></Field>
        <label className="block"><span className="field-label">Role</span><select className="field-control w-full" value={fields.role} onChange={(event) => onFields({ ...fields, role: event.target.value === "Admin" ? "Admin" : "Staff" })}><option>Staff</option><option>Admin</option></select></label>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Button type="button" disabled={busy} onClick={onApprove} className="min-h-14 bg-brand-green text-white hover:bg-brand-green/90">Approve</Button>
        <Button type="button" variant="outline" disabled={busy} onClick={onReject} className="min-h-14 border-border text-brand-gray">Reject</Button>
      </div>
    </article>
  );
}

function AddHolidayDialog({ mode, setMode, year, holidays, singleDate, setSingleDate, singleName, setSingleName, singleType, setSingleType, bulkText, setBulkText, busy, onClose, onSaveOne, onSaveBulk }: {
  mode: "choose" | "one" | "list";
  setMode: (mode: "choose" | "one" | "list") => void;
  year: string;
  holidays: Holiday[];
  singleDate: string;
  setSingleDate: (value: string) => void;
  singleName: string;
  setSingleName: (value: string) => void;
  singleType: Holiday["type"];
  setSingleType: (value: Holiday["type"]) => void;
  bulkText: string;
  setBulkText: (value: string) => void;
  busy: boolean;
  onClose: () => void;
  onSaveOne: () => void;
  onSaveBulk: (rows: BulkRow[]) => void;
}) {
  const preview = useMemo(() => parseBulkRows(bulkText, holidays, Number(year)), [bulkText, holidays, year]);
  const validCount = preview.filter((row) => row.valid).length;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-brand-navy/45 p-0 sm:items-center sm:p-4">
      <section role="dialog" aria-modal="true" aria-labelledby="holiday-dialog-title" className="max-h-[92svh] w-full max-w-xl overflow-y-auto rounded-t-lg bg-white p-5 shadow-xl sm:rounded-lg sm:p-6">
        <div className="flex items-center justify-between gap-3">
          <h2 id="holiday-dialog-title" className="text-xl font-bold">Add dates</h2>
          <Button type="button" variant="ghost" size="icon" aria-label="Close" onClick={onClose} className="size-12"><X /></Button>
        </div>
        {mode === "choose" && <div className="mt-5 grid gap-3 sm:grid-cols-2"><Button type="button" onClick={() => setMode("one")} className="min-h-16 bg-brand-navy text-primary-foreground hover:bg-brand-navy/90">Add one</Button><Button type="button" variant="outline" onClick={() => setMode("list")} className="min-h-16 border-brand-navy/20 text-brand-navy">Add list for the year</Button></div>}
        {mode === "one" && (
          <div className="mt-5 space-y-4">
            <Field label="Date"><Input type="date" min={`${year}-01-01`} max={`${year}-12-31`} value={singleDate} onChange={(event) => setSingleDate(event.target.value)} className="field-control" required /></Field>
            <Field label="Name"><Input value={singleName} onChange={(event) => setSingleName(event.target.value)} className="field-control" required /></Field>
            <label className="block"><span className="field-label">Type</span><select className="field-control w-full" value={singleType} onChange={(event) => setSingleType(event.target.value as Holiday["type"])}><option value="Gazetted">Gazetted holiday</option><option value="Office closed">Office closed</option><option value="Working">Working day</option></select></label>
            <Button type="button" disabled={busy} onClick={onSaveOne} className="min-h-14 w-full bg-brand-navy text-primary-foreground hover:bg-brand-navy/90">Save date</Button>
          </div>
        )}
        {mode === "list" && (
          <div className="mt-5 space-y-4">
            <Field label={`Paste dates for ${year} (one per line)`}><textarea value={bulkText} onChange={(event) => setBulkText(event.target.value)} placeholder={`2027-01-26, Republic Day`} rows={5} className="field-control min-h-32 w-full resize-y py-3" /></Field>
            {preview.length > 0 && (
              <div className="overflow-x-auto rounded-md border border-border">
                <table className="w-full min-w-[26rem] text-left text-sm">
                  <thead className="bg-soft-surface"><tr><th className="p-3">Date</th><th className="p-3">Name</th><th className="p-3">Review</th></tr></thead>
                  <tbody>{preview.map((row, index) => <tr key={`${row.date}-${index}`} className={row.valid ? "text-brand-green" : "text-brand-red"}><td className="border-t border-border p-3">{row.date || "—"}</td><td className="border-t border-border p-3">{row.name || "—"}</td><td className="border-t border-border p-3">{row.valid ? "Ready" : row.reason}</td></tr>)}</tbody>
                </table>
              </div>
            )}
            <Button type="button" disabled={busy || validCount === 0} onClick={() => onSaveBulk(preview)} className="min-h-14 w-full bg-brand-navy text-primary-foreground hover:bg-brand-navy/90">Save {validCount} holidays</Button>
          </div>
        )}
      </section>
    </div>
  );
}

function StatusPill({ label }: { label: string }) {
  return <span className={`inline-flex min-h-7 max-w-full items-center rounded-full px-3 py-1 text-xs font-semibold ${statusClass(label)}`}>{label}</span>;
}

function statusClass(label: string) {
  const value = label.toLowerCase();
  if (value.includes("on leave")) return "bg-brand-blue/10 text-brand-blue";
  if (value.includes("worked on holiday")) return "bg-brand-teal/10 text-brand-teal";
  if (value.includes("weekly off") || value.includes("holiday")) return "bg-brand-blue/10 text-brand-blue";
  if (value.includes("present")) return "bg-brand-green/10 text-brand-green";
  if (value.includes("late")) return "bg-brand-amber/20 text-brand-navy";
  if (value.includes("half day")) return "bg-brand-orange/10 text-brand-orange";
  if (value.includes("absent")) return "bg-brand-red/10 text-brand-red";
  if (value.includes("not in yet")) return "bg-muted text-brand-gray";
  return "bg-muted text-brand-gray";
}

function homeStatusText(status: StatusResponse) {
  if (status.state === "NOT_IN") return "Not checked in yet";
  if (status.state === "IN") return `Checked in at ${status.inTime || "—"}`;
  return `Day complete: ${status.inTime || "—"} to ${status.outTime || "—"}${status.hours !== null && status.hours !== undefined ? ` (${status.hours})` : ""}`;
}

function offDayMessage(status: StatusResponse) {
  if (status.dayType === "HOLIDAY") return `Today is a holiday: ${status.holidayName || "Holiday"}`;
  if (status.dayType === "OFFICE_CLOSED") return "Office is closed today";
  return "Weekly off. If you are working today, you can still check in.";
}

function isWorkingDay(dayType: string | undefined) {
  return dayType?.toUpperCase() === "WORKING";
}

function friendlyApiMessage(error: ApiError) {
  switch (error.code) {
    case "MOBILE_EXISTS": return "This mobile number is already registered. Try logging in, or ask admin to reset your phone.";
    case "PENDING_APPROVAL": return "Your registration is waiting for admin approval.";
    case "DEVICE_MISMATCH": return "This account is linked to another phone. Please contact Aarti Ma'am to reset it.";
    case "REJECTED": return "Your registration was not approved. Please contact Aarti Ma'am.";
    case "NOT_ADMIN": return "Only admin can do this.";
    case "INVALID_LOGIN": return "The Employee ID or mobile number and PIN do not match.";
    case "LOCKED": return error.message || "This account is temporarily locked. Please try again later.";
    case "INACTIVE": return error.message || "This account is inactive. Please contact Aarti Ma'am.";
    default: return error.message || "Please try again.";
  }
}

function isSession(value: unknown): value is Session {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Record<string, unknown>;
  return typeof candidate.employeeId === "string" && typeof candidate.name === "string" && typeof candidate.token === "string" && typeof candidate.shiftStart === "string" && (candidate.role === "Staff" || candidate.role === "Admin");
}

function localDate(date: Date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function shiftDate(value: string, offset: number) {
  const [yearText, monthText, dayText] = value.split("-");
  const date = new Date(Number(yearText), Number(monthText) - 1, Number(dayText));
  date.setDate(date.getDate() + offset);
  return localDate(date);
}

function clockTime(date: Date) {
  return date.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", hour12: false });
}

function longDate(date: Date) {
  return date.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
}

function displayDate(value: string, includeWeekday: boolean) {
  const date = new Date(`${value}T00:00:00`);
  return date.toLocaleDateString(undefined, includeWeekday
    ? { weekday: "long", day: "numeric", month: "short", year: "numeric" }
    : { day: "numeric", month: "short", year: "numeric" });
}

function sortHolidays(items: Holiday[]) {
  return [...items].sort((a, b) => a.date.localeCompare(b.date));
}

function visibleHolidays(items: Holiday[]) {
  return sortHolidays(items).filter((holiday) => {
    const weekday = new Date(`${holiday.date}T00:00:00`).getDay();
    return weekday !== 0 || holiday.type === "Working";
  });
}

function parseBulkRows(text: string, existing: Holiday[], selectedYear: number): BulkRow[] {
  const usedDates = new Set(existing.map((holiday) => holiday.date));
  return text.split(/\r?\n/).map((line) => line.trim()).filter(Boolean).map((line) => {
    const comma = line.indexOf(",");
    const date = comma >= 0 ? line.slice(0, comma).trim() : "";
    const name = comma >= 0 ? line.slice(comma + 1).trim() : "";
    let reason = "";
    if (comma < 0) reason = "Use date, name";
    else if (!isValidDate(date)) reason = "Invalid date";
    else if (new Date(`${date}T00:00:00`).getFullYear() !== selectedYear) reason = `Date is not in ${selectedYear}`;
    else if (!name) reason = "Name is required";
    else if (usedDates.has(date)) reason = "Duplicate date";
    const valid = reason === "";
    if (valid) usedDates.add(date);
    return { date, name, valid, reason };
  });
}

function isValidDate(value: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(`${value}T00:00:00`);
  return !Number.isNaN(date.getTime()) && localDate(date) === value;
}

function sortedDashboardRows(rows: DashboardResponse["rows"]) {
  const rank = (status: string) => status.toLowerCase() === "late" ? 0 : status.toLowerCase() === "absent" ? 1 : 2;
  return [...rows].sort((a, b) => rank(a.status) - rank(b.status));
}

function announceSuccess(message: string) {
  window.dispatchEvent(new CustomEvent("attendance-success", { detail: message }));
}