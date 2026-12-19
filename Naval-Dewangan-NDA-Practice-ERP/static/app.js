const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const inr = n => n === null || n === undefined ? '' : '₹' + Number(n).toLocaleString('en-IN', {maximumFractionDigits: 0});
const dmy = s => s ? s.slice(0, 10).split('-').reverse().join('-') : '';
const todayIso = () => { const d = new Date(); return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };
const yearEndIso = () => { const d = new Date(); return (d.getMonth() > 2 ? d.getFullYear() + 1 : d.getFullYear()) + '-03-31'; };
const STATUSES = ['Pending', 'In progress', 'Waiting on client', 'Done'];
const GOOD = ['Matched', 'Paid in time', 'Within limit', 'In time', 'Not yet due', 'Not covered', 'Done', 'Active',
  'Filed', 'Not applicable', 'Received', 'Not required', 'Replied', 'Closed', 'Won', 'Paid', 'Valid', 'Generated', 'In office', 'Good'];
const WARN = ['Probable match', 'Paid late', 'Pending', 'Check data', 'In progress', 'Waiting on client', 'Inactive', 'Medium',
  'Not started', 'Waiting for client', 'Ready for review', 'Open', 'Reply drafted', 'New', 'Contacted', 'Proposal sent', 'Part paid', 'Draft', 'Expiring soon', 'With client', 'Watch'];
const tag = s => `<span class="tag ${GOOD.includes(s) || s === 'Low' ? 'ok' : WARN.includes(s) ? 'warn' : 'bad'}">${esc(s)}</span>`;
let user, firm, team = [], clients = [], taskFilter = {status: 'open', who: '', client: ''}, check = {client: '', kind: 'gst'};

