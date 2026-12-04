import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ArrowLeft, Download, LoaderCircle, Printer } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { post } from "@/lib/api";
import type {
  AdminBody,
  AdminLeaveRequest,
  AdminLeaveResponse,
  ApiResponse,
  LeaveBalanceRow,
  LeaveBalancesResponse,
  LeaveMineResponse,
  LeaveRequest,
  MonthlyReportResponse,
  RunRequest,
} from "@/lib/api";

interface Props {
  identity: AdminBody;
  runRequest: RunRequest;
  busy: boolean;
}

function announce(message: string) {
  window.dispatchEvent(new CustomEvent("attendance-success", { detail: message }));
}

function fmtDate(value: string) {
  const [y, m, d] = value.split("-").map(Number);
  if (!y || !m || !d) return value;
  return new Date(y, m - 1, d).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

function rangeText(r: Pick<LeaveRequest, "fromDate" | "toDate" | "halfDay">) {
  if (r.fromDate === r.toDate) return `${fmtDate(r.fromDate)}${r.halfDay ? " (half day)" : ""}`;
  return `${fmtDate(r.fromDate)} to ${fmtDate(r.toDate)}`;
}

function daysText(n: number) {
  return `${n} day${n === 1 ? "" : "s"}`;
}

function LeavePill({ status }: { status: string }) {
  const tone =
    status === "Approved"
      ? "bg-brand-green/10 text-brand-green"
      : status === "Rejected"
        ? "bg-brand-red/10 text-brand-red"
        : status === "Pending"
          ? "bg-brand-amber/20 text-brand-navy"
          : "bg-muted text-brand-gray";
  return <span className={`inline-flex min-h-7 items-center rounded-full px-3 py-1 text-xs font-semibold ${tone}`}>{status}</span>;
}

function Loading({ label }: { label: string }) {
  return (
    <div className="flex min-h-20 items-center justify-center gap-2 text-sm text-muted-foreground">
      <LoaderCircle className="size-5 animate-spin" />
      {label}
    </div>
  );
}

function FieldBox({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="field-label">{label}</span>
      {children}
    </label>
  );
}

export function LeaveScreen({ identity, runRequest, busy, onBack }: Props & { onBack: () => void }) {
  const [data, setData] = useState<LeaveMineResponse | null>(null);
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [half, setHalf] = useState(false);
  const [reason, setReason] = useState("");

  const load = useCallback(
    () => runRequest(() => post<LeaveMineResponse>({ op: "leave_my", ...identity }), setData),
    [identity, runRequest],
  );

  useEffect(() => {
    void load();
  }, [load]);

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void runRequest(
      async () => {
        const res = await post<ApiResponse>({
          op: "leave_apply",
          ...identity,
          fromDate,
          toDate: half ? fromDate : toDate || fromDate,
          halfDay: half,
          reason: reason.trim(),
        });
        const fresh = await post<LeaveMineResponse>({ op: "leave_my", ...identity });
        return { res, fresh };
      },
      ({ res, fresh }) => {
        setData(fresh);
        setFromDate("");
        setToDate("");
        setHalf(false);
        setReason("");
        announce(res.message || "Leave request sent.");
      },
    );
  };

  const cancel = (r: LeaveRequest) => {
    if (!window.confirm(`Cancel your leave request for ${rangeText(r)}?`)) return;
    void runRequest(
      async () => {
        const res = await post<ApiResponse>({ op: "leave_cancel", ...identity, requestId: r.requestId });
        const fresh = await post<LeaveMineResponse>({ op: "leave_my", ...identity });
        return { res, fresh };
      },
      ({ res, fresh }) => {
        setData(fresh);
        announce(res.message || "Leave request cancelled.");
      },
    );
  };

  return (
    <section className="app-content max-w-lg py-5">
      <div className="flex min-h-14 items-center gap-2">
        <Button type="button" variant="ghost" size="icon" aria-label="Back to Home" onClick={onBack} className="size-14 text-brand-navy">
          <ArrowLeft className="size-5" />
        </Button>
        <h1 className="text-2xl font-bold">My leave</h1>
      </div>

      <div className="admin-card mt-4 p-5 text-center">
        <p className="text-sm font-semibold text-muted-foreground">Leave balance</p>
        <p className={`mt-1 text-5xl font-bold tabular-nums ${data && data.balance < 0 ? "text-brand-red" : "text-brand-navy"}`}>
          {data ? data.balance : "—"}
        </p>
        <p className="mt-1 text-sm text-muted-foreground">
          {data ? `days${data.pendingDays > 0 ? ` · ${daysText(data.pendingDays)} waiting for approval` : ""}` : ""}
        </p>
      </div>

      <form onSubmit={submit} className="admin-card mt-4 space-y-4 p-4">
        <h2 className="text-lg font-bold">Apply for leave</h2>
        <FieldBox label={half ? "Date" : "From date"}>
          <Input type="date" required value={fromDate} onChange={(e) => setFromDate(e.target.value)} className="field-control" />
        </FieldBox>
        {!half && (
          <FieldBox label="To date">
            <Input type="date" required min={fromDate || undefined} value={toDate} onChange={(e) => setToDate(e.target.value)} className="field-control" />
          </FieldBox>
        )}
        <label className="flex min-h-12 items-center gap-3 text-sm font-semibold">
          <input type="checkbox" checked={half} onChange={(e) => setHalf(e.target.checked)} className="size-5 accent-[var(--brand-green)]" />
          Half day
        </label>
        <FieldBox label="Reason">
          <Input type="text" required minLength={3} maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} className="field-control" placeholder="For example: family function" />
        </FieldBox>
        <p className="text-xs text-muted-foreground">Sundays and holidays are not counted.</p>
        <Button type="submit" disabled={busy || !fromDate || (!half && !toDate) || reason.trim().length < 3} className="min-h-14 w-full bg-brand-navy text-primary-foreground hover:bg-brand-navy/90">
          Send request
        </Button>
      </form>

      <h2 className="mt-8 text-lg font-bold">My requests</h2>
      <div className="mt-3 space-y-3">
        {data === null && busy && <Loading label="Loading your leave…" />}
        {data?.requests.length === 0 && <p className="py-6 text-center text-sm text-muted-foreground">No leave requests yet.</p>}
        {data?.requests.map((r) => (
          <article key={r.requestId} className="admin-card p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="font-semibold text-brand-navy">{rangeText(r)}</p>
                <p className="mt-1 text-sm text-muted-foreground">{daysText(r.days)} · {r.reason}</p>
              </div>
              <LeavePill status={r.status} />
            </div>
            {r.note && <p className="mt-2 text-sm text-muted-foreground">Admin note: {r.note}</p>}
            {r.status === "Pending" && (
              <Button type="button" variant="outline" disabled={busy} onClick={() => cancel(r)} className="mt-3 min-h-12 border-brand-navy/20 text-brand-navy">
                Cancel request
              </Button>
            )}
          </article>
        ))}
      </div>
    </section>
  );
}

