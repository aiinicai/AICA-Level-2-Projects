'use strict';
const ExcelJS = require('exceljs');
const PDFDocument = require('pdfkit');
const { db } = require('./db');
const P = require('./payroll');
const E = require('./engine');

const money = (n) => (n == null ? '' : Number(n).toFixed(2));
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const monthLabel = (m) => `${MONTHS[+m.slice(5) - 1]} ${m.slice(0, 4)}`;
const sum = (items, f) => E.r2(items.reduce((a, i) => a + (f(i) || 0), 0));
const CODE = { P: 'P', H: 'H', PL: 'PL', UL: 'UL', A: 'A', SUN: 'S', HOL: 'HL', '-': '-', '': '' };

function build(type, month, opts = {}) {
  const data = P.computeAll(month);
  let items = data.items;
  if (opts.employeeId) items = items.filter((i) => i.employee.id === +opts.employeeId);
  const S = data.settings;
  const head = `${S.company_name}${S.establishment_code ? ' | EPF Est. ' + S.establishment_code : ''}`;
  const status = data.finalized ? 'FINALIZED' : 'DRAFT (live calculation)';
  const sub = `${monthLabel(month)} | ${status}`;
  const base = { company: head, month };

  if (type === 'attendance') {
    const n = E.daysInMonth(month);
    const columns = [{ key: 'code', label: 'Code', w: 6 }, { key: 'name', label: 'Employee', w: 18 }];
    for (let d = 1; d <= n; d++) columns.push({ key: 'd' + d, label: String(d), w: 3.2, align: 'center' });
    columns.push({ key: 'present', label: 'P', w: 4 }, { key: 'half', label: 'H', w: 4 }, { key: 'pl', label: 'PL', w: 4 }, { key: 'ul', label: 'UL', w: 4 },
      { key: 'abs', label: 'A', w: 4 }, { key: 'paid', label: 'Paid days', w: 7 }, { key: 'hours', label: 'Hours', w: 7 });
    const rows = items.map((i) => {
      const r = { code: i.employee.emp_code, name: i.employee.name, present: i.present, half: i.half, pl: i.paidLeave, ul: i.unpaidLeave, abs: i.absent, paid: i.paidDays, hours: i.actualHours };
      i.days.forEach((d, k) => { r['d' + (k + 1)] = CODE[d.status] ?? d.status; });
      return r;
    });
    return { ...base, title: 'Monthly Attendance Sheet', subtitle: sub + ' | P=Full day, H=Half day, PL=Paid leave, UL=Unpaid leave, A=Absent, S=Sunday, HL=Holiday', columns, rows, landscape: true };
  }

  if (type === 'hours') {
    const columns = [{ key: 'code', label: 'Code' }, { key: 'name', label: 'Employee' }, { key: 'date', label: 'Date' }, { key: 'dow', label: 'Day' }, { key: 'status', label: 'Status' }, { key: 'hours', label: 'Hours', align: 'right' }, { key: 'pot', label: 'Potential OT', align: 'right' }];
    const rows = [];
    for (const i of items) for (const d of i.days) if (d.hours > 0 || ['A', 'PL', 'UL'].includes(d.status)) rows.push({ code: i.employee.emp_code, name: i.employee.name, date: d.date, dow: ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][d.dow], status: d.status, hours: d.hours, pot: d.potentialOT || '' });
    return { ...base, title: 'Daily Working Hours', subtitle: sub, columns, rows };
  }

  if (type === 'salary') {
    const columns = [
      { key: 'code', label: 'Code' }, { key: 'name', label: 'Employee' }, { key: 'paid', label: 'Paid days', align: 'right' },
      { key: 'fixed', label: 'Fixed gross', align: 'right' }, { key: 'earned', label: 'Earned gross', align: 'right' }, { key: 'otH', label: 'OT hrs', align: 'right' },
      { key: 'ot', label: 'OT pay', align: 'right' }, { key: 'xe', label: 'Other earn', align: 'right' }, { key: 'gross', label: 'Gross pay', align: 'right' },
      { key: 'pf', label: 'EPF (EE)', align: 'right' }, { key: 'xd', label: 'Other ded', align: 'right' }, { key: 'net', label: 'Net pay', align: 'right' }];
    const rows = items.map((i) => ({ code: i.employee.emp_code, name: i.employee.name, paid: i.paidDays, fixed: money(i.fixed.gross), earned: money(i.earned.gross), otH: i.approvedOT, ot: money(i.otPay), xe: money(i.extrasEarning), gross: money(i.grossTotal), pf: money(i.epf.eeEpf), xd: money(i.extrasDeduction), net: money(i.netPay) }));
    const totals = { code: '', name: 'TOTAL', paid: '', fixed: money(sum(items, (i) => i.fixed.gross)), earned: money(sum(items, (i) => i.earned.gross)), otH: sum(items, (i) => i.approvedOT), ot: money(sum(items, (i) => i.otPay)), xe: money(sum(items, (i) => i.extrasEarning)), gross: money(sum(items, (i) => i.grossTotal)), pf: money(sum(items, (i) => i.epf.eeEpf)), xd: money(sum(items, (i) => i.extrasDeduction)), net: money(sum(items, (i) => i.netPay)) };
    return { ...base, title: 'Salary Register', subtitle: sub, columns, rows, totals, landscape: true };
  }

  if (type === 'overtime') {
    const columns = [{ key: 'code', label: 'Code' }, { key: 'name', label: 'Employee' }, { key: 'wd', label: 'Working days', align: 'right' }, { key: 'req', label: 'Min hours (8 x days)', align: 'right' },
      { key: 'act', label: 'Actual hours', align: 'right' }, { key: 'pot', label: 'Potential OT (>8.5h/day)', align: 'right' }, { key: 'pay', label: 'Eligible OT hrs', align: 'right' }, { key: 'apr', label: 'Approved OT hrs', align: 'right' }, { key: 'rate', label: 'Rate/hr', align: 'right' }, { key: 'amt', label: 'OT amount', align: 'right' }, { key: 'note', label: 'Remark' }];
    const rows = items.map((i) => ({ code: i.employee.emp_code, name: i.employee.name, wd: i.workingDays, req: i.requiredHours, act: i.actualHours, pot: i.potentialOT, pay: i.payableOT, apr: i.approvedOT, rate: money(i.otRate), amt: money(i.otPay), note: i.payableOT > 0 ? (i.otStatus === 'pending' ? 'Awaiting employer approval' : i.otStatus === 'rejected' ? 'Rejected by employer' : '') : (i.actualHours > 0 ? 'Actual hours do not exceed minimum - no OT payable' : '') }));
    const totals = { code: '', name: 'TOTAL', wd: '', req: sum(items, (i) => i.requiredHours), act: sum(items, (i) => i.actualHours), pot: sum(items, (i) => i.potentialOT), pay: sum(items, (i) => i.payableOT), apr: sum(items, (i) => i.approvedOT), rate: '', amt: money(sum(items, (i) => i.otPay)), note: '' };
    return { ...base, title: 'Overtime Calculation', subtitle: sub + ' | Payable OT = Actual monthly hours - (8 x working days), only if positive', columns, rows, totals, landscape: true };
  }

  if (type === 'leave') {
    const from = `${month}-01`; const to = P.monthEnd(month); const S2 = S;
    const columns = [{ key: 'code', label: 'Code' }, { key: 'name', label: 'Employee' }, { key: 'pl', label: 'Paid leave (month)', align: 'right' }, { key: 'ul', label: 'Unpaid leave (month)', align: 'right' }, { key: 'ent', label: 'Entitled (year)', align: 'right' }, { key: 'used', label: 'Used (year)', align: 'right' }, { key: 'bal', label: 'Balance', align: 'right' }, { key: 'sun', label: 'Paid Sundays', align: 'right' }, { key: 'hol', label: 'Paid holidays', align: 'right' }];
    const rows = items.map((i) => { const b = P.leaveBalance(i.employee.id, to, S2); return { code: i.employee.emp_code, name: i.employee.name, pl: i.paidLeave, ul: i.unpaidLeave, ent: b.entitled, used: b.used, bal: b.balance, sun: i.paidSundays, hol: i.paidHolidays }; });
    void from;
    return { ...base, title: 'Leave Statement', subtitle: sub + ` | Sunday policy: ${S.sunday_policy}; Sundays in leave counted: ${S.leave_count_sundays ? 'yes' : 'no'}`, columns, rows };
  }

  if (type === 'payroll') { // employee-wise
    const columns = [{ key: 'item', label: 'Particulars' }, { key: 'fixed', label: 'Fixed (monthly)', align: 'right' }, { key: 'earned', label: 'Earned', align: 'right' }];
    const rows = [];
    for (const i of items) {
      rows.push({ item: `${i.employee.emp_code} - ${i.employee.name} (${i.employee.designation || ''})`, fixed: '', earned: '' });
      rows.push({ item: `  Paid days ${i.paidDays}/${i.daysInMonth} | P ${i.present} H ${i.half} PL ${i.paidLeave} UL ${i.unpaidLeave} A ${i.absent} | Sundays paid ${i.paidSundays}`, fixed: '', earned: '' });
      rows.push({ item: '  Basic', fixed: money(i.fixed.basic), earned: money(i.earned.basic) });
      rows.push({ item: '  DA', fixed: money(i.fixed.da), earned: money(i.earned.da) });
      rows.push({ item: '  HRA', fixed: money(i.fixed.hra), earned: money(i.earned.hra) });
      rows.push({ item: '  Other allowance', fixed: money(i.fixed.other), earned: money(i.earned.other) });
      rows.push({ item: `  Overtime (${i.approvedOT} h x ${money(i.otRate)})`, fixed: '', earned: money(i.otPay) });
      for (const x of i.extras || []) rows.push({ item: `  ${x.type === 'earning' ? '+' : '-'} ${x.label}`, fixed: '', earned: money(x.amount) });
      rows.push({ item: '  Employee EPF 12%', fixed: '', earned: '-' + money(i.epf.eeEpf) });
      rows.push({ item: '  NET PAY', fixed: '', earned: money(i.netPay) });
      rows.push({ item: `  Hours: actual ${i.actualHours} / minimum ${i.requiredHours} / potential OT ${i.potentialOT}`, fixed: '', earned: '' });
      rows.push({ item: '', fixed: '', earned: '' });
    }
    return { ...base, title: opts.employeeId ? 'Payslip' : 'Employee-wise Payroll Report', subtitle: sub, columns, rows };
  }

  if (type === 'epf') {
    const columns = [{ key: 'uan', label: 'UAN' }, { key: 'name', label: 'Member name' }, { key: 'gross', label: 'Gross wages', align: 'right' }, { key: 'epfw', label: 'EPF wages', align: 'right' }, { key: 'epsw', label: 'EPS wages', align: 'right' }, { key: 'edliw', label: 'EDLI wages', align: 'right' },
      { key: 'ee', label: 'EE EPF 12%', align: 'right' }, { key: 'eps', label: 'ER EPS 8.33%', align: 'right' }, { key: 'er', label: 'ER EPF 3.67%', align: 'right' }, { key: 'ncp', label: 'NCP days', align: 'right' }];
    const pf = items.filter((i) => i.epf.applicable);
    const rows = pf.map((i) => ({ uan: i.employee.uan || '(missing)', name: i.employee.name, gross: Math.round(i.grossTotal), epfw: i.epf.epfWages, epsw: i.epf.epsWages, edliw: i.epf.edliWages, ee: i.epf.eeEpf, eps: i.epf.eps, er: i.epf.erEpf, ncp: i.epf.ncp }));
    const T = (f) => pf.reduce((a, i) => a + f(i), 0);
    const ee = T((i) => i.epf.eeEpf), eps = T((i) => i.epf.eps), er = T((i) => i.epf.erEpf), edli = T((i) => i.epf.edli);
    const admin = pf.length ? Math.max(S.admin_min, Math.round(T((i) => i.epf.epfWages) * S.admin_rate / 100)) : 0;
    const totals = { uan: '', name: 'TOTAL', gross: T((i) => Math.round(i.grossTotal)), epfw: T((i) => i.epf.epfWages), epsw: T((i) => i.epf.epsWages), edliw: T((i) => i.epf.edliWages), ee, eps, er, ncp: T((i) => i.epf.ncp) };
    const summary = [
      ['A/c No. 01 - EPF (EE 12% + ER 3.67%)', ee + er], ['A/c No. 10 - EPS (ER 8.33%)', eps], ['A/c No. 21 - EDLI (ER 0.5%)', edli], ['A/c No. 02 - EPF admin charges (0.5%, min Rs.' + S.admin_min + ')', admin],
      ['Employee share total', ee], ['Employer share total (EPF + EPS + EDLI + admin)', er + eps + edli + admin], ['TOTAL CHALLAN AMOUNT', ee + er + eps + edli + admin]];
    return { ...base, title: 'EPF Monthly Contribution Report', subtitle: sub + ` | Wage ceiling Rs.${S.pf_ceiling}`, columns, rows, totals, summary, landscape: true, ecr: pf.map((i) => [i.employee.uan || '', i.employee.name, Math.round(i.grossTotal), i.epf.epfWages, i.epf.epsWages, i.epf.edliWages, i.epf.eeEpf, i.epf.eps, i.epf.erEpf, i.epf.ncp, 0]) };
  }
  throw new Error('Unknown report type');
}

