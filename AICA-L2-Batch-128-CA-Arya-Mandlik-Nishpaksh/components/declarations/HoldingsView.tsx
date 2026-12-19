"use client";

import { useCallback, useEffect, useRef, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import { Crumbs } from "@/components/ui/Chip";
import { Dialog, SidePanel } from "@/components/ui/Dialog";
import {
  checkHoldingsUpload, importHoldingsAction, saveHoldingAction, searchCompanies, submitDivestmentAction,
  type CompanyHit, type UploadCheck,
} from "@/app/(app)/my/actions";

export interface HoldingItem {
  id: string; holder: "self" | "spouse" | "dependant"; isin: string; company_name: string; quantity: number; as_of: string;
  status: "held" | "divested"; updated_at: string; sold_on: string | null; sold_quantity: number | null;
  divestment_status: "submitted" | "verified" | null;
  clients: string[];
  conflict: { id: string; status: string; engagements: string | null; reviewer: string | null } | null;
}

const HOLDER: Record<string, string> = { self: "Self", spouse: "Spouse", dependant: "Dependant" };
const DATE = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });
const fmt = (d: string | null) => (d ? DATE.format(new Date(d)) : "—");
const qty = (n: number) => Number(n).toLocaleString("en-IN", { maximumFractionDigits: 2 });
const today = () => new Date(Date.now() + 330 * 60_000).toISOString().slice(0, 10);
const OPEN = ["pending_review", "clarification_requested", "recheck_required"];

const Err = ({ e }: { e: string | null }) => (e ? <div className="err" role="alert"><Icon name="alert" size={18} /><div style={{ fontWeight: 600 }}>{e}</div></div> : null);

function Flag({ h }: { h: HoldingItem }) {
  if (h.status !== "held" || h.clients.length === 0) return <span className="muted">—</span>;
  const s = h.conflict?.status;
  if (s === "approved_with_safeguards") return <span className="chip s-safeguards"><Icon name="shield-check" size={14} />Cleared with safeguards</span>;
  if (s === "disqualified") return <span className="chip s-disqualified"><Icon name="x-circle" size={14} />Disqualified: {h.clients[0]}</span>;
  return <span className="chip s-conflict"><Icon name="alert" size={14} />Matches audit client: {h.clients.join(", ")}</span>;
}

