import type { Metadata } from "next";
import Link from "next/link";
import { Icon } from "@/components/icons";
import { Chip } from "@/components/ui/Chip";
import { guardPage } from "@/lib/guard";
import { fmtDate } from "@/lib/data/directory";
import { myProspectChip, PROSPECT_CHIP, type ProspectState } from "@/lib/rules/engagements";
import { createClient } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Prospects" };

interface Row { id: string; name: string; brought_by: string; created_at: string; can_see: boolean; is_owner: boolean; my_status: string | null;
  is_listed: boolean | null; is_pie: boolean | null; proposed_services: string[] | null; state: ProspectState | null;
  cleared: number | null; pending: number | null; conflicts: number | null; safeguards: number | null }

export default async function ProspectsPage() {
  await guardPage("/prospects");
  const supabase = await createClient();
  const { data } = await supabase.rpc("prospect_overview");
  const rows = (data ?? []) as Row[];
  return (
    <>
      <div className="phead">
        <div>
          <h1>Prospects</h1>
          <p className="pdesc">Potential clients. Every partner declares independence before a prospect can become a client.</p>
        </div>
        <div className="actions"><Link className="btn btn-primary" href="/clients/new?type=prospect"><Icon name="plus" size={16} />New prospect</Link></div>
      </div>
      <section className="card flush">
        <div className="card-h"><h2>{rows.length} prospect{rows.length === 1 ? "" : "s"}</h2></div>
        <table className="t">
          <thead>
            <tr>
              <th scope="col" style={{ width: "21%" }}>Prospect</th><th scope="col" style={{ width: "15%" }}>Brought by</th>
              <th scope="col" style={{ width: "16%" }}>Proposed services</th><th scope="col" style={{ width: "10%" }}>Listed / PIE</th>
              <th scope="col" style={{ width: "16%" }}>Partner declarations</th><th scope="col" style={{ width: "14%" }}>Status</th>
              <th scope="col" style={{ width: "8%" }}><span className="sr-only">Open</span></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const mine = myProspectChip(r.my_status);
              return (
                <tr key={r.id}>
                  <td><Link href={`/prospects/${r.id}`} target="_blank" rel="noopener" style={{ fontWeight: 600 }}>{r.name}</Link>
                    <div className="small muted">Added {fmtDate(r.created_at)}</div></td>
                  <td>{r.brought_by}</td>
                  {r.can_see ? (
                    <>
                      <td>{(r.proposed_services ?? []).join(", ") || "—"}</td>
                      <td>{[r.is_listed ? "Listed" : "Unlisted", r.is_pie && "PIE"].filter(Boolean).join(" · ")}</td>
                      <td><div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                        {(r.cleared ?? 0) > 0 && <span className="chip s-cleared" title="Cleared"><Icon name="check-circle" size={14} />{r.cleared}</span>}
                        {(r.safeguards ?? 0) > 0 && <span className="chip s-safeguards" title="Cleared with safeguards"><Icon name="shield-check" size={14} />{r.safeguards}</span>}
                        {(r.pending ?? 0) > 0 && <span className="chip s-pending" title="Pending"><Icon name="clock" size={14} />{r.pending}</span>}
                        {(r.conflicts ?? 0) > 0 && <span className="chip s-conflict" title="Conflict"><Icon name="alert" size={14} />{r.conflicts}</span>}
                      </div></td>
                      <td>{r.state && <Chip chip={PROSPECT_CHIP[r.state]} />}</td>
                    </>
                  ) : (
                    <>
                      <td colSpan={3} className="small muted">Details are visible only to the partners who brought this prospect.</td>
                      <td>{mine ? <Chip chip={mine.chip} label={mine.label} /> : "—"}</td>
                    </>
                  )}
                  <td><div className="row-actions"><Link className="btn btn-secondary btn-sm" href={`/prospects/${r.id}`} target="_blank" rel="noopener">
                    {r.can_see ? "Open" : r.my_status === "pending" ? "Declare" : "Open"}</Link></div></td>
                </tr>
              );
            })}
            {rows.length === 0 && <tr><td colSpan={7} className="empty">No prospects at the moment. Create one with New prospect.</td></tr>}
          </tbody>
        </table>
      </section>
    </>
  );
}
