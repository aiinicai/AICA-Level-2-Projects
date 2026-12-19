"use client";

import Link from "next/link";
import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon, type IconName } from "@/components/icons";
import { SidePanel } from "@/components/ui/Dialog";
import { Switch } from "@/components/settings/SettingsForm";
import { sendTestEmailAction, setDemoEmailAction, setIntegrationAction } from "@/app/(app)/settings/integrations/actions";

export interface CardStatus { cls: string; label: string; icon?: IconName }

function Shell({ id, icon, title, sub, on, onToggle, pending, status, configure, children }: {
  id: string; icon: IconName; title: string; sub: string; on: boolean; onToggle?: (v: boolean) => void; pending?: boolean;
  status: CardStatus; configure?: () => void; children?: React.ReactNode;
}) {
  return (
    <section className="card" aria-labelledby={id} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
        <span style={{ width: 40, height: 40, borderRadius: 8, background: "#EAF0F7", color: "#1F3A5F", display: "flex", alignItems: "center", justifyContent: "center", flex: "none" }}>
          <Icon name={icon} size={20} />
        </span>
        <div className="grow">
          <h2 id={id} style={{ fontSize: 16 }}>{title}</h2>
          <p className="small muted" style={{ marginTop: 2, overflowWrap: "anywhere" }}>{sub}</p>
        </div>
        <Switch on={on} onChange={(v) => onToggle?.(v)} labelledBy={id} disabled={!onToggle || pending} />
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
        <span className={`chip ${status.cls}`}>{status.icon && <Icon name={status.icon} size={14} />}{status.label}</span>
        {configure && <button className="btn btn-link btn-sm" type="button" onClick={configure}>Configure</button>}
      </div>
      {children}
    </section>
  );
}

function useToggle(name: "microsoft_sign_in" | "email" | "entra_sync") {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const toggle = (on: boolean) => start(async () => {
    setError(null);
    const r = await setIntegrationAction(name, on);
    if (!r.ok) setError(r.error); else router.refresh();
  });
  return { pending, error, toggle };
}

export function SignInCard({ on, tenant, status }: { on: boolean; tenant: string | null; status: CardStatus }) {
  const t = useToggle("microsoft_sign_in");
  const [open, setOpen] = useState(false);
  return (
    <Shell id="in0" icon="key" title="Microsoft 365 sign-in" sub="Staff sign in with their firm account." on={on} onToggle={t.toggle} pending={t.pending}
      status={status} configure={() => setOpen(true)}>
      {t.error && <span className="form-error">{t.error}</span>}
      {open && (
        <SidePanel title="Microsoft 365 sign-in" subtitle="Single tenant: only the firm's Microsoft 365 accounts can sign in." onClose={() => setOpen(false)}
          footer={<button className="btn btn-secondary" type="button" onClick={() => setOpen(false)}>Close</button>}>
          <div className="dl" style={{ gridTemplateColumns: "140px 1fr", gap: "8px 12px", fontSize: 13 }}>
            <span className="muted">Provider</span><span>Supabase Auth · Azure (Microsoft Entra ID)</span>
            <span className="muted">Tenant</span><span className="mono" style={{ overflowWrap: "anywhere" }}>{tenant ?? "Not set on this server"}</span>
            <span className="muted">First sign-in</span><span>Linked to the person&apos;s profile by email. Someone new becomes a new joiner (Staff) and gets the new joiner declaration.</span>
            <span className="muted">Switched off</span><span>The &ldquo;Sign in with Microsoft 365&rdquo; button stops working; demo accounts still work.</span>
          </div>
          <p className="small muted">The client secret lives only in Supabase (Authentication → Providers → Azure) and Vercel. It is never shown here.</p>
        </SidePanel>
      )}
    </Shell>
  );
}