export function AdminLeave({ identity, runRequest, busy }: Props) {
  const [filter, setFilter] = useState<"Pending" | "All">("Pending");
  const [requests, setRequests] = useState<AdminLeaveRequest[] | null>(null);
  const [balances, setBalances] = useState<LeaveBalanceRow[] | null>(null);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [notes, setNotes] = useState<Record<string, string>>({});

  const fetchAll = useCallback(
    async (status: string) => {
      const [reqs, bals] = await Promise.all([
        post<AdminLeaveResponse>({ op: "admin_leave_requests", ...identity, status }),
        post<LeaveBalancesResponse>({ op: "admin_leave_balances", ...identity }),
      ]);
      return { reqs, bals };
    },
    [identity],
  );

  const apply = useCallback((result: { reqs: AdminLeaveResponse; bals: LeaveBalancesResponse }) => {
    setRequests(result.reqs.requests);
    setBalances(result.bals.staff);
    setEdits({});
  }, []);

  useEffect(() => {
    void runRequest(() => fetchAll(filter), apply);
  }, [apply, fetchAll, filter, runRequest]);

  const decide = (r: AdminLeaveRequest, decision: "Approve" | "Reject" | "Cancel") => {
    if (decision !== "Approve" && !window.confirm(`${decision} ${r.name}'s leave (${rangeText(r)})?`)) return;
    void runRequest(
      async () => {
        const res = await post<ApiResponse>({
          op: "admin_leave_decide",
          ...identity,
          requestId: r.requestId,
          decision,
          note: (notes[r.requestId] ?? "").trim(),
        });
        const fresh = await fetchAll(filter);
        return { res, fresh };
      },
      ({ res, fresh }) => {
        apply(fresh);
        announce(res.message || "Saved.");
      },
    );
  };

  const changed = (balances ?? []).filter((b) => {
    const v = edits[b.id];
    return v !== undefined && v.trim() !== "" && Number(v) !== b.balance;
  });
  const invalid = changed.some((b) => {
    const n = Number(edits[b.id]);
    return !Number.isFinite(n) || n < 0 || n > 365;
  });

  const saveBalances = () => {
    const items = changed.map((b) => ({ targetId: b.id, days: Number(edits[b.id]) }));
    void runRequest(
      async () => {
        const res = await post<ApiResponse>({ op: "admin_leave_setBalance", ...identity, mode: "set", items });
        const fresh = await fetchAll(filter);
        return { res, fresh };
      },
      ({ res, fresh }) => {
        apply(fresh);
        announce(res.message || "Leave balances saved.");
      },
    );
  };

  return (
    <div className="pt-5">
      <section>
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-lg font-bold">Leave requests</h2>
          <select aria-label="Request filter" className="field-control min-h-12 w-36" value={filter} onChange={(e) => setFilter(e.target.value as "Pending" | "All")}>
            <option value="Pending">Pending</option>
            <option value="All">All</option>
          </select>
        </div>
        <div className="mt-3 space-y-3">
          {requests === null && busy && <Loading label="Loading leave requests…" />}
          {requests?.length === 0 && <p className="py-4 text-sm text-muted-foreground">{filter === "Pending" ? "No leave requests waiting." : "No leave requests yet."}</p>}
          {requests?.map((r) => (
            <article key={r.requestId} className="admin-card p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="font-semibold text-brand-navy">{r.name}</p>
                  <p className="mt-1 text-sm">{rangeText(r)} · {daysText(r.days)}</p>
                  <p className="mt-1 text-sm text-muted-foreground">{r.reason}</p>
                  <p className={`mt-1 text-xs font-semibold ${r.balance < r.days && r.status === "Pending" ? "text-brand-red" : "text-muted-foreground"}`}>Balance now: {r.balance} days</p>
                </div>
                <LeavePill status={r.status} />
              </div>
              {r.status === "Pending" && (
                <div className="mt-3 space-y-3">
                  <Input type="text" maxLength={200} aria-label="Note (optional)" placeholder="Note (optional)" value={notes[r.requestId] ?? ""} onChange={(e) => setNotes((cur) => ({ ...cur, [r.requestId]: e.target.value }))} className="field-control" />
                  <div className="flex gap-2">
                    <Button type="button" disabled={busy} onClick={() => decide(r, "Approve")} className="min-h-14 flex-1 bg-brand-green text-white hover:bg-brand-green/90">Approve</Button>
                    <Button type="button" variant="outline" disabled={busy} onClick={() => decide(r, "Reject")} className="min-h-14 flex-1 border-brand-red/30 text-brand-red">Reject</Button>
                  </div>
                </div>
              )}
              {r.status === "Approved" && (
                <Button type="button" variant="outline" disabled={busy} onClick={() => decide(r, "Cancel")} className="mt-3 min-h-12 border-brand-navy/20 text-brand-navy">Cancel this leave</Button>
              )}
              {r.note && r.status !== "Pending" && <p className="mt-2 text-sm text-muted-foreground">Note: {r.note}</p>}
            </article>
          ))}
        </div>
      </section>

      <section className="mt-8">
        <h2 className="text-lg font-bold">Leave balances</h2>
        <p className="mt-1 text-sm text-muted-foreground">Type a number of days against a name and save. Approved leave is deducted automatically.</p>
        <div className="mt-3 space-y-3">
          {balances === null && busy && <Loading label="Loading balances…" />}
          {balances?.map((b) => (
            <article key={b.id} className="admin-card flex flex-wrap items-center justify-between gap-3 p-4">
              <div className="min-w-0 flex-1">
                <p className="font-semibold">{b.name}</p>
                <p className="text-xs text-muted-foreground">{b.pendingDays > 0 ? `${daysText(b.pendingDays)} pending approval` : "No pending requests"}</p>
              </div>
              <Input type="number" step="0.5" min="0" max="365" inputMode="decimal" aria-label={`${b.name} leave balance`} value={edits[b.id] ?? String(b.balance)} onChange={(e) => setEdits((cur) => ({ ...cur, [b.id]: e.target.value }))} className="field-control min-h-12 w-28 text-center" />
            </article>
          ))}
          {balances && balances.length > 0 && (
            <Button type="button" disabled={busy || changed.length === 0 || invalid} onClick={saveBalances} className="min-h-14 w-full bg-brand-navy text-primary-foreground hover:bg-brand-navy/90">
              Save balances{changed.length > 0 ? ` (${changed.length})` : ""}
            </Button>
          )}
          {invalid && <p className="text-sm text-brand-red">Balances must be between 0 and 365 days.</p>}
        </div>
      </section>
    </div>
  );
}

