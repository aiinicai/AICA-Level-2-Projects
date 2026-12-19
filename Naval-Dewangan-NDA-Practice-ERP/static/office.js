// Office modules: filings, registers, billing, MIS, client 360 and the drafting desk. Uses the helpers in app.js.
const isProprietor = () => user.role === 'admin';
const money2 = n => '₹' + Number(n || 0).toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2});
const dateCell = (d, late) => d ? `<span class="${late ? 'late' : ''}">${dmy(d)}</span>` : '';
const area = (name, label, value, rows = 3) => `<label class="wide">${label}<textarea name="${name}" rows="${rows}">${esc(value)}</textarea></label>`;
const on = (sel, fn) => $$(sel).forEach(b => b.onclick = safely(() => fn(b.dataset)));
const monthIso = () => todayIso().slice(0, 7);
const addDays = n => { const d = new Date(todayIso()); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); };
let services = [], filingView = {month: '', client: '', who: '', status: 'open', matrix: false}, billTab = 'invoices', regFilter = {};

function messageLinks(r, subject, text) {
  let phone = String(r.phone || '').replace(/\D/g, ''); if (phone.length === 10) phone = '91' + phone;
  const full = `Dear ${r.contact_person || 'Sir/Madam'},\n\n${text}\n\nRegards,\n${firm.name}\n${firm.phone}`;
  return `<a class="btn link" target="_blank" rel="noopener" href="${esc(`https://wa.me/${phone}?text=${encodeURIComponent(full)}`)}">WhatsApp</a>` +
    `<a class="btn link" href="${esc(`mailto:${encodeURIComponent(r.email || '').replace('%40', '@')}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(full)}`)}">Email</a>`;
}
function alertList(rows) {
  const shown = rows.slice(0, 14);
  return table([['Module', a => `<a href="#${a.page}">${a.kind}</a>`], ['Client', a => esc(a.client)], ['What', a => esc(a.text)], ['Date', a => dateCell(a.due, a.late), 'nw'],
    ['', a => a.late ? tag('Overdue') : '', 'nw']], shown, 'Nothing is waiting.') + (rows.length > shown.length ? `<p class="small">${rows.length - shown.length} more in the modules.</p>` : '');
}

// ---------- services of a client ----------
async function servicesForm(c) {
  const [all, mine] = await Promise.all([api('/services'), api(`/clients/${c.id}/services`)]);
  const fee = Object.fromEntries(mine.map(m => [m.code, m.fee]));
  modal('Filings and fees: ' + esc(c.name), `<p class="wide small">Tick what the firm files for this client. The fee is per filing and is used for billing.</p>
    <div class="svc">${all.map(s => `<label><input type="checkbox" name="on_${s.code}" ${s.code in fee ? 'checked' : ''}><span>${esc(s.name)} <span class="small">${esc(s.due)}</span></span></label>
    <input name="fee_${s.code}" type="number" min="0" step="any" aria-label="Fee for ${esc(s.name)}" value="${fee[s.code] ?? ''}" placeholder="Fee ₹">`).join('')}</div>`,
    v => api(`/clients/${c.id}/services`, 'PUT', {services: all.filter(s => v['on_' + s.code]).map(s => ({code: s.code, fee: v['fee_' + s.code]}))}));
}