function ecrText(rep) { return rep.ecr.map((r) => r.join('#~#')).join('\n') + '\n'; }

async function toXlsx(rep) {
  const wb = new ExcelJS.Workbook(); const ws = wb.addWorksheet(rep.title.slice(0, 30));
  ws.addRow([rep.company]).font = { bold: true, size: 13 }; ws.addRow([rep.title]).font = { bold: true, size: 12 }; ws.addRow([rep.subtitle]); ws.addRow([]);
  const hr = ws.addRow(rep.columns.map((c) => c.label)); hr.font = { bold: true };
  hr.eachCell((c) => { c.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FFDDE7F3' } }; c.border = { bottom: { style: 'thin' } }; });
  const asNum = (v) => (typeof v === 'string' && /^-?\d+(\.\d+)?$/.test(v) ? Number(v) : v);
  for (const r of rep.rows) ws.addRow(rep.columns.map((c) => asNum(r[c.key])));
  if (rep.totals) { const t = ws.addRow(rep.columns.map((c) => asNum(rep.totals[c.key]))); t.font = { bold: true }; }
  if (rep.summary) { ws.addRow([]); for (const [k, v] of rep.summary) { const r = ws.addRow([k, v]); r.font = { bold: k.startsWith('TOTAL') }; } }
  rep.columns.forEach((c, i) => { ws.getColumn(i + 1).width = Math.max(c.w || 0, Math.min(34, Math.max(c.label.length + 2, 10))); });
  if (rep.landscape) ws.pageSetup = { orientation: 'landscape', fitToPage: true, fitToWidth: 1, fitToHeight: 0 };
  return Buffer.from(await wb.xlsx.writeBuffer());
}

function toPdf(rep) {
  return new Promise((resolve) => {
    const doc = new PDFDocument({ size: 'A4', layout: rep.landscape ? 'landscape' : 'portrait', margin: 28 });
    const chunks = []; doc.on('data', (c) => chunks.push(c)); doc.on('end', () => resolve(Buffer.concat(chunks)));
    const W = doc.page.width - 56; const fs = rep.columns.length > 20 ? 6.5 : 8;
    const weights = rep.columns.map((c) => c.w || Math.max(6, c.label.length * 0.8, 8));
    const tot = weights.reduce((a, b) => a + b, 0); const widths = weights.map((w) => (w / tot) * W);
    const header = () => {
      doc.font('Helvetica-Bold').fontSize(12).text(rep.company, { align: 'left' }); doc.fontSize(11).text(rep.title);
      doc.font('Helvetica').fontSize(8).text(rep.subtitle, { width: W }); doc.moveDown(0.5);
    };
    const row = (vals, bold, shade) => {
      doc.font(bold ? 'Helvetica-Bold' : 'Helvetica').fontSize(fs);
      const h = Math.max(...vals.map((v, i) => doc.heightOfString(String(v ?? ''), { width: widths[i] - 4 }))) + 4;
      if (doc.y + h > doc.page.height - 36) { doc.addPage(); if (bold !== 'hdr') { /* continue */ } }
      const y = doc.y; let x = 28;
      if (shade) doc.save().rect(x, y, W, h).fill('#e4ecf6').restore();
      vals.forEach((v, i) => { doc.fillColor('black').text(String(v ?? ''), x + 2, y + 2, { width: widths[i] - 4, align: rep.columns[i].align || 'left', lineBreak: true }); x += widths[i]; });
      doc.y = y + h; doc.moveTo(28, doc.y).lineTo(28 + W, doc.y).lineWidth(0.3).strokeColor('#999').stroke();
    };
    header();
    row(rep.columns.map((c) => c.label), true, true);
    for (const r of rep.rows) row(rep.columns.map((c) => r[c.key]));
    if (rep.totals) row(rep.columns.map((c) => rep.totals[c.key]), true, true);
    if (rep.summary) { doc.moveDown(); doc.font('Helvetica-Bold').fontSize(9).text('Challan summary'); for (const [k, v] of rep.summary) { doc.font(k.startsWith('TOTAL') ? 'Helvetica-Bold' : 'Helvetica').fontSize(9).text(`${k}: Rs. ${v}`); } }
    doc.font('Helvetica').fontSize(7).fillColor('#666').text(`Generated ${new Date().toISOString().replace('T', ' ').slice(0, 16)} UTC`, 28, doc.page.height - 30, { lineBreak: false });
    doc.end();
  });
}

module.exports = { build, toXlsx, toPdf, ecrText, monthLabel };
