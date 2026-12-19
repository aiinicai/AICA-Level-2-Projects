"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import { decideVersionAction } from "@/app/(app)/compliance/questionnaires/actions";

/** S24 "Your decision": send back (comment required) or approve & publish (R31). */
export function ApprovalDecision({ versionId, impact, canApprove, why }: { versionId: string; impact: string; canApprove: boolean; why: string | null }) {
  const router = useRouter();
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const decide = (approve: boolean) => start(async () => {
    setError(null);
    if (!approve && note.trim().length < 5) { setError("Write a comment (at least 5 characters) so the Admin knows what to change."); return; }
    const r = await decideVersionAction(versionId, approve, note.trim());
    if (r.ok) router.push(`/questionnaire-approvals?msg=${encodeURIComponent(r.data)}`); else setError(r.error);
  });
  return (
    <section className="card" aria-labelledby="ac-h" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <h2 id="ac-h">Your decision</h2>
      {why && <div className="banner info" style={{ padding: "12px 14px" }}><Icon name="info" size={18} /><span className="small">{why}</span></div>}
      <div className="field">
        <label htmlFor="acm">Comment <span className="muted" style={{ fontWeight: 400 }}>(required to send back)</span></label>
        <textarea id="acm" className="textarea" value={note} disabled={pending} onChange={(e) => setNote(e.target.value)}
          placeholder="Explain what needs to change, or add a note for the record." />
      </div>
      <div className="banner info" style={{ padding: "12px 14px" }}><Icon name="info" size={18} /><span className="small">{impact}</span></div>
      {error && <div className="err" role="alert"><Icon name="alert" size={18} /><div style={{ fontWeight: 600 }}>{error}</div></div>}
      <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
        <button className="btn btn-secondary" type="button" disabled={pending} onClick={() => decide(false)}><Icon name="send" size={16} />Send back</button>
        <button className="btn btn-primary" type="button" disabled={!canApprove || pending} onClick={() => decide(true)}><Icon name="check" size={16} />{pending ? "Saving…" : "Approve & publish"}</button>
      </div>
    </section>
  );
}