// ---------- filing calendar ----------
const FSTATES = ['Not started', 'Waiting for client', 'In progress', 'Ready for review', 'Filed', 'Not applicable'];
const SHORT = {'Not started': 'To do', 'Waiting for client': 'Client', 'In progress': 'Working', 'Ready for review': 'Review', 'Filed': 'Filed', 'Not applicable': 'N/A'};
const closed = f => ['Filed', 'Not applicable'].includes(f.status);
function filingForm(f) {
  modal(`${esc(f.service)}, ${esc(f.period_label)}`, `<p class="wide">${esc(f.client)}. Due ${dmy(f.due)}${f.due !== f.base_due ? ` (normal date ${dmy(f.base_due)})` : ''}.
    ${f.review ? 'Staff prepare and mark it Ready for review; the proprietor files it.' : 'No review by the proprietor is needed for this item.'}
    ${f.prepared_by ? '<br>Prepared by ' + esc(f.prepared_by) : ''}${f.reviewed_by ? ', reviewed by ' + esc(f.reviewed_by) + (f.reviewed_by === f.prepared_by ? ' (self-reviewed)' : '') : ''}</p>` +
    select('status', 'Status', FSTATES, f.status) + select('assigned_to', 'Assigned to', teamNames(f.assigned_to), f.assigned_to) +
    field('ack_no', 'Acknowledgement / challan no. (needed to file)', f.ack_no) + field('filed_on', 'Filed on', f.filed_on || todayIso(), 'type="date"') +
    area('remark', 'Remark or review point', f.remark), v => api('/filings/' + f.id, 'PUT', v));
}
function extendForm(f) {
  modal('Extend due date', `<p class="wide">${esc(f.service)}, ${esc(f.period_label)}. Normal date ${dmy(f.base_due)}. Every open filing with this date moves for all clients.</p>` +
    field('due', 'New due date', f.due, 'type="date" required') + field('notification', 'Notification / circular no.', '', 'required'),
    async v => { const r = await api('/extensions', 'POST', {...v, filing_id: f.id}); setTimeout(() => toast(`${r.moved} filing(s) moved.`), 50); });
}
VIEWS.filings = async () => {
  const w = filingView; w.month = w.month || monthIso();
  const {rows} = await api('/filings?month=' + w.month);
  const open = rows.filter(f => !closed(f));
  $('#main').innerHTML = cards([['Open', open.length, 'warn'], ['Overdue', open.filter(f => f.late).length, 'bad'], [isProprietor() ? 'Waiting for your review' : 'Waiting for review', open.filter(f => f.status === 'Ready for review').length, 'warn'], ['Filed, due this month', rows.filter(f => f.status === 'Filed').length, 'ok']]) +
    `<div class="panel"><h2>Filing calendar</h2><p class="sub">Returns and payments due in the month, with older open items. Dates come from the due-date master.</p>
    <div class="row">${field('month', 'Due in', w.month, 'type="month"')}
      ${select('status', 'Show', [['open', 'Open'], ['late', 'Overdue'], ['', 'Everything'], ...FSTATES], w.status)}
      ${select('client', 'Client', [['', 'All clients'], ...clientOptions()], w.client)}${select('who', 'Person', [['', 'Everyone'], ...team.map(t => t.name)], w.who)}
      <span class="sp"></span><button id="mx">${w.matrix ? 'Show list' : 'Show client grid'}</button><button class="pri" id="gen">Create work for this month</button></div><div id="list"></div></div>`;
  const pass = f => (!w.status || (w.status === 'open' ? !closed(f) : w.status === 'late' ? f.late : f.status === w.status)) && (!w.client || String(f.client_id) === w.client) && (!w.who || f.assigned_to === w.who);
  const draw = () => {
    if (w.matrix) {
      const scope = rows.filter(f => f.due.startsWith(w.month) && (!w.client || String(f.client_id) === w.client) && (!w.who || f.assigned_to === w.who));
      const codes = [...new Map(scope.map(f => [f.code, f.service])).entries()], names = [...new Set(scope.map(f => f.client))].sort();
      $('#list').innerHTML = !scope.length ? '<p class="empty">Nothing falls due in this month. Set filings in Client master, then create the work.</p>' :
        `<div class="scroll matrix"><table><thead><tr><th>Client</th>${codes.map(c => `<th>${esc(c[1])}</th>`).join('')}</tr></thead><tbody>${names.map(n => `<tr><td>${esc(n)}</td>${codes.map(([c]) => {
          const f = scope.find(f => f.client === n && f.code === c);
          return `<td>${f ? `<button class="link" data-f="${f.id}" aria-label="${esc(n + ', ' + f.service + ', ' + f.status)}"><span class="tag ${f.late ? 'bad' : f.status === 'Filed' ? 'ok' : f.status === 'Not applicable' ? '' : 'warn'}">${f.late ? 'Overdue' : SHORT[f.status]}</span></button>` : ''}</td>`;
        }).join('')}</tr>`).join('')}</tbody></table></div>`;
    } else {
      $('#list').innerHTML = table([['Client', f => esc(f.client)], ['Filing', f => `<b>${esc(f.service)}</b><br><span class="small">${esc(f.period_label)}</span>`], ['Due', f => dateCell(f.due, f.late) + (f.due !== f.base_due ? '<br><span class="small">extended</span>' : ''), 'nw'],
        ['Assigned to', f => esc(f.assigned_to)], ['Status', f => tag(f.status)], ['Filed', f => f.filed_on ? `${dmy(f.filed_on)}<br><span class="small">${esc(f.ack_no)}</span>` : '', 'nw'],
        ['Remind client', f => closed(f) ? '' : messageLinks(f, 'Reminder: ' + f.service, `${f.service} for ${f.period_label} of ${f.client} is due on ${dmy(f.due)}. Please send the pending details.`), 'nw'],
        ['', f => `<button class="link" data-f="${f.id}">Update</button>${isProprietor() && !closed(f) ? `<button class="link" data-x="${f.id}">Extend</button>` : ''}`, 'nw']], rows.filter(pass),
        rows.length ? 'No filings match.' : 'No filings yet. In Client master choose "Filings & fees" for a client, then create the work here.');
    }
    on('[data-f]', d => filingForm(rows.find(f => f.id == d.f))); on('[data-x]', d => extendForm(rows.find(f => f.id == d.x)));
  };
  draw();
  ['client', 'who', 'status'].forEach(n => $(`select[name=${n}]`).onchange = e => { w[n] = e.target.value; draw(); });
  $('input[name=month]').onchange = e => { w.month = e.target.value || monthIso(); route(); };
  $('#mx').onclick = () => { w.matrix = !w.matrix; route(); };
  $('#gen').onclick = safely(async () => { const r = await api('/filings/generate', 'POST', {month: w.month}); await route(); toast(r.created ? `${r.created} filing(s) created.` : 'Everything for this month is already there.'); });
};

