import type { Metadata } from "next";
import Link from "next/link";
import { Chip } from "@/components/ui/Chip";
import { StartDraftButton } from "@/components/questionnaires/StartDraftButton";
import { guardPage } from "@/lib/guard";
import { createClient } from "@/lib/supabase/server";
import { fmtDate } from "@/lib/data/directory";
import { VERSION_CHIP } from "@/lib/rules/questionnaire-admin";

export const metadata: Metadata = { title: "Questionnaires" };

interface Overview {
  id: string; kind: string; title: string; last_change: string | null;
  versions: { id: string; version_no: number; status: string; published_on: string | null; questions: number; sections: number }[];
}

/** S23: questionnaires and their versions. */
export default async function QuestionnairesPage() {
  await guardPage("/compliance/questionnaires");
  const supabase = await createClient();
  const { data, error } = await supabase.rpc("questionnaire_overview");
  if (error) return <div className="banner red" role="alert"><div>{error.message}</div></div>;
  const rows = (data ?? []) as Overview[];
  return (
    <>
      <div className="phead">
        <div>
          <h1>Questionnaires</h1>
          <p className="pdesc">Declaration questions and their versions. Admin drafts changes; the Risk Partner approves before anything is published.</p>
        </div>
      </div>
      <section className="card flush">
        <table className="t t-ql">
          <thead><tr>
            <th scope="col" style={{ width: "30%" }}>Questionnaire</th><th scope="col" style={{ width: "36%" }}>Versions</th>
            <th scope="col" style={{ width: "12%" }}>Last change</th><th scope="col" style={{ width: "22%" }}></th>
          </tr></thead>
          <tbody>
            {rows.map((q) => {
              const open = q.versions.find((v) => v.status === "draft" || v.status === "pending_approval");
              const live = q.versions.find((v) => v.status === "published");
              const shown = open ?? live ?? q.versions[0];
              return (
                <tr key={q.id}>
                  <td>
                    <span style={{ fontWeight: 600 }}>{q.title}</span>
                    {shown && <div className="small muted">{shown.sections} sections · {shown.questions} questions in v{shown.version_no}</div>}
                  </td>
                  <td>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      {q.versions.map((v) => {
                        const c = VERSION_CHIP[v.status] ?? VERSION_CHIP.retired;
                        return (
                          <Link key={v.id} href={`/compliance/questionnaires/${v.id}`} style={{ textDecoration: "none" }}>
                            <Chip chip={c} label={`v${v.version_no} ${c.label}`} />
                          </Link>
                        );
                      })}
                    </div>
                  </td>
                  <td>{fmtDate(q.last_change)}</td>
                  <td>
                    <div className="row-actions" style={{ flexWrap: "wrap" }}>
                      {shown && <Link className="btn btn-secondary btn-sm" href={`/compliance/questionnaires/${shown.id}`}>Open{open ? (open.status === "draft" ? " draft" : " pending") : ""}</Link>}
                      {!open && <StartDraftButton kind={q.kind} />}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <div className="card-f"><span>A published version stays fixed. Every submitted declaration records the version it used. To change questions, start a new version: it opens as a copy of the published one.</span></div>
      </section>
    </>
  );
}
