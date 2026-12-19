import type { Metadata } from "next";
import Link from "next/link";
import { Icon } from "@/components/icons";
import { Chip, Crumbs } from "@/components/ui/Chip";
import { UpdateDeclarationButton } from "@/components/declarations/UpdateButton";
import { StartAnnualButton } from "@/components/declarations/StartAnnualButton";
import { guardPage } from "@/lib/guard";
import { createClient } from "@/lib/supabase/server";
import { fmtDate } from "@/lib/data/directory";
import { loadMyRequests, type MyRequest } from "@/lib/data/declarations";
import { ACTION_STATES, KIND_LABEL, STATE_CHIP, dueText, type RequestState } from "@/lib/rules/declarations";
import { financialYearLabel } from "@/lib/rules/financial-year";
import { getSettings } from "@/lib/session";

export const metadata: Metadata = { title: "My declarations" };

const ANNUAL = ["annual", "new_joiner", "change"];

interface HistoryRow {
  id: string; submitted_at: string; request_id: string;
  questionnaire_versions: { version_no: number };
  declaration_requests: { kind: MyRequest["kind"]; fy: string; engagements: { code: string; clients: { name: string } } | null };
}

const engagementCell = (code: string | null, client: string | null) =>
  code ? `${code} ${client ?? ""}` : <span className="muted">—</span>;