export function EmailCard({ on, mailbox, status, demo, redirectTo, adminEmail }: {
  on: boolean; mailbox: string | null; status: CardStatus; demo: "log_only" | "redirect"; redirectTo: string | null; adminEmail: string;
}) {
  const router = useRouter();
  const t = useToggle("email");
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState(demo);
  const [inbox, setInbox] = useState(redirectTo ?? mailbox ?? "");
  const [to, setTo] = useState(mailbox ?? (adminEmail.endsWith(".example") ? "" : adminEmail));
  const [pending, start] = useTransition();
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const saveDemo = () => start(async () => {
    setMsg(null);
    const r = await setDemoEmailAction(mode, inbox);
    setMsg(r.ok ? { ok: true, text: "Saved." } : { ok: false, text: r.error });
    if (r.ok) router.refresh();
  });
  const test = () => start(async () => {
    setMsg(null);
    const r = await sendTestEmailAction(to);
    setMsg(r.ok ? { ok: true, text: r.data } : { ok: false, text: r.error });
    router.refresh();
  });
  return (
    <Shell id="in1" icon="email" title="Email via Microsoft 365 mailbox" sub={`Sender: ${mailbox ?? "not set (Settings → General)"}`} on={on} onToggle={t.toggle}
      pending={t.pending} status={status} configure={() => { setMsg(null); setOpen(true); }}>
      <span className="small muted">{demo === "redirect" ? `Demo addresses: one copy to ${redirectTo}` : "Demo addresses: kept in the Email Log only"}</span>
      {t.error && <span className="form-error">{t.error}</span>}
      {open && (
        <SidePanel title="Email via Microsoft 365" subtitle={`Sent with Microsoft Graph from ${mailbox ?? "the compliance mailbox"}.`} onClose={() => setOpen(false)}
          footer={<button className="btn btn-secondary" type="button" onClick={() => setOpen(false)}>Close</button>}>
          <div className="field"><span className="lbl">Emails to demo people (…@sahyadriledger.example)</span>
            <div style={{ border: "1px solid #E2E8F0", borderRadius: 8 }}>
              <label className="list-row" style={{ padding: "12px 14px", alignItems: "flex-start" }}>
                <input type="radio" name="demo" checked={mode === "log_only"} onChange={() => setMode("log_only")} style={{ marginTop: 3 }} />
                <div className="grow"><div style={{ fontWeight: 500 }}>Keep in the Email Log only</div><div className="small muted">Nothing is sent to demo addresses (they cannot receive mail). Real people still get theirs.</div></div>
              </label>
              <label className="list-row" style={{ padding: "12px 14px", alignItems: "flex-start" }}>
                <input type="radio" name="demo" checked={mode === "redirect"} onChange={() => setMode("redirect")} style={{ marginTop: 3 }} />
                <div className="grow"><div style={{ fontWeight: 500 }}>Send one copy to a demo inbox</div><div className="small muted">Useful for the demo video: each email meant for demo people arrives once in this inbox, with a note saying who it was for.</div></div>
              </label>
            </div>
          </div>
          {mode === "redirect" && (
            <div className="field"><label htmlFor="dm-in">Demo inbox</label><input id="dm-in" className="input" type="email" value={inbox} onChange={(e) => setInbox(e.target.value)} /></div>
          )}
          <div><button className="btn btn-primary btn-sm" type="button" disabled={pending} onClick={saveDemo}>Save</button></div>
          <hr style={{ border: 0, borderTop: "1px solid #E2E8F0", margin: "4px 0" }} />
          <div className="field">
            <label htmlFor="tm-to">Send a test email to</label>
            <div style={{ display: "flex", gap: 8 }}>
              <input id="tm-to" className="input" type="email" value={to} onChange={(e) => setTo(e.target.value)} placeholder="you@yourfirm.com" />
              <button className="btn btn-secondary" type="button" disabled={pending || !to} onClick={test}><Icon name="send" size={16} />{pending ? "Sending…" : "Send test"}</button>
            </div>
          </div>
          {msg && <div className={`banner ${msg.ok ? "green" : "red"}`} style={{ padding: "10px 14px" }}><span className="small">{msg.text}</span></div>}
        </SidePanel>
      )}
    </Shell>
  );
}

export function SyncCard({ on, status, lastRun }: { on: boolean; status: CardStatus; lastRun: string | null }) {
  const t = useToggle("entra_sync");
  return (
    <Shell id="in2" icon="users" title="New-joiner sync" sub="Adds new people from Microsoft 365 and sends their declaration; makes leavers inactive." on={on} onToggle={t.toggle}
      pending={t.pending} status={status}>
      <span className="small muted" style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
        {lastRun ? `Last run ${lastRun}` : "Not run yet"}
        <Link className="btn btn-secondary btn-sm" href="/users">Sync now in Users &amp; Roles</Link>
      </span>
      {t.error && <span className="form-error">{t.error}</span>}
    </Shell>
  );
}
