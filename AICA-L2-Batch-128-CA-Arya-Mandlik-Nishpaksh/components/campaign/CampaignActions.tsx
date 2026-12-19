"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import { Dialog } from "@/components/ui/Dialog";
import { launchCampaignAction, remindOneAction, runRemindersAction } from "@/app/(app)/compliance/annual-campaign/actions";

const EXPORT = "/compliance/annual-campaign/export";
const DAY = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });

function useToast() {
  const router = useRouter();
  return (msg: string) => router.replace(`/compliance/annual-campaign?msg=${encodeURIComponent(msg)}`, { scroll: false });
}

/** Export status · Run reminders now · Launch campaign (with the S22 confirmation dialog). */
export function CampaignActions({ fy, toAsk, version, defaultDue }: { fy: string; toAsk: number; version: number | null; defaultDue: string }) {
  const [open, setOpen] = useState(false);
  const [due, setDue] = useState(defaultDue);
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  const run = (fn: () => Promise<{ ok: true; data: string } | { ok: false; error: string }>, after?: () => void) => start(async () => {
    setError(null);
    const r = await fn();
    if (r.ok) { after?.(); toast(r.data); } else setError(r.error);
  });
  return (
    <div className="actions" style={{ flexDirection: "column", alignItems: "flex-end", gap: 4 }}>
      <div style={{ display: "flex", gap: 8 }}>
        <a className="btn btn-secondary" href={EXPORT} download><Icon name="download" size={16} />Export status</a>
        <button className="btn btn-secondary" type="button" disabled={pending} onClick={() => run(runRemindersAction)}>
          <Icon name="send" size={16} />{pending && !open ? "Running…" : "Run reminders now"}
        </button>
        <button className="btn btn-primary" type="button" disabled={toAsk === 0} title={toAsk === 0 ? `Everyone already has a ${fy} request` : undefined}
          onClick={() => { setError(null); setOpen(true); }}>
          <Icon name="campaign" size={16} />Launch campaign
        </button>
      </div>
      {error && !open && <span className="form-error">{error}</span>}
      {open && (
        <Dialog title={`Launch the ${fy} annual campaign?`} width={600} onClose={() => setOpen(false)}
          footer={<>
            <button className="btn btn-secondary" type="button" onClick={() => setOpen(false)}>Cancel</button>
            <button className="btn btn-primary" type="button" disabled={pending || !due} onClick={() => run(() => launchCampaignAction(due), () => setOpen(false))}>
              <Icon name="send" size={16} />{pending ? "Launching…" : `Launch and email ${toAsk} ${toAsk === 1 ? "person" : "people"}`}
            </button>
          </>}>
          <p>Every active person in the firm who does not yet have a {fy} request gets one to complete the annual independence declaration.</p>
          <div className="dl" style={{ padding: 16, borderRadius: 8, background: "#F8FAFC", border: "1px solid #E2E8F0" }}>
            <div><div className="k">People</div><div className="v">{toAsk}</div></div>
            <div><div className="k">Questionnaire</div><div className="v">Annual v{version ?? 1}</div></div>
            <div><div className="k">Issue date</div><div className="v">{DAY.format(new Date())}</div></div>
            <div>
              <label className="k" htmlFor="lc-due">Due date</label>
              <input id="lc-due" className="input" type="date" value={due} onChange={(e) => setDue(e.target.value)} style={{ marginTop: 4 }} />
            </div>
          </div>
          <div className="banner info" style={{ padding: "12px 14px" }}>
            <Icon name="info" size={18} />
            <span className="small"><b>{toAsk} email{toAsk === 1 ? "" : "s"} go out now.</b> Reminders and escalations then follow the schedule automatically. A campaign cannot be recalled once launched.</span>
          </div>
          {error && <span className="form-error">{error}</span>}
        </Dialog>
      )}
    </div>
  );
}

export function RemindButton({ requestId, name, remindedToday }: { requestId: string; name: string; remindedToday: boolean }) {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const toast = useToast();
  return (
    <span style={{ display: "inline-flex", flexDirection: "column", alignItems: "flex-end" }}>
      <button className="btn btn-secondary btn-sm" type="button" disabled={pending || remindedToday} title={remindedToday ? "Already reminded today" : undefined}
        onClick={() => start(async () => {
          setError(null);
          const r = await remindOneAction(requestId, name);
          if (r.ok) toast(r.data); else setError(r.error);
        })}>
        <Icon name="send" size={14} />{remindedToday ? "Reminded today" : pending ? "Sending…" : "Send reminder"}
      </button>
      {error && <span className="form-error">{error}</span>}
    </span>
  );
}