export default async function MyDeclarationsPage({ searchParams }: { searchParams: Promise<{ tab?: string }> }) {
  const { person } = await guardPage("/my/declarations");
  const { tab } = await searchParams;
  const history = tab === "history";
  const settings = await getSettings();
  const fy = financialYearLabel(new Date(), settings.fyStartMonth);
  const supabase = await createClient();
  const [requests, hist] = await Promise.all([
    loadMyRequests(),
    supabase.from("declarations")
      .select("id, submitted_at, request_id, questionnaire_versions!inner(version_no), declaration_requests!inner(kind, fy, engagements(code, clients(name)))")
      .eq("user_id", person.id).neq("declaration_requests.kind", "prospect")
      .order("submitted_at", { ascending: false })
      .then((r) => (r.data ?? []) as unknown as HistoryRow[]),
  ]);

  // Current: what is in force now. For the annual declaration only the newest one counts.
  const live = requests.filter((r) => r.state !== "closed" && r.fy === fy);
  const annualSubmitted = live.filter((r) => ANNUAL.includes(r.kind) && r.submitted_at)
    .sort((a, b) => (b.submitted_at ?? "").localeCompare(a.submitted_at ?? ""))[0];
  const current = live.filter((r) => !ANNUAL.includes(r.kind) || r.req_status === "pending" || r === annualSubmitted || ACTION_STATES.includes(r.state));
  const openAnnual = live.find((r) => (r.kind === "annual" || r.kind === "new_joiner") && r.req_status === "pending");
  const hasAnnual = requests.some((r) => (r.kind === "annual" || r.kind === "new_joiner") && r.fy === fy);
  const byRequest = new Map(requests.map((r) => [r.id, r]));

  return (
    <>
      <div className="phead">
        <div>
          <Crumbs items={[{ label: "My area" }, { label: "My declarations" }]} />
          <h1>My declarations</h1>
          <p className="pdesc">{history
            ? "Every declaration you have submitted, newest first. Submitted declarations cannot be changed."
            : `Declarations in force for ${fy}. Use Update if your circumstances change.`}</p>
        </div>
        <div className="actions">
          {hasAnnual ? <UpdateDeclarationButton openRequestId={openAnnual?.id} /> : <StartAnnualButton fy={fy} />}
        </div>
      </div>
      <section className="card flush">
        <nav className="tabs" aria-label="Declaration views" style={{ padding: "0 16px" }}>
          <Link href="/my/declarations" aria-current={history ? undefined : "page"}>Current<span className="n">{current.length}</span></Link>
          <Link href="/my/declarations?tab=history" aria-current={history ? "page" : undefined}>History<span className="n">{hist.length}</span></Link>
        </nav>
        <table className="t t-decl">
          <thead>
            <tr>
              <th scope="col" style={{ width: "11%" }}>Type</th>
              <th scope="col" style={{ width: "10%" }}>FY</th>
              <th scope="col" style={{ width: "22%" }}>Engagement</th>
              <th scope="col" style={{ width: "8%" }}>Version</th>
              <th scope="col" style={{ width: "12%" }}>Submitted on</th>
              <th scope="col" style={{ width: "17%" }}>Status</th>
              <th scope="col" style={{ width: "20%" }}><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {!history && current.length === 0 && <tr><td colSpan={7} className="muted">No declarations requested for {fy} yet.</td></tr>}
            {!history && current.map((r) => {
              const act = ACTION_STATES.includes(r.state) && r.state !== "recheck";
              return (
                <tr key={r.id}>
                  <td><span className="tag">{r.kind === "change" ? "Change" : KIND_LABEL[r.kind]}</span></td>
                  <td>{r.fy}</td>
                  <td>{engagementCell(r.engagement_code, r.client_name)}</td>
                  <td>{r.version_no ? `v${r.version_no}` : "—"}</td>
                  <td>{r.submitted_at ? fmtDate(r.submitted_at) : <span className="muted">Not submitted</span>}</td>
                  <td>{r.due_on && (r.state === "overdue" || r.state === "pending") && !r.submitted_at
                    ? <Chip chip={STATE_CHIP[r.state]} label={dueText(r.due_on)} /> : <Chip chip={STATE_CHIP[r.state]} />}</td>
                  <td>
                    <div className="row-actions">
                      {act ? (
                        <Link className="btn btn-primary btn-sm" href={`/my/declarations/request/${r.id}`}>{r.state === "clarification" ? "Reply" : "Continue"}</Link>
                      ) : (
                        <>
                          {r.declaration_id && <Link className="btn btn-link btn-sm" href={`/declarations/${r.declaration_id}`}>View</Link>}
                          {r.declaration_id && (r.state === "cleared" || r.state === "safeguards") && (
                            <a className="ib" href={`/certificates/${r.declaration_id}`} download aria-label={`Download certificate, ${KIND_LABEL[r.kind].toLowerCase()} ${r.fy} (PDF)`} title="Download certificate (PDF)"><Icon name="download" size={16} /></a>
                          )}
                          {r.kind === "engagement"
                            ? <Link className="btn btn-secondary btn-sm" href={`/my/declarations/request/${r.id}`}><Icon name="refresh" size={16} />{r.state === "recheck" ? "Re-confirm" : "Update"}</Link>
                            : r.declaration_id && <UpdateDeclarationButton small label="Update" />}
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
            {history && hist.length === 0 && <tr><td colSpan={7} className="muted">You have not submitted a declaration yet.</td></tr>}
            {history && hist.map((d) => {
              const r = byRequest.get(d.request_id);
              const latest = r?.declaration_id === d.id;
              const state: RequestState = !r ? "closed" : latest ? r.state : "closed";
              const k = d.declaration_requests.kind;
              return (
                <tr key={d.id}>
                  <td><span className="tag">{k === "change" ? "Change" : KIND_LABEL[k]}</span></td>
                  <td>{d.declaration_requests.fy}</td>
                  <td>{engagementCell(d.declaration_requests.engagements?.code ?? null, d.declaration_requests.engagements?.clients.name ?? null)}</td>
                  <td>v{d.questionnaire_versions.version_no}</td>
                  <td>{fmtDate(d.submitted_at)}</td>
                  <td>{latest ? <Chip chip={STATE_CHIP[state]} /> : <span className="chip s-neutral">Superseded</span>}</td>
                  <td>
                    <div className="row-actions">
                      <Link className="btn btn-link btn-sm" href={`/declarations/${d.id}`}>View</Link>
                      {(state === "cleared" || state === "safeguards" || !latest) && (
                        <a className="ib" href={`/certificates/${d.id}`} download aria-label={`Download certificate, ${KIND_LABEL[k].toLowerCase()} ${d.declaration_requests.fy} (PDF)`} title="Download certificate (PDF)"><Icon name="download" size={16} /></a>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>
    </>
  );
}
