import type { Metadata } from "next";
import Link from "next/link";
import { Icon } from "@/components/icons";
import { AutoFilter } from "@/components/ui/AutoFilter";
import { AddPersonButton, DeletePersonButton, EditPersonButton, SyncNowButton } from "@/components/users/UserActions";
import { guardPage } from "@/lib/guard";
import { createClient } from "@/lib/supabase/server";
import { daysUntil } from "@/lib/rules/declarations";
import { FIRM_ROLE_LABEL, flagLabels, initials, type FirmRole } from "@/lib/rules/roles";
import { getSettings } from "@/lib/session";

export const metadata: Metadata = { title: "Users & Roles" };

export interface PersonRow {
  id: string; full_name: string; email: string; designation: string | null; office: string | null; firm_role: FirmRole;
  is_risk_partner: boolean; is_managing_partner: boolean; is_eqcr_eligible: boolean; auth_source: "entra" | "demo";
  status: "active" | "inactive"; joined_on: string; left_on: string | null; is_new_joiner: boolean;
  annual_state: "cleared" | "pending" | "overdue" | "not_requested" | "inactive"; annual_due: string | null;
}

const PAGE = 25;
const WHEN = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kolkata" });
const DAY = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });

function when(iso: string): string {
  const d = new Date(iso);
  const today = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata" }).format(new Date());
  const that = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata" }).format(d);
  const time = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kolkata" }).format(d);
  return today === that ? `today ${time}` : WHEN.format(d);
}

function AnnualChip({ p }: { p: PersonRow }) {
  if (p.annual_state === "inactive") return <span className="muted">—</span>;
  if (p.annual_state === "cleared") return <span className="chip s-cleared"><Icon name="check-circle" size={14} />Cleared</span>;
  if (p.annual_state === "not_requested") return <span className="chip s-neutral">Not requested</span>;
  const n = p.annual_due ? daysUntil(p.annual_due) : 0;
  if (p.annual_state === "overdue") return <span className="chip s-overdue"><Icon name="clock" size={14} />{-n} day{n === -1 ? "" : "s"}</span>;
  return <span className="chip s-pending"><Icon name="clock" size={14} />{n === 0 ? "Due today" : `Due in ${n} day${n === 1 ? "" : "s"}`}</span>;
}

type Q = { q?: string; role?: string; status?: string; annual?: string; page?: string; msg?: string };

