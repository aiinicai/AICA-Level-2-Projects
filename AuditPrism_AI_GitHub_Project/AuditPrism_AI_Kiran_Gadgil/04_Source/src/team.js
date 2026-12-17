/* AuditPrism AI - Team mode (SIA 130, SIA 260): roles, allocation by business cycle, encrypted work packs,
   work returns (JSON, or the JSON read straight from a saved email .eml), integrity checks, conflict review and merge.
   Work packs carry only the red flags and their supporting rows for the member's areas - never the raw files. */
"use strict";

S.team = S.team || { members: [], imports: [] };
const ROLES = ["Preparer", "Reviewer", "Approver"];
const engId = () => (S.eng.created || "") + "|" + (S.eng.entity || "");
const b64 = buf => { let s = ""; const b = new Uint8Array(buf); for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000)); return btoa(s); };
const unb64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
async function aesKey(pw, salt) { const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(pw), "PBKDF2", false, ["deriveKey"]); return crypto.subtle.deriveKey({ name: "PBKDF2", salt, iterations: 150000, hash: "SHA-256" }, base, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]); }
async function encryptJson(obj, pw) { const salt = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12)); const ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await aesKey(pw, salt), new TextEncoder().encode(JSON.stringify(obj))); return { alg: "AES-256-GCM, PBKDF2-SHA256 150000", salt: b64(salt), iv: b64(iv), data: b64(ct) }; }
async function decryptJson(enc, pw) { const pt = await crypto.subtle.decrypt({ name: "AES-GCM", iv: unb64(enc.iv) }, await aesKey(pw, unb64(enc.salt)), unb64(enc.data)); return JSON.parse(new TextDecoder().decode(pt)); }
const memberTests = m => allResults().filter(R => R.id !== "D").flatMap(R => R.tests.map(t => ({ R, t }))).filter(({ t }) => m.areas.includes(t.cycle));
const sealed = obj => { const body = JSON.stringify(obj); return { body, seal: sha256js(new TextEncoder().encode(body)) }; };

