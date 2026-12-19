/* Form 3CD clause-wise report (Parts A and B, Annexures A and B) from the Tally books.
   Every clause ends in one of four states:
     auto  - worked out from the books
     nil   - searched in the books, nothing found
     input - the auditor typed the answer in the screen
     na    - "Report not possible due to data entry": the books cannot answer it, and the screen says what to enter. */
(function (root) {
  'use strict';
  const E = root.TallyEngine || (typeof require !== 'undefined' ? require('./engine.js') : null);
  const ST = root.TallyStat || (typeof require !== 'undefined' ? require('./stat.js') : null);
  const S2 = root.TallyStat2 || (typeof require !== 'undefined' ? require('./stat2.js') : null);
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const dmy = s => s ? s.slice(8, 10) + '-' + MON[+s.slice(5, 7) - 1] + '-' + s.slice(0, 4) : '';
  const sum = (a, f) => a.reduce((s, x) => s + (f ? f(x) : x), 0);
  const r0 = v => Math.round(v);
  const addD = (s, n) => { const d = new Date(s + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
  const NA = 'Report not possible due to data entry';

  const C = (id, no, title, o) => Object.assign({ id, no, title, status: 'na', blocks: [], part: 'B' }, o || {});
  const T = (title, cols, rows, o) => Object.assign({ t: 'table', title, cols, rows }, o || {});
  const X = text => ({ t: 'text', text });

  function build(ctx) {
    const { M, R, per, S, D, P, PF } = ctx;
    const CD = (S && S.cd3) || {}, A = CD.a || {}, IN = CD.in || {}, REL = CD.rel || [], FILED = CD.filed || {};
    const from = per.from, to = per.to, P1 = addD(to, 1);
    const fy = +from.slice(0, 4), newAct = to >= '2026-04-01';
    const itrDue = (+to.slice(0, 4)) + '-10-31';                    // due date of the return for an audit case (31 October)
    const out = [];
    const inP = d => d >= from && d <= to;
    const led = (rx, cls) => Object.values(M.ledgers).filter(L => rx.test(L.name) && (!cls || cls.test(L.cls)));
    const periodDr = (L, o) => { let a = 0; L.entries.forEach(e => { if (inP(e.v.date)) a += e.l.amt; }); return a; };
    const needIn = (id, what) => IN[id] && String(IN[id]).trim() ? { status: 'input', blocks: [X(String(IN[id]).trim())] } : { status: 'na', blocks: [X(NA + ': ' + what)] };
    const lines = (rx, o) => {   // expense-ledger debits matching a pattern, by ledger
      o = o || {}; const rows = [];
      Object.values(M.ledgers).forEach(L => { if (!/^(iexp|dexp|purchase)$/.test(L.cls) || !rx.test(L.name)) return; if (o.not && o.not.test(L.name)) return; const a = periodDr(L); if (Math.abs(a) > 0.5) rows.push({ particulars: L.name, amount: r0(a), remarks: o.remark || '' }); });
      return rows;
    };
    const nilOrTable = (c, rows, what, title) => { if (rows.length) { c.status = 'auto'; c.blocks = [T(title || what, [{ k: 'particulars', h: 'Particulars' }, { k: 'amount', h: 'Amount in Rs.', f: 'money' }, { k: 'remarks', h: 'Remarks if any' }], rows)]; } else { c.status = 'nil'; c.blocks = [X('Nil. No entry found in the books under: ' + what + '.')]; } };

    // ---------------------------------------------------------------- PART A
    const cashMoves = (() => {
      let cashIn = 0, bankIn = 0, cashOut = 0, bankOut = 0;
      M.vouchers.forEach(V => {
        if (V.date < from || V.date > to || /contra/i.test(V.base || V.type)) return;
        V.lines.forEach(l => { const c = M.ledgers[l.ledger].cls; if (c === 'cash') { if (l.amt > 0) cashIn += l.amt; else cashOut -= l.amt; } else if (c === 'bank') { if (l.amt > 0) bankIn += l.amt; else bankOut -= l.amt; } });
      });
      return { cashIn, bankIn, cashOut, bankOut, rp: cashIn / Math.max(cashIn + bankIn, 1) * 100, pp: cashOut / Math.max(cashOut + bankOut, 1) * 100 };
    })();
    const sales = R.pl.totalSales, other = R.pl.totalOtherInc, turnover = sales;
    const pan = (A.pan || '').toUpperCase(), panOk = /^[A-Z]{5}\d{4}[A-Z]$/.test(pan);
    const statusAuto = A.status || (panOk ? ST.panKind(ST.panType(pan)) : '');

    let c = C('1', '1', 'Name of the assessee', { part: 'A', ref: '' });
    c.status = 'auto'; c.blocks = [X(A.name || M.company || '')]; out.push(c);
    c = C('2', '2', 'Address', { part: 'A' }); Object.assign(c, A.addr ? { status: 'input', blocks: [X(A.addr)] } : { status: 'na', blocks: [X(NA + ': enter the address in "Assessee details" above.')] }); out.push(c);
    c = C('3', '3', 'Permanent Account Number (PAN)', { part: 'A' }); Object.assign(c, panOk ? { status: 'input', blocks: [X(pan)] } : { status: 'na', blocks: [X(NA + ': enter the PAN in "Assessee details" above' + (pan ? ' (the one typed is not in the PAN format)' : '') + '.')] }); out.push(c);
    const gstLed = led(/gst|igst|cgst|sgst/i, /^tax$/);
    c = C('4', '4', 'Whether the assessee is liable to pay indirect tax like excise duty, service tax, sales tax, goods and services tax, customs duty etc.', { part: 'A' });
    if (gstLed.length) { c.status = 'auto'; c.blocks = [X('Yes. GST ledgers exist in the books (' + gstLed.slice(0, 6).map(l => l.name).join(', ') + ').' + (A.gstin ? ' GSTIN: ' + A.gstin + '.' : ' GSTIN is not in Tally: enter it in "Assessee details".'))]; } else { c.status = 'nil'; c.blocks = [X('No. No GST or other indirect-tax ledger found in the books.')]; }
    out.push(c);
    c = C('5', '5', 'Status', { part: 'A' }); Object.assign(c, statusAuto ? { status: A.status ? 'input' : 'auto', blocks: [X(statusAuto + (A.status ? '' : ' (from the 4th letter of the PAN)'))] } : { status: 'na', blocks: [X(NA + ': enter the PAN or status in "Assessee details".')] }); out.push(c);
    c = C('6', '6', newAct ? 'Tax year (previous year)' : 'Previous year', { part: 'A' }); c.status = 'auto'; c.blocks = [X('From ' + dmy(from) + ' to ' + dmy(to))]; out.push(c);
    c = C('7', '7', newAct ? 'Tax year' : 'Assessment year', { part: 'A' }); c.status = 'auto'; c.blocks = [X(newAct ? (fy + '-' + String(fy + 1).slice(2)) : ((fy + 1) + '-' + String(fy + 2).slice(2)))]; out.push(c);
    // 8: tax audit applicability (section 44AB; section 63 of the Income-tax Act 2025)
    c = C('8', '8', 'Relevant clause of section 44AB (section 63 of the Income-tax Act, 2025) under which the audit has been conducted', { part: 'A', ref2025: 'Section 63' });
    {
      const lim = (cashMoves.rp <= 5 && cashMoves.pp <= 5) ? 100000000 : 10000000;
      const req = turnover > lim;
      c.status = 'auto'; c.blocks = [T('Tax audit limit test', [{ k: 'p', h: 'Test' }, { k: 'v', h: 'Figure' }], [
        { p: 'Turnover / gross receipts from the business (sales ledgers)', v: Math.round(turnover).toLocaleString('en-IN') },
        { p: 'Cash receipts as % of all receipts through cash and bank', v: cashMoves.rp.toFixed(2) + '%' },
        { p: 'Cash payments as % of all payments through cash and bank', v: cashMoves.pp.toFixed(2) + '%' },
        { p: 'Limit that applies (Rs 10 crore if cash receipts and cash payments are each 5% or less, otherwise Rs 1 crore)', v: lim === 100000000 ? '10,00,00,000' : '1,00,00,000' },
        { p: 'Audit required on turnover', v: req ? 'Yes: turnover is above the limit' : 'No on this test (audit may still be needed for other reasons, e.g. loss claimed under presumptive scheme)' }
      ])];
    }
    out.push(c);
    c = C('8a', '8a', 'Whether the assessee has opted for taxation under section 115BAA / 115BAB / 115BAC', { part: 'A' });
    if (A.opt) { c.status = 'input'; c.blocks = [X(A.opt)]; } else { c.status = 'na'; c.blocks = [X(NA + ': choose the option in "Assessee details" above.')]; } out.push(c);

    // ---------------------------------------------------------------- PART B
    c = C('9', '9', 'If firm or association of persons: names of partners / members and profit sharing ratio');
    if (/company/i.test(statusAuto)) { c.status = 'nil'; c.blocks = [X('Not applicable: the assessee is a company.')]; } else if (IN['9']) { c.status = 'input'; c.blocks = [X(IN['9'])]; } else { c.status = 'na'; c.blocks = [X(NA + ': names of partners or members and their profit-sharing ratio are not in the books. Enter them below.')]; }
    out.push(c);
    c = C('10', '10', 'Nature of business or profession'); {
      const sl = Object.values(M.ledgers).filter(L => L.cls === 'sales' && Math.abs(periodDr(L)) > 0.5).map(L => ({ l: L.name, a: -periodDr(L) })).sort((a, b) => b.a - a.a);
      if (A.nature) { c.status = 'input'; c.blocks = [X(A.nature)]; } else if (sl.length) { c.status = 'auto'; c.blocks = [X('Not stated by the assessee in Tally. Sales ledgers in the books: ' + sl.slice(0, 6).map(s => s.l).join(', ') + '. Enter the nature of business and code in "Assessee details".')]; } else { c.status = 'na'; c.blocks = [X(NA + ': enter the nature of business in "Assessee details".')]; }
    } out.push(c);
    c = C('11', '11', 'Whether books of account are prescribed under section 44AA (section 62 of the Income-tax Act, 2025); list of books of account maintained and the address where kept', { ref2025: 'Section 62' });
    c.status = 'auto'; c.blocks = [X('Yes. Books maintained in TallyPrime: ledgers ' + Object.keys(M.ledgers).length + ', vouchers ' + M.vouchers.length + ' (voucher types: ' + Array.from(new Set(M.vouchers.map(v => v.type))).slice(0, 12).join(', ') + '). ' + (A.booksAt ? 'Kept at: ' + A.booksAt + '.' : 'Address where kept: enter in "Assessee details" (defaults to the address in clause 2).'))]; out.push(c);
    c = C('12', '12', 'Whether the profit and loss account includes any profits and gains assessable on presumptive basis (sections 44AD, 44ADA, 44AE, 44B, 44BB, 44BBA, 44BBB)');
    Object.assign(c, needIn('12', 'whether any income is on a presumptive basis cannot be seen in the books. Type Yes or No with details.')); out.push(c);
    c = C('13', '13', 'Method of accounting employed in the previous year; any change; effect of deviation from the accounting standards notified under section 145(2)');
    {
      const mer = led(/outstanding|provision for|prepaid|accrued|payable/i, /provision|otherliab|otherasset/).length > 0 && Object.values(M.ledgers).some(L => L.cls === 'creditor' || L.cls === 'debtor');
      if (A.method) { c.status = 'input'; c.blocks = [X(A.method)]; } else if (mer) { c.status = 'auto'; c.blocks = [X('Mercantile system. Debtors, creditors and outstanding / prepaid expense ledgers are in the books. Change in the method of accounting: report not possible due to data entry (enter in "Assessee details" if any).')]; } else { c.status = 'na'; c.blocks = [X(NA + ': the books do not show debtors, creditors or outstanding expenses, so the method cannot be told. Enter it in "Assessee details".')]; }
    } out.push(c);
    c = C('14', '14', 'Method of valuation of closing stock employed in the previous year; any change');
    {
      const cs = R.pl.closingStock, os = R.pl.openingStock;
      if (A.valuation) { c.status = 'input'; c.blocks = [X(A.valuation), X('Closing stock in the books: ' + r0(cs).toLocaleString('en-IN') + '; opening stock: ' + r0(os).toLocaleString('en-IN') + '.')]; }
      else if (cs || os) { c.status = 'na'; c.blocks = [X(NA + ': the method of valuation (cost or net realisable value, FIFO or weighted average) is not recorded in Tally. Closing stock in the books is ' + r0(cs).toLocaleString('en-IN') + ' (opening ' + r0(os).toLocaleString('en-IN') + '). Enter the method in "Assessee details".')]; }
      else { c.status = 'nil'; c.blocks = [X('No stock in the books.')]; }
    } out.push(c);
    c = C('15', '15', 'Particulars of the capital asset converted into stock-in-trade'); Object.assign(c, needIn('15', 'conversion of a capital asset into stock is not identifiable from the ledgers.')); out.push(c);
    c = C('16', '16', 'Amounts not credited to the profit and loss account (a) item falling within section 28 (b) proforma credits, drawbacks, refund of duty (c) escalation claims (d) other items of income (e) capital receipt'); Object.assign(c, needIn('16', 'by definition these are amounts that are NOT in the books.')); out.push(c);
    // 17 land / building transferred
    c = C('17', '17', 'Where any land or building or both is transferred during the previous year for a consideration less than the value adopted or assessable by stamp valuation authority (section 43CA / 50C; section 78 of the Act 2025)', { ref2025: 'Section 78' });
    {
      const s = P.sales.filter(x => x.block === 'land' || /^bld/.test(x.block));
      if (s.length) { c.status = 'auto'; c.blocks = [T('Sale or transfer of land or building found in the books', [{ k: 'date', h: 'Date', f: 'date' }, { k: 'ledger', h: 'Asset ledger' }, { k: 'cost', h: 'Value removed from books', f: 'money' }, { k: 'proceeds', h: 'Sale amount in books', f: 'money' }], s), X('Stamp-duty value of the property is not in Tally: compare it with the sale amount and enter the result below.')]; if (IN['17']) c.blocks.push(X(IN['17'])); }
      else { c.status = 'nil'; c.blocks = [X('Nil. No sale or transfer entry found on land or building ledgers.')]; }
    } out.push(c);
    c = C('18', '18', 'Particulars of depreciation allowable as per the Income-tax Act, 1961 (section 33 of the Income-tax Act, 2025) in respect of each asset or block of assets: as per Annexure A', { ref2025: 'Section 33' });
    c.status = P.rows.length ? 'auto' : 'na'; c.blocks = [P.rows.length ? X('See Annexure A at the end of this report: ' + P.blocks.length + ' blocks, depreciation as per the Income-tax Act ' + r0(P.T.it).toLocaleString('en-IN') + '.') : X(NA + ': no fixed-asset ledgers in the books.')]; out.push(c);
    c = C('19', '19', 'Amounts admissible under sections 33AB, 33ABA, 35, 35ABA, 35ABB, 35AC, 35AD, 35CCA, 35CCB, 35CCC, 35CCD, 35D, 35DD, 35DDA and others'); Object.assign(c, needIn('19', 'these deductions are computed outside the books. Enter the sections and amounts, or Nil.')); out.push(c);
    // 20
    c = C('20', '20', '(a) Any sum paid to an employee as bonus or commission for services rendered, where such sum was otherwise payable as profits or dividend; (b) details of contributions received from employees for various funds as referred to in section 36(1)(va)');
    {
      const b = lines(/bonus|ex.?gratia|commission to (employee|staff)|incentive to (employee|staff)/i);
      const bl = b.length ? [T('20(a) Bonus / commission to employees in the books', [{ k: 'particulars', h: 'Particulars' }, { k: 'amount', h: 'Amount', f: 'money' }, { k: 'remarks', h: 'Remarks' }], b.map(x => Object.assign(x, { remarks: 'Check whether it was otherwise payable as profit or dividend' })))] : [X('20(a) Nil. No bonus or commission-to-employee ledger has a debit in the period.')];
      if (PF.found) {
        const rows = PF.rows.filter(r => r.employee > 0).map(r => { const share = r.total ? r.employee / r.total : 1, late = r.late * share, un = r.unpaid * share; return { fund: r.fund, month: r.month, employee: r.employee, due: r.due, paid: Math.round(r.paid * share), paidOn: r.paidOn, status: un > 1 ? 'Not paid' : late > 1 ? 'Paid late' : 'Paid on time' }; });
        c.status = 'auto'; c.blocks = bl.concat([rows.length ? T('20(b) Employees\' contribution received (deducted from salary) and deposited', [{ k: 'fund', h: 'Nature of fund' }, { k: 'month', h: 'Month' }, { k: 'employee', h: 'Sum received from employees', f: 'money' }, { k: 'due', h: 'Due date for payment', f: 'date' }, { k: 'paid', h: 'Actual amount paid', f: 'money' }, { k: 'paidOn', h: 'Date of actual payment', f: 'date' }, { k: 'status', h: 'Status' }], rows, { total: true }) : X('20(b) Employees\' contribution could not be separated from the employer\'s in the ledgers (a single PF / ESIC payable ledger credited with both). See the PF and ESIC tab, and name the ledgers "Employee" and "Employer" or use separate expense ledgers.')]);
      } else { c.status = 'na'; c.blocks = bl.concat([X('20(b) ' + NA + ': no PF, ESIC or similar fund ledger found in the books.')]); }
    } out.push(c);
    // 21
    c = C('21', '21', '(a) Amounts debited to the profit and loss account being in the nature of capital, personal, advertisement in political souvenir, clubs, penalty / fine, offences etc.; (b) amounts inadmissible under section 40(a); (c) section 40(b) / 40(ba); (d) section 40A(3); (e) gratuity provision 40A(7); (f) section 40A(9); (g) contingent liability; (h) section 14A', { ref2025: 'Sections 29 and 36 (40A)' });
    {
      const bl = [];
      const sub = [
        ['i', 'expenditure of capital nature', /capital|fixed asset|asset purchase|machinery purchase/i],
        ['ii', 'expenditure of personal nature', /personal|drawing|household|domestic|owner'?s? exp|director'?s? personal|private/i],
        ['iii', 'advertisement in any souvenir, brochure, tract, pamphlet or the like published by a political party', /souvenir|political|brochure|pamphlet/i],
        ['iv', 'expenditure at clubs: entrance fees and subscriptions', /club.*(fee|subscription|member)|(fee|subscription|member).*club|gymkhana/i],
        ['v', 'expenditure at clubs: cost of club services and facilities used', /club.*(service|facilit|expense|bill)/i],
        ['vi', 'expenditure for any purpose which is an offence or prohibited by law, or penalty or fine for violation of any law', /penalt|fine\b|fines\b|offence|challan fine|traffic fine/i],
        ['vii', 'any other penalty or fine not covered above', /late fee|late fine|interest on (gst|tds|tax|income tax|statutory|delay)|delay.*interest|notice charges|damages/i],
        ['viii', 'expenditure incurred to compound an offence', /compound/i],
        ['ix', 'benefit or perquisite in violation of any law', /bribe|illegal|unlawful/i],
        ['x', 'expenditure to settle proceedings in relation to contravention of law', /settlement|contravention/i]
      ];
      const hits = [];
      sub.forEach(([n, t, rx]) => { const rows = lines(rx); const subRows = rows.map(x => Object.assign({ n }, x)); hits.push([n, t, subRows]); });
      bl.push(T('21(a) Items found in the books (searched by ledger name)', [{ k: 'n', h: 'Sub-clause' }, { k: 'item', h: 'Nature' }, { k: 'particulars', h: 'Ledger' }, { k: 'amount', h: 'Amount', f: 'money' }], [].concat.apply([], hits.map(([n, t, rows]) => rows.length ? rows.map(r => ({ n: '(' + n + ')', item: t, particulars: r.particulars, amount: r.amount })) : [{ n: '(' + n + ')', item: t, particulars: 'Nil: no ledger found', amount: 0 }])), { total: true }));
      // 21(b) 40(a)(i), (ia)
      const nd = D.nonDed.filter(x => x.gross > 0), sh = D.exceptions.filter(e => /Short deduction/.test(e.type)), late = D.rows.filter(r => r.unpaid > 1 || (r.paidOn && r.paidOn > itrDue));
      const b = [];
      nd.forEach(x => b.push({ n: '(ia)', party: x.party, sec: x.sec, gross: x.gross, tds: x.tds, dis: r0(x.gross * 0.3), why: 'No tax deducted though payment exceeds the threshold (30% of the payment is disallowed)' }));
      sh.forEach(e => b.push({ n: '(ia)', party: e.party, sec: e.sec, gross: 0, tds: e.amount, dis: 0, why: e.detail }));
      late.forEach(r => b.push({ n: '(ia)', party: r.party, sec: r.secOld, gross: r.gross, tds: r.unpaid || r.tds, dis: r0(r.gross * 0.3), why: r.unpaid > 1 ? 'Tax deducted but not deposited by the due date of the return of income' : 'Tax deposited after the due date of the return of income' }));
      bl.push(b.length ? T('21(b) Amounts inadmissible under section 40(a)(i) / (ia): from the TDS tab (check each; the disallowance is 30% of the payment)', [{ k: 'n', h: 'Sub-clause' }, { k: 'party', h: 'Name of party' }, { k: 'sec', h: 'Section (Income-tax Act 2025)' }, { k: 'gross', h: 'Payment', f: 'money' }, { k: 'tds', h: 'Tax not deducted / not deposited', f: 'money' }, { k: 'dis', h: 'Amount inadmissible (30%)', f: 'money' }, { k: 'why', h: 'Reason' }], b) : X('21(b) Nil. The TDS tab found no payment without deduction and no deduction deposited late.'));
      bl.push(X('21(c) section 40(b) / 40(ba) (payment to partners): not applicable to a company; for a firm enter below.'));
      const cashP = (R.cash.flags || []).filter(f => /40A\(3\)/.test(f.rule));
      bl.push(cashP.length ? T('21(d) Payments in cash above Rs 10,000 to one person in a day (section 40A(3); section 36 of the Act 2025). Whole amount is disallowed unless an exception applies.', [{ k: 'date', h: 'Date', f: 'date' }, { k: 'who', h: 'Paid to / ledger' }, { k: 'amt', h: 'Amount', f: 'money' }, { k: 'ref', h: 'Voucher' }], cashP, { total: true }) : X('21(d) Nil. No cash payment above Rs 10,000 in a day found.'));
      const gr = led(/gratuity|leave encash/i, /provision|otherliab/).map(L => ({ particulars: L.name, amount: r0(-(E.balanceAt(M, L, P1) - E.balanceAt(M, L, from))), remarks: 'Net increase in the provision during the year' })).filter(x => Math.abs(x.amount) > 0.5);
      bl.push(gr.length ? T('21(e) Provision for gratuity / leave not allowable until paid (section 40A(7))', [{ k: 'particulars', h: 'Provision ledger' }, { k: 'amount', h: 'Provided in the year', f: 'money' }, { k: 'remarks', h: 'Remarks' }], gr) : X('21(e) Nil. No gratuity provision ledger found.'));
      bl.push(X('21(f) section 40A(9) contribution to non-approved funds, 21(g) liability of a contingent nature, 21(h) section 14A: ' + (IN['21'] ? IN['21'] : NA + ': contingent liabilities and exempt-income expenses are not identifiable from the ledgers. Enter them below.')));
      c.status = 'auto'; c.blocks = bl;
    } out.push(c);
    // 22 MSMED
    c = C('22', '22', 'Amount of interest inadmissible under section 23 of the Micro, Small and Medium Enterprises Development Act, 2006; (ii) and (iii) any amount payable beyond 45 days');
    {
      const ms = Object.values(M.ledgers).filter(L => L.msme && L.cls === 'creditor').map(L => ({ party: L.name, msme: L.msme, close: r0(-E.balanceAt(M, L, P1)) }));
      if (ms.length) { c.status = 'auto'; c.blocks = [T('Suppliers tagged MSME in Tally and the balance owed at the end of the year (interest is due if a bill remained unpaid beyond 45 days: see the Payments + MSME tab)', [{ k: 'party', h: 'Supplier' }, { k: 'msme', h: 'Udyam / MSME number' }, { k: 'close', h: 'Balance payable', f: 'money' }], ms, { total: true })]; if (IN['22']) c.blocks.push(X(IN['22'])); }
      else Object.assign(c, needIn('22', 'no supplier is tagged MSME (Udyam) in the Tally ledgers, so interest under the MSMED Act cannot be worked out. Enter the MSME number in the supplier ledger.'));
    } out.push(c);
    // 23 related parties
    c = C('23', '23', 'Particulars of payments made to persons specified under section 40A(2)(b)');
    {
      if (REL.length) {
        const rows = REL.filter(r => r.name && M.ledgers[r.name]).map(r => { const L = M.ledgers[r.name]; let a = 0, dn = [], n = 0; L.entries.forEach(e => { if (!inP(e.v.date)) return; if (e.l.amt < 0) { a += -e.l.amt; n++; e.v.lines.forEach(o => { const oc = M.ledgers[o.ledger]; if (o.amt > 0 && /^(iexp|dexp|purchase)$/.test(oc.cls)) dn.push(o.ledger); }); } }); return { name: r.name, relation: r.relation || '', pan: L.pan || '', amount: r0(a), nature: Array.from(new Set(dn)).slice(0, 3).join(', ') || 'Credited to the account (see ledger)', n }; });
        c.status = 'auto'; c.blocks = [T('Payments to related parties (amounts credited to their ledgers in the year)', [{ k: 'name', h: 'Name of related party' }, { k: 'relation', h: 'Relation' }, { k: 'amount', h: 'Payment made (amount)', f: 'money' }, { k: 'nature', h: 'Nature of transaction' }, { k: 'pan', h: 'PAN of related party' }], rows, { total: true })];
      } else {
        const sg = Object.values(M.ledgers).filter(L => /director|partner|proprietor|promoter|relative|brother|sister|mother|father|wife|husband|son\b|daughter|huf/i.test(L.name)).map(L => L.name);
        c.status = 'na'; c.blocks = [X(NA + ': the books do not say who the related parties are. Add them in "Related parties" below (name and relation).' + (sg.length ? ' Ledgers whose names suggest a related party: ' + sg.slice(0, 8).join(', ') + '.' : ''))];
      }
    } out.push(c);
    c = C('24', '24', 'Amounts deemed to be profits and gains under section 32AC or 32AD or 33AB or 33ABA or 33AC'); Object.assign(c, needIn('24', 'not identifiable from the books.')); out.push(c);
    c = C('25', '25', 'Any amount of profit chargeable to tax under section 41 and computation thereof'); Object.assign(c, needIn('25', 'remission of liabilities and recoveries of earlier deductions are not tagged in the ledgers.')); out.push(c);
    // 26
    c = C('26', '26', '(i) Sums referred to in section 43B (section 37 of the Income-tax Act, 2025): liability pre-existing (A) or incurred in the previous year (B); paid on or before the due date for furnishing the return of income (31 October for audit cases), or not; (ii) whether indirect tax is passed through the profit and loss account', { ref2025: 'Section 37' });
    {
      const nature = [];
      const afterPaid = (L, upto) => { let a = 0; L.entries.forEach(e => { if (e.v.date > to && e.v.date <= upto && e.l.amt > 0) a += e.l.amt; }); return a; };
      const addLedgerGroup = (title, sec, ledgers, payLedgers) => {
        let open = 0, close = 0, paidIn = 0, paidAfter = 0; const pl = payLedgers || ledgers;
        ledgers.forEach(L => { open += -E.balanceAt(M, L, from); close += -E.balanceAt(M, L, P1); });
        pl.forEach(L => { L.entries.forEach(e => { if (inP(e.v.date) && e.l.amt > 0) paidIn += e.l.amt; }); paidAfter += afterPaid(L, itrDue); });
        nature.push({ nature: title, sec, open: r0(open), openPaid: r0(Math.min(Math.max(open, 0), paidIn)), openUnpaid: r0(Math.max(open - Math.min(Math.max(open, 0), paidIn), 0)), close: r0(Math.max(close, 0)), paidB: r0(Math.min(Math.max(close, 0), paidAfter)), unpaidB: r0(Math.max(Math.max(close, 0) - paidAfter, 0)) });
      };
      const gstAll = led(/gst|igst|cgst|sgst|utgst/i, /^tax$/), gstOut = gstAll.filter(L => L.gst === 'output' || L.gst === 'gst');
      if (gstAll.length) addLedgerGroup('GST payable (output less input credit)', 'Section 43B(a): tax, duty, cess, fee', gstAll, gstOut);
      const tdsL = led(/\b(tds|tcs)\b/i, /^tax$/).filter(L => D.bal.some(b => b.ledger === L.name && b.kind === 'PAYABLE'));
      if (tdsL.length) addLedgerGroup('TDS payable', 'Section 43B(a): tax, duty, cess, fee', tdsL);
      const pfL = led(/\b(pf|epf|provident fund)\b/i, /^(otherliab|provision|tax|other)$/); if (pfL.length) addLedgerGroup('Provident fund', 'Section 43B(b): provident / superannuation / gratuity / other fund', pfL);
      const esL = led(/\b(esi|esic)\b|employee'?s? state insurance/i, /^(otherliab|provision|tax|other)$/); if (esL.length) addLedgerGroup('ESIC payable', 'Section 43B(b)', esL);
      const ptL = led(/professional tax|\bp\.?t\.? payable/i, /^(otherliab|provision|tax|other)$/); if (ptL.length) addLedgerGroup('Professional tax payable', 'Section 43B(a): tax, duty, cess, fee', ptL);
      const bonL = led(/bonus payable|outstanding bonus|bonus provision/i, /^(otherliab|provision)$/); if (bonL.length) addLedgerGroup('Bonus payable', 'Section 43B(c): bonus or commission to employees', bonL);
      const lvL = led(/leave encash/i, /^(otherliab|provision)$/); if (lvL.length) addLedgerGroup('Leave encashment provision', 'Section 43B(f): leave encashment', lvL);
      const intL = led(/interest (accrued|payable|due)|outstanding interest/i, /^(otherliab|provision|loan)$/); if (intL.length) addLedgerGroup('Interest payable on loan / borrowing', 'Section 43B(d)/(e): interest on loan from public financial institution, bank, NBFC', intL);
      if (nature.length) {
        c.status = 'auto';
        c.blocks = [T('26(i) Statutory dues: opening liability and the liability for the year, and when paid. Payments after the year-end are read from entries in Tally up to ' + dmy(itrDue) + '.', [{ k: 'nature', h: 'Nature of liability' }, { k: 'sec', h: 'Section' }, { k: 'open', h: 'A. Pre-existing on first day', f: 'money' }, { k: 'openPaid', h: 'A(a) paid during the year', f: 'money' }, { k: 'openUnpaid', h: 'A(b) not paid during the year', f: 'money' }, { k: 'close', h: 'B. Incurred in the year and outstanding at year-end', f: 'money' }, { k: 'paidB', h: 'B(a) paid on or before ' + dmy(itrDue), f: 'money' }, { k: 'unpaidB', h: 'B(b) not paid by that date', f: 'money' }], nature, { total: true }), X('26(ii) Indirect tax passed through the profit and loss account: ' + (led(/gst|duty|cess/i, /^(iexp|dexp)$/).filter(L => !/input/i.test(L.name) && Math.abs(periodDr(L)) > 0.5).length ? 'Yes. GST or duty ledgers carry a debit in the profit and loss account: ' + led(/gst|duty|cess/i, /^(iexp|dexp)$/).map(l => l.name).join(', ') : 'No. GST ledgers are in the balance sheet (duties and taxes), not in the profit and loss account.'))];
      } else { c.status = 'nil'; c.blocks = [X('Nil. No GST, TDS, PF, ESIC or other statutory payable ledger found.')]; }
    } out.push(c);
    c = C('27', '27', '(a) Amount of Central Value Added Tax credits availed or utilised; (b) treatment of outstanding credits in the profit and loss account');
    { const cv = led(/cenvat|excise|service tax|central value/i); if (cv.some(L => Math.abs(periodDr(L)) > 0.5 || Math.abs(L.close) > 0.5)) { c.status = 'auto'; c.blocks = [T('CENVAT / excise ledgers in the books', [{ k: 'particulars', h: 'Ledger' }, { k: 'amount', h: 'Movement in the year', f: 'money' }, { k: 'remarks', h: '' }], cv.map(L => ({ particulars: L.name, amount: r0(periodDr(L)), remarks: '' })))]; } else { c.status = 'nil'; c.blocks = [X('No. No CENVAT, excise or service-tax ledger found. Credits are under GST.')]; } } out.push(c);
    c = C('28', '28', 'Whether during the previous year the assessee has received any property, being share of a company not being a company in which the public are substantially interested, without consideration or for inadequate consideration (section 56(2)(viia))'); Object.assign(c, needIn('28', 'not identifiable from the books.')); out.push(c);
    c = C('29', '29', 'Whether any amount is to be included as income chargeable under the head Income from other sources as referred to in section 56(2)(viib) (A) and 56(2)(x) (B): consideration for issue of shares exceeding fair market value'); Object.assign(c, needIn('29', 'share issues at a premium and receipt of property are not identifiable from the books.')); out.push(c);
    c = C('30', '30', 'Details of any amount borrowed on hundi or any amount due thereon (including interest) repaid, otherwise than through an account payee cheque (section 69D)');
    { const h = led(/hundi/i); if (h.length) { c.status = 'auto'; c.blocks = [T('Hundi ledgers', [{ k: 'particulars', h: 'Ledger' }, { k: 'amount', h: 'Balance', f: 'money' }, { k: 'remarks', h: '' }], h.map(L => ({ particulars: L.name, amount: r0(L.close), remarks: '' })))]; } else { c.status = 'nil'; c.blocks = [X('Nil. No hundi ledger in the books.')]; } } out.push(c);
    c = C('30A', '30A', 'Whether primary adjustments to transfer price (section 92CE) have been made'); Object.assign(c, needIn('30A', 'international transactions are not tagged in the ledgers.')); out.push(c);
    c = C('30B', '30B', 'Whether the assessee has incurred expenditure during the previous year by way of interest or similar nature exceeding one crore rupees (section 94B: thin capitalisation)');
    { const fin = Object.values(M.ledgers).filter(L => /^(iexp|dexp)$/.test(L.cls) && /interest/i.test(L.name) && !/received|income/i.test(L.name)).reduce((a, L) => a + periodDr(L), 0); if (fin > 10000000) Object.assign(c, needIn('30B', 'interest in the books is ' + r0(fin).toLocaleString('en-IN') + ', above 1 crore, but whether it was paid to a non-resident associated enterprise is not in the books.')); else { c.status = 'nil'; c.blocks = [X('Nil. Interest expense in the books is ' + r0(fin).toLocaleString('en-IN') + ', not above Rs 1 crore.')]; } } out.push(c);
    c = C('30C', '30C', 'Whether the assessee has entered into an impermissible avoidance arrangement (section 96)'); Object.assign(c, needIn('30C', 'a matter of the auditor\'s inquiry, not of the books.')); out.push(c);
    // 31
    c = C('31', '31', '(a) Loans or deposits taken or accepted, exceeding Rs 20,000, otherwise than by account payee cheque / draft / electronic mode (section 269SS); (b) repayment of loans or deposits in cash above Rs 20,000 (section 269T); (c) receipts in cash of Rs 2 lakh or more (section 269ST; section 186(1) of the Act 2025); (d) loans or deposits accepted by a person other than banking mode', { ref2025: 'Section 186(1) for the 269ST item' });
    {
      // Loans from banks and financial institutions are outside sections 269SS / 269T (the lender is exempt), so they are not reported here.
      const FIre = /\b(bank|banking|bk|finance|financial|finserv|fincorp|nbfc|leasing|housing finance|hdfc|icici|sbi|axis|kotak|idbi|sidbi|nabard|pnb|canara|union bank|bob|iifl|bajaj fin|tata capital|mahindra fin|l&t fin|co-?operative|credit society|lic\b|government|govt)\b/i;
      const FIx = String(A.fi || '').split(/[,\n;]/).map(x => x.trim().toLowerCase()).filter(Boolean);
      const isFI = L => FIre.test(L.name) || FIx.some(x => L.name.toLowerCase().includes(x));
      const ld0 = Object.values(M.ledgers).filter(L => L.cls === 'loan' || (L.cls === 'otherliab' && /deposit|loan/i.test(L.name)) || /unsecured loan|loan from|deposit from/i.test(L.name) && /^(otherliab|loan)$/.test(L.cls));
      const ld = ld0.filter(L => !isFI(L)), fiOut = ld0.filter(isFI);
      const taken = [], repaid = [];
      ld.forEach(L => {
        let run = E.balanceAt(M, L, from), peak = -run;
        L.entries.forEach(e => {
          if (!inP(e.v.date)) return; run += e.l.amt; if (-run > peak) peak = -run;
          const v = e.v, cash = v.lines.some(x => M.ledgers[x.ledger].cls === 'cash'), bank = v.lines.some(x => M.ledgers[x.ledger].cls === 'bank');
          const mode = cash ? 'Cash' : bank ? 'Bank (account payee cheque or electronic: confirm)' : 'Journal entry, not through a bank (confirm)';
          const row = { lender: L.name, pan: L.pan || '', date: v.date, amount: r0(Math.abs(e.l.amt)), mode, vch: v.type + ' ' + v.no, violates: cash && Math.abs(e.l.amt) > 20000 ? 'Yes: cash above Rs 20,000' : '' };
          if (e.l.amt < 0 && Math.abs(e.l.amt) > 20000) taken.push(Object.assign(row, { peak: r0(peak) }));
          if (e.l.amt > 0 && e.l.amt > 20000) repaid.push(row);
        });
      });
      const cashR = (R.cash.flags || []).filter(f => /269ST/.test(f.rule));
      const bl = [];
      bl.push(taken.length ? T('31(a) Loans or deposits taken in the year above Rs 20,000', [{ k: 'lender', h: 'Name of lender / depositor' }, { k: 'pan', h: 'PAN' }, { k: 'date', h: 'Date', f: 'date' }, { k: 'amount', h: 'Amount taken', f: 'money' }, { k: 'peak', h: 'Maximum amount outstanding in the year', f: 'money' }, { k: 'mode', h: 'Mode (as seen in the voucher)' }, { k: 'violates', h: 'Taken in cash?' }, { k: 'vch', h: 'Voucher' }], taken, { total: false }) : X('31(a) Nil. No loan or deposit above Rs 20,000 taken in the year.'));
      bl.push(repaid.length ? T('31(b) Repayments above Rs 20,000', [{ k: 'lender', h: 'Name of payee' }, { k: 'pan', h: 'PAN' }, { k: 'date', h: 'Date', f: 'date' }, { k: 'amount', h: 'Amount repaid', f: 'money' }, { k: 'mode', h: 'Mode' }, { k: 'violates', h: 'In cash?' }, { k: 'vch', h: 'Voucher' }], repaid) : X('31(b) Nil.'));
      bl.push(cashR.length ? T('31(c) Receipts of Rs 2 lakh or more in cash in a day from one person', [{ k: 'date', h: 'Date', f: 'date' }, { k: 'who', h: 'Received from' }, { k: 'amt', h: 'Amount', f: 'money' }, { k: 'ref', h: 'Voucher' }], cashR) : X('31(c) Nil. No cash receipt of Rs 2 lakh or more found.'));
      if (fiOut.length) bl.push(X('Not reported above: loans from banks and financial institutions are outside sections 269SS / 269T (Tally ledgers: ' + fiOut.map(L => L.name).join(', ') + '). If a ledger is wrongly left out, or a private lender is wrongly treated as a bank, correct the list in "Assessee details".'));
      c.status = taken.length || repaid.length || cashR.length ? 'auto' : 'nil'; c.blocks = bl;
    } out.push(c);
    c = C('32', '32', '(a) Details of brought forward loss or depreciation allowance, in the following manner, to the extent available; (b) whether a change in shareholding has taken place (section 79); (c) speculation loss; (d) 73A'); Object.assign(c, needIn('32', 'losses of earlier years are not in the Tally books. Enter them from last year\'s return.')); out.push(c);
    c = C('33', '33', 'Section-wise details of deductions, if any, admissible under Chapter VI-A (sections 80C to 80U)'); Object.assign(c, needIn('33', 'deductions under Chapter VI-A are not in the books (a company claims none under the new regime).')); out.push(c);
    // 34
    c = C('34', '34', '(a) Whether the assessee is required to deduct or collect tax as per the provisions of Chapter XVII-B or XVII-BB (TDS and TCS: section 393 of the Income-tax Act, 2025); (b) statements of tax deducted or collected; (c) interest under section 201(1A) / 206C(7) (section 398 of the Act 2025)', { ref2025: 'Sections 393 and 398' });
    {
      const secs = {};
      D.rows.forEach(r => { const s = ST.SECBYID[r.sec] || {}; const k = r.sec; const o = secs[k] = secs[k] || { sec: r.secOld, old: s.old || r.sec, nature: s.name || r.nature, total: 0, req: 0, spec: 0, specTax: 0, less: 0, lessTax: 0, unpaid: 0 }; o.total += r.gross; o.req += r.gross; if (r.rate >= (s.rate || 0) - 0.01 || !s.rate) { o.spec += r.gross; o.specTax += r.tds; } else { o.less += r.gross; o.lessTax += r.tds; } o.unpaid += r.unpaid; });
      D.nonDed.forEach(n => { const s = ST.SEC.find(x => NEWLABx(x) === n.sec) || {}; const k = s.id || n.sec; const o = secs[k] = secs[k] || { sec: n.sec, old: s.old || '', nature: s.name || n.nature, total: 0, req: 0, spec: 0, specTax: 0, less: 0, lessTax: 0, unpaid: 0 }; o.total += n.gross; o.req += n.gross; });
      function NEWLABx(s) { return ST.secLabel(s); }
      const rows = Object.values(secs).map(o => ({ tan: A.tan || '', sec: o.sec, old: o.old, nature: o.nature, total: r0(o.total), req: r0(o.req), spec: r0(o.spec), specTax: r0(o.specTax), less: r0(o.less), lessTax: r0(o.lessTax), unpaid: r0(o.unpaid) }));
      const bl = [];
      bl.push(X('34(a) Yes. The assessee is required to deduct tax. ' + (A.tan ? '' : 'TAN is not in Tally: enter it in "Assessee details".')));
      bl.push(T('34(a) Section-wise details (columns 1 to 10 of the form). Amounts are from the vouchers; "required to be deducted" includes payments where no deduction was found.', [{ k: 'tan', h: '(1) TAN' }, { k: 'sec', h: '(2) Section (Income-tax Act 2025)' }, { k: 'old', h: 'Earlier section (Form 3CD for FY 2025-26)' }, { k: 'nature', h: '(3) Nature of payment' }, { k: 'total', h: '(4) Total amount of payment of the nature', f: 'money' }, { k: 'req', h: '(5) Amount on which tax was required to be deducted', f: 'money' }, { k: 'spec', h: '(6) Amount on which tax was deducted at the specified rate', f: 'money' }, { k: 'specTax', h: '(7) Tax deducted on (6)', f: 'money' }, { k: 'less', h: '(8) Amount on which tax was deducted at less than the specified rate', f: 'money' }, { k: 'lessTax', h: '(9) Tax deducted on (8)', f: 'money' }, { k: 'unpaid', h: '(10) Tax deducted not deposited', f: 'money' }], rows, { total: true, sumFrom: 4 }));
      const q = [1, 2, 3, 4].map(n => ({ tan: A.tan || '', form: newAct ? (n === 1 ? 'Form 138 / 140' : 'Form 138 / 140') : '24Q / 26Q', q: 'Q' + n, due: ST.qtrDue(fy, n), filed: FILED['Q' + n] || '', all: FILED['Q' + n] ? 'Yes' : '' }));
      bl.push(T('34(b) Statements of tax deducted: due date and date of furnishing (the date of filing is not in Tally: type it in the boxes below)', [{ k: 'tan', h: 'TAN' }, { k: 'form', h: 'Type of form' }, { k: 'q', h: 'Quarter' }, { k: 'due', h: 'Due date for furnishing', f: 'date' }, { k: 'filed', h: 'Date of furnishing' }, { k: 'all', h: 'Statement contains all transactions?' }], q));
      const intPaid = D.challans.reduce((a, x) => a + (x.interest || 0), 0);
      bl.push(X('34(c) Interest under section 398 (old 201(1A)) payable on late or short deduction or deposit: estimate by the TDS tab ' + r0(D.tot.int201).toLocaleString('en-IN') + '; interest or fee paid through challans in the year ' + r0(intPaid).toLocaleString('en-IN') + '. Check the interest paid with the challans.'));
      c.status = 'auto'; c.blocks = bl;
    } out.push(c);
    // 35 quantitative details
    c = C('35', '35', '(a) In the case of a trading concern, quantitative details of principal items of goods traded; (b) in the case of a manufacturing concern, raw materials, finished products and by-products');
    {
      const items = {}; (M.stockItems || []).forEach(r => { (items[r.item] = items[r.item] || []).push(r); });
      const names = Object.keys(items);
      if (names.length) {
        const snapAt = (arr, d) => { let v = null; arr.forEach(x => { if (x.date <= d) v = x; }); return v; };
        const rows = names.map(n => { const arr = items[n].sort((a, b) => a.date < b.date ? -1 : 1), o = snapAt(arr, addD(from, -1)), cl = snapAt(arr, to); const mv = (M.moves || []).filter(m => m.item === n && inP(m.date)); return { item: n, unit: arr[0].unit, open: o ? o.qty : 0, purch: sum(mv.filter(m => /purchase/i.test(m.base)), m => m.qty), sold: sum(mv.filter(m => /sales|delivery/i.test(m.base)), m => m.qty), closing: cl ? cl.qty : 0, cat: arr[0].parent }; });
        rows.forEach(r => { r.diff = r.open + r.purch - r.sold - r.closing; });
        c.status = 'auto'; c.blocks = [T('Item-wise quantities from the stock data (shortage or excess = opening + purchases - sales - closing; production and consumption by manufacturing vouchers are not read, so for a manufacturer treat this as indicative)', [{ k: 'item', h: 'Item name' }, { k: 'unit', h: 'Unit' }, { k: 'open', h: 'Opening stock', f: 'rnum' }, { k: 'purch', h: 'Purchases during the year', f: 'rnum' }, { k: 'sold', h: 'Sales during the year', f: 'rnum' }, { k: 'closing', h: 'Closing stock', f: 'rnum' }, { k: 'diff', h: 'Shortage / excess, if any', f: 'rnum' }], rows)];
      } else { c.status = 'na'; c.blocks = [X(NA + ': item-wise stock (quantities) is not in the Tally data extracted. Use the stock option in the Tally export.')]; }
    } out.push(c);
    c = C('36', '36', '(A) Whether the assessee has received any amount, being the consideration from shares exceeding fair market value: deemed dividend under section 2(22)(e) (B) buy-back of shares'); Object.assign(c, needIn('36', 'not identifiable from the ledgers.')); out.push(c);
    c = C('37', '37', 'Whether any cost audit was carried out; if yes, details'); Object.assign(c, needIn('37', 'whether a cost audit was carried out is not in the books.')); out.push(c);
    c = C('38', '38', 'Whether any audit was conducted under the Central Excise Act, 1944'); Object.assign(c, needIn('38', 'not in the books.')); out.push(c);
    c = C('39', '39', 'Whether any audit was conducted under section 72A of the Finance Act, 1994 in relation to valuation of taxable services'); Object.assign(c, needIn('39', 'not in the books.')); out.push(c);
    c = C('40', '40', 'Details regarding turnover, gross profit etc. for the previous year and the preceding previous year: as per Annexure B');
    c.status = 'auto'; c.blocks = [X('See Annexure B at the end of this report.')]; out.push(c);
    c = C('41', '41', 'Please furnish the details of demand raised or refund issued during the previous year under any tax law other than the Income-tax Act and the Wealth-tax Act'); Object.assign(c, needIn('41', 'demand and refund orders are not entered in the books (check the GST portal; a refund received appears in a bank entry).')); out.push(c);
    c = C('42', '42', 'Whether the assessee is required to furnish the statement in Form 61 or 61A or 61B (statement of financial transactions / reportable account)'); Object.assign(c, needIn('42', 'not in the books.')); out.push(c);
    c = C('43', '43', '(a) Whether the assessee or its parent entity or alternate reporting entity has opted to furnish report under section 286(2) (country-by-country report); (b) details'); Object.assign(c, needIn('43', 'not in the books (applies only to groups above the limit).')); out.push(c);
    // 44
    c = C('44', '44', 'Break-up of total expenditure of entities registered or not registered under the Goods and Services Tax');
    {
      let reg = 0, regGoodsExempt = 0, comp = 0, otherReg = 0, unreg = 0, total = 0;
      const nr = [];
      M.vouchers.forEach(V => {
        if (V.date < from || V.date > to) return;
        const ex = V.lines.filter(l => { const L = M.ledgers[l.ledger]; return /^(purchase|dexp|iexp)$/.test(L.cls) && l.amt > 0 && !/depreci|amorti/i.test(L.name); });
        const exAmt = sum(ex, l => l.amt) - sum(V.lines.filter(l => /^(purchase|dexp|iexp)$/.test(M.ledgers[l.ledger].cls) && l.amt < 0), l => -l.amt);
        if (!ex.length) return; total += exAmt;
        const party = V.party && M.ledgers[V.party] && /creditor|debtor|other/.test(M.ledgers[V.party].cls) ? M.ledgers[V.party] : (V.lines.map(l => M.ledgers[l.ledger]).find(L => L.cls === 'creditor'));
        const gst = party && /^\d{2}[A-Z0-9]{13}$/i.test(party.gstin || '');
        const taxed = V.lines.some(l => { const L = M.ledgers[l.ledger]; return L.cls === 'tax' && (L.gst === 'input' || L.gst === 'gst') && Math.abs(l.amt) > 0.5; });
        if (!gst) unreg += exAmt; else if (/composition/i.test(party.name + ' ' + party.parent)) comp += exAmt; else if (!taxed) regGoodsExempt += exAmt; else otherReg += exAmt;
      });
      const tot = reg = regGoodsExempt + comp + otherReg;
      c.status = 'auto';
      c.blocks = [T('Break-up of expenditure charged to the profit and loss account (vouchers where a purchase or expense ledger is debited)', [{ k: 'total', h: 'Total amount of expenditure incurred during the year', f: 'money' }, { k: 'ex', h: 'Relating to goods or services exempt from GST (registered supplier, no GST charged)', f: 'money' }, { k: 'comp', h: 'Relating to entities falling under the composition scheme', f: 'money' }, { k: 'oth', h: 'Relating to other registered entities', f: 'money' }, { k: 'reg', h: 'Total payment to registered entities', f: 'money' }, { k: 'unreg', h: 'Expenditure relating to entities not registered under GST', f: 'money' }], [{ total: r0(total), ex: r0(regGoodsExempt), comp: r0(comp), oth: r0(otherReg), reg: r0(tot), unreg: r0(unreg) }]), X('A supplier counts as registered when the party ledger has a GSTIN in Tally. Salaries, wages and payments entered straight to bank or cash with no party count as unregistered. Where a supplier ledger has no GSTIN the amount falls under unregistered even if the supplier is registered: add the GSTIN in Tally.')];
    } out.push(c);

    return out;
  }

  // Annexure B: turnover, gross profit etc. for this and the previous year
  function annexB(R, Rprev) {
    const m = R_ => {
      if (!R_ || !R_.pl) return null; const pl = R_.pl, cls = pl.byClass || {}, s = pl.totalSales;
      const direct = (cls.purchase || 0) + (cls.dexp || 0), gp = s + (pl.closingStock - pl.openingStock) - direct - 0, mat = cls.purchase || 0;
      return { sales: s, gp, gpPct: s ? gp / s * 100 : 0, np: pl.profit, npPct: s ? pl.profit / s * 100 : 0, stock: pl.closingStock, stockPct: s ? pl.closingStock / s * 100 : 0, mat, matPct: s ? mat / s * 100 : 0 };
    };
    const a = m(R), b = m(Rprev);
    const rows = [
      { p: 'Total turnover of the assessee', a: a && a.sales, b: b && b.sales, f: 'money' },
      { p: 'Gross profit / turnover', a: a && a.gpPct, b: b && b.gpPct, f: 'pct' },
      { p: 'Net profit / turnover', a: a && a.npPct, b: b && b.npPct, f: 'pct' },
      { p: 'Stock-in-trade / turnover', a: a && a.stockPct, b: b && b.stockPct, f: 'pct' },
      { p: 'Material consumed / finished goods produced (purchases of materials / turnover)', a: a && a.matPct, b: b && b.matPct, f: 'pct' }
    ];
    return { rows, cur: a, prev: b };
  }

  const api = { build, annexB, NA };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.TallyCD3 = api;
})(this);