export function HoldingsView({ userId, items }: { userId: string; items: HoldingItem[] }) {
  const router = useRouter();
  const [filter, setFilter] = useState("all");
  const [edit, setEdit] = useState<HoldingItem | "new" | null>(null);
  const [sell, setSell] = useState<HoldingItem | null>(null);
  const [upload, setUpload] = useState<UploadCheck | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [checking, startCheck] = useTransition();
  const fileRef = useRef<HTMLInputElement>(null);

  const done = (msg: string) => {
    setEdit(null); setSell(null); setUpload(null);
    router.replace(`/my/holdings?msg=${encodeURIComponent(msg)}`, { scroll: false });
  };

  const shown = items.filter((h) => filter === "all" || h.holder === filter);
  const held = items.filter((h) => h.status === "held");
  const flagged = held.filter((h) => h.clients.length > 0 && (!h.conflict || OPEN.includes(h.conflict.status) || h.conflict.status === "disqualified"));
  const last = items.reduce<string | null>((m, h) => (!m || h.updated_at > m ? h.updated_at : m), null);

  return (
    <>
      <div className="phead">
        <div>
          <Crumbs items={[{ label: "My area" }, { label: "My holdings" }]} />
          <h1>My holdings</h1>
          <p className="pdesc">Listed equity shares held by you, your spouse and dependants. Each holding is matched against the firm&apos;s audit clients automatically.</p>
        </div>
        <div className="actions">
          <a className="btn btn-secondary" href="/my/holdings/template" download><Icon name="download" size={16} />Download Excel template</a>
          <button className="btn btn-secondary" type="button" disabled={checking} onClick={() => fileRef.current?.click()}>
            <Icon name="upload" size={16} />{checking ? "Checking…" : "Upload Excel"}
          </button>
          <input ref={fileRef} type="file" className="sr-only" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            aria-label="Upload Excel"
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (!f) return;
              setUploadError(null);
              const fd = new FormData();
              fd.set("file", f);
              startCheck(async () => {
                const r = await checkHoldingsUpload(fd);
                if (r.ok) setUpload(r.data); else setUploadError(r.error);
              });
            }} />
          <button className="btn btn-primary" type="button" onClick={() => setEdit("new")}><Icon name="plus" size={16} />Add holding</button>
        </div>
      </div>
      {uploadError && <Err e={uploadError} />}

      <div className="banner info" role="note" style={{ alignItems: "center" }}>
        <Icon name="info" size={18} />
        <span><b>Mutual funds are not listed here.</b> Answer the mutual fund question in your declaration.</span>
      </div>

      <section className="card flush" aria-labelledby="ht-h">
        <div className="card-h">
          <div>
            <h2 id="ht-h">Holdings</h2>
            <p className="small muted" style={{ marginTop: 2 }}>
              {held.length} holding{held.length === 1 ? "" : "s"} · {flagged.length} flagged{last ? ` · last updated ${fmt(last)}` : ""}
            </p>
          </div>
          <div className="actions">
            <label className="sr-only" htmlFor="hf">Filter by holder</label>
            <select id="hf" className="select" style={{ width: 180, height: 36 }} value={filter} onChange={(e) => setFilter(e.target.value)}>
              <option value="all">All holders</option><option value="self">Self</option><option value="spouse">Spouse</option><option value="dependant">Dependant</option>
            </select>
          </div>
        </div>
        <table className="t t-hold">
          <thead>
            <tr>
              <th scope="col" style={{ width: "8%" }}>Holder</th>
              <th scope="col" style={{ width: "17%" }}>Company name</th>
              <th scope="col" style={{ width: "13%" }}>ISIN</th>
              <th scope="col" style={{ width: "7%" }}><span style={{ display: "block", textAlign: "right" }}>Quantity</span></th>
              <th scope="col" style={{ width: "10%" }}>As of</th>
              <th scope="col" style={{ width: "9%" }}>Status</th>
              <th scope="col" style={{ width: "20%" }}>Flag</th>
              <th scope="col" style={{ width: "16%" }}><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {shown.length === 0 && <tr><td colSpan={8} className="muted">No holdings yet. Add one, or upload the Excel template.</td></tr>}
            {shown.map((h) => (
              <tr key={h.id}>
                <td>{HOLDER[h.holder]}</td>
                <td><span style={{ fontWeight: 500 }}>{h.company_name}</span></td>
                <td><span className="mono">{h.isin}</span></td>
                <td><span style={{ display: "block", textAlign: "right" }}>{qty(h.quantity)}</span></td>
                <td>{fmt(h.as_of)}</td>
                <td>
                  {h.status === "divested" ? <span className="chip s-divested"><Icon name="trending-down" size={14} />Divested</span>
                    : h.divestment_status === "submitted" ? <span className="chip s-pending"><Icon name="clock" size={14} />Sale being verified</span>
                      : <span className="chip s-neutral">Held</span>}
                </td>
                <td><Flag h={h} /></td>
                <td>
                  <div className="row-actions">
                    {h.status === "held" && h.divestment_status !== "submitted" && (
                      <>
                        <button className="ib" type="button" aria-label={`Edit ${h.company_name} holding`} title={`Edit ${h.company_name} holding`} onClick={() => setEdit(h)}>
                          <Icon name="edit" size={16} />
                        </button>
                        <button className="btn btn-secondary btn-sm" type="button" aria-label={`Mark ${h.company_name} as sold`} onClick={() => setSell(h)}>Mark as sold</button>
                      </>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="card-f"><span>ISINs come from the NSE list and cannot be typed. Pick the company and the ISIN fills in.</span></div>
      </section>

      {flagged.length > 0 && (
        <section className="card" aria-labelledby="fl-h" style={{ borderColor: "#F5C2BC" }}>
          {flagged.map((h, i) => (
            <div key={h.id} style={{ display: "flex", gap: 14, alignItems: "flex-start", ...(i > 0 ? { marginTop: 16, paddingTop: 16, borderTop: "1px solid #EEF1F5" } : {}) }}>
              <span style={{ color: "#B42318" }}><Icon name="alert" size={20} /></span>
              <div className="grow">
                {i === 0 && <h2 id="fl-h">{flagged.length} holding{flagged.length === 1 ? " matches" : "s match"} an audit client</h2>}
                <p className="muted" style={{ marginTop: 4 }}>
                  {h.company_name} is audited by the firm{h.conflict?.engagements ? ` (${h.conflict.engagements})` : ""}.{" "}
                  {h.conflict?.status === "disqualified" ? "You were disqualified from those engagements. Selling the shares and uploading proof lets the reviewer restore access."
                    : `${h.conflict?.reviewer ?? "The reviewer"} is reviewing it. If you sell the shares, mark the holding as sold and upload the contract note or demat statement.`}
                </p>
              </div>
              {h.divestment_status !== "submitted" && (
                <button className="btn btn-secondary" type="button" onClick={() => setSell(h)}><Icon name="trending-down" size={16} />Mark {h.company_name} as sold</button>
              )}
            </div>
          ))}
        </section>
      )}

      {edit && <HoldingPanel item={edit === "new" ? null : edit} onClose={() => setEdit(null)} onDone={done} />}
      {sell && <SellPanel userId={userId} item={sell} onClose={() => setSell(null)} onDone={done} />}
      {upload && <UploadDialog check={upload} onClose={() => setUpload(null)} onDone={done} />}
    </>
  );
}

function HoldingPanel({ item, onClose, onDone }: { item: HoldingItem | null; onClose: () => void; onDone: (m: string) => void }) {
  const [holder, setHolder] = useState<string>(item?.holder ?? "self");
  const [q, setQ] = useState(item?.company_name ?? "");
  const [hits, setHits] = useState<CompanyHit[]>([]);
  const [pick, setPick] = useState<CompanyHit | null>(item ? { isin: item.isin, company_name: item.company_name, symbol: null } : null);
  const [quantity, setQuantity] = useState(item ? String(item.quantity) : "");
  const [asOf, setAsOf] = useState(item?.as_of ?? today());
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();

  useEffect(() => {
    if (pick && q === pick.company_name) return;
    const t = setTimeout(async () => setHits(await searchCompanies(q)), 200);
    return () => clearTimeout(t);
  }, [q, pick]);

  const close = useCallback(onClose, [onClose]);
  const highlight = (name: string) => {
    const i = name.toLowerCase().indexOf(q.trim().toLowerCase());
    if (i < 0 || !q.trim()) return name;
    return <>{name.slice(0, i)}<mark style={{ background: "#FFE9A8", color: "inherit" }}>{name.slice(i, i + q.trim().length)}</mark>{name.slice(i + q.trim().length)}</>;
  };

  return (
    <SidePanel title={item ? "Edit holding" : "Add holding"} subtitle="Search the ISIN master. The ISIN fills automatically." onClose={close}
      footer={<>
        <button className="btn btn-secondary" type="button" onClick={close}>Cancel</button>
        <button className="btn btn-primary" type="button" disabled={pending || !pick}
          onClick={() => start(async () => {
            setError(null);
            const r = await saveHoldingAction({ id: item?.id, holder, isin: pick!.isin, quantity, as_of: asOf });
            if (!r.ok) { setError(r.error); return; }
            onDone(r.data.matches.length
              ? `Holding saved. It matches the audit client ${r.data.matches.join(", ")} and was sent for review.`
              : "Holding saved. No match with any audit client.");
          })}>
          <Icon name={item ? "check" : "plus"} size={16} />{item ? "Save holding" : "Add holding"}
        </button>
      </>}>
      <div className="field">
        <span className="lbl" id="hold-l">Holder <span className="req">*</span></span>
        <div className="seg" role="group" aria-labelledby="hold-l">
          {(["self", "spouse", "dependant"] as const).map((h) => (
            <button key={h} type="button" aria-pressed={holder === h} onClick={() => setHolder(h)}>{HOLDER[h]}</button>
          ))}
        </div>
      </div>
      <div className="field" style={{ position: "relative" }}>
        <label htmlFor="co">Company <span className="req">*</span></label>
        <div style={{ position: "relative" }}>
          <span style={{ position: "absolute", left: 12, top: 11, color: "#5B6B7F", display: "inline-flex" }}><Icon name="search" size={18} /></span>
          <input id="co" className="input" type="text" role="combobox" value={q} style={{ paddingLeft: 38 }} autoComplete="off"
            aria-expanded={hits.length > 0 && (!pick || pick.company_name !== q)} aria-controls="co-list" placeholder="Type a company name, symbol or ISIN"
            onChange={(e) => { setQ(e.target.value); setPick(null); }} />
        </div>
        {(!pick || pick.company_name !== q) && q.trim().length >= 2 && (
          <div id="co-list" role="listbox" aria-label="Matching companies" style={{ border: "1px solid #CBD5E1", borderRadius: 8, background: "#fff", overflow: "hidden", marginTop: 4 }}>
            <div style={{ padding: "8px 12px", fontSize: 12, color: "#5B6B7F", background: "#F8FAFC", borderBottom: "1px solid #E2E8F0" }}>
              {hits.length === 0 ? "No match in ISIN master" : `${hits.length}${hits.length === 12 ? "+" : ""} match${hits.length === 1 ? "" : "es"} in ISIN master`}
            </div>
            {hits.map((h, i) => (
              <button key={h.isin} type="button" role="option" aria-selected={i === 0}
                onClick={() => { setPick(h); setQ(h.company_name); setHits([]); }}
                style={{ width: "100%", textAlign: "left", border: 0, borderTop: i ? "1px solid #EEF1F5" : 0, background: i === 0 ? "#EAF0F7" : "#fff", padding: 12, font: "inherit", cursor: "pointer", display: "flex", gap: 12, alignItems: "center" }}>
                <div className="grow">
                  <div style={{ fontWeight: 600 }}>{highlight(h.company_name)}</div>
                  <div className="small muted"><span className="mono" style={{ fontSize: 12 }}>{h.isin}</span>{h.symbol ? ` · NSE: ${h.symbol}` : ""}</div>
                </div>
              </button>
            ))}
          </div>
        )}
      </div>
      <div className="field">
        <label htmlFor="isin">ISIN</label>
        <input id="isin" className="input ro" type="text" value={pick?.isin ?? ""} readOnly tabIndex={-1} />
        <span className="small muted"><Icon name="lock" size={14} /> Filled from the company you pick. It cannot be typed.</span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 16 }}>
        <div className="field">
          <label htmlFor="qty">Quantity <span className="req">*</span></label>
          <input id="qty" className="input" type="text" inputMode="numeric" placeholder="Number of shares" value={quantity} onChange={(e) => setQuantity(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="asof">As of <span className="req">*</span></label>
          <input id="asof" className="input" type="date" max={today()} value={asOf} onChange={(e) => setAsOf(e.target.value)} />
        </div>
      </div>
      <Err e={error} />
    </SidePanel>
  );
}

function SellPanel({ userId, item, onClose, onDone }: { userId: string; item: HoldingItem; onClose: () => void; onDone: (m: string) => void }) {
  const [soldOn, setSoldOn] = useState(today());
  const [quantity, setQuantity] = useState(String(item.quantity));
  const [proof, setProof] = useState<{ path: string; name: string } | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const conflict = item.conflict && item.conflict.status !== "resolved_divested";
  const engs = item.conflict?.engagements;

  return (
    <SidePanel title="Mark as sold" subtitle={`${item.company_name} · ${conflict ? "upload proof for verification" : "upload proof of sale"}`} onClose={onClose}
      footer={<>
        <button className="btn btn-secondary" type="button" onClick={onClose}>Cancel</button>
        <button className="btn btn-primary" type="button" disabled={pending || uploading || !proof}
          onClick={() => start(async () => {
            setError(null);
            const r = await submitDivestmentAction(item.id, soldOn, Number(quantity.replace(/,/g, "")), proof!.path);
            if (!r.ok) { setError(r.error); return; }
            onDone(r.data === "verification" ? `Proof sent to ${item.conflict?.reviewer ?? "the reviewer"} for verification.` : `${item.company_name} marked as sold.`);
          })}>
          <Icon name="send" size={16} />{conflict ? "Submit for verification" : "Mark as sold"}
        </button>
      </>}>
      <div className="dl" style={{ padding: 16, background: "#F8FAFC", border: "1px solid #E2E8F0", borderRadius: 8 }}>
        <div><div className="k">Company</div><div className="v">{item.company_name}</div></div>
        <div><div className="k">ISIN</div><div className="v mono">{item.isin}</div></div>
        <div><div className="k">Holder</div><div className="v">{HOLDER[item.holder]}</div></div>
        <div><div className="k">Quantity held</div><div className="v">{qty(item.quantity)}</div></div>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 16 }}>
        <div className="field">
          <label htmlFor="dsale">Date of sale <span className="req">*</span></label>
          <input id="dsale" className="input" type="date" max={today()} value={soldOn} onChange={(e) => setSoldOn(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="dqty">Quantity sold <span className="req">*</span></label>
          <input id="dqty" className="input" type="text" inputMode="numeric" value={quantity} onChange={(e) => setQuantity(e.target.value)} />
        </div>
      </div>
      <div className="field">
        <span className="lbl">Proof of sale <span className="req">*</span></span>
        {!proof && (
          <>
            <label className="drop" htmlFor="dproof" style={{ flexDirection: "column", alignItems: "center", padding: 22, textAlign: "center" }}>
              <Icon name="upload" size={20} />
              <span><b>{uploading ? "Uploading…" : "Upload contract note or demat statement"}</b></span>
              <span className="small muted">PDF or image, up to 10 MB</span>
            </label>
            <input id="dproof" className="sr-only" type="file" accept="application/pdf,image/png,image/jpeg"
              onChange={async (e) => {
                const f = e.target.files?.[0];
                if (!f) return;
                setUploading(true); setError(null);
                const r = await (await import("@/lib/supabase/client")).uploadEvidence(userId, "sale", f);
                setUploading(false);
                if ("error" in r) setError(r.error); else setProof({ path: r.path, name: f.name });
              }} />
          </>
        )}
        {proof && (
          <div className="cell" style={{ padding: "10px 12px", border: "1px solid #E2E8F0", borderRadius: 6 }}>
            <Icon name="file" size={18} />
            <div className="grow"><div style={{ fontWeight: 500 }}>{proof.name}</div><div className="small muted">Uploaded just now</div></div>
            <button className="ib danger" type="button" aria-label="Remove file" title="Remove file" onClick={() => setProof(null)}><Icon name="trash" size={16} /></button>
          </div>
        )}
      </div>
      <div className="banner info" style={{ padding: "12px 14px" }}>
        <Icon name="info" size={18} />
        {conflict ? (
          <span className="small">{item.conflict?.reviewer ?? "The reviewer"} will verify the proof. Once verified, the conflict moves to <b>Resolved – divested</b>{engs ? <> and your access to {engs} is restored</> : null}.</span>
        ) : (
          <span className="small">This holding has no conflict, so it is updated as soon as you submit. The proof is kept with your records.</span>
        )}
      </div>
      <Err e={error} />
    </SidePanel>
  );
}

function UploadDialog({ check, onClose, onDone }: { check: UploadCheck; onClose: () => void; onDone: (m: string) => void }) {
  const [pending, start] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const n = check.good.length;
  const downloadRejected = () => {
    const esc = (s: string) => `"${s.replace(/"/g, '""')}"`;
    const csv = ["Row,Company,ISIN,Reason", ...check.bad.map((b) => [b.row, esc(b.company), b.isin, esc(`${b.reason} ${b.detail}`)].join(","))].join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "rejected-rows.csv";
    a.click();
    URL.revokeObjectURL(a.href);
  };
  return (
    <Dialog title="Upload result" onClose={onClose} width={720} footer={<div style={{ display: "flex", justifyContent: "space-between", width: "100%" }}>
      <button className="btn btn-link" type="button" disabled={check.bad.length === 0} onClick={downloadRejected}><Icon name="download" size={16} />Download rejected rows</button>
      <div className="actions">
        <button className="btn btn-secondary" type="button" onClick={onClose}>Cancel</button>
        <button className="btn btn-primary" type="button" disabled={pending || n === 0}
          onClick={() => start(async () => {
            setError(null);
            const r = await importHoldingsAction(check.good.map((g) => ({ holder: g.holder, isin: g.isin, quantity: g.quantity, as_of: g.as_of })));
            if (!r.ok) { setError(r.error); return; }
            onDone(`${r.data} holding${r.data === 1 ? "" : "s"} imported and checked against audit clients.`);
          })}>
          <Icon name="upload" size={16} />Import {n} holding{n === 1 ? "" : "s"}
        </button>
      </div>
    </div>}>
      <p className="small muted" style={{ marginTop: -12 }}>{check.file} · checked against the ISIN master</p>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 12 }}>
        <div style={{ padding: 16, borderRadius: 8, background: "#F8FAFC", border: "1px solid #E2E8F0" }}>
          <div className="small muted">Rows read</div>
          <div className="num" style={{ fontSize: 28, lineHeight: "34px", fontWeight: 600, color: "#1F3A5F" }}>{check.read}</div>
        </div>
        <div style={{ padding: 16, borderRadius: 8, background: "#E6F4EC", border: "1px solid #BFE3CD" }}>
          <div className="small" style={{ color: "#116A3A", display: "flex", gap: 6, alignItems: "center" }}><Icon name="check-circle" size={14} />Accepted</div>
          <div className="num" style={{ fontSize: 28, lineHeight: "34px", fontWeight: 600, color: "#116A3A" }}>{n}</div>
        </div>
        <div style={{ padding: 16, borderRadius: 8, background: "#FDECEA", border: "1px solid #F5C2BC" }}>
          <div className="small" style={{ color: "#B42318", display: "flex", gap: 6, alignItems: "center" }}><Icon name="x-circle" size={14} />Rejected</div>
          <div className="num" style={{ fontSize: 28, lineHeight: "34px", fontWeight: 600, color: "#B42318" }}>{check.bad.length}</div>
        </div>
      </div>
      {check.bad.length > 0 && (
        <div>
          <h3 style={{ marginBottom: 8 }}>Rejected rows</h3>
          <div style={{ border: "1px solid #E2E8F0", borderRadius: 8, overflow: "hidden" }}>
            <table className="t t-rej">
              <thead><tr><th scope="col" style={{ width: "10%" }}>Row</th><th scope="col" style={{ width: "25%" }}>ISIN in file</th><th scope="col" style={{ width: "65%" }}>Reason</th></tr></thead>
              <tbody>
                {check.bad.map((b) => (
                  <tr key={b.row}>
                    <td>{b.row}</td>
                    <td>{b.isin ? <span className="mono">{b.isin}</span> : <span className="muted">{b.company || "—"}</span>}</td>
                    <td><span style={{ color: "#B42318", fontWeight: 500 }}>{b.reason}</span> {b.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      <p className="small muted">
        Importing adds the {n} accepted row{n === 1 ? "" : "s"} to your holdings and checks each one against audit clients.
        {check.bad.length > 0 && ` Row${check.bad.length === 1 ? "" : "s"} ${check.bad.map((b) => b.row).join(", ")} ${check.bad.length === 1 ? "is" : "are"} not imported.`}
      </p>
      <Err e={error} />
    </Dialog>
  );
}
