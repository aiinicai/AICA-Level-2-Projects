import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Builder } from "@/components/questionnaires/Builder";
import { guardPage } from "@/lib/guard";
import { loadVersion } from "@/lib/data/questionnaires";
import { fmtDate } from "@/lib/data/directory";
import { toDraft } from "@/lib/rules/questionnaire-admin";
import { getSettings } from "@/lib/session";

export const metadata: Metadata = { title: "Questionnaire builder" };

/** S23 builder: a draft is edited here; any other version is shown read-only. */
export default async function QuestionnaireVersionPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  await guardPage(`/compliance/questionnaires/${id}`);
  const [data, { riskPartnerLabel }] = await Promise.all([loadVersion(id), getSettings()]);
  if (!data) notFound();
  const { version, questionnaire, questions, base, baseQuestions, names } = data;
  const readOnly = version.status !== "draft";
  const locked = questions.filter((q) => q.is_locked).map((q) => ({ code: q.code, text: q.text, type: q.type }));
  const status = version.status === "pending_approval"
    ? { cls: "info", text: `Submitted${names.submitted ? ` by ${names.submitted}` : ""} on ${fmtDate(version.submitted_at)}. Waiting for the ${riskPartnerLabel}'s approval; it cannot be edited meanwhile.` }
    : version.status === "published"
      ? { cls: "green", text: `Published on ${fmtDate(version.published_on)}${names.reviewed ? `, approved by ${names.reviewed}` : ""}. New declarations use this version.` }
      : version.status === "retired"
        ? { cls: "info", text: "Retired. Declarations already made on it stay linked to exactly these questions." }
        : null;
  return (
    <>
      {status && <div className={`banner ${status.cls}`} role="status" style={{ marginBottom: 16 }}><div>{status.text}</div></div>}
      <Builder
        versionId={version.id} versionNo={version.version_no} title={questionnaire.title}
        start={questionnaire.kind === "annual" ? 2 : 1}
        initial={toDraft(questions)} base={baseQuestions} baseLabel={base ? `v${base.version_no}` : null}
        locked={locked} requires={version.requires_redeclaration} note={version.change_note ?? ""}
        reviewNote={version.status === "draft" ? version.review_note : null} riskLabel={riskPartnerLabel} readOnly={readOnly}
      />
    </>
  );
}
