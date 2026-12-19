import type { Metadata } from "next";
import Link from "next/link";
import { Icon } from "@/components/icons";
import { Chip, Crumbs } from "@/components/ui/Chip";
import { guardPage } from "@/lib/guard";
import { loadMyEngagements } from "@/lib/data/declarations";
import { ROLE_LABEL, STATUS_CHIP, type MemberStatus } from "@/lib/rules/engagements";

export const metadata: Metadata = { title: "Audit Workspace" };

/** Staff: the engagements they are on, and whether each workspace opens for them now (R1–R4). */
export default async function WorkspaceListPage() {
  await guardPage("/audit-workspace");
  const rows = await loadMyEngagements();
  return (
    <>
      <div className="phead">
        <div>
          <Crumbs items={[{ label: "Home", href: "/home" }, { label: "Audit Workspace" }]} />
          <h1>Audit Workspace</h1>
          <p className="pdesc">Your engagements. A workspace opens only when you are cleared; access is checked every time you open it.</p>
        </div>
      </div>
      <section className="card flush">
        <table className="t">
          <thead>
            <tr>
              <th scope="col" style={{ width: "34%" }}>Engagement</th>
              <th scope="col" style={{ width: "14%" }}>Your role</th>
              <th scope="col" style={{ width: "18%" }}>Engagement Partner</th>
              <th scope="col" style={{ width: "18%" }}>Your status</th>
              <th scope="col" style={{ width: "16%" }}><span className="sr-only">Open</span></th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && <tr><td colSpan={5} className="empty">You are not on any live engagement.</td></tr>}
            {rows.map((r) => (
              <tr key={r.id}>
                <td><span style={{ fontWeight: 500 }}>{r.code}</span> {r.client_name} – {r.title}</td>
                <td>{ROLE_LABEL[r.engagement_role] ?? r.engagement_role}</td>
                <td>{r.ep_name}</td>
                <td>{r.access === "override"
                  ? <span className="chip s-safeguards"><Icon name="key" size={14} />Override</span>
                  : <Chip chip={STATUS_CHIP[(r.member_status as MemberStatus)] ?? STATUS_CHIP.pending} />}</td>
                <td>
                  <div className="row-actions">
                    <Link className={r.access === "blocked" ? "btn btn-secondary btn-sm" : "btn btn-primary btn-sm"} href={`/audit-workspace/${r.code}`}>
                      <Icon name={r.access === "blocked" ? "lock" : "workspace"} size={16} />{r.access === "blocked" ? "Why blocked" : "Open"}
                    </Link>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