// ---------- registers ----------
const picker = (r, label = 'Client *') => select('client_id', label, clientOptions(), r.client_id || check.client);
const REG = {
  leads: {title: 'Leads', add: 'Add lead', note: 'Enquiries from first contact to client. Converting a lead creates the client record.', status: 'stage',
    cols: [['Name', r => `<b>${esc(r.name)}</b><br><span class="small">${esc(r.contact_person)}</span>`], ['Services', r => esc(r.services)], ['Expected fee', r => inr(r.est_fee), 'n'], ['Source', r => esc(r.source)], ['Owner', r => esc(r.owner)],
      ['Follow up', r => dateCell(r.follow_up, r.follow_up && r.follow_up < todayIso() && !['Won', 'Lost'].includes(r.stage)), 'nw'], ['Stage', r => tag(r.stage)]],
    form: r => field('name', 'Name *', r.name, 'required') + field('contact_person', 'Contact person', r.contact_person) + field('phone', 'Mobile', r.phone) + field('email', 'Email', r.email, 'type="email"') +
      field('services', 'Services asked for', r.services) + field('est_fee', 'Expected yearly fee (₹)', r.est_fee, 'type="number" min="0" step="any"') + field('source', 'Source', r.source) + select('stage', 'Stage', ['New', 'Contacted', 'Proposal sent', 'Won', 'Lost'], r.stage) +
      field('follow_up', 'Follow up on', r.follow_up, 'type="date"') + select('owner', 'Owner', teamNames(r.owner), r.owner) + area('notes', 'Notes', r.notes),
    extra: r => isProprietor() && !r.client_id ? `<button class="link" data-convert="${r.id}">Make client</button>` : '',
    top: rows => cards([['Open leads', rows.filter(r => !['Won', 'Lost'].includes(r.stage)).length], ['Expected fees, open', inr(rows.filter(r => !['Won', 'Lost'].includes(r.stage)).reduce((a, r) => a + (r.est_fee || 0), 0)), 'ok'], ['Won', rows.filter(r => r.stage === 'Won').length, 'ok']])},
  documents: {title: 'Documents awaited', add: 'Add one item', note: 'What each client still has to send. Use a checklist to ask for a full set.', status: 'status',
    cols: [['Client', r => esc(r.client)], ['Document', r => `<b>${esc(r.item)}</b>`], ['For', r => esc(r.purpose)], ['Needed by', r => dateCell(r.needed_by, r.late), 'nw'], ['Received on', r => dmy(r.received_on), 'nw'], ['Status', r => tag(r.status)],
      ['Remind', r => r.status !== 'Pending' ? '' : messageLinks(r, 'Documents needed', `We still need these from ${r.client}:\n` + REG.documents.rows.filter(x => x.client_id === r.client_id && x.status === 'Pending').map(x => `- ${x.item}, by ${dmy(x.needed_by)}`).join('\n')), 'nw']],
    form: r => picker(r) + field('item', 'Document *', r.item, 'required') + field('purpose', 'For which work', r.purpose) + field('needed_by', 'Needed by *', r.needed_by || addDays(5), 'type="date" required') +
      select('status', 'Status', ['Pending', 'Received', 'Not required'], r.status) + field('received_on', 'Received on', r.received_on, 'type="date"') + area('notes', 'Notes', r.notes),
    extra: r => r.status === 'Pending' ? `<button class="link" data-got="${r.id}">Received</button>` : '', buttons: '<button id="chk">Use a checklist</button>'},
  notices: {title: 'Notices and hearings', add: 'Add notice', note: 'Every notice with its reply date. The drafting desk prepares a first draft of the reply.', status: 'status',
    cols: [['Client', r => esc(r.client)], ['Notice', r => `<b>${esc(r.law)}</b> ${r.section ? 's. ' + esc(r.section) : ''}<br><span class="small">${esc(r.ref_no)}, dated ${dmy(r.notice_date)}</span>`], ['Reply by', r => dateCell(r.reply_by, r.late), 'nw'], ['Hearing', r => dmy(r.hearing_on), 'nw'],
      ['Demand', r => inr(r.demand), 'n'], ['Assigned to', r => esc(r.assigned_to)], ['Notes', r => esc(r.notes)], ['Status', r => tag(r.status)]],
    form: r => picker(r) + select('law', 'Law', ['Income Tax', 'GST', 'TDS', 'ROC', 'Other'], r.law) + field('section', 'Section', r.section) + field('ref_no', 'DIN / reference no. *', r.ref_no, 'required') + field('notice_date', 'Notice date *', r.notice_date || todayIso(), 'type="date" required') +
      field('reply_by', 'Reply by *', r.reply_by || addDays(15), 'type="date" required') + field('hearing_on', 'Hearing on', r.hearing_on, 'type="date"') + field('demand', 'Demand (₹)', r.demand, 'type="number" min="0" step="any"') +
      select('assigned_to', 'Assigned to', teamNames(r.assigned_to), r.assigned_to) + select('status', 'Status', ['Open', 'Reply drafted', 'Replied', 'Closed'], r.status) + area('notes', 'Notes', r.notes),
    extra: r => r.status === 'Open' || r.status === 'Reply drafted' ? `<button class="link" data-draft="${r.id}">Draft reply</button>` : ''},
  udin: {title: 'UDIN register', add: 'Add signed document', note: 'A UDIN can be generated within 60 days of signing, counting both days. This register reminds; the UDIN itself is generated on the ICAI portal.', status: 'state',
    cols: [['Client', r => esc(r.client)], ['Document', r => `<b>${esc(r.document)}</b>`], ['Signed by', r => esc(r.signed_by)], ['Signed on', r => dmy(r.signed_on), 'nw'], ['UDIN', r => esc(r.udin) || '<span class="late">Not generated</span>', 'nw'], ['Last date', r => dateCell(r.last_date, r.alert && r.last_date < todayIso()), 'nw'],
      ['State', r => r.alert && r.last_date >= todayIso() ? `<span class="tag warn">${r.state}</span>` : tag(r.state)]],
    form: r => picker(r) + field('document', 'Document *', r.document, 'required') + select('signed_by', 'Signed by *', team.filter(t => t.role === 'admin').map(t => t.name).concat(r.signed_by && !team.some(t => t.role === 'admin' && t.name === r.signed_by) ? [r.signed_by] : []), r.signed_by) +
      field('signed_on', 'Signed on *', r.signed_on || todayIso(), 'type="date" required') + field('udin', 'UDIN (18 characters)', r.udin, 'maxlength="24"') + field('generated_on', 'Generated on', r.generated_on, 'type="date"') + area('notes', 'Notes', r.notes), extra: () => ''},
  dsc: {title: 'DSC register', add: 'Add DSC', note: 'Validity and custody of digital signature tokens. Never record the token password here.', status: 'state',
    cols: [['Client', r => esc(r.client)], ['Holder', r => `<b>${esc(r.holder)}</b>`], ['Valid to', r => dateCell(r.valid_to, r.state === 'Expired'), 'nw'], ['Custody', r => tag(r.custody)], ['Place', r => esc(r.location)], ['State', r => tag(r.state)]],
    form: r => picker(r) + field('holder', 'Holder *', r.holder, 'required') + field('valid_to', 'Valid to *', r.valid_to, 'type="date" required') + select('custody', 'Custody', ['In office', 'With client'], r.custody) + field('location', 'Box or place', r.location) + area('notes', 'Notes', r.notes), extra: () => ''},
  timesheets: {title: 'Timesheets', add: 'Add time', note: 'Staff see their own time, the proprietor sees everybody. Time and cost per hour feed the Practice MIS.', status: 'person',
    cols: [['Date', r => dmy(r.date), 'nw'], ['Person', r => esc(r.person)], ['Client', r => esc(r.client)], ['Work', r => esc(r.work)], ['Hours', r => r.hours, 'n'], ['Billable', r => r.billable]],
    form: r => picker(r) + field('date', 'Date *', r.date || todayIso(), 'type="date" required') + field('hours', 'Hours *', r.hours, 'type="number" min="0.25" max="16" step="0.25" required') + select('billable', 'Billable', ['Yes', 'No'], r.billable) + `<label class="wide">Work done *<input name="work" value="${esc(r.work)}" required></label>`,
    extra: () => '', top: rows => cards([['Hours today', rows.filter(r => r.date === todayIso()).reduce((a, r) => a + r.hours, 0)], ['Hours this month', rows.filter(r => r.date.startsWith(monthIso())).reduce((a, r) => a + r.hours, 0)],
      ['Billable this month', rows.filter(r => r.date.startsWith(monthIso()) && r.billable === 'Yes').reduce((a, r) => a + r.hours, 0), 'ok']])},
};
Object.entries(REG).forEach(([name, g]) => VIEWS[name] = async () => {
  const rows = g.rows = await api('/reg/' + name), needsClient = name !== 'leads';
  const states = [...new Set(rows.map(r => r[g.status]))].sort(), f = regFilter[name] = regFilter[name] || {state: '', q: ''};
  if (!states.includes(f.state)) f.state = '';
  const form = (r = {}) => needsClient && !clients.length ? toast('Add a client first.', true) : modal(r.id ? 'Edit' : g.add, g.form(r), v => api(`/reg/${name}${r.id ? '/' + r.id : ''}`, r.id ? 'PUT' : 'POST', v));
  $('#main').innerHTML = (g.top ? g.top(rows) : '') + `<div class="panel"><h2>${g.title}</h2><p class="sub">${g.note}</p><div class="row"><button class="pri" id="add">${g.add}</button>${g.buttons || ''}<span class="sp"></span>
    ${select('state', 'Show', [['', 'All'], ...states], f.state)}<label>Search<input id="find" value="${esc(f.q)}"></label></div><div id="list"></div></div>`;
  const draw = () => {
    const shown = rows.filter(r => (!f.state || r[g.status] === f.state) && Object.values(r).join(' ').toLowerCase().includes(f.q.toLowerCase()));
    $('#list').innerHTML = table([...g.cols, ['', r => `${g.extra(r)}<button class="link" data-edit="${r.id}">Edit</button>${isProprietor() || name === 'timesheets' ? `<button class="link" data-del="${r.id}">Delete</button>` : ''}`, 'nw']], shown.slice(0, 200), rows.length ? 'Nothing matches.' : 'Nothing here yet.') +
      (shown.length > 200 ? `<p class="small">First 200 of ${shown.length} shown. Use the search to narrow the list.</p>` : '');
    on('[data-edit]', d => form(rows.find(r => r.id == d.edit)));
    on('[data-del]', async d => { if (confirm('Delete this entry? This cannot be undone.')) { await api(`/reg/${name}/${d.del}`, 'DELETE'); route(); } });
    on('[data-got]', async d => { await api('/reg/documents/' + d.got, 'PUT', {status: 'Received'}); toast('Marked as received'); route(); });
    on('[data-convert]', async d => { if (confirm('Create a client from this lead?')) { await api(`/leads/${d.convert}/convert`, 'POST'); toast('Client created. Complete the PAN and GSTIN in Client master.'); route(); } });
    on('[data-draft]', d => { const n = rows.find(r => r.id == d.draft); check.client = String(n.client_id); draftPick = {kind: 'notice', notice: String(n.id)}; go('drafts'); });
  };
  draw(); $('#add').onclick = () => form();
  $('select[name=state]').onchange = e => { f.state = e.target.value; draw(); }; $('#find').oninput = e => { f.q = e.target.value; draw(); };
  if ($('#chk')) $('#chk').onclick = safely(async () => {
    if (!clients.length) return toast('Add a client first.', true);
    const lists = await api('/checklists');
    modal('Ask for a full set', picker({}) + select('checklist', 'Checklist', Object.keys(lists)) + field('needed_by', 'Needed by', addDays(5), 'type="date" required') + `<p class="wide small" id="items"></p>`, v => api('/checklists', 'POST', v));
    const s = $('#dlg select[name=checklist]'), show = () => $('#items').textContent = lists[s.value].join(', '); s.onchange = show; show();
  });
});