export default async function UsersPage({ searchParams }: { searchParams: Promise<Q> }) {
  const { person: me } = await guardPage("/users");
  const q = await searchParams;
  const supabase = await createClient();
  const { riskPartnerLabel } = await getSettings();
  const [{ data, error }, { data: lastSync }] = await Promise.all([
    supabase.rpc("people_overview"),
    supabase.from("jobs_runs").select("started_at, status, result, started_by").eq("job", "entra_sync").order("started_at", { ascending: false }).limit(1).maybeSingle(),
  ]);
  const all = (data ?? []) as PersonRow[];
  const s = (q.q ?? "").trim().toLowerCase();
  const rows = all.filter((p) =>
    (!s || p.full_name.toLowerCase().includes(s) || p.email.toLowerCase().includes(s)) &&
    (!q.role || q.role === "all" || p.firm_role === q.role) &&
    (!q.status || q.status === "all" || (q.status === "new" ? p.is_new_joiner : q.status === "active" ? p.status === "active" && !p.is_new_joiner : p.status === q.status)) &&
    (!q.annual || q.annual === "all" || p.annual_state === q.annual));
  const page = Math.max(1, Number(q.page ?? 1) || 1);
  const pages = Math.max(1, Math.ceil(rows.length / PAGE));
  const shown = rows.slice((page - 1) * PAGE, page * PAGE);
  const link = (n: number) => "?" + new URLSearchParams({ ...Object.fromEntries(Object.entries(q).filter(([k, v]) => v && k !== "msg")), page: String(n) } as Record<string, string>);

  const holders = {
    risk: all.find((p) => p.is_risk_partner && p.status === "active") ?? null,
    managing: all.find((p) => p.is_managing_partner && p.status === "active") ?? null,
  };
  const sync = lastSync as { started_at: string; status: string; result: Record<string, unknown> | null } | null;
  const syncNew = (sync?.result?.new_joiners as string[] | undefined) ?? [];
  const syncLeft = (sync?.result?.leavers as string[] | undefined) ?? [];
  const entraCount = all.filter((p) => p.auth_source === "entra").length;

  return (
    <>
      <div className="phead">
        <div>
          <h1>Users &amp; Roles</h1>
          <p className="pdesc">Everyone in the firm, their firm role and flags. People come from Microsoft 365; roles and flags are set here.</p>
        </div>
        <div className="actions">
          <SyncNowButton />
          <AddPersonButton />
        </div>
      </div>

      {sync ? (
        <div className={`banner ${sync.status === "failed" ? "red" : "info"}`} role="status" style={{ alignItems: "center" }}>
          <Icon name={sync.status === "failed" ? "alert" : "refresh"} size={20} />
          <span className="grow">
            <b>Last Microsoft 365 sync: {when(sync.started_at)}</b>
            {sync.status === "failed"
              ? <> — it did not complete: {String(sync.result?.error ?? "unknown error")}</>
              : <> — {syncNew.length
                  ? <>{syncNew.length} new joiner{syncNew.length === 1 ? "" : "s"} found ({syncNew.join(", ")}). Their new joiner declaration was sent automatically.</>
                  : "no new joiners."}
                  {syncLeft.length > 0 && <> {syncLeft.length} leaver{syncLeft.length === 1 ? "" : "s"} ({syncLeft.join(", ")}) made inactive and removed from open engagements.</>}</>}
          </span>
          <Link className="btn btn-secondary btn-sm" href="/settings/general#set7">View sync log</Link>
        </div>
      ) : (
        <div className="banner info" role="status" style={{ alignItems: "center" }}>
          <Icon name="info" size={20} />
          <span className="grow"><b>Microsoft 365 has not been synced yet.</b> Press &ldquo;Sync from Microsoft 365 now&rdquo; to bring in the firm&apos;s Microsoft 365 accounts. After that it runs every 15 minutes.</span>
        </div>
      )}
      {error && <div className="banner red" role="alert"><div>{error.message}</div></div>}

      <section className="card flush">
        <div className="card-h">
          <h2>{all.length} people</h2>
          <span className="small muted">{entraCount} from Microsoft 365 · {all.length - entraCount} demo accounts</span>
        </div>
        <AutoFilter>
          <div className="field" style={{ minWidth: 240 }}>
            <label htmlFor="us">Search</label>
            <input id="us" name="q" className="input" type="search" placeholder="Name or email" defaultValue={q.q} />
          </div>
          <div className="field">
            <label htmlFor="ur">Firm role</label>
            <select id="ur" name="role" className="select" defaultValue={q.role ?? "all"}>
              <option value="all">All roles</option><option value="admin">Admin</option><option value="partner">Partner</option>
              <option value="manager">Manager</option><option value="staff">Staff</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="ust">Status</label>
            <select id="ust" name="status" className="select" defaultValue={q.status ?? "all"}>
              <option value="all">All statuses</option><option value="active">Active</option><option value="new">New joiner</option><option value="inactive">Inactive</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="uan">Annual status</label>
            <select id="uan" name="annual" className="select" defaultValue={q.annual ?? "all"}>
              <option value="all">Any</option><option value="cleared">Cleared</option><option value="pending">Pending</option>
              <option value="overdue">Overdue</option><option value="not_requested">Not requested</option>
            </select>
          </div>
          <button type="submit" className="sr-only">Apply filters</button>
        </AutoFilter>
        <div className="t-scroll" role="region" aria-label="People" tabIndex={0}>
        <table className="t t-fit">
          <thead>
            <tr>
              <th scope="col">Name and email</th>
              <th scope="col" style={{ width: "10%" }}>Designation</th>
              <th scope="col" style={{ width: "7%" }}>Office</th>
              <th scope="col" style={{ width: "9%" }}>Firm role</th>
              <th scope="col" style={{ width: "11%" }}>Flags</th>
              <th scope="col" style={{ width: "11%" }}>Sign-in source</th>
              <th scope="col" style={{ width: "9%" }}>Status</th>
              <th scope="col" style={{ width: "12%" }}>Annual status</th>
              <th scope="col" style={{ width: 96 }}><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {shown.map((p) => {
              const flags = flagLabels(p, riskPartnerLabel);
              return (
                <tr key={p.id} style={p.status === "inactive" ? { color: "#5B6B7F" } : undefined}>
                  <td>
                    <div className="cell">
                      <span className="avatar soft">{initials(p.full_name)}</span>
                      <div className="cell-col">
                        <span style={{ fontWeight: 500 }}>{p.full_name}</span>
                        <span className="small muted" style={{ overflowWrap: "anywhere" }}>{p.email}</span>
                      </div>
                    </div>
                  </td>
                  <td>{p.designation ?? <span className="muted">—</span>}</td>
                  <td>{p.office ?? <span className="muted">—</span>}</td>
                  <td><span className="role">{FIRM_ROLE_LABEL[p.firm_role]}</span></td>
                  <td><div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>{flags.length ? flags.map((f) => <span key={f} className="flag">{f}</span>) : <span className="muted">—</span>}</div></td>
                  <td>{p.auth_source === "entra"
                    ? <span className="small">Microsoft 365</span>
                    : <span className="tag" style={{ height: 18, fontSize: 11 }}>Demo account</span>}</td>
                  <td>
                    {p.status === "inactive"
                      ? <span className="chip s-neutral" title={p.left_on ? `Left ${DAY.format(new Date(p.left_on))}` : undefined}>Inactive</span>
                      : p.is_new_joiner
                        ? <span className="chip s-neutral" style={{ background: "#E7EEFB", color: "#1E4FA8", borderColor: "#C4D5F5" }}>New joiner</span>
                        : <span className="chip s-neutral">Active</span>}
                  </td>
                  <td><AnnualChip p={p} /></td>
                  <td>
                    <div className="row-actions">
                      {p.status === "active" && (
                        <EditPersonButton person={{ id: p.id, name: p.full_name, email: p.email, role: p.firm_role, risk: p.is_risk_partner, managing: p.is_managing_partner, eqcr: p.is_eqcr_eligible }}
                          riskLabel={riskPartnerLabel}
                          riskHolder={holders.risk && holders.risk.id !== p.id ? holders.risk.full_name : null}
                          managingHolder={holders.managing && holders.managing.id !== p.id ? holders.managing.full_name : null} />
                      )}
                      {me.firm_role === "admin" && p.id !== me.id && <DeletePersonButton id={p.id} name={p.full_name} />}
                    </div>
                  </td>
                </tr>
              );
            })}
            {shown.length === 0 && <tr><td colSpan={9} className="empty">No one matches these filters.</td></tr>}
          </tbody>
        </table>
        </div>
        <div className="card-f">
          <span>Showing {shown.length ? (page - 1) * PAGE + 1 : 0}–{(page - 1) * PAGE + shown.length} of {rows.length}</span>
          <span style={{ display: "flex", gap: 8 }}>
            {page > 1 && <a className="btn btn-secondary btn-sm" href={link(page - 1)}>Previous page</a>}
            {page < pages && <a className="btn btn-secondary btn-sm" href={link(page + 1)}>Next page</a>}
          </span>
        </div>
      </section>
    </>
  );
}
