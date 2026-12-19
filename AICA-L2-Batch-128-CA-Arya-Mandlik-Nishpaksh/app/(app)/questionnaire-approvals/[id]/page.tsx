import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Icon } from "@/components/icons";
import { Chip, Crumbs } from "@/components/ui/Chip";
import { ApprovalDecision } from "@/components/questionnaires/ApprovalDecision";
import { VersionDiff } from "@/components/questionnaires/VersionDiff";
import { guardPage } from "@/lib/guard";
import { loadVersion } from "@/lib/data/questionnaires";
import { fmtDate } from "@/lib/data/directory";
import { diffCounts, diffVersions } from "@/lib/rules/questionnaire-admin";
import { getSettings } from "@/lib/session";

export const metadata: Metadata = { title: "Approve questionnaire" };

/** S24: compare a submitted version with the published one; approve & publish or send back (R31). */
export default async function ApprovalPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ all?: string }> }) {
  const { id } = await params;
  const { all } = await searchParams;
  const { person } = await guardPage(`/questionnaire-approvals/${id}`);
  const [data, { riskPartnerLabel }] = await Promise.all([loadVersion(id), getSettings()]);
  if (!data) notFound();
  const { version, questionnaire, questions, base, baseQuestions, names } = data;
  const rows = diffVersions(baseQuestions, questions);
  const n = diffCounts(rows);
  const kind = questionnaire.title.replace(/ declaration.*$/i, "").toLowerCase();
  const isPending = version.status === "pending_approval";
  const own = version.submitted_by === person.id;
  const baseLabel = base ? `v${base.version_no} · ${base.status === "published" ? `published ${fmtDate(base.published_on)}` : base.status}` : "No earlier version";
  const newLabel = `v${version.version_no} · ${isPending ? `submitted ${fmtDate(version.submitted_at)}` : version.status === "draft" ? "draft" : `${version.status} ${fmtDate(version.published_on)}`}`;
  const redeclare = version.requires_redeclaration;
  const impact = (base ? `Publishing retires v${base.version_no}. ` : "")
    + (redeclare
      ? questionnaire.kind === "engagement"
        ? `Everyone on an active engagement is asked to re-declare on v${version.version_no}.`
        : questionnaire.kind === "annual"
          ? `Everyone who has filed this year's annual declaration is asked to declare again on v${version.version_no}.`
          : `Partners are asked to declare again on v${version.version_no}.`
      : `New declarations use v${version.version_no}. Nobody is asked to re-declare.`);
  return (
    <>
      <div className="phead">
        <div>
          <Crumbs items={[{ label: "Questionnaire Approvals", href: "/questionnaire-approvals" }, { label: `${questionnaire.title} v${version.version_no}` }]} />
          <h1>{isPending ? "Approve" : "Review of"} {kind} declaration v{version.version_no}</h1>
          <p className="pdesc">
            {version.submitted_at ? `Submitted by ${names.submitted ?? "the Admin"} on ${fmtDate(version.submitted_at)}. ` : ""}
            {isPending ? `Compare it with ${base ? `the published v${base.version_no}` : "nothing (first version)"}, then approve or send it back.`
              : version.reviewed_at ? `${version.status === "draft" ? "Sent back" : "Approved"} by ${names.reviewed ?? riskPartnerLabel} on ${fmtDate(version.reviewed_at)}.` : ""}
          </p>
        </div>
      </div>
      <div style={{ display: "flex", gap: 12, flexWrap: "wrap", marginBottom: 16 }}>
        <Chip chip={{ cls: "s-cleared", label: `${n.added} added`, icon: "plus" }} />
        <Chip chip={{ cls: "s-safeguards", label: `${n.changed} changed`, icon: "edit" }} />
        <Chip chip={{ cls: "s-conflict", label: `${n.removed} removed`, icon: "x" }} />
        <Chip chip={{ cls: "s-neutral", label: `${n.same} unchanged`, icon: null }} />
        {redeclare && <Chip chip={{ cls: "s-pending", label: "Re-declaration required on publish", icon: "alert" }} />}
      </div>
      {version.change_note && (
        <div className="banner info" style={{ marginBottom: 16 }}><Icon name="info" size={18} /><div><b>Note from {names.submitted ?? "the Admin"}:</b> {version.change_note}</div></div>
      )}
      <VersionDiff rows={rows} oldLabel={baseLabel} newLabel={newLabel} oldAll={baseQuestions} newAll={questions}
        all={all === "1"} allHref={all === "1" ? `/questionnaire-approvals/${id}` : `/questionnaire-approvals/${id}?all=1`}
        total={questions.filter((q) => !q.is_locked).length} />
      <div style={{ marginTop: 16 }}>
        {isPending ? (
          <ApprovalDecision versionId={id} impact={impact} canApprove={!own}
            why={own ? `You submitted this version, so another ${riskPartnerLabel} must approve it. You can still send it back to edit.` : null} />
        ) : (
          <div className="banner info"><Icon name="info" size={18} /><div>
            {version.status === "draft" ? "This version was sent back and is being edited again." : "This version has been decided. Nothing more to do here."}
            {version.review_note ? <> Comment: “{version.review_note}”</> : null}
          </div></div>
        )}
      </div>
    </>
  );
}