// ---------- advance tax ----------
VIEWS.advtax = async () => {
  const now = new Date(), fy = now.getFullYear() - (now.getMonth() < 3 ? 1 : 0), y = Math.max(fy, 2026);
  $('#main').innerHTML = `<div class="panel"><h2>Advance tax planner</h2><p class="sub">Instalments and interest under s.425 and s.424, Income-tax Act 2025 [old s.234C and 234B]. For regular taxpayers; not for presumptive cases, or income such as capital gains that arises late in the year.</p>
    <form class="row">${select('fy', 'Tax year', [0, 1, 2].map(k => [y + k, `${y + k}-${String(y + k + 1).slice(2)}`]), y)}${field('tax', 'Estimated tax for the year (₹)', '', 'type="number" min="0" step="any" required')}${field('credits', 'TDS and TCS (₹)', '0', 'type="number" min="0" step="any"')}
    ${['Paid by 15 June', 'Paid 16 June to 15 Sep', 'Paid 16 Sep to 15 Dec', 'Paid 16 Dec to 15 March'].map((l, i) => field('paid' + (i + 1), l + ' (₹)', '0', 'type="number" min="0" step="any"')).join('')}
    ${field('balance_on', 'Balance will be paid on', (y + 1) + '-07-15', 'type="date" required')}<button class="pri">Calculate</button></form><div id="taxOut"></div></div>`;
  $('#main form').onsubmit = safely(async e => {
    e.preventDefault();
    const r = await api('/advance-tax', 'POST', values(e.target));
    $('#taxOut').innerHTML = !r.liable ? '<p class="empty">Tax after TDS is below ₹10,000. Advance tax is not payable.</p>' :
      cards([['Tax after TDS and TCS', inr(r.net)], ['Interest s.425', inr(r.deferment), r.deferment ? 'bad' : 'ok'], [`Interest s.424, ${r.months} month(s)`, inr(r.default), r.default ? 'bad' : 'ok'], ['Balance tax', inr(r.balance), 'warn']]) +
      table([['Due date', x => dmy(x.due), 'nw'], ['Up to', x => x.percent + '%', 'n'], ['Should be paid', x => inr(x.target), 'n'], ['Paid so far', x => inr(x.paid), 'n'], ['Shortfall', x => inr(x.short), 'n'], ['Interest', x => inr(x.interest), 'n']], r.rows) +
      '<p class="small">No interest for the first two instalments if at least 12% and 36% is paid. The calculation assumes that later instalments are exactly as typed above.</p>';
  });
};

