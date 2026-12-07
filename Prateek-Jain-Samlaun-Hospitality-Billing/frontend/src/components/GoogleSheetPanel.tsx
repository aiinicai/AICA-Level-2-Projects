import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { Button, toast } from "@/components/ui";

type SheetsStatus = {
  spreadsheet_id: string;
  url: string;
  credentials_ok: boolean;
  mirror_enabled: boolean;
  method?: string;
  gas_webapp_ok?: boolean;
  gas_webapp_url?: string;
  service_account_email: string;
  last_pull_at?: string;
  last_push_at?: string;
  hint: string;
};

export function GoogleSheetPanel({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [unlocked, setUnlocked] = useState(false);
  const [password, setPassword] = useState("");
  const [unlockBusy, setUnlockBusy] = useState(false);
  const pwdRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) {
      setUnlocked(false);
      setPassword("");
      setBusy(false);
      return;
    }
    const t = window.setTimeout(() => pwdRef.current?.focus(), 50);
    return () => window.clearTimeout(t);
  }, [open]);

  const statusQ = useQuery({
    queryKey: ["sheets-status"],
    queryFn: () => api<SheetsStatus>("/sheets/status"),
    enabled: open && unlocked,
  });
  const st = statusQ.data;

  async function unlock(e?: React.FormEvent) {
    e?.preventDefault();
    if (!password.trim()) {
      toast("Enter password", "err");
      return;
    }
    setUnlockBusy(true);
    try {
      await api("/sheets/unlock", { method: "POST", body: { password } });
      setUnlocked(true);
      setPassword("");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Wrong password", "err");
      setPassword("");
      pwdRef.current?.focus();
    } finally {
      setUnlockBusy(false);
    }
  }

  async function syncNow() {
    setBusy(true);
    try {
      const res = await api<{ spreadsheet?: string; counts?: Record<string, number>; method?: string }>(
        "/sheets/sync",
        { method: "POST", body: {} },
      );
      toast(`Uploaded to Google Sheet${res.spreadsheet ? ` · ${res.spreadsheet}` : ""}`);
      qc.invalidateQueries({ queryKey: ["sheets-status"] });
    } catch (e) {
      toast(e instanceof Error ? e.message : "Upload failed", "err");
    } finally {
      setBusy(false);
    }
  }

  async function pullNow() {
    setBusy(true);
    try {
      const res = await api<{ counts?: Record<string, number> }>("/sheets/pull", {
        method: "POST",
        body: {},
      });
      const n = res.counts ? Object.values(res.counts).reduce((a, b) => a + b, 0) : 0;
      toast(`Refreshed from Google Sheet (${n} rows)`);
      qc.invalidateQueries();
    } catch (e) {
      toast(e instanceof Error ? e.message : "Refresh failed", "err");
    } finally {
      setBusy(false);
    }
  }

  if (!open) return null;

  if (!unlocked) {
    return (
      <div className="busy-modal">
        <div className="busy-win" style={{ maxWidth: 380 }}>
          <div className="busy-win-title">
            <span>Google Sheet — Password</span>
            <button type="button" className="text-white text-xs" onClick={onClose}>
              ✕
            </button>
          </div>
          <form onSubmit={unlock}>
            <div className="busy-win-body space-y-2 text-[12.5px]">
              <p className="text-[#4a5c54] m-0">Enter password to open Google Sheet settings.</p>
              <table className="busy-hdr">
                <tbody>
                  <tr>
                    <th>Password</th>
                    <td>
                      <input
                        ref={pwdRef}
                        className="fld"
                        type="password"
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        autoComplete="off"
                        disabled={unlockBusy}
                      />
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div className="busy-win-footer">
              <Button type="button" variant="secondary" onClick={onClose}>
                Cancel
              </Button>
              <Button type="submit" variant="add" disabled={unlockBusy || !password}>
                {unlockBusy ? "Checking…" : "OK"}
              </Button>
            </div>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="busy-modal">
      <div className="busy-win" style={{ maxWidth: 540 }}>
        <div className="busy-win-title">
          <span>Google Sheet</span>
          <button type="button" className="text-white text-xs" onClick={onClose}>
            ✕
          </button>
        </div>
        <div className="busy-win-body space-y-2 text-[12.5px]">
          <p className="text-[#4a5c54] m-0">
            Local-first sync: phone/PC saves to its own DB first, then merges to Google Sheet by
            timestamp. New devices pull existing Sheet data before uploading. Empty uploads never
            wipe the Sheet. Manual Sheet edits still need password <b>Prateek@1234</b>.
          </p>
          <table className="busy-hdr">
            <tbody>
              <tr>
                <th>Sheet</th>
                <td>
                  {st?.url ? (
                    <a className="text-[#143d32] underline" href={st.url} target="_blank" rel="noreferrer">
                      Open spreadsheet
                    </a>
                  ) : (
                    "Not configured"
                  )}
                </td>
              </tr>
              <tr>
                <th>Method</th>
                <td>{st?.method || "—"}</td>
              </tr>
              <tr>
                <th>Bridge</th>
                <td>{st?.credentials_ok ? "Ready" : "Not ready"}</td>
              </tr>
              <tr>
                <th>Mirror</th>
                <td>{st?.mirror_enabled ? "Two-way (multi-PC)" : "Off"}</td>
              </tr>
              <tr>
                <th>Last pull</th>
                <td>{st?.last_pull_at || "—"}</td>
              </tr>
              <tr>
                <th>Last push</th>
                <td>{st?.last_push_at || "—"}</td>
              </tr>
              {st?.service_account_email ? (
                <tr>
                  <th>Share with</th>
                  <td>
                    <div className="cell" style={{ height: "auto", whiteSpace: "normal" }}>
                      {st.service_account_email}
                    </div>
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
          <div className="text-[11px] text-[#4a5c54] leading-snug">{st?.hint}</div>
          <ol className="text-[11px] text-[#4a5c54] m-0 pl-4 space-y-1">
            <li>
              Open your Sheet → <b>Extensions → Apps Script</b>. Paste the latest <b>Code.gs</b> and
              Save.
            </li>
            <li>
              Project Settings → Script properties → add <b>SYNC_SECRET</b> (same value as{" "}
              <b>GAS_SYNC_SECRET</b> in Samlaun <b>.env</b>).
            </li>
            <li>
              Deploy → New deployment → Web app → Execute as: <b>Me</b>, Who has access:{" "}
              <b>Anyone</b>. Copy the <b>/exec</b> URL.
            </li>
            <li>
              Put that URL in <b>.env</b> as <b>GAS_WEBAPP_URL</b>, restart the backend, then Sync
              now.
            </li>
            <li>
              After any Code.gs edit: Deploy → Manage deployments → Edit → New version.
            </li>
            <li>
              In the Sheet: menu <b>Billing Bot → Lock sheet</b>. Unlock only with password{" "}
              <b>Prateek@1234</b>.
            </li>
          </ol>
        </div>
        <div className="busy-win-footer">
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
          <Button variant="secondary" disabled={busy || !st?.credentials_ok} onClick={pullNow}>
            {busy ? "…" : "Refresh from Sheet"}
          </Button>
          <Button variant="add" disabled={busy || !st?.credentials_ok} onClick={syncNow}>
            {busy ? "…" : "Upload to Sheet"}
          </Button>
        </div>
      </div>
    </div>
  );
}