function renderTeam() {
  const v = $("#view-team"), T = S.team, mem = S.memberPack;
  if (mem) return renderMemberHome(v);
  const areas = [...CYCLES, "Compliance"];
  const prog = m => { if (!S.results || !S.results.A) return "—"; const fs = memberTests(m).flatMap(({ t }) => t.findings); const done = fs.filter(f => fstatus(f) !== "Open").length; return fs.length ? `${done} of ${fs.length} reviewed` : "no red flags"; };
  v.innerHTML = `<h2>Team</h2><div class="card" style="padding:10px 14px"><span class="note">Team member? </span><button class="btn ghost small" id="wpOpen">Open my work pack</button><input type="file" id="wpFile" accept=".json" hidden> <span class="note">Choose the WorkPack_….json file your manager sent you (usually in Downloads) and enter the password they gave you separately.</span></div>
  <p class="lead">Allocate areas to the team, issue each person an encrypted work pack, and merge their work returns. Work packs carry only the red flags and supporting rows for that person's areas, never the raw files (SIA 130, SIA 260).</p>
  <div class="card"><h3>Team members</h3>
    <table class="t"><thead><tr><th>Name</th><th>Role</th><th>Areas (business cycles)</th><th>Progress</th><th>Last return</th><th></th></tr></thead><tbody>
    ${T.members.map((m, i) => { const li = T.imports.filter(x => x.member === m.name).slice(-1)[0]; return `<tr><td><b>${esc(m.name)}</b></td><td>${m.role}</td><td class="note">${m.areas.map(esc).join(", ") || "—"}</td><td>${prog(m)}</td><td class="note">${li ? fmtTime(li.time) + (li.complete ? " · area complete" : "") : "—"}</td>
      <td style="white-space:nowrap">${m.role === "Preparer" ? `<button class="btn ghost small" data-pack="${i}" ${S.results && S.results.A ? "" : "disabled"}>Issue work pack</button>` : ""}<a href="#" class="note" data-del="${i}">Remove</a></td></tr>`; }).join("") || `<tr><td colspan="6" class="note">No team members yet.</td></tr>`}</tbody></table>
    <div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap"><input type="text" id="tmName" placeholder="Name, e.g. Article 1 – Priya" style="width:220px"><select id="tmRole">${ROLES.map(r => `<option>${r}</option>`).join("")}</select>
      ${areas.map(a => `<label class="row" style="gap:4px"><input type="checkbox" data-tmarea="${a}">${a}</label>`).join("")}<button class="btn primary small" id="tmAdd">Add member</button></div></div>
  <div class="card"><h3>Import a work return</h3><p class="note" style="margin:-6px 0 8px">Drop the work return (.json) or the saved email that carries it (.eml from Gmail "Download message" or Outlook "Save as"). The JSON attached to the email is read directly, so it is proved to be the actual attachment. You can also attach the covering email separately.</p>
    <div class="row" style="gap:8px"><button class="btn ghost small" id="wrPick">Choose work return (.json or .eml)</button><button class="btn ghost small" id="wrMail">Covering email (optional)</button><input type="file" id="wrFile" accept=".json,.eml" hidden><input type="file" id="wrMailFile" accept=".eml,.pdf,.png,.jpg,.jpeg" hidden></div>
    <div id="wrOut"></div></div>
  <div class="card"><h3>Work returns merged</h3><table class="t"><thead><tr><th>When</th><th>Member</th><th>Items</th><th>Conflicts</th><th>Covering email</th><th>Integrity</th></tr></thead><tbody>
    ${T.imports.map(x => `<tr><td>${fmtTime(x.time)}</td><td>${esc(x.member)}</td><td>${x.items}</td><td>${x.conflicts}</td><td class="note">${esc(x.mail || "—")}</td><td><span class="pill g">verified</span></td></tr>`).join("") || `<tr><td colspan="6" class="note">None yet.</td></tr>`}</tbody></table></div>`;
  $("#wpOpen").onclick = () => $("#wpFile").click(); $("#wpFile").onchange = ev => ev.target.files[0] && openPack(ev.target.files[0]);
  $("#tmAdd").onclick = () => { const name = $("#tmName").value.trim(); if (!name) return toast("Enter a name"); const m = { name, role: $("#tmRole").value, areas: [...v.querySelectorAll("[data-tmarea]")].filter(c => c.checked).map(c => c.dataset.tmarea) }; T.members.push(m); logEvent("Team member added", `${m.name} (${m.role}): ${m.areas.join(", ") || "no areas"}`); renderTeam(); };
  v.querySelectorAll("[data-del]").forEach(a => a.onclick = ev => { ev.preventDefault(); const m = T.members[+a.dataset.del]; if (!confirm(`Remove ${m.name} from the team?`)) return; T.members.splice(+a.dataset.del, 1); logEvent("Team member removed", m.name); renderTeam(); });
  v.querySelectorAll("[data-pack]").forEach(b => b.onclick = () => issuePack(T.members[+b.dataset.pack]));
  $("#wrPick").onclick = () => $("#wrFile").click(); $("#wrMail").onclick = () => $("#wrMailFile").click();
  $("#wrMailFile").onchange = async ev => { const f = ev.target.files[0]; if (!f) return; S._covering = { name: f.name, hash: await sha256(await f.arrayBuffer()) }; toast("Covering email attached: " + f.name); };
  $("#wrFile").onchange = async ev => { const f = ev.target.files[0]; if (f) await previewReturn(f); };
}
async function issuePack(m) {
  if (!(window.crypto && crypto.subtle)) return alert("This browser cannot encrypt files here. Open the app in Chrome or Edge.");
  const pw = prompt(`Password for ${m.name}'s work pack (share it separately, e.g. by phone). At least 8 characters:`); if (!pw || pw.length < 8) return toast("Work pack not issued: password of at least 8 characters needed.");
  const tests = memberTests(m), keys = new Set(tests.flatMap(({ t }) => t.findings.map(f => f.key)));
  const payload = { engagement: { ...S.eng, letter: S.eng.letter ? { name: S.eng.letter.name, hash: S.eng.letter.hash, suggest: S.eng.letter.suggest } : null }, member: m, issued: nowIso(), version: APP_VERSION,
    results: tests.reduce((o, { R, t }) => { (o[R.id] = o[R.id] || { id: R.id, ran: R.ran, thresholds: R.thresholds, tests: [] }).tests.push(t); return o; }, {}),
    status: Object.fromEntries([...keys].filter(k => S.findingStatus[k]).map(k => [k, S.findingStatus[k]])), responses: Object.fromEntries([...keys].filter(k => S.responses[k]).map(k => [k, S.responses[k]])), notes: Object.fromEntries([...keys].filter(k => S.notes[k]).map(k => [k, S.notes[k]])) };
  const pack = { type: "auditprism-workpack", engagementId: engId(), member: m.name, issued: payload.issued, items: keys.size, enc: await encryptJson(payload, pw) };
  download(`WorkPack_${m.name.replace(/[^A-Za-z0-9]+/g, "_")}_${new Date().toISOString().slice(0, 10)}.json`, new Blob([JSON.stringify(pack)], { type: "application/json" }));
  logEvent("Work pack issued", `${m.name}: ${tests.length} test(s), ${keys.size} red flag(s) in ${m.areas.join(", ")}; encrypted AES-256-GCM`);
}
function emlParts(text) {
  const hdr = n => (text.match(new RegExp("^" + n + ":\\s*(.+)$", "mi")) || [])[1] || "";
  const m = text.match(/filename\*?=(?:UTF-8'')?"?([^"\r\n;]+\.json)"?[\s\S]*?\r?\n\r?\n([A-Za-z0-9+\/=\r\n]+?)(?:\r?\n--|\r?\n\r?\n)/i);
  return { from: hdr("From"), date: hdr("Date"), subject: hdr("Subject"), attachment: m ? m[1] : "", json: m ? new TextDecoder().decode(unb64(m[2].replace(/\s+/g, ""))) : null };
}
async function previewReturn(file) {
  const out = $("#wrOut"), txt = await file.text(); let json = txt, mail = null;
  if (/\.eml$/i.test(file.name)) { const p = emlParts(txt); if (!p.json) { out.innerHTML = `<div class="warnbox">No .json work return was found attached to this email. Drop the JSON separately.</div>`; return; } json = p.json; mail = p; }
  let W; try { W = JSON.parse(json); } catch (e) { out.innerHTML = `<div class="warnbox">This is not a valid work return file.</div>`; return; }
  const checks = [], m = S.team.members.find(x => x.name === W.member), last = S.team.imports.filter(x => x.member === W.member).slice(-1)[0];
  checks.push([W.type === "auditprism-workreturn", "File is an AuditPrism work return"]);
  checks.push([W.engagementId === engId(), "Belongs to this engagement"]);
  checks.push([!!m, `Member ${W.member} is on this team`]);
  checks.push([sha256js(new TextEncoder().encode(W.body || "")) === W.seal, "Not altered since export (integrity seal)"]);
  checks.push([!last || W.exported > last.exported, "Newer than the last return from this member"]);
  if (mail) { checks.push([!m || !m.email || mail.from.toLowerCase().includes(m.email.toLowerCase()), `Sent by ${mail.from || "?"}`]); checks.push([true, `Attachment ${mail.attachment} read from the email`]); }
  const ok = checks.every(c => c[0]), data = ok ? JSON.parse(W.body) : null;
  let conflicts = [];
  if (data) conflicts = Object.entries(data.status).filter(([k, s]) => { const mine = S.findingStatus[k]; return mine && mine.time > data.packIssued && (mine.status !== s.status || mine.reason !== s.reason); }).map(([k, s]) => ({ k, mine: S.findingStatus[k], theirs: s }));
  out.innerHTML = `<div class="card" style="margin-top:10px;background:#fbfcfe">${mail ? `<div class="note">Email: <b>${esc(mail.subject)}</b> · from ${esc(mail.from)} · ${esc(mail.date)}</div>` : ""}
    ${checks.map(c => `<div>${c[0] ? "✅" : "❌"} ${esc(c[1])}</div>`).join("")}
    ${data ? `<p style="margin:8px 0">${esc(W.member)}: <b>${Object.keys(data.status).length}</b> red flag(s) with a status, ${Object.keys(data.responses || {}).length} response(s), ${Object.values(data.evidence || {}).flat().length} attachment(s).${data.complete ? ` <span class="pill g">Area marked complete</span> “${esc(data.note || "")}”` : ""}</p>
      ${conflicts.length ? `<table class="t"><thead><tr><th>Red flag</th><th>Your status (changed after the pack was issued)</th><th>${esc(W.member)}'s status</th><th>Keep</th></tr></thead><tbody>${conflicts.map((c, i) => `<tr><td class="note">${esc(c.k)}</td><td>${esc(c.mine.status)}<div class="note">${esc(c.mine.reason || "")}</div></td><td>${esc(c.theirs.status)}<div class="note">${esc(c.theirs.reason || "")}</div></td><td><select data-cf="${i}"><option value="theirs">${esc(W.member)}'s</option><option value="mine">Mine</option></select></td></tr>`).join("")}</tbody></table>` : `<div class="note">No conflicts with your own changes.</div>`}
      <div class="row" style="margin-top:8px"><span class="spacer"></span><button class="btn primary small" id="wrMerge">Merge</button></div>` : `<div class="warnbox" style="margin-top:8px">The work return cannot be merged until every check passes.</div>`}</div>`;
  if (data) $("#wrMerge").onclick = () => {
    const keepMine = new Set(conflicts.filter((c, i) => (out.querySelector(`[data-cf="${i}"]`) || {}).value === "mine").map(c => c.k)); let n = 0;
    Object.entries(data.status).forEach(([k, s]) => { if (keepMine.has(k)) return; S.findingStatus[k] = { ...s, by: s.by || W.member }; n++; });
    Object.assign(S.responses, data.responses || {}); Object.assign(S.notes, data.notes || {});
    (data.obs || []).forEach(o => { if (S.obs.some(x => x.id === o.id && x.time === o.time)) return; const st = data.status["obs:" + o.id]; o = { ...o }; if (S.obs.some(x => x.id === o.id)) o.id = "O" + (S.obs.reduce((m, x) => Math.max(m, +String(x.id).slice(1) || 0), 0) + 1); S.obs.push(o); S.findingStatus["obs:" + o.id] = st || { status: FSTATUS.internal[1], reason: "Auditor's own observation", by: o.by, time: o.time }; n++; });
    Object.entries(data.evidence || {}).forEach(([k, l]) => { S.evidence[k] = [...(S.evidence[k] || []).filter(a => !l.some(b => b.hash === a.hash)), ...l]; });
    const rec = { member: W.member, time: nowIso(), exported: W.exported, items: n, conflicts: conflicts.length, complete: !!data.complete, mail: mail ? `${mail.from} – ${mail.subject}` : S._covering ? `${S._covering.name} (SHA-256 ${S._covering.hash.slice(0, 12)})` : "", seal: W.seal };
    S.team.imports.push(rec); S._covering = null; if (S.results) buildReportD();
    logEvent("Work return merged", `${W.member}: ${n} item(s), ${conflicts.length} conflict(s), seal ${W.seal.slice(0, 16)}${rec.mail ? "; email " + rec.mail : ""}`); toast(`Merged ${n} item(s) from ${W.member}`); renderTeam();
  };
}
// ---------------------------------------------------------------- member side
async function openPack(file) {
  const P = JSON.parse(await file.text()); if (P.type !== "auditprism-workpack") return alert("This is not an AuditPrism work pack.");
  const pw = prompt(`Password for ${P.member}'s work pack:`); if (!pw) return;
  let d; try { d = await decryptJson(P.enc, pw); } catch (e) { return alert("Wrong password, or the work pack has been altered."); }
  S.memberPack = { engagementId: P.engagementId, member: P.member, issued: P.issued, file: file.name };
  S.eng = d.engagement; S.results = d.results; S.results.prepVersion = S.prepVersion; S.findingStatus = d.status || {}; S.responses = d.responses || {}; S.evidence = {}; S.notes = d.notes || {}; S.obs = [];
  S.eng.preparedBy = P.member; buildReportD(); logEvent("Work pack opened", `${P.member}; issued ${fmtTime(P.issued)}; ${P.items} red flag(s)`); updateHeader(); show("team");
}
function renderMemberHome(v) {
  const M = S.memberPack, fs = allResults().filter(R => R.id !== "D").flatMap(R => R.tests).flatMap(t => t.findings), done = fs.filter(f => fstatus(f) !== "Open").length;
  v.innerHTML = `<h2>My work pack</h2><p class="lead">${esc(M.member)} · ${esc(S.eng.entity)} · issued ${fmtTime(M.issued)}. Review each red flag on the Tests & reports page: set its status with a reason, add notes and attach evidence. Then export your work return and send it to your manager.</p>
    <div class="stats"><div class="stat"><div class="n">${done} / ${fs.length}</div><div class="l">Red flags reviewed</div></div></div>
    <div class="card"><h3>Send my work back</h3><label class="row" style="gap:6px"><input type="checkbox" id="wrDone" ${done === fs.length ? "" : "disabled"}> Mark my area complete ${done === fs.length ? "" : "(review every red flag first)"}</label>
      <textarea id="wrNote" placeholder="Completion note, e.g. P2P completed; 2 items need management explanation" style="margin-top:6px"></textarea>
      <div class="row" style="margin-top:8px"><button class="btn ghost small" data-view-go="tests">Open my red flags</button><span class="spacer"></span><button class="btn primary small" id="wrExport">Export work return (.json)</button></div></div>`;
  v.querySelector("[data-view-go]").onclick = () => show("tests");
  $("#wrExport").onclick = () => {
    const keys = new Set(fs.map(f => f.key)), body = { member: M.member, packIssued: M.issued, complete: $("#wrDone").checked, note: $("#wrNote").value,
      status: Object.fromEntries(Object.entries(S.findingStatus).filter(([k]) => keys.has(k))), responses: Object.fromEntries(Object.entries(S.responses).filter(([k]) => keys.has(k))), evidence: Object.fromEntries(Object.entries(S.evidence).filter(([k]) => keys.has(k))), notes: Object.fromEntries(Object.entries(S.notes).filter(([k]) => keys.has(k))), obs: S.obs };
    const { body: b, seal } = sealed(body), W = { type: "auditprism-workreturn", engagementId: M.engagementId, member: M.member, exported: nowIso(), body: b, seal };
    const area = (S.team.members[0] || {}).areas || []; download(`WorkReturn_${M.member.replace(/[^A-Za-z0-9]+/g, "_")}_${new Date().toISOString().slice(0, 10)}.json`, new Blob([JSON.stringify(W)], { type: "application/json" }));
    logEvent("Work return exported", `${Object.keys(body.status).length} item(s)${body.complete ? "; area complete" : ""}; seal ${seal.slice(0, 16)}`);
  };
}