// ---------- client 360 ----------
VIEWS.client360 = async () => {
  if (!clients.length) { $('#main').innerHTML = '<p class="empty">Add a client first.</p>'; return; }
  const pick = pickClient(), d = await api(`/clients/${check.client}/360`), c = d.client, h = d.health;
  const open = d.filings.filter(f => !closed(f)), due = d.invoices.reduce((a, i) => a + i.due, 0);
  $('#main').innerHTML = `<div class="panel"><div class="row">${pick}<span class="sp"></span><button id="rep">Client report</button><button id="draft">Draft a letter</button></div>
      <h2>${esc(c.name)}</h2><p class="sub">${[c.entity_type, c.city, c.pan && 'PAN ' + c.pan, c.gstin && 'GSTIN ' + c.gstin, c.contact_person, c.assigned_to && 'Handled by ' + c.assigned_to].filter(Boolean).map(esc).join(' · ')}</p>
      ${cards([[`Health score: ${h.band}`, h.score + ' / 100', h.band === 'Good' ? 'ok' : h.band === 'Watch' ? 'warn' : 'bad'], ['Open filings', open.length, 'warn'], ['Overdue filings', open.filter(f => f.late).length, 'bad'], ['Hours spent', d.hours], ...(isProprietor() ? [['Fees outstanding', inr(due), due ? 'warn' : 'ok']] : [])])}
      ${h.reasons.length ? `<p><b>Why not 100:</b> ${h.reasons.map(r => `${esc(r.reason)} ${r.count} (−${r.marks})`).join(', ')}.</p>` : '<p>No weak area found.</p>'}</div>
    <div class="two"><div class="panel"><h2>Filings</h2>${table([['Filing', f => `${esc(f.service)}<br><span class="small">${esc(f.period_label)}</span>`], ['Due', f => dateCell(f.due, f.late), 'nw'], ['Status', f => tag(f.status)]], [...open, ...d.filings.filter(closed).reverse()].slice(0, 12), 'No filings set.')}</div>
    <div class="panel"><h2>Tasks</h2>${table([['Task', t => esc(t.title)], ['Due', t => dateCell(t.due_date, t.status !== 'Done' && t.due_date < todayIso()), 'nw'], ['Status', t => tag(t.status)]], d.tasks)}</div>
    <div class="panel"><h2>Notices</h2>${table([['Notice', n => `${esc(n.law)} ${esc(n.ref_no)}`], ['Reply by', n => dateCell(n.reply_by, n.late), 'nw'], ['Status', n => tag(n.status)]], d.notices, 'No notices.')}</div>
    <div class="panel"><h2>Documents awaited</h2>${table([['Document', x => esc(x.item)], ['Needed by', x => dateCell(x.needed_by, x.late), 'nw'], ['Status', x => tag(x.status)]], d.documents, 'Nothing awaited.')}</div>
    <div class="panel"><h2>Compliance checks</h2>${table([['Area', x => esc(x.area)], ['Finding', x => esc(x.note)]], d.checks, 'No check has been run.')}</div>
    ${isProprietor() ? `<div class="panel"><h2>Invoices</h2>${table([['Invoice', i => esc(i.no || 'Draft')], ['Date', i => dmy(i.date), 'nw'], ['Total', i => inr(i.total), 'n'], ['Outstanding', i => inr(i.due), 'n'], ['Status', i => tag(i.state)]], d.invoices, 'No invoices.')}</div>` : ''}</div>`;
  $('select[name=client]').onchange = e => { check.client = e.target.value; route(); };
  $('#rep').onclick = () => go('report'); $('#draft').onclick = () => go('drafts');
};

