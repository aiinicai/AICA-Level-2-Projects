"use client";

import { useEffect, useMemo, useRef, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "@/components/icons";
import {
  checkDuplicates, saveClientAction, searchIsins,
  type ClientPayload, type Duplicate, type IsinHit,
} from "@/app/(app)/(clients-engagements)/clients/actions";

export interface ClientFormProps {
  /** Which record types this person may create ("client" for Admin; both for partners). */
  kinds: ("client" | "prospect")[];
  initialKind: "client" | "prospect";
  initial?: ClientPayload & { isinNames?: Record<string, string> };
  groups: { id: string; name: string }[];
  partners: { id: string; full_name: string }[];
  services: string[];
  cancelHref: string;
  /** The signed-in person, and for an existing prospect the partner who created it. */
  meId: string;
  creatorId?: string | null;
}

const PAN_RE = /^[A-Z]{5}[0-9]{4}[A-Z]$/;

/** Add client / prospect form (design S13), also used to edit a client. */
export function ClientForm({ kinds, initialKind, initial, groups, partners, services, cancelHref, meId, creatorId }: ClientFormProps) {
  const router = useRouter();
  const editing = Boolean(initial?.id);
  const [kind, setKind] = useState(initialKind);
  const [name, setName] = useState(initial?.name ?? "");
  const [cin, setCin] = useState(initial?.cin ?? "");
  const [pan, setPan] = useState(initial?.pan ?? "");
  const [listed, setListed] = useState(initial?.is_listed ?? false);
  const [pie, setPie] = useState(initial?.is_pie ?? false);
  const [status, setStatus] = useState(initial?.status ?? "active");
  const [isins, setIsins] = useState<IsinHit[]>(
    (initial?.isins ?? []).map((i) => ({ isin: i, company_name: initial?.isinNames?.[i] ?? "", symbol: null })));
  const [groupId, setGroupId] = useState(initial?.group_id ?? "none");
  const [newGroup, setNewGroup] = useState("");
  const [relation, setRelation] = useState(initial?.group_relation ?? "");
  const [partner, setPartner] = useState(initial?.client_partner_id ?? "");
  const [svc, setSvc] = useState<string[]>(initial?.proposed_services ?? []);
  const lead = creatorId ?? meId; // the creating partner always brings the prospect
  const [bringers, setBringers] = useState<string[]>((initial?.prospect_partners ?? []).filter((id) => id !== lead));
  const [dups, setDups] = useState<Duplicate[]>([]);
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<IsinHit[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const panRef = useRef<HTMLInputElement>(null);

  // R23: check for duplicates as the person types (debounced).
  useEffect(() => {
    if (!name.trim() && !cin.trim() && !pan.trim()) { setDups([]); return; }
    const t = setTimeout(() => { checkDuplicates(name, cin, pan.toUpperCase(), initial?.id ?? null).then(setDups); }, 350);
    return () => clearTimeout(t);
  }, [name, cin, pan, initial?.id]);

  useEffect(() => {
    if (q.trim().length < 2) { setHits([]); return; }
    const t = setTimeout(() => { searchIsins(q).then(setHits); }, 250);
    return () => clearTimeout(t);
  }, [q]);

  const panUpper = pan.toUpperCase();
  const panBad = pan.length > 0 && !PAN_RE.test(panUpper);
  const dup = dups[0];
  const missing = !name.trim() || !cin.trim() || !PAN_RE.test(panUpper)
    || (groupId !== "none" && !relation) || (groupId === "new" && !newGroup.trim())
    || (kind === "prospect" && svc.length === 0);
  const label = kind === "prospect" ? (editing ? "Save prospect" : "Save prospect and ask partners") : (editing ? "Save changes" : "Save client");

  const dupField = useMemo(() => (dup ? dup.matched_on : null), [dup]);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const p: ClientPayload = {
      id: initial?.id, kind, name: name.trim(), cin: cin.trim(), pan: panUpper.trim(), is_listed: listed, is_pie: pie,
      status: status as "active" | "inactive",
      group_id: groupId === "none" || groupId === "new" ? null : groupId,
      new_group_name: groupId === "new" ? newGroup.trim() : null,
      group_relation: groupId === "none" ? null : relation || null,
      client_partner_id: partner || null,
      isins: isins.map((i) => i.isin),
      proposed_services: kind === "prospect" ? svc : [],
      prospect_partners: kind === "prospect" ? bringers : [],
    };
    start(async () => {
      const r = await saveClientAction(p);
      if (!r.ok) { setError(r.error); return; }
      const msg = kind === "prospect" && !editing ? "Prospect saved. Every partner has been asked to declare." : editing ? "Changes saved." : "Client saved.";
      router.push(`${kind === "prospect" ? "/prospects" : "/clients"}/${r.id}?msg=${encodeURIComponent(msg)}`);
    });
  }

  return (
    <form className="card" aria-label={kind === "prospect" ? "Add prospect" : "Add client"} onSubmit={submit}
      style={{ display: "flex", flexDirection: "column", gap: 22 }}>
      {!editing && kinds.length > 1 && (
        <div className="field">
          <span className="lbl" id="st-l">Record type <span className="req">*</span></span>
          <div className="seg" role="group" aria-labelledby="st-l">
            {kinds.map((k) => (
              <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)}>{k === "client" ? "Client" : "Prospect"}</button>
            ))}
          </div>
          {kind === "prospect" && <span className="small muted">Every partner of the firm is asked to declare independence on a new prospect.</span>}
        </div>
      )}

      <div className="field">
        <label htmlFor="cn">Name <span className="req">*</span></label>
        <input id="cn" className={`input${dupField === "name" ? " invalid" : ""}`} type="text" value={name} onChange={(e) => setName(e.target.value)}
          required autoComplete="off" aria-invalid={dupField === "name" || undefined} aria-describedby={dupField === "name" ? "dup" : undefined} />
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 16 }}>
        <div className="field">
          <label htmlFor="ccin">CIN <span className="req">*</span></label>
          <input id="ccin" className={`input${dupField === "CIN" ? " invalid" : ""}`} type="text" value={cin} onChange={(e) => setCin(e.target.value.toUpperCase())}
            placeholder="21 characters, e.g. L17110MH1985PLC… (LLPIN for an LLP)" required autoComplete="off"
            aria-invalid={dupField === "CIN" || undefined} aria-describedby={dupField === "CIN" ? "dup" : undefined} />
        </div>
        <div className="field">
          <label htmlFor="cpan">PAN <span className="req">*</span></label>
          <input id="cpan" ref={panRef} className={`input${dupField === "PAN" || panBad ? " invalid" : ""}`} type="text" value={pan} maxLength={10}
            onChange={(e) => setPan(e.target.value.toUpperCase())} placeholder="e.g. AAACP1234T" required autoComplete="off"
            aria-invalid={dupField === "PAN" || panBad || undefined} aria-describedby={dupField === "PAN" ? "dup" : panBad ? "pan-err" : undefined} />
          {panBad && <span id="pan-err" className="form-error">5 letters, 4 digits, 1 letter.</span>}
        </div>
      </div>

      {dup && (
        <div id="dup" className="err" role="alert">
          <Icon name="alert" size={18} />
          <div className="grow">
            <div style={{ fontWeight: 600 }}>A client with this {dup.matched_on} already exists: {dup.name}</div>
            <p className="small" style={{ marginTop: 2 }}>
              {[dup.is_listed ? "Listed" : "Unlisted", dup.status[0].toUpperCase() + dup.status.slice(1), dup.client_partner && `Client partner ${dup.client_partner}`].filter(Boolean).join(" · ")}.
              {" "}Open the existing record instead of creating a duplicate.
            </p>
          </div>
          {!dup.name.startsWith("a prospect") && (
            <a className="btn btn-secondary btn-sm" href={`${dup.status === "prospect" ? "/prospects" : "/clients"}/${dup.id}`}>Open {dup.name}</a>
          )}
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 16 }}>
        <div className="field">
          <span className="lbl">Listed</span>
          <label className="check" style={{ alignItems: "center" }}>
            <input type="checkbox" checked={listed} onChange={(e) => setListed(e.target.checked)} />
            <span>Listed on a stock exchange</span>
          </label>
        </div>
        <div className="field">
          <span className="lbl">Public interest entity</span>
          <label className="check" style={{ alignItems: "center" }}>
            <input type="checkbox" checked={pie} onChange={(e) => setPie(e.target.checked)} />
            <span>PIE (EQCR becomes mandatory)</span>
          </label>
        </div>
      </div>

      <div className="field">
        <label htmlFor="cisin">ISINs</label>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", minHeight: 40, border: "1px solid #CBD5E1", borderRadius: 6, padding: "4px 8px" }}>
          {isins.map((i) => (
            <span key={i.isin} className="tag" title={i.company_name}>
              {i.isin} · equity
              <button type="button" aria-label={`Remove ${i.isin}`} onClick={() => setIsins(isins.filter((x) => x.isin !== i.isin))}
                style={{ border: 0, background: "transparent", padding: 0, marginLeft: 4, cursor: "pointer", color: "inherit", display: "inline-flex" }}>
                <Icon name="x" size={12} />
              </button>
            </span>
          ))}
          <input id="cisin" type="text" placeholder="Search ISIN master…" value={q} onChange={(e) => setQ(e.target.value)} autoComplete="off"
            style={{ border: 0, outlineOffset: 0, font: "inherit", flex: 1, minWidth: 160, height: 30 }} />
        </div>
        {hits.length > 0 && (
          <div className="isin-results" role="listbox" aria-label="Matching companies">
            {hits.map((h) => (
              <button key={h.isin} type="button" role="option" aria-selected={false}
                onClick={() => { if (!isins.some((x) => x.isin === h.isin)) setIsins([...isins, h]); setQ(""); setHits([]); }}>
                <span className="mono">{h.isin}</span><span className="grow">{h.company_name}</span><span className="small muted">{h.symbol}</span>
              </button>
            ))}
          </div>
        )}
        <span className="small muted">Picked from the NSE list; never typed.</span>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 16 }}>
        <div className="field">
          <label htmlFor="cgrp">Group</label>
          <select id="cgrp" className="select" value={groupId ?? "none"} onChange={(e) => setGroupId(e.target.value)}>
            <option value="none">Not part of a group</option>
            {groups.map((g) => <option key={g.id} value={g.id}>{g.name}</option>)}
            <option value="new">New group…</option>
          </select>
          {groupId === "new" && (
            <input className="input" type="text" aria-label="New group name" placeholder="Group name, e.g. Sahyadri group" value={newGroup} onChange={(e) => setNewGroup(e.target.value)} />
          )}
        </div>
        <div className="field">
          <label htmlFor="crel">Relation in group{groupId !== "none" && <> <span className="req">*</span></>}</label>
          <select id="crel" className="select" value={relation ?? ""} onChange={(e) => setRelation(e.target.value)} disabled={groupId === "none"}>
            <option value="">Select relation</option>
            <option value="parent">Parent</option><option value="subsidiary">Subsidiary</option><option value="associate">Associate</option>
          </select>
        </div>
      </div>

      {kind === "prospect" && (
        <fieldset className="field" style={{ border: 0, padding: 0, margin: 0 }}>
          <legend className="lbl" style={{ marginBottom: 2 }}>Brought by</legend>
          <p className="small muted" style={{ marginBottom: 8 }}>
            Only these partners see the prospect&apos;s full status and can edit or convert it. Every other partner only declares independence.
          </p>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: "8px 16px" }}>
            {partners.map((pt) => (
              <label key={pt.id} className="check" style={{ alignItems: "center" }}>
                <input type="checkbox" checked={pt.id === lead || bringers.includes(pt.id)} disabled={pt.id === lead}
                  onChange={(e) => setBringers(e.target.checked ? [...bringers, pt.id] : bringers.filter((x) => x !== pt.id))} />
                <span>{pt.full_name}{pt.id === lead && (editing ? " (created it)" : " (you)")}</span>
              </label>
            ))}
          </div>
        </fieldset>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 16 }}>
        <div className="field">
          <label htmlFor="cpa">Client partner</label>
          <select id="cpa" className="select" value={partner} onChange={(e) => setPartner(e.target.value)}>
            <option value="">{kind === "prospect" ? "Me (creating partner)" : "Not assigned"}</option>
            {partners.map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
          </select>
        </div>
        {editing && kind === "client" && (
          <div className="field">
            <label htmlFor="cst">Status</label>
            <select id="cst" className="select" value={status} onChange={(e) => setStatus(e.target.value as "active" | "inactive")}>
              <option value="active">Active</option><option value="inactive">Inactive</option>
            </select>
          </div>
        )}
      </div>

      {kind === "prospect" && (
        <fieldset className="field" style={{ border: 0, padding: 0, margin: 0 }}>
          <legend className="lbl" style={{ marginBottom: 6 }}>Proposed services <span className="req">*</span></legend>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: "8px 16px" }}>
            {services.map((s) => (
              <label key={s} className="check" style={{ alignItems: "center" }}>
                <input type="checkbox" checked={svc.includes(s)} onChange={(e) => setSvc(e.target.checked ? [...svc, s] : svc.filter((x) => x !== s))} />
                <span>{s}</span>
              </label>
            ))}
          </div>
        </fieldset>
      )}

      {error && <div className="err" role="alert"><Icon name="alert" size={18} /><div className="grow" style={{ fontWeight: 600 }}>{error}</div></div>}

      <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, paddingTop: 16, borderTop: "1px solid #EEF1F5" }}>
        <a className="btn btn-secondary" href={cancelHref}>Cancel</a>
        <button className="btn btn-primary" type="submit" disabled={pending || missing || Boolean(dup)}>{pending ? "Saving…" : label}</button>
      </div>
    </form>
  );
}