function currentMonth() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function monthLabel(value: string) {
  const [y, m] = value.split("-").map(Number);
  if (!y || !m) return value;
  return new Date(y, m - 1, 1).toLocaleDateString("en-IN", { month: "long", year: "numeric" });
}

function csvCell(value: string | number) {
  const text = String(value);
  return /[",\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

export function AdminReport({ identity, runRequest, busy }: Props) {
  const [month, setMonth] = useState(currentMonth());
  const [data, setData] = useState<MonthlyReportResponse | null>(null);

  useEffect(() => {
    if (!/^[0-9]{4}-[0-9]{2}$/.test(month)) return;
    setData(null);
    void runRequest(() => post<MonthlyReportResponse>({ op: "admin_monthlyReport", ...identity, month }), setData);
  }, [identity, month, runRequest]);

  const downloadCsv = () => {
    if (!data) return;
    const head = ["Employee ID", "Name", "Working days", "Present", "Late", "Half day", "Worked on holiday", "Leave", "Absent", "Hours", "Leave balance"];
    const lines = [head.join(",")].concat(
      data.rows.map((r) => [r.id, r.name, r.workingDays, r.present, r.late, r.halfDay, r.holidayWorked, r.leave, r.absent, r.hours, r.leaveBalance].map(csvCell).join(",")),
    );
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `attendance-report-${data.month}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="pt-5">
      <div className="hidden items-center gap-3 pb-4 print:flex">
        <img src="/logo.png" alt="Aarti Beri & Associates" className="h-10 object-contain" />
        <h2 className="text-xl font-bold">Attendance report - {monthLabel(month)}</h2>
      </div>
      <div className="flex items-center gap-2 print:hidden">
        <Input type="month" aria-label="Report month" value={month} max={currentMonth()} onChange={(e) => setMonth(e.target.value)} className="field-control min-w-0 flex-1 text-center font-semibold" />
        <Button type="button" variant="outline" disabled={!data} onClick={downloadCsv} className="min-h-14 border-brand-navy/20 px-3 text-brand-navy"><Download /> CSV</Button>
        <Button type="button" variant="outline" disabled={!data} onClick={() => window.print()} className="min-h-14 border-brand-navy/20 px-3 text-brand-navy"><Printer /> Print</Button>
      </div>
      {data === null && busy && <Loading label="Preparing report…" />}
      {data && (
        <>
          <p className="mt-4 text-sm text-muted-foreground">
            {monthLabel(data.month)} · {data.totalWorkingDays} working days in the month, counted up to {fmtDate(data.to)}.
          </p>
          <div className="mt-3 overflow-x-auto rounded-md border border-border bg-white">
            <table className="w-full min-w-[40rem] text-left text-sm">
              <thead className="bg-soft-surface text-xs text-muted-foreground">
                <tr>
                  {["Name", "Days", "Present", "Late", "Half", "Leave", "Absent", "Hours", "Balance"].map((h) => (
                    <th key={h} className={`px-3 py-3 font-semibold ${h === "Name" ? "" : "text-center"}`}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.rows.map((r) => (
                  <tr key={r.id} className="border-t border-border">
                    <td className="px-3 py-3 font-semibold text-brand-navy">{r.name}</td>
                    <td className="px-3 py-3 text-center tabular-nums">{r.workingDays}</td>
                    <td className="px-3 py-3 text-center tabular-nums">{r.present}</td>
                    <td className="px-3 py-3 text-center tabular-nums">{r.late}</td>
                    <td className="px-3 py-3 text-center tabular-nums">{r.halfDay}</td>
                    <td className="px-3 py-3 text-center tabular-nums">{r.leave}</td>
                    <td className={`px-3 py-3 text-center tabular-nums ${r.absent > 0 ? "font-semibold text-brand-red" : ""}`}>{r.absent}</td>
                    <td className="px-3 py-3 text-center tabular-nums">{r.hours}</td>
                    <td className={`px-3 py-3 text-center tabular-nums ${r.leaveBalance < 0 ? "font-semibold text-brand-red" : ""}`}>{r.leaveBalance}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {data.rows.some((r) => r.holidayWorked > 0) && (
            <p className="mt-3 text-xs text-muted-foreground">
              Days worked on holidays: {data.rows.filter((r) => r.holidayWorked > 0).map((r) => `${r.name} ${r.holidayWorked}`).join(", ")}.
            </p>
          )}
        </>
      )}
    </div>
  );
}