// ---------- billing ----------
function invoiceForm(inv = {}) {
  if (!clients.length) return toast('Add a client first.', true);
  const lines = [...(inv.lines || []), {}, {}, {}].slice(0, Math.max(4, (inv.lines || []).length + 1));
  modal(inv.id ? 'Edit draft invoice' : 'New invoice', (inv.id ? `<p class="wide">${esc(inv.client)}</p>` : picker(inv)) + field('date', 'Invoice date', inv.date || todayIso(), 'type="date" required') +
    field('pos', 'Place of supply: state code (blank = from GSTIN)', inv.pos, 'maxlength="2" pattern="[0-9]{2}"') +
    `<div class="lines"><span class="small">Description</span><span class="small">SAC</span><span class="small">Fee before GST (₹)</span>${lines.map((l, i) => `<input name="d${i}" aria-label="Description ${i + 1}" value="${esc(l.description)}"><input name="s${i}" aria-label="SAC ${i + 1}" value="${esc(l.sac || '998231')}"><input name="a${i}" aria-label="Fee ${i + 1}" type="number" min="0" step="any" value="${esc(l.amount)}">`).join('')}</div>`,
    v => api(inv.id ? '/invoices/' + inv.id : '/invoices', inv.id ? 'PUT' : 'POST', {...v, lines: lines.map((_, i) => ({description: v['d' + i], sac: v['s' + i], amount: v['a' + i]}))}));
}
function receiptForm(i) {
  const tds = Math.round(i.taxable * 0.1);
  modal('Receipt against ' + esc(i.no), `<p class="wide">${esc(i.client)}. Outstanding ${money2(i.due)}. If the client deducts TDS at 10% on the fee, it is ${inr(tds)}.</p>` + field('date', 'Received on', todayIso(), 'type="date" required') + field('amount', 'Amount received (₹)', i.due, 'type="number" min="0" step="any" required') +
    field('tds', 'TDS deducted by client (₹)', '0', 'type="number" min="0" step="any"') + select('mode', 'Mode', ['Bank transfer', 'UPI', 'Cheque', 'Cash']) + field('ref', 'Reference no.', ''), v => api('/receipts', 'POST', {...v, invoice_id: i.id}));
}
async function showInvoice(id) {
  const {invoice: i, firm: f} = await api('/invoices/' + id);
  $('#main').innerHTML = `<div class="panel"><div class="row noprint"><button id="back">Back to billing</button><button class="pri" id="print">Print / Save as PDF</button></div>
    <div class="paper"><div class="lh"><h2>${esc(f.name)}</h2><p>Chartered Accountants${f.frn ? ' · FRN ' + esc(f.frn) : ''}<br>${esc(f.address)}<br>${esc(f.email)} · ${esc(f.phone)}${f.gstin ? '<br>GSTIN ' + esc(f.gstin) : ''}</p></div>
    <h3>${f.gstin ? 'Tax invoice' : 'Invoice'}${i.status !== 'Issued' ? ' (' + i.status.toUpperCase() + ')' : ''}</h3>
    <div class="row"><p>Billed to<br><b>${esc(i.client)}</b><br>${esc(i.city)}${i.gstin ? '<br>GSTIN ' + esc(i.gstin) : ''}</p><span class="sp"></span><p>Invoice no. <b>${esc(i.no || 'given on issue')}</b><br>Date ${dmy(i.date)}<br>Place of supply: state code ${esc(i.pos)}</p></div>
    ${table([['Description', l => esc(l.description)], ['SAC', l => esc(l.sac)], ['Amount', l => money2(l.amount), 'n']], i.lines)}
    <div class="totals"><div><span>Taxable value</span><span>${money2(i.taxable)}</span></div>${i.igst ? `<div><span>IGST ${f.gst_rate}%</span><span>${money2(i.igst)}</span></div>` : i.cgst ? `<div><span>CGST ${f.gst_rate / 2}%</span><span>${money2(i.cgst)}</span></div><div><span>SGST ${f.gst_rate / 2}%</span><span>${money2(i.sgst)}</span></div>` : ''}<div class="sum"><span>Total</span><span>${money2(i.total)}</span></div></div>
    <p>${esc(i.words)}</p><p class="small">Tax payable under reverse charge: No. ${f.bank ? 'Pay to: ' + esc(f.bank) : ''}</p><p style="text-align:right;margin-top:40px">For ${esc(f.name)}<br><br><br>Authorised signatory</p></div></div>`;
  $('#back').onclick = route; $('#print').onclick = () => window.print();
}
VIEWS.billing = async () => {
  const d = await api('/billing'), inv = d.invoices, due = inv.reduce((a, i) => a + i.due, 0);
  const tabs = {invoices: 'Invoices', unbilled: `Filed, not billed (${d.unbilled.reduce((a, u) => a + u.count, 0)})`, ageing: 'Outstanding by age', receipts: 'Receipts'};
  $('#main').innerHTML = cards([['Outstanding', inr(due), 'warn'], ['Over 90 days', inr(inv.filter(i => i.age > 90).reduce((a, i) => a + i.due, 0)), 'bad'], ['Filed, not billed', inr(d.unbilled.reduce((a, u) => a + u.amount, 0)), 'warn'], ['Drafts', inv.filter(i => i.status === 'Draft').length]]) +
    `<div class="panel"><h2>Billing</h2><div class="row tabs">${Object.entries(tabs).map(([k, v]) => `<button data-t="${k}" class="${k === billTab ? 'on' : ''}">${v}</button>`).join('')}<span class="sp"></span><button class="pri" id="add">New invoice</button></div><div id="list"></div></div>`;
  const body = {
    invoices: () => table([['Invoice', i => `<b>${esc(i.no || 'Draft')}</b>`, 'nw'], ['Date', i => dmy(i.date), 'nw'], ['Client', i => esc(i.client)], ['Total', i => inr(i.total), 'n'], ['Outstanding', i => inr(i.due), 'n'], ['Status', i => tag(i.state)],
      ['', i => `<button class="link" data-see="${i.id}">View</button>` + (i.status === 'Draft' ? `<button class="link" data-edit="${i.id}">Edit</button><button class="link" data-issue="${i.id}">Issue</button><button class="link" data-cancel="${i.id}">Delete</button>` :
        i.status === 'Issued' ? (i.due > 0 ? `<button class="link" data-pay="${i.id}">Receipt</button>` : '') + (i.settled ? '' : `<button class="link" data-cancel="${i.id}">Cancel</button>`) : ''), 'nw']], inv, 'No invoices yet.'),
    unbilled: () => '<p>Work that is filed and has a fee, but is not on an invoice.</p>' + table([['Client', u => esc(u.client)], ['Filings', u => u.count, 'n'], ['Fees', u => inr(u.amount), 'n'], ['', u => `<button class="link" data-make="${u.client_id}">Make draft invoice</button>`, 'nw']], d.unbilled, 'All filed work is billed.'),
    ageing: () => table([['Client', a => esc(a.client)], ...d.buckets.map(b => [b, a => a[b] ? inr(a[b]) : '', 'n']), ['Total', a => `<b>${inr(a.total)}</b>`, 'n'], ['Remind', a => messageLinks(a, 'Fees outstanding', `Our records show professional fees of ${inr(a.total)} outstanding from ${a.client}. Please arrange the payment, or tell us if it is already paid.`), 'nw']], d.ageing, 'Nothing is outstanding.'),
    receipts: () => table([['Date', r => dmy(r.date), 'nw'], ['Client', r => esc(r.client)], ['Invoice', r => esc(r.no), 'nw'], ['Received', r => inr(r.amount), 'n'], ['TDS', r => inr(r.tds), 'n'], ['Mode', r => esc(r.mode)], ['Reference', r => esc(r.ref)], ['', r => `<button class="link" data-rdel="${r.id}">Remove</button>`]], d.receipts, 'No receipts yet.'),
  };
  $('#list').innerHTML = body[billTab]();
  const find = id => inv.find(i => i.id == id);
  $('#add').onclick = () => invoiceForm(); on('[data-t]', x => { billTab = x.t; route(); });
  on('[data-see]', x => showInvoice(x.see)); on('[data-edit]', x => invoiceForm(find(x.edit))); on('[data-pay]', x => receiptForm(find(x.pay)));
  on('[data-issue]', async x => { if (confirm('Issue this invoice? It gets a number and cannot be edited after that.')) { const r = await api(`/invoices/${x.issue}/issue`, 'POST'); toast('Issued as ' + r.no); route(); } });
  on('[data-cancel]', x => { const i = find(x.cancel);
    modal(i.status === 'Draft' ? 'Delete draft' : 'Cancel ' + esc(i.no), i.status === 'Draft' ? '<p class="wide">The draft is deleted and its work becomes unbilled again.</p>' : `<p class="wide">The number stays in the series as cancelled.</p>` + field('reason', 'Reason', '', 'required'), v => api(`/invoices/${i.id}/cancel`, 'POST', v)); });
  on('[data-make]', async x => { await api('/invoices/from-work', 'POST', {client_id: +x.make}); billTab = 'invoices'; await route(); toast('Draft made. Check it and issue it.'); });
  on('[data-rdel]', async x => { if (confirm('Remove this receipt? The invoice becomes outstanding again.')) { await api('/receipts/' + x.rdel, 'DELETE'); route(); } });
};

