import type { Metadata } from "next";
import { Icon } from "@/components/icons";
import { NewOverrideButton, type BlockedMember } from "@/components/conflicts/NewOverride";
import { guardPage } from "@/lib/guard";
import { createClient } from "@/lib/supabase/server";
import { fmtDate } from "@/lib/data/directory";
import { financialYearLabel, financialYearStart } from "@/lib/rules/financial-year";
import { getSettings } from "@/lib/session";

export const metadata: Metadata = { title: "Overrides" };

const KIND: Record<string, string> = { access_block: "Access block", team_picker: "Team picker", prohibited_nas: "Section 144" };

interface OverrideRow {
  id: string; kind: string; reason: string; at: string;
  person: { full_name: string; designation: string | null } | null;
  engagement: { code: string; title: string; clients: { name: string } } | null;
  by: { full_name: string } | null;
}

/** Overrides (S19): exceptions only the Risk Partner can make, each one permanent in the log. */
export default async function OverridesPage() {
  await guardPage("/overrides");
  const settings = await getSettings();
  const now = new Date();
  const fy = financialYearLabel(now, settings.fyStartMonth);
  const fyStart = new Date(Date.UTC(financialYearStart(now, settings.fyStartMonth), settings.fyStartMonth - 1, 1)).toISOString();
  const supabase = await createClient();
  const [{ data }, { data: blocked }] = await Promise.all([
    supabase.from("overrides")
      .select("id, kind, reason, at, person:profiles!overrides_user_id_fkey(full_name, designation), engagement:engagements(code, title, clients(name)), by:profiles!overrides_by_user_fkey(full_name)")
      .gte("at", fyStart).order("at", { ascending: false }),
    supabase.rpc("blocked_members"),
  ]);
  const rows = (data ?? []) as unknown as OverrideRow[];
  return (
    <>
      <div className="phead">
        <div>
          <h1>Overrides</h1>
          <p className="pdesc">Exceptions only the Risk Partner can make. Every override is permanent in the audit log.</p>
        </div>
        <div className="actions"><NewOverrideButton blocked={(blocked ?? []) as BlockedMember[]} /></div>
      </div>
      <section className="card flush">
        <table className="t t-ov">
          <thead>
            <tr>
              <th scope="col" style={{ width: "14%" }}>Type</th>
              <th scope="col" style={{ width: "16%" }}>Person</th>
              <th scope="col" style={{ width: "16%" }}>Engagement</th>
              <th scope="col" style={{ width: "28%" }}>Reason</th>
              <th scope="col" style={{ width: "14%" }}>By</th>
              <th scope="col" style={{ width: "12%" }}>Date</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td><span className="tag">{KIND[r.kind] ?? r.kind}</span></td>
                <td>{r.person ? <>{r.person.full_name}{r.person.designation && <div className="small muted">{r.person.designation}</div>}</> : <span className="muted">—</span>}</td>
                <td>{r.engagement ? <>{r.engagement.code}<div className="small muted">{r.engagement.clients.name}</div></> : <span className="muted">—</span>}</td>
                <td>{r.reason}</td>
                <td>{r.by?.full_name ?? "—"}</td>
                <td>{fmtDate(r.at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length === 0 && (
          <div style={{ padding: "40px 24px", display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 8, borderTop: "1px solid #EEF1F5" }}>
            <span style={{ width: 48, height: 48, borderRadius: "50%", background: "#EAF0F7", color: "#1F3A5F", display: "flex", alignItems: "center", justifyContent: "center" }}><Icon name="key" size={22} /></span>
            <h3>No overrides in {fy}</h3>
            <p className="small muted" style={{ maxWidth: 380 }}>Overrides lift an access block, a team-picker lock or a Section 144 block. Each one is logged with its reason.</p>
          </div>
        )}
      </section>
    </>
  );
}
