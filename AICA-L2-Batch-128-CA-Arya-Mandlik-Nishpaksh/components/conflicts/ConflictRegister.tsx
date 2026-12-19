import Link from "next/link";
import { Icon } from "@/components/icons";
import { AutoFilter } from "@/components/ui/AutoFilter";
import { Chip } from "@/components/ui/Chip";
import { fmtDate } from "@/lib/data/directory";
import { CONFLICT_CHIP, ageDays, ageText, filterConflicts, isOpen, type ConflictRow, type RegisterFilter } from "@/lib/rules/conflicts";
import { initials } from "@/lib/rules/roles";

const ROLE: Record<string, string> = { partner: "Partner", manager: "Manager", admin: "Admin", staff: "Staff" };

/**
 * The Conflict Register table (S18). Used by the Risk Partner (/conflicts), the Admin
 * (Compliance → Conflict Register, read-only) and partners (Conflicts awaiting me).
 */
export function ConflictRegister({ base, rows, filter, partners, exportHref, title, description, showTabs = true, embedded = false }: {
  base: string; rows: ConflictRow[]; filter: RegisterFilter; partners: { id: string; name: string }[];
  exportHref?: string; title: string; description: string; showTabs?: boolean;
  /** Inside the Admin's Compliance page, which has its own heading. */
  embedded?: boolean;
}) {
  const closedTab = filter.tab === "closed";
  const shown = filterConflicts(rows, filter);
  const open = rows.filter((r) => isOpen(r.status));
  const closed = rows.length - open.length;
  const clients = [...new Map(rows.map((r) => [r.client_id, r.client_name + (r.client_status === "prospect" ? " (prospect)" : "")])).entries()]
    .sort((a, b) => a[1].localeCompare(b[1]));
  const oldest = shown.reduce((m, r) => Math.max(m, ageDays(r.opened_on, r.closed_on)), 0);
  const q = new URLSearchParams(Object.entries(filter).filter(([, v]) => v) as [string, string][]).toString();

  return (
    <>
      <div className={embedded ? undefined : "phead"} style={embedded ? { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16 } : undefined}>
        <div>
          {embedded ? <h2>{title}</h2> : <h1>{title}</h1>}
          <p className={embedded ? "small muted" : "pdesc"}>{description}</p>
        </div>
        {exportHref && (
          <div className="actions">
            <a className="btn btn-secondary" href={`${exportHref}${q ? `?${q}` : ""}`}><Icon name="download" size={16} />Export to Excel</a>
          </div>
        )}
      </div>
      <section className="card flush">
        {showTabs && (
          <nav className="tabs" aria-label="Conflict views" style={{ padding: "0 16px" }}>
            <Link href={base} aria-current={closedTab ? undefined : "page"}>Open<span className="n">{open.length}</span></Link>
            <Link href={`${base}?tab=closed`} aria-current={closedTab ? "page" : undefined}>Closed{closed > 0 && <span className="n">{closed}</span>}</Link>
          </nav>
        )}
        <div style={{ paddingTop: 16 }}>
          <AutoFilter>
            {filter.tab && <input type="hidden" name="tab" value={filter.tab} />}
            <div className="field">
              <label htmlFor="rs">Status</label>
              <select id="rs" name="status" className="select" defaultValue={filter.status ?? (closedTab ? "closed" : "open")}>
                <option value="open">Open</option><option value="all">All</option><option value="closed">Closed</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="rc">Client</label>
              <select id="rc" name="client" className="select" defaultValue={filter.client ?? "all"}>
                <option value="all">All clients</option>
                {clients.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="rso">Source</label>
              <select id="rso" name="source" className="select" defaultValue={filter.source ?? "all"}>
                <option value="all">Holding and Answer</option><option value="holding">Holding</option><option value="answer">Answer</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="ra">Age</label>
              <select id="ra" name="age" className="select" defaultValue={filter.age ?? "all"}>
                <option value="all">Any age</option><option value="7">Older than 7 days</option><option value="30">Older than 30 days</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="rp">Partner</label>
              <select id="rp" name="partner" className="select" defaultValue={filter.partner ?? "all"}>
                <option value="all">All partners</option>
                {partners.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </div>
            <button type="submit" className="sr-only">Apply filters</button>
          </AutoFilter>
        </div>
        <table className="t t-reg">
          <thead>
            <tr>
              <th scope="col" style={{ width: "15%" }}>Person</th>
              <th scope="col" style={{ width: "15%" }}>Client</th>
              <th scope="col" style={{ width: "10%" }}>Engagement</th>
              <th scope="col" style={{ width: "8%" }}>Source</th>
              <th scope="col" style={{ width: "10%" }}>Detected</th>
              <th scope="col" style={{ width: "7%" }}>Age</th>
              <th scope="col" style={{ width: "15%" }}>Status</th>
              <th scope="col" style={{ width: "12%" }}>Decided by</th>
              <th scope="col" style={{ width: "8%" }}>Safeguards</th>
            </tr>
          </thead>
          <tbody>
            {shown.length === 0 && <tr><td colSpan={9} className="empty">No conflicts match these filters.</td></tr>}
            {shown.map((r) => (
              <tr key={r.id}>
                <td>
                  <Link href={`/conflicts/${r.id}`} className="cell" style={{ textDecoration: "none", color: "inherit" }}>
                    <span className="avatar soft">{initials(r.person)}</span>
                    <span className="cell-col">
                      <span style={{ fontWeight: 500, color: "#1F3A5F" }}>{r.person}</span>
                      <span className="small muted">{r.firm_role === "staff" ? r.designation ?? "Staff" : ROLE[r.firm_role]}</span>
                    </span>
                  </Link>
                </td>
                <td>{r.client_name}{r.client_status === "prospect" ? " (prospect)" : ""}</td>
                <td>{r.engagements ?? <span className="muted">—</span>}</td>
                <td>{r.source === "holding" ? "Holding" : "Answer"}</td>
                <td>{fmtDate(r.opened_on)}</td>
                <td>{ageText(ageDays(r.opened_on, r.closed_on))}</td>
                <td><Chip chip={CONFLICT_CHIP[r.status]} /></td>
                <td>{r.decided_by && r.status !== "pending_review" && r.status !== "recheck_required" ? r.decided_by
                  : r.pending_with ? <span className="muted">{r.pending_with}</span> : <span className="muted">—</span>}</td>
                <td>{r.safeguards?.length ? <span title={r.safeguards.join("; ")}>{r.safeguards.length}</span> : <span className="muted">—</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="card-f">
          <span>Showing {shown.length} of {rows.length} conflict{rows.length === 1 ? "" : "s"}{shown.length ? ` · oldest ${ageText(oldest)}` : ""}</span>
        </div>
      </section>
    </>
  );
}