// ---------- MIS ----------
VIEWS.mis = async () => {
  const m = await api('/mis'), top = Math.max(1, ...m.trend.flatMap(t => [t.billed, t.collected])), hrs = Math.max(1, ...m.team.map(t => t.hours));
  $('#main').innerHTML = cards([[`Fees billed, ${m.fy}`, inr(m.billed)], ['Collected', inr(m.collected), 'ok'], ['Outstanding', inr(m.outstanding), 'warn'], ['Filed, not billed', inr(m.unbilled), 'warn'], ['Filed on time', m.on_time === null ? 'No data' : m.on_time + '%', 'ok']]) +
    `<div class="row"><a class="btn" href="/api/mis/export">Export to Excel</a></div><div class="two">
    <div class="panel"><h2>Billed and collected, six months</h2><div class="bars">${m.trend.map(t => `<span>${t.label}</span><span><i style="width:${t.billed / top * 100}%"></i><i class="two" style="width:${t.collected / top * 100}%;margin-top:2px"></i></span><span class="n">${inr(t.billed)}<br>${inr(t.collected)}</span>`).join('')}</div><p class="key"><i></i>Billed before GST<i class="two"></i>Collected, with GST</p></div>
    <div class="panel"><h2>Team hours, last 30 days</h2><div class="bars">${m.team.map(t => `<span>${esc(t.name)}</span><span><i style="width:${t.hours / hrs * 100}%"></i></span><span class="n">${t.hours} h, ${t.hours ? Math.round(t.billable / t.hours * 100) : 0}% billable</span>`).join('')}</div></div></div>
    <div class="panel"><h2>Filed on time</h2>${table([['Area', x => esc(x.module)], ['Filed', x => x.filed, 'n'], ['On time', x => x.on_time, 'n'], ['Share', x => Math.round(x.on_time / x.filed * 100) + '%', 'n']], m.modules, 'Nothing filed this year yet.')}</div>
    <div class="panel"><h2>Clients: fees against cost of time</h2><p class="sub">Lowest margin first. Fees are before GST, for the current year.</p>${table([['Client', c => esc(c.client)], ['Fees', c => inr(c.fees), 'n'], ['Hours', c => c.hours, 'n'], ['Cost of time', c => inr(c.cost), 'n'],
      ['Margin', c => `<span class="${c.margin < 0 ? 'late' : ''}">${inr(c.margin)}</span>`, 'n'], ['Outstanding', c => inr(c.outstanding), 'n'], ['Health', c => `${c.score} ${tag(c.band)}`, 'nw']], m.clients)}</div>`;
};

