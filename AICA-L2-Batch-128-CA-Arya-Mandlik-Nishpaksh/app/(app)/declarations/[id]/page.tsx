import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Icon } from "@/components/icons";
import { requirePerson } from "@/lib/session";
import { fmtDate } from "@/lib/data/directory";
import { HOLDER_LABEL, fmtQty, loadDeclaration, loadDeclarationStatusNow } from "@/lib/data/declarations";
import { CERT_CHIP, type CertificateStatus } from "@/lib/rules/certificates";
import { Chip, Crumbs } from "@/components/ui/Chip";
import { KIND_LABEL, KIND_TITLE } from "@/lib/rules/declarations";

export const metadata: Metadata = { title: "Declaration" };

const ANSWER: Record<string, string> = { yes: "Yes", no: "No", na: "Not applicable" };

function show(type: string, v: unknown): React.ReactNode {
  if (v === null || v === undefined || v === "") return <span className="muted">—</span>;
  if (type === "yes_no_na") return ANSWER[String(v)] ?? String(v);
  if (type === "undertaking" || type === "affirmation") return v === true ? "Accepted" : "Not accepted";
  if (type === "date") return fmtDate(String(v));
  if (type === "file_upload") return <span className="mono small">{String(v).split("/").pop()}</span>;
  return <span style={{ whiteSpace: "pre-wrap" }}>{String(v)}</span>;
}

/**
 * A submitted declaration, read-only. Who may open it is decided in the database
 * (declaration_view): the person, their reviewers, the Admin and the Risk Partner.
 */
export default async function DeclarationPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const me = await requirePerson();
  const v = await loadDeclaration(id);
  if (!v) notFound();
  const own = v.person.id === me.id;
  const now = await loadDeclarationStatusNow(v.declaration.id, v.request.id);
  const nowChip = now.status && now.status in CERT_CHIP ? CERT_CHIP[now.status as CertificateStatus] : null;
  const bySection = new Map<number, { title: string; rows: typeof v.answers }>();
  for (const a of v.answers) {
    if (!bySection.has(a.section_no)) bySection.set(a.section_no, { title: a.section, rows: [] });
    bySection.get(a.section_no)!.rows.push(a);
  }
  const title = v.engagement ? `${KIND_TITLE.engagement} — ${v.engagement.code}` : KIND_TITLE[v.request.kind];
  return (
    <>
      <div className="phead">
        <div>
          <Crumbs items={own ? [{ label: "My declarations", href: "/my/declarations?tab=history" }, { label: "View" }] : [{ label: v.person.name }, { label: "Declaration" }]} />
          <h1>{title}</h1>
          <p className="pdesc">
            {v.person.name}{v.person.designation ? ` · ${v.person.designation}` : ""}
            {v.engagement ? ` · ${v.engagement.client} – ${v.engagement.title}` : v.client ? ` · ${v.client}` : ""}
          </p>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center", marginTop: 12 }}>
            <span className="tag">{v.request.kind === "change" ? "Change" : KIND_LABEL[v.request.kind]}</span>
            <span className="tag">{v.request.fy}</span>
            {v.version && <span className="tag">Questionnaire v{v.version.version_no}</span>}
            <span className="small muted">Submitted {fmtDate(v.declaration.submitted_at)}</span>
            <span className="small muted">Declared:</span>
            {v.declaration.has_conflict
              ? <span className="chip s-conflict">Flagged for review</span>
              : <span className="chip s-cleared">No conflict declared</span>}
            {nowChip && <><span className="small muted">Status now:</span><Chip chip={nowChip} /></>}
          </div>
        </div>
        <div className="actions">
          <a className="btn btn-secondary" href={`/certificates/${v.declaration.id}`} download><Icon name="download" size={16} />Certificate (PDF)</a>
        </div>
      </div>

      {now.status === "recheck" && (
        <div className="banner info" role="status">
          <Icon name="refresh" size={20} />
          <div className="grow">
            <div className="bt">Re-check required{now.recheckSince ? ` since ${fmtDate(now.recheckSince.slice(0, 10))}` : ""}</div>
            <p style={{ marginTop: 4 }}>
              The answers below were submitted with no conflict. Afterwards {own ? "you" : v.person.name} made a change
              ({now.recheckReason ?? "declaration changed"}), so this clearance must be re-confirmed. This is not a conflict
              {v.engagement ? ` on ${v.engagement.client}` : ""}: {own ? "re-confirm it" : "they re-confirm it"} from My declarations.
            </p>
          </div>
        </div>
      )}

      <section className="card" aria-labelledby="ev-h">
        <div className="card-h" style={{ marginBottom: 8 }}><h2 id="ev-h">Evidence</h2><span className="small muted">Submitted declarations cannot be changed</span></div>
        <div className="dl" style={{ gridTemplateColumns: "repeat(4, minmax(0, 1fr))", marginTop: 8 }}>
          <div><div className="k">Submitted at</div><div className="v">{new Date(v.declaration.submitted_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" })}</div></div>
          <div><div className="k">From address</div><div className="v mono">{v.declaration.ip_address ?? "—"}</div></div>
          <div><div className="k">Email</div><div className="v" style={{ overflowWrap: "anywhere" }}>{v.person.email}</div></div>
          <div><div className="k">Fingerprint (SHA-256)</div><div className="v mono small" style={{ overflowWrap: "anywhere" }}>{v.declaration.sha256}</div></div>
        </div>
      </section>

      {[...bySection.entries()].map(([no, s]) => (
        <section className="card" key={no} aria-labelledby={`s${no}`}>
          <div className="card-h" style={{ marginBottom: 8 }}><h2 id={`s${no}`}>{no}. {s.title}</h2></div>
          {s.rows.map((a) => (
            <div className="q" key={a.code}>
              <div className="qtext">{a.code} {a.text}</div>
              <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
                <b>{show(a.type, a.answer)}</b>
                {a.trigger && a.answer === a.trigger && <span className="chip s-conflict">Raised for review</span>}
                {a.comment && <span className="small muted">{a.comment}</span>}
              </div>
              {a.ref && <div className="ref">{a.ref}</div>}
            </div>
          ))}
        </section>
      ))}

      <section className="card flush" aria-labelledby="hs-h">
        <div className="card-h">
          <h2 id="hs-h">Holdings as declared</h2>
          <span className="small muted">{v.holdings_count ?? 0} holding{v.holdings_count === 1 ? "" : "s"}</span>
        </div>
        {v.holdings ? (
          <table className="t">
            <thead><tr><th scope="col">Holder</th><th scope="col">Company</th><th scope="col">ISIN</th><th scope="col">Quantity</th><th scope="col">As of</th></tr></thead>
            <tbody>
              {v.holdings.length === 0 && <tr><td colSpan={5} className="muted">No listed holdings declared.</td></tr>}
              {v.holdings.map((h, i) => (
                <tr key={i}><td>{HOLDER_LABEL[h.holder]}</td><td>{h.company_name}</td><td><span className="mono">{h.isin}</span></td><td>{fmtQty(h.quantity)}</td><td>{fmtDate(h.as_of)}</td></tr>
              ))}
            </tbody>
          </table>
        ) : (
          <div className="card-f"><span>Holding details are visible only to the person, the Admin and the Risk Partner.</span></div>
        )}
      </section>
    </>
  );
}
