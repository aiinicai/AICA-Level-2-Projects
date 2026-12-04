/* =====================================================================
   ABV & Co. Employee Attendance Portal — v5 documents
   Appointment letters, annual salary statements, employee "My documents".
   Requires Supabase migration 008. Loaded after app.js (uses its helpers).
   ===================================================================== */
'use strict';
window.ABVDocs = (function () {
  const FIRM = 'Anand Behl Verma &amp; Co.';
  const SIGNATORY = 'FCA Abhishek Verma';
  const SIGN_TITLE = 'Managing Partner';

  /* ---------- financial-year helpers ---------- */
  const fyStart = iso => { const [y, m] = iso.split('-').map(Number); return m >= 4 ? y : y - 1; };
  const fyLabel = y => `${y}-${String((y + 1) % 100).padStart(2, '0')}`;
  const fyMonths = y => Array.from({ length: 12 }, (_, i) => { const mm = ((i + 3) % 12) + 1, yy = i < 9 ? y : y + 1; return `${yy}-${String(mm).padStart(2, '0')}`; });
  const longDate = d => d ? new Date(d + 'T12:00:00Z').toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }) : '';
  const fyOptions = (years, sel) => years.map(y => `<option value="${y}"${y === sel ? ' selected' : ''}>FY ${fyLabel(y)}</option>`).join('');

  /* =================== Appointment letter =================== */
  let letters = [];

  /* Firm letterhead (A4). Header, footer and corner design repeat on every printed page. */
  const LOGO_URL = () => new URL('ca-logo.png', location.href).href; // add your own logo file as portal/ca-logo.png
  const LH_CSS = `@page{size:A4;margin:0}
body{margin:0!important;background:#e8ecf1}
.lh{font-family:Arial,Helvetica,sans-serif;color:#1c1c1c;font-size:10.1pt;line-height:1.42;width:210mm;min-height:297mm;margin:14px auto;background:#fff;position:relative;overflow:hidden;box-shadow:0 2px 14px #0003;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.lh .tr,.lh .bl{position:absolute;overflow:hidden;pointer-events:none}
.lh .tr{top:0;right:0;width:64mm;height:50mm}
.lh .bl{bottom:0;left:0;width:70mm;height:38mm}
.lh .dc{position:absolute;border-radius:50%}
.lh .c1{left:12mm;top:-34mm;width:66mm;height:66mm;background:#4dbabd}
.lh .c2{left:42mm;top:-8mm;width:56mm;height:56mm;background:#0a879e}
.lh .c3{left:20mm;top:6mm;width:14mm;height:14mm;background:#dcd92a}
.lh .c4{left:-30mm;top:10mm;width:58mm;height:58mm;background:#0a879e}
.lh .c5{left:-8mm;top:20mm;width:64mm;height:56mm;background:#4dbabd}
.lh .c6{left:27mm;top:18mm;width:11mm;height:11mm;background:#22dde8}
.lh .bar{position:absolute;right:0;bottom:0;width:6mm;height:26mm;background:#0a879e;border-radius:0}
.lh .brand{position:absolute;left:12mm;top:11mm;display:flex;align-items:center;gap:4mm}
.lh .brand img{height:17mm;width:auto}
.lh .bn{font-family:'Arial Narrow','Roboto Condensed',Arial,sans-serif;font-stretch:condensed;font-weight:700;color:#0b6f87;font-size:25pt;line-height:1;letter-spacing:.2px}
.lh .bs{display:inline-block;margin-top:2mm;padding-top:1.2mm;border-top:1px solid #333;font-family:'Arial Narrow',Arial,sans-serif;font-stretch:condensed;font-weight:700;font-size:12.5pt;color:#222;letter-spacing:.3px}
.lh .foot{position:absolute;right:12mm;bottom:7mm;text-align:right;font-size:8.8pt;line-height:1.55;color:#222}
.lh .foot b{font-family:'Arial Narrow',Arial,sans-serif;font-stretch:condensed}
.lh table.lt{width:100%;border-collapse:collapse;font-size:inherit}
.lh table.lt td,.lh table.lt tfoot td,.lh table.lt thead td{border:0;padding:0;text-align:left;white-space:normal;font-size:inherit;background:none;font-weight:inherit}
.lh .bd{padding:0 20mm 0 20mm}
.lh .meta{display:flex;justify-content:space-between;font-size:10.2pt;margin:0 0 5mm}
.lh .conf{font-weight:700;text-decoration:underline;font-size:9.8pt;letter-spacing:.4px;margin:0 0 3mm}
.lh p{margin:0 0 2.4mm;text-align:justify}
.lh .subj{font-weight:700;margin:4mm 0}
.lh .subj u{text-underline-offset:2px}
.lh ol{margin:0 0 3mm;padding-left:6mm}
.lh ol>li{margin:0 0 1.8mm;text-align:justify;padding-left:1.5mm}
.lh ol>li b.h{display:block;margin-bottom:.6mm}
.lh .keep{break-inside:avoid;page-break-inside:avoid}
.lh .sigblk{margin-top:4mm}
.lh .acc{margin-top:5mm;border:1px solid #9bb7c4;border-radius:2mm;padding:4mm 5mm}
.lh .acc h4{margin:0 0 2mm;text-align:center;letter-spacing:1px;font-size:10.6pt}
.lh .enote{margin-top:1mm;font-size:8.6pt;color:#555;font-style:italic}.lh .lsg{display:flex;justify-content:space-between;gap:6mm;margin-top:9mm}
.lh .lsg div{flex:1;border-top:1px solid #333;padding-top:1.2mm;text-align:center;font-size:9.4pt}
@media print{html,body{background:#fff!important}.lh{margin:0;box-shadow:none;overflow:visible;min-height:0}.lh .tr,.lh .bl,.lh .bar,.lh .brand,.lh .foot{position:fixed}}`;
  function letterhead(inner) {
    return `<style>${LH_CSS}</style><div class="lh">
      <div class="tr"><div class="dc c1"></div><div class="dc c2"></div><div class="dc c3"></div></div><div class="bl"><div class="dc c4"></div><div class="dc c5"></div><div class="dc c6"></div></div><div class="bar"></div>
      <div class="brand"><img src="${LOGO_URL()}" alt="CA India"><div><div class="bn">ANAND BEHL VERMA &amp; CO.</div><div class="bs">CHARTERED ACCOUNTANTS</div></div></div>
      <div class="foot"><b>Reg. Office Address :</b> G-346, Nehru Colony, Dehradun, Uttarakhand 248001 (INDIA)<br><b>E-mail :</b> caabv.info@gmail.com<br><b>Mob. :</b> +91-89099 88339, 99970 03097</div>
      <table class="lt"><thead><tr><td><div style="height:37mm"></div></td></tr></thead><tfoot><tr><td><div style="height:28mm"></div></td></tr></tfoot>
      <tbody><tr><td><div class="bd">${inner}</div></td></tr></tbody></table></div>`;
  }

  function letterHtml(d) {
    const gross = Number(d.gross) || 0;
    const joined = d.joining && d.joining <= d.letter_date;
    const extra = String(d.extra || '').split(/\n+/).map(x => x.trim()).filter(Boolean);
    const probation = Number(d.probation) || 0;
    const nm = esc(d.name), des = esc(d.designation);
    const terms = [
      ['Commencement of employment', joined ? `Your appointment as <b>${des}</b> is effective from <b>${longDate(d.joining)}</b>, being the date on which you joined the firm.` : `Your appointment as <b>${des}</b> shall commence from <b>${longDate(d.joining)}</b>, on which date you are requested to report for duty.`],
      ['Place of posting', `You shall be posted at <b>${esc(d.posting)}</b>. Depending upon professional assignments, you may be required to work at the firm's office, at client premises or at audit locations, including outstation official duty, as directed by the firm from time to time.`],
      ['Remuneration', `You shall be paid a consolidated monthly gross salary of <b>${inr(gross)}/-</b> (Rupees ${amountInWords(gross)} only). Salary for each month shall be paid on or before the 7th day of the following month by ${esc(String(d.mode || 'bank transfer').toLowerCase())}. Salary shall be computed on the basis of the attendance recorded in the firm's attendance portal; one day's pay shall be the monthly gross salary divided by 26. Statutory deductions (PF, ESI and income-tax TDS) shall be made as and when applicable under law. Your remuneration is strictly confidential and shall not be discussed with others.`],
      probation ? ['Probation', `You shall be on probation for a period of <b>${probation} (${amountInWords(probation)}) months</b> from the date of joining. On satisfactory completion, your services shall be confirmed in writing. The firm may, at its discretion, extend the period of probation. Unless confirmed in writing, you shall be deemed to continue on probation.`] : ['Confirmation', 'Your appointment is confirmed from the date of joining.'],
      ['Working hours and attendance', `The office hours are <b>${esc(d.hours)}</b>, with a break of 30 minutes. Sunday is the weekly off; work on a Sunday is permitted only with the prior approval of the firm and shall be paid at 1.5 times the per-day rate. You shall mark your attendance every working day through the firm's attendance portal by GPS check-in and check-out. Late arrival shall be recorded. A day on official duty shall be treated as paid only if you check in from the place of duty.`],
      ['Leave and holidays', 'Leave shall be applied for through the attendance portal in advance and availed only after approval. At present, leave is without pay and shall be deducted at the per-day rate; half-day leave requires a minimum of 4 hours of work. Unauthorised absence shall be deducted at one day\'s pay for each day of absence. Holidays notified by the firm shall be paid holidays.'],
      ['Confidentiality and professional conduct', 'All information relating to the firm and its clients, including their accounts, records, documents and affairs, is strictly confidential. You shall not disclose, copy, retain or remove any such information, either during or after your employment, except as required in the course of your duties. You shall observe the Code of Ethics of the Institute of Chartered Accountants of India, as applicable to the staff of a firm of Chartered Accountants.'],
      ['Exclusive service', 'During your employment you shall devote your full working time to the work of the firm and shall not undertake any other employment, business or professional assignment, whether paid or unpaid, without the prior written permission of the firm.'],
      ['Property of the firm', 'All documents, working papers, data, equipment and identity cards entrusted to you shall remain the property of the firm and shall be returned in good condition on or before your last working day.'],
      ['Termination of employment', `Either party may terminate this employment by giving <b>${esc(d.notice)}</b>'s notice in writing, or salary in lieu of the notice period. The firm may terminate your services without notice in the event of misconduct, dishonesty, breach of confidentiality, or prolonged unauthorised absence.`],
      ...extra.map((x, k) => [extra.length > 1 ? `Additional term ${k + 1}` : 'Additional term', esc(x)]),
      ['General', 'You shall be governed by the rules, policies and instructions of the firm as notified and amended from time to time, including the staff notice on the attendance portal. Any change in your residential address or contact details shall be intimated to the firm in writing.']
    ];
    const inner = `
      <div class="meta"><span>Ref. No.: <b>${esc(d.ref)}</b></span><span>Date: <b>${longDate(d.letter_date)}</b></span></div>
      <div class="conf">STRICTLY PRIVATE &amp; CONFIDENTIAL</div>
      <p style="text-align:left">To,<br><b>${nm}</b>${d.employee_code ? `<br>Employee ID: ${esc(d.employee_code)}` : ''}${d.address ? '<br>' + esc(d.address).replace(/\n/g, '<br>') : ''}</p>
      <div class="subj">Subject: <u>Letter of Appointment as ${des}</u></div>
      <p>Dear ${nm},</p>
      <p>We are pleased to appoint you as <b>${des}</b> in <b>M/s Anand Behl Verma &amp; Co., Chartered Accountants</b>, on the following terms and conditions:</p>
      <ol>${terms.map(([h, t]) => `<li class="keep"><b class="h">${h}</b>${t}</li>`).join('')}</ol>
      <p>This letter is being sent to you by email from the firm's official email address. Kindly confirm your acceptance of the above terms and conditions by replying to that email, as set out below.</p>
      <p>We welcome you to the firm and look forward to a long and mutually rewarding association.</p>
      <div class="sigblk keep">Yours faithfully,<br>For <b>Anand Behl Verma &amp; Co.</b><br>Chartered Accountants<br><br><b>${SIGNATORY}</b><br>${SIGN_TITLE}<div class="enote">(Electronically issued from the official email address of the firm; no physical signature is required.)</div></div>
        <div class="acc keep"><h4>ACCEPTANCE BY EMAIL</h4><p style="margin:0 0 2mm">Please reply to the email by which this letter is sent to you, with the following statement:</p>
        <p style="margin:0 0 2mm;font-style:italic;text-align:left">"I, ${nm}, have read and understood the terms and conditions of my appointment as ${des} (Ref. No. ${esc(d.ref)}) and I hereby accept the same."</p>
        <p style="margin:0">Your email reply shall be treated as your acceptance of this appointment.</p></div>`;
    return letterhead(inner);
  }

  function nextRef(letterDate) {
    const fy = fyLabel(fyStart(letterDate || todayIST()));
    const used = letters.map(l => l.ref_no).filter(r => r.startsWith(`ABV/HR/${fy}/`)).map(r => parseInt(r.split('/').pop(), 10) || 0);
    return `ABV/HR/${fy}/${String((used.length ? Math.max(...used) : 0) + 1).padStart(3, '0')}`;
  }
  function formData() {
    const e = emps.find(x => x.id === $('alEmp').value);
    return { employee_id: e?.id, name: e?.full_name || '', employee_code: e?.employee_code || '', letter_date: $('alDate').value, ref: $('alRef').value.trim(),
      designation: $('alDesig').value.trim(), joining: $('alJoin').value, gross: $('alGross').value, mode: $('alMode').value, posting: $('alPost').value.trim(),
      probation: $('alProb').value, notice: $('alNotice').value.trim(), hours: $('alHours').value.trim(), address: $('alAddr').value.trim(), extra: $('alExtra').value };
  }
  function checkForm(d) {
    const miss = [['employee_id', 'employee'], ['letter_date', 'letter date'], ['ref', 'reference no.'], ['designation', 'designation'], ['joining', 'date of joining'], ['posting', 'place of posting'], ['notice', 'notice period'], ['hours', 'office hours']].filter(([k]) => !d[k]).map(([, l]) => l);
    if (d.gross === '' || Number(d.gross) <= 0) miss.push('monthly gross salary');
    return miss.length ? 'Please fill in: ' + miss.join(', ') + '.' : '';
  }
  function fillFromEmployee() {
    const e = emps.find(x => x.id === $('alEmp').value); if (!e) return;
    const s = latestSalary(e.id) || {};
    $('alDesig').value = e.designation ? e.designation.replace(/\b\w+/g, w => w[0].toUpperCase() + w.slice(1).toLowerCase()) : '';
    $('alJoin').value = e.date_of_joining || '';
    $('alGross').value = s.monthly_gross ?? '';
    $('alMode').value = s.payment_mode || 'Bank transfer';
    $('alPost').value = projectName(e.project_id) !== '—' ? projectName(e.project_id) : 'Dehradun';
    const prev = letters.filter(l => l.employee_id === e.id && !l.withdrawn);
    msg('alMsg', prev.length ? `Note: ${e.full_name} already has letter ${prev.map(l => l.ref_no).join(', ')}. Issuing again creates an additional letter (withdraw the old one if it is replaced).` : (s.monthly_gross == null ? 'No salary is set for this employee in the Salary tab — enter the gross salary here.' : ''), prev.length || s.monthly_gross == null ? 'warn' : 'muted');
  }
  function renderLetterForm() {
    const staff = emps.filter(e => e.role !== 'admin' && e.approval_status === 'approved').sort((a, b) => a.full_name.localeCompare(b.full_name));
    const cur = $('alEmp').value;
    $('alEmp').innerHTML = '<option value="">— choose employee —</option>' + staff.map(e => `<option value="${e.id}"${e.id === cur ? ' selected' : ''}>${esc(e.full_name)}${e.employee_code ? ' (' + esc(e.employee_code) + ')' : ''}</option>`).join('');
    if (!$('alDate').value) $('alDate').value = todayIST();
    if (!$('alRef').value || /^ABV\/HR\//.test($('alRef').value)) $('alRef').value = nextRef($('alDate').value);
  }
  function renderLetters() {
    $('alRows').innerHTML = letters.map(l => { const e = emps.find(x => x.id === l.employee_id);
      return `<tr><td>${esc(l.ref_no)}</td><td>${esc(e?.full_name || l.details?.name || '')}</td><td>${dateFmt(l.letter_date)}</td><td>${istStamp(l.issued_at)}</td>
        <td>${l.withdrawn ? `<span class="pill pill-bad">Withdrawn</span><br><small class="muted">${esc(l.withdraw_reason || '')}</small>` : '<span class="pill pill-ok">Issued</span>'}</td>
        <td><div class="actions"><button class="secondary" onclick="ABVDocs.viewLetter('${l.id}')">View / print</button>${l.withdrawn ? '' : `<button onclick="ABVDocs.emailLetter('${l.id}')">Email to employee</button>`}${l.withdrawn ? '' : `<button class="danger" onclick="ABVDocs.withdrawLetter('${l.id}')">Withdraw</button>`}</div></td></tr>`; }).join('')
      || '<tr><td colspan="6" class="muted">No letters issued yet.</td></tr>';
  }
  async function loadLetters() {
    const { data, error } = await sb.from('appointment_letters').select('id,employee_id,ref_no,letter_date,details,issued_at,withdrawn,withdraw_reason').order('issued_at', { ascending: false });
    if (error) { msg('alMsg', /appointment_letters/.test(error.message) ? 'Appointment letters need database Migration 008.' : error.message, 'bad'); letters = []; }
    else letters = data || [];
    renderLetterForm(); renderLetters();
  }
  $('alEmp').onchange = () => { fillFromEmployee(); };
  $('alDate').onchange = () => { if (/^ABV\/HR\//.test($('alRef').value)) $('alRef').value = nextRef($('alDate').value); };
  $('alPreview').onclick = () => { const d = formData(), bad = checkForm(d); if (bad) { msg('alMsg', bad, 'bad'); return; } openPrint(letterHtml(d), `Appointment letter — ${d.name}`, true); };
  $('alIssue').onclick = async () => {
    const d = formData(), bad = checkForm(d); if (bad) { msg('alMsg', bad, 'bad'); return; }
    if (!confirm(`Issue appointment letter ${d.ref} to ${d.name}?\n\nDesignation: ${d.designation}\nSalary: ${inr(d.gross)} per month\nJoining: ${dateFmt(d.joining)}\n\nThe letter is saved exactly as shown in Preview and ${d.name} will be able to see it in the portal.`)) return;
    const html = letterHtml(d);
    $('alIssue').disabled = true;
    const { error } = await sb.rpc('issue_appointment_letter', { p_employee: d.employee_id, p_ref: d.ref, p_letter_date: d.letter_date, p_details: d, p_html: html });
    $('alIssue').disabled = false;
    if (error) { msg('alMsg', error.message, 'bad'); return; }
    msg('alMsg', `Letter ${d.ref} issued to ${d.name}. Save it as PDF from the print window, then use "Email to employee" below to send it. The employee accepts by replying to that email.`, 'ok');
    $('alRef').value = ''; await loadLetters(); openPrint(html, `Appointment letter — ${d.name}`, true);
  };
  async function viewLetter(id) {
    const { data, error } = await sb.from('appointment_letters').select('ref_no,letter_html,details,withdrawn').eq('id', id).maybeSingle();
    if (error || !data) { alert((error && error.message) || 'Letter not found.'); return; }
    const mark = data.withdrawn ? '<p class="prov" style="text-align:center;font-size:16px">WITHDRAWN — NOT VALID</p>' : '';
    openPrint(mark + data.letter_html, `Appointment letter ${data.ref_no}`, true);
  }
  function emailLetter(id) {
    const l = letters.find(x => x.id === id); if (!l) return;
    const e = emps.find(x => x.id === l.employee_id), d = l.details || {};
    if (!e?.email) { msg('alMsg', `No email address is recorded for ${e?.full_name || 'this employee'}.`, 'bad'); return; }
    const first = String(e.full_name).trim();
    const subject = `Letter of Appointment – ${d.designation || e.designation || ''} – Ref. ${l.ref_no}`;
    const body = `Dear ${first},\n\nPlease find attached your Letter of Appointment (Ref. No. ${l.ref_no} dated ${longDate(l.letter_date)}) as ${d.designation || e.designation || ''} with M/s Anand Behl Verma & Co., Chartered Accountants.\n\nThe letter is also available in the ABV attendance portal under My workspace > Appointment Letter.\n\nKindly confirm your acceptance by replying to this email with the following statement:\n\n"I, ${first}, have read and understood the terms and conditions of my appointment as ${d.designation || e.designation || ''} (Ref. No. ${l.ref_no}) and I hereby accept the same."\n\nYour reply to this email will be treated as your acceptance; no physical signature is required.\n\nWe welcome you to the firm.\n\nRegards,\n${SIGNATORY.replace('FCA ', 'CA ')}\n${SIGN_TITLE}\nAnand Behl Verma & Co., Chartered Accountants\nG-346, Nehru Colony, Dehradun, Uttarakhand 248001 (INDIA)\nE-mail: caabv.info@gmail.com | Mob.: +91-89099 88339, 99970 03097`;
    const url = 'https://mail.google.com/mail/?view=cm&fs=1&to=' + encodeURIComponent(e.email) + '&su=' + encodeURIComponent(subject) + '&body=' + encodeURIComponent(body);
    window.open(url, '_blank', 'noopener');
    msg('alMsg', `Gmail opened with the email to ${e.full_name} (${e.email}). To attach the letter: click "View / print" → choose "Save as PDF" → attach that PDF in Gmail, then press Send.`, 'ok');
  }
  async function withdrawLetter(id) {
    const l = letters.find(x => x.id === id); if (!l) return;
    const reason = prompt(`Withdraw letter ${l.ref_no}? The employee will no longer see it.\n\nReason (kept in the audit log):`);
    if (reason === null) return; if (!reason.trim()) { alert('A reason is required.'); return; }
    const { error } = await sb.rpc('withdraw_appointment_letter', { p_id: id, p_reason: reason.trim() });
    if (error) { msg('alMsg', error.message, 'bad'); return; }
    msg('alMsg', `Letter ${l.ref_no} withdrawn.`, 'ok'); await loadLetters();
  }

  /* =================== Annual salary statement =================== */
  function annualTable(rowsByMonth) {
    const t = { workingDays: 0, paidDays: 0, lopDays: 0, late: 0, ot: 0, gross: 0, otAdd: 0, ded1: 0, earned: 0, ded: 0, net: 0 };
    const body = rowsByMonth.map(({ month, r, status }) => {
      const paidDays = r.present + r.duty + r.holidays + (r.half || 0) * 0.5, otAdd = r.otPay + r.additions + r.allowances, ded1 = r.lossOfPay + r.lateDeduction;
      Object.entries({ workingDays: r.workingDays, paidDays, lopDays: r.lopDays, late: r.lateMinutesTotal, ot: r.otDays, gross: r.gross, otAdd, ded1, earned: r.grossEarned, ded: r.totalDeductions, net: r.net }).forEach(([k, v]) => { t[k] += Number(v) || 0; });
      return `<tr><td>${monthLabel(month)}</td><td>${r.workingDays}</td><td>${+paidDays.toFixed(1)}</td><td>${+(r.leave + 0.5 * (r.half || 0)).toFixed(1) || '—'}</td><td>${r.absent}</td><td>${minsText(r.lateMinutesTotal)}</td><td>${r.otDays || '—'}</td><td>${r.lopDays || '—'}</td><td>${inr(r.gross)}</td><td>${otAdd ? inr(otAdd) : '—'}</td><td>${ded1 ? '−' + inr(ded1) : '—'}</td><td>${inr(r.grossEarned)}</td><td>${r.totalDeductions ? inr(r.totalDeductions) : '—'}</td><td><b>${inr(r.net)}</b></td><td style="text-align:left">${status}</td></tr>`;
    }).join('');
    const foot = `<tr><td>TOTAL</td><td>${t.workingDays}</td><td>${+t.paidDays.toFixed(1)}</td><td></td><td></td><td>${minsText(t.late)}</td><td>${t.ot || '—'}</td><td>${+t.lopDays.toFixed(2) || '—'}</td><td>${inr(t.gross)}</td><td>${inr(t.otAdd)}</td><td>${t.ded1 ? '−' + inr(t.ded1) : '—'}</td><td>${inr(t.earned)}</td><td>${inr(t.ded)}</td><td>${inr(t.net)}</td><td></td></tr>`;
    return { html: `<table class="annual"><thead><tr><th>Month</th><th>Working days</th><th>Paid days</th><th>Leave</th><th>Absent</th><th>Late time</th><th>Sun OT</th><th>LOP days</th><th>Monthly gross</th><th>OT &amp; additions</th><th>LOP / late ded.</th><th>Gross earned</th><th>Deductions</th><th>Net pay</th><th>Status</th></tr></thead><tbody>${body}</tbody><tfoot>${foot}</tfoot></table>`, totals: t };
  }
  function annualHtml(emp, fy, rowsByMonth, note) {
    const kv = rows => `<table class="kv">${rows.map(([k, v]) => `<tr><td>${k}</td><td>${v}</td></tr>`).join('')}</table>`;
    const { html, totals } = annualTable(rowsByMonth);
    const last = rowsByMonth[rowsByMonth.length - 1]?.r;
    return `<div class="slip" style="max-width:none">${firmHead(`Annual Salary Statement — FY ${fyLabel(fy)} (April ${fy} – March ${fy + 1})`, `Prepared on ${new Date().toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata' })}`)}
      <div class="grid2"><div>${kv([['Employee', `<b>${esc(emp.full_name)}</b>`], ['Designation', esc(emp.designation || '—')], ['Employee ID', esc(emp.employee_code || '—')]])}</div>
      <div>${kv([['Project', esc(last?.projectName || projectName(emp.project_id))], ['Date of joining', emp.date_of_joining ? dateFmt(emp.date_of_joining) : '—'], ['Months in statement', rowsByMonth.length]])}</div></div>
      <div style="margin-top:10px">${html}</div>
      <div class="net">Total net salary for FY ${fyLabel(fy)}: ${inr(totals.net)} &nbsp;·&nbsp; Rupees ${amountInWords(totals.net)} only</div>
      <div class="note">${note}</div>
      <div class="note" style="text-align:center;font-style:italic">This is a computer-generated statement and does not require a signature.</div></div>`;
  }
  const NOTE_ADMIN = 'Status "Paid" = month locked after payment (figures frozen as paid). "Not final" = month not yet locked; figures are calculated from current attendance and may change. Months before the salary start date are not shown.';
  const NOTE_EMP = 'Includes only months whose salary has been paid and finalised by the firm. Months before the salary start date are not shown.';

  // Admin: payroll results month by month for a financial year (locked snapshots where available)
  async function adminYear(fy) {
    if (!pay.ready) { await loadPayrollBase(); if (!pay.ready) throw new Error('Payroll is not set up.'); }
    const thisMonth = todayIST().slice(0, 7);
    const months = fyMonths(fy).filter(m => m <= thisMonth);
    if (!months.length) return [];
    const start = months[0] + '-01', end = ABVPayroll.monthBounds(months[months.length - 1]).end;
    const att = []; for (let from = 0; ; from += 1000) {
      const { data, error } = await sb.from('attendance').select('employee_id,work_date,check_in_at,status,late_minutes,is_overtime,net_work_minutes').gte('work_date', start).lte('work_date', end).order('work_date').range(from, from + 999);
      if (error) throw error; att.push(...(data || [])); if (!data || data.length < 1000) break;
    }
    const [lk, ad] = await Promise.all([
      sb.from('payroll_locks').select('pay_month,locked_at,snapshot').gte('pay_month', start).lte('pay_month', end),
      sb.from('payroll_adjustments').select('*').gte('pay_month', start).lte('pay_month', end)
    ]);
    if (lk.error || ad.error) throw (lk.error || ad.error);
    const today = todayIST();
    return months.map(m => {
      const lock = (lk.data || []).find(l => l.pay_month === m + '-01');
      if (lock) return { month: m, result: lock.snapshot.result, locked: true, lockedAt: lock.locked_at };
      const R = ABVPayroll.computePayroll({ month: m, today, employees: emps, salaries: pay.salaries, settings: pay.settings, holidays: pay.holidays, attendance: att, adjustments: (ad.data || []).filter(a => a.pay_month === m + '-01') });
      R.rows.forEach(r => { r.projectName = projectName(r.employee.project_id); }); R.settings = Object.assign({}, pay.settings);
      return { month: m, result: R, locked: false };
    }).filter(x => x.result.rows.length);
  }
  function perEmployee(year, empId) {
    return year.map(y => { const r = y.result.rows.find(x => x.employee.id === empId); return r ? { month: y.month, r, status: y.locked ? 'Paid' : (y.result.provisional ? 'Not final (month running)' : 'Not final (not locked)'), y } : null; }).filter(Boolean);
  }
  function renderAnnualControls() {
    const cur = fyStart(todayIST()), years = []; for (let y = cur; y >= 2026; y--) years.push(y);
    const sel = Number($('anFy').value) || cur;
    $('anFy').innerHTML = fyOptions(years, sel);
    const cur2 = $('anEmp').value;
    $('anEmp').innerHTML = '<option value="">All employees (one page each)</option>' + emps.filter(e => e.role !== 'admin').sort((a, b) => a.full_name.localeCompare(b.full_name)).map(e => `<option value="${e.id}"${e.id === cur2 ? ' selected' : ''}>${esc(e.full_name)}</option>`).join('');
  }
  async function runAnnual(kind) {
    const fy = Number($('anFy').value), only = $('anEmp').value;
    msg('anMsg', `Preparing FY ${fyLabel(fy)}…`);
    let year; try { year = await adminYear(fy); } catch (e) { msg('anMsg', e.message || String(e), 'bad'); return; }
    if (!year.length) { msg('anMsg', `No salary months in FY ${fyLabel(fy)} yet (salary is calculated from December 2026).`, 'warn'); return; }
    const people = emps.filter(e => e.role !== 'admin' && (!only || e.id === only)).sort((a, b) => a.full_name.localeCompare(b.full_name)).map(e => ({ e, rows: perEmployee(year, e.id) })).filter(p => p.rows.length);
    if (!people.length) { msg('anMsg', 'No salary months for the selected employee in this year.', 'warn'); return; }
    const notFinal = year.filter(y => !y.locked).map(y => monthLabel(y.month));
    if (kind === 'print') openPrint(people.map(p => annualHtml(p.e, fy, p.rows, NOTE_ADMIN)).join(''), `ABV Annual Salary Statement FY ${fyLabel(fy)}`);
    else if (kind === 'slips') openPrint(people.flatMap(p => p.rows.map(x => slipHtml(x.r, x.month, { settings: x.y.result.settings, provisional: !x.y.locked && x.y.result.provisional, lockedAt: x.y.lockedAt }))).join(''), `ABV Payslips FY ${fyLabel(fy)}`, true);
    else csvDownload([[`Annual salary statement — FY ${fyLabel(fy)}`], ['Employee', 'Employee ID', 'Month', 'Status', 'Working days', 'Present', 'Official duty', 'Paid holidays', 'Half days', 'Leave', 'Absent', 'Late minutes', 'Sunday OT days', 'LOP days', 'Monthly gross', 'Loss of pay', 'Late deduction', 'OT pay', 'Allowances', 'Other additions', 'Gross earned', 'Total deductions', 'Net pay'],
      ...people.flatMap(p => p.rows.map(({ month, r, status }) => [p.e.full_name, p.e.employee_code, monthLabel(month), status, r.workingDays, r.present, r.duty, r.holidays, r.half, r.leave, r.absent, r.lateMinutesTotal, r.otDays, r.lopDays, r.gross, r.lossOfPay, r.lateDeduction, r.otPay, r.allowances, r.additions, r.grossEarned, r.totalDeductions, r.net]))], `ABV_Annual_Salary_FY${fyLabel(fy)}.csv`);
    msg('anMsg', `FY ${fyLabel(fy)}: ${people.length} employee(s), ${year.length} month(s).` + (notFinal.length ? ` Not final (not yet locked): ${notFinal.join(', ')}.` : ' All months are paid and locked.'), notFinal.length ? 'warn' : 'ok');
  }
  $('anPrint').onclick = () => runAnnual('print');
  $('anSlips').onclick = () => runAnnual('slips');
  $('anCsv').onclick = () => runAnnual('csv');

  async function loadAdmin() {
    if (!isSuper()) return;
    renderAnnualControls();
    await loadLetters();
  }

  /* =================== Employee: My documents =================== */
  let mySlips = [], myLetterRows = [];
  function renderMyProfile() {
    const P = profile || {};
    $('myProfileRows').innerHTML = [['Name', P.full_name], ['Employee ID', P.employee_code], ['Designation', P.designation], ['Date of joining', P.date_of_joining ? dateFmt(P.date_of_joining) : ''], ['Mobile', P.mobile], ['Email', P.email || user?.email], ['Project', projectName(P.project_id)], ['Reporting admin', adminName(P.reporting_admin_id)]]
      .map(([k, v]) => `<tr><td>${k}</td><td><b>${esc(v || '—')}</b></td></tr>`).join('');
  }
  async function loadMine() {
    renderMyProfile();
    const [a, b] = await Promise.all([
      sb.from('appointment_letters').select('id,ref_no,letter_date,issued_at').eq('employee_id', user.id).order('letter_date', { ascending: false }),
      sb.rpc('my_payslips')
    ]);
    if (a.error || b.error) {
      const m = (a.error || b.error).message; $('myLetters').textContent = '—';
      $('mySlipRows').innerHTML = `<tr><td colspan="4" class="muted">${/appointment_letters|my_payslips/.test(m) ? 'Documents will be available soon.' : esc(m)}</td></tr>`; return;
    }
    myLetterRows = a.data || []; mySlips = (b.data || []).map(x => ({ month: x.pay_month.slice(0, 7), lockedAt: x.locked_at, r: x.slip, settings: x.settings || {} }));
    $('myLetters').innerHTML = myLetterRows.length ? myLetterRows.map(l => `<div class="row" style="justify-content:flex-start;gap:12px;margin:6px 0"><span>Ref. <b>${esc(l.ref_no)}</b> dated ${dateFmt(l.letter_date)}</span><button class="secondary" style="flex:0 0 auto" onclick="ABVDocs.viewLetter('${l.id}')">View / print</button></div>`).join('') : '<span class="muted">No appointment letter has been issued to you in the portal yet.</span>';
    $('mySlipRows').innerHTML = mySlips.map((s, i) => `<tr><td>${monthLabel(s.month)}</td><td><b>${inr(s.r.net)}</b></td><td>${payDateFor(s.month, s.settings)}</td><td><button class="secondary" onclick="ABVDocs.mySlip(${i})">View / print</button></td></tr>`).join('') || '<tr><td colspan="4" class="muted">No finalised payslips yet. Your first payslip appears after that month\'s salary is paid.</td></tr>';
    const years = [...new Set(mySlips.map(s => fyStart(s.month + '-01')))].sort((x, y) => y - x);
    if (!years.length) years.push(fyStart(todayIST()));
    $('myFy').innerHTML = fyOptions(years, years[0]);
  }
  function mySlip(i) { const s = mySlips[i]; if (s) openPrint(slipHtml(s.r, s.month, { settings: s.settings, lockedAt: s.lockedAt }), `Payslip ${monthLabel(s.month)}`, true); }
  $('myAnnual').onclick = () => {
    const fy = Number($('myFy').value), months = fyMonths(fy);
    const rows = mySlips.filter(s => months.includes(s.month)).sort((a, b) => a.month.localeCompare(b.month)).map(s => ({ month: s.month, r: s.r, status: 'Paid' }));
    if (!rows.length) { msg('myDocsMsg', `No finalised salary months in FY ${fyLabel(fy)} yet.`, 'warn'); return; }
    msg('myDocsMsg', '');
    openPrint(annualHtml(profile, fy, rows, NOTE_EMP), `Annual Salary Statement FY ${fyLabel(fy)}`);
  };

  // app.js may have finished signing in before this file loaded: start once, if so
  setTimeout(() => {
    if (typeof profile === 'undefined' || !profile || profile.approval_status !== 'approved') return;
    if (isAnyAdmin()) { if (isSuper() && pay.ready) loadAdmin(); } else loadMine();
  }, 0);

  return { loadAdmin, loadMine, viewLetter, withdrawLetter, emailLetter, mySlip, letterHtml, fyMonths, fyLabel, fyStart };
})();