// ---------- drafting desk ----------
let draftPick = {kind: 'notice', notice: ''};
VIEWS.drafts = async () => {
  if (!clients.length) { $('#main').innerHTML = '<p class="empty">Add a client first.</p>'; return; }
  const pick = pickClient(), [kinds, notices] = await Promise.all([api('/drafts'), api('/reg/notices')]), mine = notices.filter(n => String(n.client_id) === check.client);
  $('#main').innerHTML = `<div class="panel"><h2>Drafting desk</h2><p class="sub">Letters are prepared on this server from your records and the firm's templates. No AI or outside service is used, and nothing leaves the server.</p>
    <form class="row">${select('kind', 'Draft', Object.entries(kinds), draftPick.kind)}${pick}${select('notice_id', 'Notice', mine.length ? mine.map(n => [n.id, `${n.law} ${n.ref_no}`]) : [['', 'None recorded']], draftPick.notice)}
    <label style="flex:1 1 100%">Points to add (optional, one on each line)<textarea name="extra" rows="3"></textarea></label><button class="pri">Prepare draft</button></form></div>
    <div class="panel" id="work" hidden><h2 id="subject"></h2><p id="confirm"></p><textarea class="big" id="letter" style="min-height:460px" aria-label="Draft letter"></textarea><div class="row" style="margin-top:10px"><button id="copy">Copy draft</button></div></div>`;
  const form = $('#main form'), sync = () => $('select[name=notice_id]').closest('label').hidden = form.kind.value !== 'notice';
  sync(); form.kind.onchange = () => { draftPick.kind = form.kind.value; sync(); $('#work').hidden = true; };
  $('select[name=client]').onchange = e => { check.client = e.target.value; draftPick.notice = ''; route(); };
  form.onsubmit = safely(async e => {
    e.preventDefault(); const v = values(form);
    const r = await api('/drafts', 'POST', {...v, client_id: +check.client, notice_id: +v.notice_id || null});
    $('#work').hidden = false; $('#subject').textContent = r.subject; $('#letter').value = r.text;
    $('#confirm').textContent = r.to_confirm ? `Complete the ${r.to_confirm} place(s) marked [TO CONFIRM], then have it reviewed before it goes out.` : 'Read it once before sending.';
  });
  $('#copy').onclick = safely(async () => {
    const box = $('#letter');
    if (navigator.clipboard) await navigator.clipboard.writeText(box.value); else { box.select(); document.execCommand('copy'); }  // plain http on the office network
    toast('Copied');
  });
};

// ---------- firm profile and activity ----------
VIEWS.firm = async () => {
  const f = await api('/firm');
  $('#main').innerHTML = `<div class="panel"><h2>Firm profile</h2><p class="sub">Printed on reports and invoices. The project ships with sample details.</p><form><div class="form">${field('name', 'Firm name', f.name, 'required')}${field('frn', 'Firm registration no.', f.frn)}${field('address', 'Address', f.address)}${field('email', 'Email', f.email, 'type="email"')}
    ${field('phone', 'Phone', f.phone)}${field('gstin', 'GSTIN (blank = no GST on invoices)', f.gstin, 'maxlength="15"')}${field('gst_rate', 'GST rate on fees (%)', f.gst_rate, 'type="number" min="0" max="40" step="any"')}${field('bank', 'Bank details for invoices', f.bank)}</div><button class="pri">Save</button></form></div>`;
  $('#main form').onsubmit = safely(async e => { e.preventDefault(); await api('/firm', 'PUT', values(e.target)); await start(); toast('Saved'); });
};
VIEWS.activity = async () => {
  $('#main').innerHTML = `<div class="panel"><h2>Activity log</h2><p class="sub">The latest 200 changes: who, what and when.</p>${table([['When', a => esc(a.at), 'nw'], ['Who', a => esc(a.person)], ['What', a => esc(a.action)]], await api('/activity'))}</div>`;
};

safely(start)();
