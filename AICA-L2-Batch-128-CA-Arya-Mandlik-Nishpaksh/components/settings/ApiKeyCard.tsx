"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import { regenerateKeyAction, revokeKeyAction } from "@/app/(app)/settings/integrations/actions";

/** Clearance API card (S29). The switch turns the API off by revoking the key. */
export function ApiKeyCard({ active, last4, created, calls }: { active: boolean; last4: string | null; created: string | null; calls: number }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [shown, setShown] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const regenerate = () => start(async () => {
    setError(null);
    const r = await regenerateKeyAction();
    if (!r.ok) setError(r.error); else { setShown(r.data); setCopied(false); router.refresh(); }
  });
  const revoke = () => start(async () => {
    setError(null);
    const r = await revokeKeyAction();
    if (!r.ok) setError(r.error); else { setShown(null); router.refresh(); }
  });
  const on = active || !!shown;
  return (
    <section className="card" aria-labelledby="in5" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
        <span style={{ width: 40, height: 40, borderRadius: 8, background: "#EAF0F7", color: "#1F3A5F", display: "flex", alignItems: "center", justifyContent: "center", flex: "none" }}>
          <Icon name="integrations" size={20} />
        </span>
        <div className="grow">
          <h2 id="in5" style={{ fontSize: 16 }}>Clearance API</h2>
          <p className="small muted" style={{ marginTop: 2 }}>Lets the audit tool ask whether a person is cleared for an engagement.</p>
        </div>
        <button type="button" role="switch" aria-checked={on} aria-labelledby="in5" disabled={pending} onClick={on ? revoke : regenerate}
          style={{ position: "relative", width: 44, height: 24, borderRadius: 12, border: "1px solid", background: on ? "#1E7B4A" : "#CBD5E1", borderColor: on ? "#1E7B4A" : "#CBD5E1", cursor: "pointer", padding: 0, flex: "none" }}>
          <span style={{ position: "absolute", top: 2, left: on ? 22 : 2, width: 18, height: 18, borderRadius: "50%", background: "#fff" }} />
        </button>
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
        {on ? <span className="chip s-cleared"><Icon name="check-circle" size={14} />Active</span> : <span className="chip s-neutral">Off</span>}
        <span className="small muted">{calls} call{calls === 1 ? "" : "s"} in the last 30 days</span>
      </div>
      {on && (
        <div className="field">
          <label htmlFor="apik">API key</label>
          <div style={{ display: "flex", gap: 8 }}>
            <input id="apik" className="input mono ro" type="text" readOnly value={shown ?? `nsk_live_••••••••••••••••${last4 ?? ""}`} />
            {shown ? (
              <button className="btn btn-secondary btn-sm" type="button" onClick={() => { navigator.clipboard?.writeText(shown); setCopied(true); }}>
                <Icon name={copied ? "check" : "file"} size={16} />{copied ? "Copied" : "Copy"}
              </button>
            ) : (
              <button className="btn btn-secondary btn-sm" type="button" disabled={pending} onClick={regenerate}><Icon name="refresh" size={16} />Regenerate</button>
            )}
          </div>
          {shown
            ? <span className="small" style={{ color: "#8A5A00" }}>Copy the key now. It is shown only once; Nishpaksh keeps only a fingerprint of it. The old key stopped working.</span>
            : created && <span className="small muted">Created {created}. Regenerating stops the old key at once.</span>}
        </div>
      )}
      <details className="small">
        <summary style={{ cursor: "pointer", color: "#1F3A5F", fontWeight: 600 }}>How the audit tool calls it</summary>
        <pre className="mono" style={{ whiteSpace: "pre-wrap", background: "#F8FAFC", border: "1px solid #E2E8F0", borderRadius: 6, padding: 10, marginTop: 8, fontSize: 12 }}>
{`GET /api/clearance?user=<email>&engagement=ENG-0142
x-api-key: <key>

{ "cleared": false, "status": "blocked",
  "reasons": [{ "code": "conflict", "message": "…" }] }`}
        </pre>
      </details>
      {error && <span className="form-error">{error}</span>}
    </section>
  );
}
