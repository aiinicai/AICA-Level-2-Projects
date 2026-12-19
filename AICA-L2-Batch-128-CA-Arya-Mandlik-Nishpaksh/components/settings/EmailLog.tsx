"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import { SidePanel } from "@/components/ui/Dialog";
import { resendAction, sendQueuedAction } from "@/app/(app)/settings/email-log/actions";

export interface EmailRow {
  id: string; created_at: string; sent_at: string | null; to: string[]; cc: string[]; toNames: string[]; subject: string;
  template: string; templateLabel: string; related: { label: string; href: string | null };
  status: "queued" | "sending" | "sent" | "failed" | "skipped" | "stubbed"; error: string | null;
  delivered_to: string[] | null; note: string | null; html: string;
}

const WHEN = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kolkata" });

function StatusChip({ s }: { s: EmailRow["status"] }) {
  switch (s) {
    case "sent": return <span className="chip s-cleared"><Icon name="check-circle" size={14} />Sent</span>;
    case "failed": return <span className="chip s-conflict"><Icon name="alert" size={14} />Failed</span>;
    case "queued": case "sending": return <span className="chip s-pending"><Icon name="clock" size={14} />Waiting</span>;
    case "skipped": return <span className="chip s-neutral" title="Every recipient is a demo address">Demo address</span>;
    default: return <span className="chip s-neutral" title="Written before email sending was switched on">Not sent</span>;
  }
}

function useToast() {
  const router = useRouter();
  return (msg: string) => router.replace(`/settings/email-log?msg=${encodeURIComponent(msg)}`, { scroll: false });
}

export function SendQueuedButton({ queued }: { queued: number }) {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  return (
    <span style={{ display: "inline-flex", flexDirection: "column", alignItems: "flex-end" }}>
      <button className="btn btn-secondary" type="button" disabled={pending || queued === 0}
        title={queued === 0 ? "Nothing is waiting" : undefined}
        onClick={() => start(async () => { setError(null); const r = await sendQueuedAction(); if (r.ok) toast(r.data); else setError(r.error); })}>
        <Icon name="send" size={16} />{pending ? "Sending…" : `Send waiting emails now${queued ? ` (${queued})` : ""}`}
      </button>
      {error && <span className="form-error">{error}</span>}
    </span>
  );
}

export function EmailLogTable({ rows, from }: { rows: EmailRow[]; from: string }) {
  const [open, setOpen] = useState<EmailRow | null>(null);
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  return (
    <>
      <table className="t t-email">
        <thead>
          <tr>
            <th scope="col" style={{ width: "12%" }}>Date and time</th>
            <th scope="col" style={{ width: "16%" }}>To</th>
            <th scope="col" style={{ width: "30%" }}>Subject</th>
            <th scope="col" style={{ width: "14%" }}>Template</th>
            <th scope="col" style={{ width: "16%" }}>Related record</th>
            <th scope="col" style={{ width: "12%" }}>Status</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((e) => (
            <tr key={e.id} onClick={() => { setError(null); setOpen(e); }} style={{ cursor: "pointer" }}>
              <td><span className="small">{WHEN.format(new Date(e.created_at))}</span></td>
              <td>{e.toNames.length > 3 ? `${e.toNames.slice(0, 2).join(", ")} and ${e.toNames.length - 2} others` : e.toNames.join(", ")}</td>
              <td><button type="button" className="btn-link" style={{ fontWeight: 500, textAlign: "left", color: "inherit", background: "none", border: 0, padding: 0, cursor: "pointer" }}
                onClick={(ev) => { ev.stopPropagation(); setOpen(e); }}>{e.subject}</button></td>
              <td><span className="small muted">{e.templateLabel}</span></td>
              <td>{e.related.href ? <a className="small" href={e.related.href} onClick={(ev) => ev.stopPropagation()}>{e.related.label}</a> : <span className="small">{e.related.label}</span>}</td>
              <td><StatusChip s={e.status} /></td>
            </tr>
          ))}
          {rows.length === 0 && <tr><td colSpan={6} className="empty">No emails match these filters.</td></tr>}
        </tbody>
      </table>
      {open && (
        <SidePanel title={open.templateLabel} subtitle={WHEN.format(new Date(open.sent_at ?? open.created_at))} onClose={() => setOpen(null)}
          footer={<>
            <button className="btn btn-secondary" type="button" onClick={() => setOpen(null)}>Close</button>
            {(open.status === "failed" || open.status === "skipped") && (
              <button className="btn btn-primary" type="button" disabled={pending} onClick={() => start(async () => {
                setError(null);
                const r = await resendAction(open.id);
                if (r.ok) { setOpen(null); toast(r.data); } else setError(r.error);
              })}><Icon name="send" size={16} />{pending ? "Sending…" : "Send again"}</button>
            )}
          </>}>
          <div><StatusChip s={open.status} /></div>
          <div className="dl" style={{ gridTemplateColumns: "80px 1fr", gap: "6px 12px", fontSize: 13 }}>
            <span className="muted">From</span><span>{from}</span>
            <span className="muted">To</span><span style={{ overflowWrap: "anywhere" }}>{open.to.join(", ")}</span>
            {open.cc.length > 0 && <><span className="muted">Cc</span><span style={{ overflowWrap: "anywhere" }}>{open.cc.join(", ")}</span></>}
            <span className="muted">Subject</span><span style={{ fontWeight: 600 }}>{open.subject}</span>
            {open.delivered_to && <><span className="muted">Delivered</span><span style={{ overflowWrap: "anywhere" }}>{open.delivered_to.join(", ")}</span></>}
          </div>
          {open.note && <div className="banner info" style={{ padding: "10px 14px" }}><Icon name="info" size={16} /><span className="small">{open.note}</span></div>}
          {open.error && <div className="banner red" style={{ padding: "10px 14px" }}><Icon name="alert" size={16} /><span className="small">{open.error}</span></div>}
          <iframe title="Email preview" srcDoc={open.html} sandbox="" style={{ width: "100%", height: 420, border: "1px solid #E2E8F0", borderRadius: 8 }} />
          <p className="small muted">Template: {open.templateLabel}</p>
          {error && <span className="form-error">{error}</span>}
        </SidePanel>
      )}
    </>
  );
}
