import type { Metadata } from "next";
import Link from "next/link";
import { Chip } from "@/components/ui/Chip";
import { guardPage } from "@/lib/guard";
import { createClient } from "@/lib/supabase/server";
import { loadPendingVersions } from "@/lib/data/dashboard";
import { fmtDate } from "@/lib/data/directory";
import { VERSION_CHIP } from "@/lib/rules/questionnaire-admin";
import { getSettings } from "@/lib/session";

export const metadata: Metadata = { title: "Questionnaire Approvals" };

/** Risk Partner: questionnaire versions waiting for approval (R31), and recent decisions. */
export default async function ApprovalsPage() {
  await guardPage("/questionnaire-approvals");
  const supabase = await createClient();
  const [pending, { riskPartnerLabel }, { data: decided }] = await Promise.all([
    loadPendingVersions(), getSettings(),
    supabase.from("questionnaire_versions")
      .select("id, version_no, status, reviewed_at, review_note, questionnaires(title), reviewer:profiles!questionnaire_versions_reviewed_by_fkey(full_name)")
      .not("reviewed_at", "is", null).order("reviewed_at", { ascending: false }).limit(10),
  ]);
  type Decided = { id: string; version_no: number; status: string; reviewed_at: string; review_note: string | null;
    questionnaires: { title: string } | null; reviewer: { full_name: string } | null };
  const history = (decided ?? []) as unknown as Decided[];
  return (
    <>
      <div className="phead">
        <div>
          <h1>Questionnaire Approvals</h1>
          <p className="pdesc">Changes to declaration questions are published only after the {riskPartnerLabel} approves them. Compare each version with the published one, then approve or send it back.</p>
        </div>
      </div>
      <section className="card flush" aria-labelledby="pa-h">
        <div className="card-h"><h2 id="pa-h">Waiting for your approval</h2></div>
        {pending.length === 0 ? <div className="empty" style={{ padding: 24 }}><span className="muted">Nothing is waiting for approval.</span></div> : (
          <table className="t">
            <thead><tr><th scope="col">Questionnaire</th><th scope="col">Replaces</th><th scope="col">Submitted by</th><th scope="col">Submitted on</th><th scope="col"></th></tr></thead>
            <tbody>
              {pending.map((v) => (
                <tr key={v.id}>
                  <td><span style={{ fontWeight: 600 }}>{v.title} v{v.version_no}</span></td>
                  <td>{v.replaces ? `v${v.replaces}` : "—"}</td>
                  <td>{v.submitted_by ?? "—"}</td>
                  <td>{fmtDate(v.submitted_at)}</td>
                  <td><div className="row-actions"><Link className="btn btn-primary btn-sm" href={`/questionnaire-approvals/${v.id}`}>Review</Link></div></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      <section className="card flush" aria-labelledby="pd-h" style={{ marginTop: 16 }}>
        <div className="card-h"><h2 id="pd-h">Recent decisions</h2></div>
        {history.length === 0 ? <div className="empty" style={{ padding: 24 }}><span className="muted">No decisions yet.</span></div> : (
          <table className="t">
            <thead><tr><th scope="col">Questionnaire</th><th scope="col">Outcome</th><th scope="col">Decided by</th><th scope="col">On</th><th scope="col">Comment</th></tr></thead>
            <tbody>
              {history.map((v) => {
                const outcome = v.status === "draft" ? { cls: "s-conflict", label: "Sent back", icon: null } : { ...(VERSION_CHIP[v.status] ?? VERSION_CHIP.retired), label: v.status === "retired" ? "Approved (since retired)" : "Approved & published" };
                return (
                  <tr key={v.id}>
                    <td><Link href={`/questionnaire-approvals/${v.id}`}>{v.questionnaires?.title ?? "Questionnaire"} v{v.version_no}</Link></td>
                    <td><Chip chip={outcome} /></td>
                    <td>{v.reviewer?.full_name ?? "—"}</td>
                    <td>{fmtDate(v.reviewed_at)}</td>
                    <td className="small">{v.review_note || <span className="muted">—</span>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}