function toast(msg, bad) {
  const t = $('#toast'); t.textContent = msg; t.className = bad ? 'err' : ''; t.hidden = false;
  clearTimeout(toast.timer); toast.timer = setTimeout(() => t.hidden = true, bad ? 7000 : 3500);
}
async function api(path, method = 'GET', data) {
  const opt = {method, headers: {'X-Requested-With': 'nda'}};
  if (data instanceof FormData) opt.body = data;
  else if (data) { opt.body = JSON.stringify(data); opt.headers['Content-Type'] = 'application/json'; }
  const res = await fetch('/api' + path, opt);
  const out = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && user) { user = null; start(); }
    throw new Error(out.error || 'Request failed');
  }
  return out;
}
const safely = fn => async (...a) => { try { await fn(...a); } catch (e) { toast(e.message, true); } };
const table = (cols, rows, empty = 'Nothing here yet.') => !rows.length ? `<p class="empty">${empty}</p>` :
  `<div class="scroll"><table><thead><tr>${cols.map(c => `<th class="${c[2] || ''}">${c[0]}</th>`).join('')}</tr></thead>
   <tbody>${rows.map(r => `<tr>${cols.map(c => `<td class="${c[2] || ''}">${c[1](r)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
const cards = a => `<div class="cards">${a.map(([l, v, c]) => `<div class="card ${c || ''}"><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join('')}</div>`;
const options = (list, value) => list.map(o => { const [v, l] = Array.isArray(o) ? o : [o, o]; return `<option value="${esc(v)}" ${String(v) === String(value ?? '') ? 'selected' : ''}>${esc(l)}</option>`; }).join('');
const field = (name, label, value, extra = '') => `<label>${label}<input name="${name}" value="${esc(value)}" ${extra}></label>`;
const select = (name, label, list, value) => `<label>${label}<select name="${name}">${options(list, value)}</select></label>`;
const values = form => Object.fromEntries(new FormData(form));

function modal(title, inner, onSave) {
  const d = $('#dlg');
  d.innerHTML = `<form><h2>${title}</h2><div class="form">${inner}</div><div class="row"><span class="sp"></span><button type="button" data-x>Cancel</button><button class="pri">Save</button></div></form>`;
  $('[data-x]', d).onclick = () => d.close();
  $('form', d).onsubmit = safely(async e => { e.preventDefault(); await onSave(values(e.target)); d.close(); toast('Saved'); route(); });
  d.showModal();
}

// ---------- sign in ----------
async function start() {
  const s = await api('/session'); user = s.user; firm = s.firm;
  $('#nav').hidden = !user; $('#who').innerHTML = '';
  if (!user) return signIn(s);
  $('#who').innerHTML = `<span>${esc(user.name)}</span><button id="out">Sign out</button>`;
  $('#out').onclick = safely(async () => { await api('/logout', 'POST'); user = null; start(); });
  route();
}
function signIn(s) {
  const setup = s.needs_setup;
  $('#main').innerHTML = setup && !s.can_set_up ? '<div class="panel login">Create the first account on the server computer itself.</div>' :
    `<form class="panel login"><h2>${setup ? 'Create the proprietor account' : 'Sign in'}</h2>
     ${setup ? field('name', 'Your name', '', 'required') : ''}${field('username', 'Username', '', 'required autocomplete="username"')}
     ${field('password', setup ? 'Password (8 or more characters)' : 'Password', '', 'type="password" required')}
     ${setup && s.needs_code ? field('code', 'Setup code', '', 'required') : ''}
     <button class="pri">${setup ? 'Create account' : 'Sign in'}</button></form>`;
  const f = $('#main form');
  if (f) f.onsubmit = safely(async e => { e.preventDefault(); await api(setup ? '/setup' : '/login', 'POST', values(f)); location.hash = '#dashboard'; start(); });
}

// ---------- pages ----------
// group: [page, label, proprietor only]
const MENU = {
  Overview: [['dashboard', 'Dashboard']],
  Clients: [['clients', 'Client master'], ['client360', 'Client 360'], ['leads', 'Leads'], ['documents', 'Documents']],
  Work: [['filings', 'Filing calendar'], ['tasks', 'Task manager'], ['timesheets', 'Timesheets'], ['notices', 'Notices']],
  Assurance: [['checks', 'Compliance checks'], ['report', 'Client report'], ['advtax', 'Advance tax'], ['udin', 'UDIN register'], ['dsc', 'DSC register']],
  Practice: [['billing', 'Billing', 1], ['mis', 'Practice MIS', 1], ['drafts', 'Drafting desk']],
  Office: [['settings', 'Team & integrations'], ['firm', 'Firm profile', 1], ['activity', 'Activity log', 1]],
};
const allowed = p => Object.values(MENU).flat().some(([k, , proprietor]) => k === p && (!proprietor || user.role === 'admin'));
const go = page => { location.hash === '#' + page ? route() : location.hash = '#' + page; };
// One page is drawn at a time: a slow page must not appear over the one opened after it.
let drawing = null, again = false;
function route() {
  again = true;
  drawing = drawing || (async () => { try { while (again) { again = false; await drawPage(); } } finally { drawing = null; } })();
  return drawing;
}
async function drawPage() {
  if (!user) return;
  const page = allowed(location.hash.slice(1)) ? location.hash.slice(1) : 'dashboard';
  $('#nav').innerHTML = Object.entries(MENU).map(([group, items]) => `<h4>${group}</h4>` + items.filter(i => allowed(i[0]))
    .map(([k, v]) => `<a href="#${k}" ${k === page ? 'class="on" aria-current="page"' : ''}>${v}</a>`).join('')).join('');
  await safely(async () => {
    [clients, team] = await Promise.all([api('/clients'), api('/team')]);
    await VIEWS[page]();
  })();
}
window.onhashchange = () => { if ($('#dlg').open) $('#dlg').close(); scrollTo(0, 0); route(); };

async function loadDemo() {
  const d = $('#dlg');
  d.innerHTML = `<h2>Load demo data</h2><p>This adds 8 demo employees, 15 clients, 19 tasks, and fictitious entries in every module. Earlier demo data is replaced. Your own data is not touched.</p>
    <div class="row"><span class="sp"></span><button type="button" data-x>Cancel</button><button class="pri" id="go">Load demo data</button></div>`;
  $('[data-x]', d).onclick = () => d.close();
  $('#go', d).onclick = async () => {
    const go = $('#go', d); go.disabled = true; go.textContent = 'Loading...';
    try {
      const r = await api('/demo', 'POST');
      d.innerHTML = `<h2>Demo data loaded</h2><p>${r.clients} clients are ready. Demo staff usernames:<br><code>${esc(r.users.join(', '))}</code></p>
        <p>Password for all of them (write it down now):<br><code>${esc(r.password)}</code></p>
        <p class="small">Remove the demo staff under Team &amp; integrations after the presentation.</p>
        <div class="row"><span class="sp"></span><button class="pri" id="ok">Open dashboard</button></div>`;
      $('#ok', d).onclick = () => { d.close(); location.hash === '#dashboard' ? route() : location.hash = '#dashboard'; };
    } catch (e) {
      d.close(); toast(e.message, true);
    }
  };
  d.showModal();
}
const clientOptions = () => clients.map(c => [c.id, c.name]);
const teamNames = current => ['', ...new Set([...team.map(t => t.name), current || ''].filter(Boolean))].map(n => [n, n || 'Unassigned']);
const VIEWS = {};

VIEWS.dashboard = async () => {
  const [d, alerts] = await Promise.all([api('/dashboard'), api('/alerts')]);
  $('#main').innerHTML = cards([['Active clients', d.clients], ['Open tasks', d.open, 'warn'], ['Overdue tasks', d.overdue, 'bad'], ['Tasks due in 7 days', d.week, 'warn']]) +
    (!d.clients && user.role === 'admin' ? '<div class="panel"><p>New here? Load fictitious clients, tasks and check results to try everything.</p><button class="pri" id="demo">Load demo data</button></div>' : '') +
    `<div class="panel"><h2>Action list, all modules</h2><p class="sub">Overdue items, and what falls due in the next few days.</p>${alertList(alerts)}</div>
     <div class="two"><div class="panel"><h2>Tasks due this week</h2>${table([['Client', t => esc(t.client)], ['Task', t => esc(t.title)], ['Due', t => dmy(t.due_date), 'nw'], ['Status', t => t.due_date < todayIso() ? tag('Overdue') : tag(t.status)]], d.due, 'Nothing due this week.')}</div>
     <div class="panel"><h2>Team workload</h2>${table([['Person', w => esc(w.who)], ['Open', w => w.open, 'n'], ['Overdue', w => w.overdue, 'n']], d.workload)}</div></div>
     <div class="panel"><h2>Compliance exposure (latest checks)</h2>${table([['Client', x => esc(x.client)], ['Area', x => esc(x.area)], ['Amount at risk', x => x.amount, 'n'], ['Exceptions', x => x.exceptions, 'n'], ['As on', x => dmy(x.as_on), 'nw']], d.exposure, 'No exceptions recorded.')}</div>`;
  const demo = $('#demo');
  if (demo) demo.onclick = safely(loadDemo);
};

function clientForm(c = {}) {
  modal(c.id ? 'Edit client' : 'Add client',
    field('name', 'Client name *', c.name, 'required') + select('entity_type', 'Constitution', ['', 'Individual', 'Proprietorship', 'Partnership', 'LLP', 'Company', 'Trust', 'Society', 'HUF'], c.entity_type) +
    field('pan', 'PAN', c.pan, 'maxlength="10"') + field('gstin', 'GSTIN', c.gstin, 'maxlength="15"') +
    field('contact_person', 'Contact person', c.contact_person) + field('phone', 'Mobile', c.phone) +
    field('email', 'Email', c.email, 'type="email"') + field('city', 'City', c.city) +
    field('services', 'Services', c.services) + select('tax_audit', 'Tax audit applies', ['No', 'Yes'], c.tax_audit) + select('assigned_to', 'Handled by', teamNames(c.assigned_to), c.assigned_to) +
    select('status', 'Status', ['Active', 'Inactive'], c.status) + `<label class="wide">Notes<textarea name="notes">${esc(c.notes)}</textarea></label>`,
    v => api(c.id ? '/clients/' + c.id : '/clients', c.id ? 'PUT' : 'POST', v));
}
VIEWS.clients = async () => {
  $('#main').innerHTML = `<div class="panel"><h2>Client master</h2><div class="row"><button class="pri" id="add">Add client</button>
    <button id="imp">Import from Excel</button><input type="file" id="file" accept=".xlsx,.csv" hidden>
    <a class="btn" href="/api/template">Input template</a><a class="btn" href="/api/export">Export to Excel</a><span class="sp"></span><input id="find" placeholder="Search name, PAN, GSTIN, city"></div><div id="list"></div></div>`;
  const draw = () => {
    const q = $('#find').value.toLowerCase();
    const rows = clients.filter(c => [c.name, c.pan, c.gstin, c.city, c.contact_person].join(' ').toLowerCase().includes(q));
    $('#list').innerHTML = table([['Client', c => `<b>${esc(c.name)}</b><br><span class="small">${esc(c.entity_type)} ${esc(c.city)}</span>`],
      ['PAN / GSTIN', c => `${esc(c.pan)}<br>${esc(c.gstin)}`], ['Contact', c => `${esc(c.contact_person)}<br>${esc(c.phone)}`], ['Services', c => esc(c.services)],
      ['Handled by', c => esc(c.assigned_to)], ['Open tasks', c => c.open_tasks, 'n'], ['Status', c => tag(c.status)],
      ['', c => `<button class="link" data-view="${c.id}">Open 360</button>${user.role === 'admin' ? `<button class="link" data-svc="${c.id}">Filings & fees</button>` : ''}<button class="link" data-edit="${c.id}">Edit</button>${user.role === 'admin' ? `<button class="link" data-del="${c.id}">Delete</button>` : ''}`, 'nw']], rows, 'No clients yet. Add one or import your list.');
    $$('[data-view]').forEach(b => b.onclick = () => { check.client = b.dataset.view; go('client360'); });
    $$('[data-svc]').forEach(b => b.onclick = safely(() => servicesForm(clients.find(c => c.id == b.dataset.svc))));
    $$('[data-edit]').forEach(b => b.onclick = () => clientForm(clients.find(c => c.id == b.dataset.edit)));
    $$('[data-del]').forEach(b => b.onclick = safely(async () => {
      const c = clients.find(c => c.id == b.dataset.del);
      if (!confirm(`Delete ${c.name} with all its tasks and check results? This cannot be undone.`)) return;
      await api('/clients/' + c.id, 'DELETE'); route();
    }));
  };
  draw(); $('#find').oninput = draw; $('#add').onclick = () => clientForm(); $('#imp').onclick = () => $('#file').click();
  $('#file').onchange = safely(async e => {
    const fd = new FormData(); fd.append('file', e.target.files[0]);
    const r = await api('/clients/import', 'POST', fd);
    await route();
    toast(`${r.added} client(s) added. ${r.skipped.length ? 'Skipped: ' + r.skipped.join(' | ') : ''}`, r.skipped.length > 0);
  });
};

const taskBody = t => Object.fromEntries(['client_id', 'title', 'category', 'assigned_to', 'due_date', 'priority', 'status', 'notes'].map(k => [k, t[k] ?? '']));
function taskForm(t = {}) {
  if (!clients.length) return toast('Add a client first.', true);
  modal(t.id ? 'Edit task' : 'Add task',
    select('client_id', 'Client *', clientOptions(), t.client_id) + field('title', 'Task *', t.title, 'required') +
    select('category', 'Category', ['GST', 'TDS', 'Income Tax', 'Audit', 'ROC', 'Other'], t.category) + select('assigned_to', 'Assigned to', teamNames(t.assigned_to), t.assigned_to) +
    field('due_date', 'Due date *', t.due_date || todayIso(), 'type="date" required') + select('priority', 'Priority', ['High', 'Medium', 'Low'], t.priority || 'Medium') +
    select('status', 'Status', STATUSES, t.status) + `<label class="wide">Notes<textarea name="notes" rows="4">${esc(t.notes)}</textarea></label>`,
    v => api(t.id ? '/tasks/' + t.id : '/tasks', t.id ? 'PUT' : 'POST', v));
}
function reminder(t) {
  return `Dear ${t.contact_person || 'Sir/Madam'},\n\nReminder for ${t.client}: ${t.title}, due on ${dmy(t.due_date)}. Please share the pending details.\n\nRegards,\n${firm.name}\n${firm.phone}`;
}
function contactLinks(t) {
  let phone = String(t.phone || '').replace(/\D/g, '');
  if (phone.length === 10) phone = '91' + phone;
  const wa = `https://wa.me/${phone}?text=${encodeURIComponent(reminder(t))}`;
  const mail = `mailto:${encodeURIComponent(t.email || '').replace('%40', '@')}?subject=${encodeURIComponent('Reminder: ' + t.title)}&body=${encodeURIComponent(reminder(t))}`;
  return `<a class="btn link" target="_blank" rel="noopener" href="${esc(wa)}">WhatsApp</a><a class="btn link" href="${esc(mail)}">Email</a>`;
}
VIEWS.tasks = async () => {
  const tasks = await api('/tasks');
  $('#main').innerHTML = `<div class="panel"><h2>Task manager</h2><div class="row"><button class="pri" id="add">Add task</button>
    ${select('status', 'Status', [['open', 'All open'], ['overdue', 'Overdue'], ['', 'Everything'], ...STATUSES], taskFilter.status)}
    ${select('who', 'Person', [['', 'Everyone'], ...team.map(t => t.name)], taskFilter.who)}
    ${select('client', 'Client', [['', 'All clients'], ...clientOptions()], taskFilter.client)}
    <span class="sp"></span><a class="btn" href="/api/calendar.ics">Add to calendar (.ics)</a></div><div id="list"></div></div>`;
  const draw = () => {
    const f = taskFilter, today = todayIso();
    const rows = tasks.filter(t => (!f.status || (f.status === 'open' ? t.status !== 'Done' : f.status === 'overdue' ? t.status !== 'Done' && t.due_date < today : t.status === f.status))
      && (!f.who || t.assigned_to === f.who) && (!f.client || String(t.client_id) === f.client));
    $('#list').innerHTML = table([['Client', t => esc(t.client)], ['Task', t => `<b>${esc(t.title)}</b>${t.source === 'Check' ? ' <span class="tag warn">from check</span>' : ''}<br><span class="small">${esc(t.notes)}</span>`],
      ['Category', t => esc(t.category)], ['Assigned to', t => esc(t.assigned_to)], ['Assigned by', t => esc(t.assigned_by)], ['Due', t => `${dmy(t.due_date)}${t.status !== 'Done' && t.due_date < today ? '<br>' + tag('Overdue') : ''}`, 'nw'],
      ['Priority', t => tag(t.priority)], ['Status', t => `<select data-status="${t.id}">${options(STATUSES, t.status)}</select>`],
      ['Remind client', contactLinks, 'nw'], ['', t => `<button class="link" data-edit="${t.id}">Edit</button><button class="link" data-del="${t.id}">Delete</button>`, 'nw']], rows, 'No tasks match.');
    $$('[data-edit]').forEach(b => b.onclick = () => taskForm(tasks.find(t => t.id == b.dataset.edit)));
    $$('[data-del]').forEach(b => b.onclick = safely(async () => { if (confirm('Delete this task? This cannot be undone.')) { await api('/tasks/' + b.dataset.del, 'DELETE'); route(); } }));
    $$('[data-status]').forEach(s => s.onchange = safely(async () => {
      const t = tasks.find(t => t.id == s.dataset.status);
      await api('/tasks/' + t.id, 'PUT', {...taskBody(t), status: s.value}); toast('Status updated'); route();
    }));
  };
  draw(); $('#add').onclick = () => taskForm();
  ['status', 'who', 'client'].forEach(n => $(`select[name=${n}]`).onchange = e => { taskFilter[n] = e.target.value; draw(); });
};

const KINDS = {
  gst: ['GST 2B match', 'Purchase register against GSTR-2B.', [['books', 'Purchase register'], ['gstr2b', 'GSTR-2B']]],
  msme: ['MSME 45-day', 's.37(2)(g), Income-tax Act 2025 [old s.43B(h)], with MSMED Act interest. Micro and small suppliers, traders excluded.', [['msme', 'MSME payables']]],
  cash: ['Cash limits', 'Same-day cash totals per person. Statutory exceptions need manual review.', [['cash', 'Cash transactions']]],
  tds: ['TDS interest', 's.398, Income-tax Act 2025 [old s.201(1A)]. 1% late deduction, 1.5% late deposit.', [['tds', 'TDS register']]],
};
const num = v => inr(v), txt = k => r => esc(r[k]), money = k => r => num(r[k]);
const COLS = {
  gst: [['Supplier', txt('party')], ['GSTIN', txt('gstin')], ['Inv (books)', txt('inv_books')], ['Inv (2B)', txt('inv_2b')], ['ITC books', money('tax_books'), 'n'], ['ITC 2B', money('tax_2b'), 'n'], ['Status', r => tag(r.status)], ['Action', txt('action')]],
  msme: [['Supplier', txt('vendor')], ['Type', txt('category')], ['Invoice', txt('inv')], ['Amount', money('amount'), 'n'], ['Due date', txt('due'), 'nw'], ['Paid on', txt('paid'), 'nw'], ['Days late', txt('delay'), 'n'], ['Interest', money('interest'), 'n'], ['Disallowance', money('disallow'), 'n'], ['Status', r => tag(r.status)], ['Action', txt('action')]],
  cash: [['Date', txt('date'), 'nw'], ['Person', txt('party')], ['Nature', r => esc(r.type.replace('_', ' '))], ['Entries', txt('count'), 'n'], ['Day total', money('amount'), 'n'], ['Limit', txt('limit')], ['Section', txt('sec')], ['Consequence', txt('effect')], ['Status', r => tag(r.status)]],
  tds: [['Deductee', txt('party')], ['Nature', txt('nature')], ['TDS', money('amount'), 'n'], ['Deducted', txt('deducted'), 'nw'], ['Deposit due', txt('due'), 'nw'], ['Deposited', txt('deposited'), 'nw'], ['Interest 1%', money('i1'), 'n'], ['Interest 1.5%', money('i2'), 'n'], ['Total', money('total'), 'n'], ['Status', r => tag(r.status)], ['Action', txt('action')]],
};
function pickClient() {
  if (!clients.some(c => String(c.id) === check.client)) check.client = clients.length ? String((clients.find(c => c.name.includes('(Demo)')) || clients[0]).id) : '';
  return select('client', 'Client', clientOptions(), check.client);
}
VIEWS.checks = async () => {
  if (!clients.length) { $('#main').innerHTML = '<p class="empty">Add a client first, in Client master.</p>'; return; }
  const picker = pickClient();
  const {runs} = await api('/checks/' + check.client);
  const [, note, files] = KINDS[check.kind], saved = runs.find(r => r.kind === check.kind);
  $('#main').innerHTML = `<div class="panel"><div class="row">${picker}<span class="sp"></span><button id="mk">Create tasks from exceptions</button><a class="btn" href="/api/template">Input template</a></div>
    <div class="row tabs">${Object.entries(KINDS).map(([k, v], i) => `<button data-k="${k}" class="${k === check.kind ? 'on' : ''}">${i + 1}. ${v[0]}</button>`).join('')}</div><p>${note}</p>
    <form class="row">${files.map(([k, l]) => `<label>${l} (.xlsx or .csv)<input type="file" name="${k}" accept=".xlsx,.csv" required></label>`).join('')}
    ${field('as_on', 'As-on date', todayIso(), 'type="date" required')}${field('year_end', 'Year end', yearEndIso(), 'type="date" required')}
    ${check.kind === 'gst' ? field('tolerance', 'Tolerance (₹)', '1', 'type="number" min="0" step="any"') : ''}<button class="pri">Run check</button></form>
    ${saved ? `<p class="small">Last saved run: as on ${dmy(saved.as_on)}, by ${esc(saved.run_by)} at ${esc(saved.created_at)}</p>` + cards(saved.result.cards) + table(COLS[check.kind], saved.result.rows) : '<p class="empty">No result saved for this client yet.</p>'}</div>`;
  $('select[name=client]').onchange = e => { check.client = e.target.value; route(); };
  $$('[data-k]').forEach(b => b.onclick = () => { check.kind = b.dataset.k; route(); });
  $('#main form').onsubmit = safely(async e => {
    e.preventDefault();
    const fd = new FormData(e.target); fd.append('client_id', check.client);
    await api('/checks/' + check.kind, 'POST', fd); toast('Check saved'); route();
  });
  $('#mk').onclick = safely(async () => { const r = await api(`/checks/${check.client}/tasks`, 'POST'); toast(`${r.created} task(s) created, ${r.updated} updated.`); });
};

const AREA = {gst: 'GST input tax credit', msme: 'MSME payments', cash: 'Cash transactions', tds: 'TDS compliance'};
VIEWS.report = async () => {
  if (!clients.length) { $('#main').innerHTML = '<p class="empty">Add a client first.</p>'; return; }
  const picker = pickClient();
  const {client, runs} = await api('/checks/' + check.client);
  $('#main').innerHTML = `<div class="panel"><div class="row noprint">${picker}<button class="pri" id="print">Print / Save as PDF</button>${runs.length ? `<a class="btn" href="/api/checks/${client.id}/export">Export to Excel</a>` : ''}</div>
    ${!runs.length ? '<p class="empty">Run at least one compliance check for this client.</p>' : `<div class="paper"><div class="lh"><h2>${esc(firm.name)}</h2><p>Chartered Accountants${firm.frn ? ' · FRN ' + esc(firm.frn) : ''}<br>${esc(firm.address)}<br>${esc(firm.email)} · ${esc(firm.phone)}</p></div>
    <h3>Compliance health report</h3><p>Client: <b>${esc(client.name)}</b>${client.gstin ? '<br>GSTIN: ' + esc(client.gstin) : ''}</p>
    ${table([['Area', r => AREA[r.kind]], ['As on', r => dmy(r.as_on), 'nw'], ['Observation', r => esc(r.result.note)], ['Recommended action', r => esc(r.result.action)]], runs)}
    <p class="small">Prepared from data supplied by the client, using rule-based checks. Exceptions and exemptions need professional review. This is a draft for discussion and not an audit opinion.</p></div>`}</div>`;
  $('select[name=client]').onchange = e => { check.client = e.target.value; route(); };
  $('#print').onclick = () => window.print();
};

VIEWS.settings = async () => {
  const admin = user.role === 'admin';
  $('#main').innerHTML = `<div class="two"><div class="panel"><h2>Team</h2>${table([['Name', t => esc(t.name)], ['Username', t => esc(t.username)], ['Role', t => t.role === 'admin' ? 'Proprietor' : 'Staff'], ...(admin ? [['Cost per hour', t => `<button class="link" data-rate="${t.id}">${inr(t.cost_rate)}</button>`, 'n']] : []),
      ['', t => !admin || t.id === user.id ? '' : t.role === 'staff' ? `<button class="link" data-role="${t.id}" data-to="admin">Give full rights</button><button class="link" data-del="${t.id}">Remove</button>` : `<button class="link" data-role="${t.id}" data-to="staff">Make staff</button>`, 'nw']], team)}
    ${admin ? `<h3 style="margin-top:16px">Add a team member</h3><form class="row">${field('name', 'Name', '', 'required')}${field('username', 'Username', '', 'required')}${field('password', 'Password', '', 'type="password" required autocomplete="new-password"')}${select('role', 'Role', [['staff', 'Staff'], ['admin', 'Proprietor (full rights)']], 'staff')}<button class="pri">Add</button></form>` : ''}</div>
    <div class="panel"><h2>Integrations</h2><p><b>Excel:</b> import clients and check data; export clients, tasks and reports.</p><p><b>Calendar:</b> task due dates as an .ics file for Google Calendar or Outlook.</p>
    <p><b>WhatsApp and email:</b> ready-written reminders from the task list. You review and press send.</p><p><b>Privacy:</b> the ERP uses no AI or cloud service. All data stays in the database on this server.</p><p><b>ERP feed:</b> read-only task list at <code>${esc(location.origin)}/api/v1/tasks</code></p>
    ${admin ? '<button id="token">Create new API token</button><p id="tokenOut"></p><p><b>Demo:</b> fictitious employees, clients, tasks and compliance results.</p><button id="demoBtn">Load / reload demo data</button><p><b>Backup:</b> a full copy of the database. Keep it safe, it holds client data.</p><a class="btn" href="/api/backup">Download backup</a>' : ''}</div></div>`;
  const f = $('#main form');
  if (f) f.onsubmit = safely(async e => { e.preventDefault(); await api('/team', 'POST', values(f)); toast('Team member added'); route(); });
  $$('[data-del]').forEach(b => b.onclick = safely(async () => { if (confirm('Remove this person\'s login?')) { await api('/team/' + b.dataset.del, 'DELETE'); route(); } }));
  $$('[data-role]').forEach(b => b.onclick = safely(async () => { await api('/team/' + b.dataset.role, 'PUT', {role: b.dataset.to}); toast('Role changed'); route(); }));
  $$('[data-rate]').forEach(b => b.onclick = () => {
    const t = team.find(t => t.id == b.dataset.rate);
    modal('Cost per hour: ' + esc(t.name), field('rate', 'Cost per hour (₹), used in Practice MIS', t.cost_rate, 'type="number" min="0" step="any" required'), v => api(`/team/${t.id}/rate`, 'PUT', v));
  });
  if ($('#demoBtn')) $('#demoBtn').onclick = safely(loadDemo);
  const tk = $('#token');
  if (tk) tk.onclick = safely(async () => { const r = await api('/token', 'POST'); $('#tokenOut').innerHTML = `Copy now, it is shown once (any older token stops working):<br><code>${esc(r.token)}</code>`; });
};

