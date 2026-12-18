import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';
import { today } from '../src/config.js';
import { createTestApp } from './support.js';

let server, base, ctx, now, types, people, locations;

before(async () => {
  ctx = await createTestApp();
  server = ctx.app.listen(0);
  await new Promise((resolve) => server.once('listening', resolve));
  base = `http://localhost:${server.address().port}/api`;
  now = today(ctx.config);
  const byKey = (rows, key) => Object.fromEntries(rows.map((row) => [row[key], row]));
  types = byKey((await call('viewer', 'GET', '/asset-types')).body, 'code');
  people = byKey((await call('viewer', 'GET', '/people')).body, 'employee_code');
  locations = (await call('viewer', 'GET', '/locations')).body;
});
after(async () => {
  server.close();
  await ctx.pglite.close();
});

async function call(role, method, path, body) {
  const form = body instanceof FormData;
  const response = await fetch(base + path, {
    method,
    headers: {
      ...(role && { authorization: `Bearer demo-${role}` }),
      ...(body && !form && { 'content-type': 'application/json' }),
    },
    body: form ? body : body && JSON.stringify(body),
  });
  const isJson = response.headers.get('content-type')?.includes('json');
  return { status: response.status, body: isJson ? await response.json() : await response.text() };
}

let serial = 0;
async function newAsset(extra = {}) {
  const { status, body } = await call('it_staff', 'POST', '/assets', {
    type_id: types.LAP.id, make: 'Test', model: 'Model', serial_number: `T-${++serial}`, condition: 'new',
    custom_values: { ram: '16 GB' }, ...extra,
  });
  assert.equal(status, 201, JSON.stringify(body));
  return body;
}
const addDays = (date, days) => new Date(Date.parse(date) + days * 86_400_000).toISOString().slice(0, 10);
const issue = (id, person, date = now) =>
  call('it_staff', 'POST', `/assets/${id}/issue`, { person_id: person.id, issued_on: date, issue_condition: 'good' });
const getAsset = async (id) => (await call('viewer', 'GET', `/assets/${id}`)).body;
const repair = (id, extra = {}) =>
  call('it_staff', 'POST', `/assets/${id}/maintenance`, { type: 'repair', issue: 'Broken', cost: 100, opened_on: now, ...extra });

test('login is required and inactive users are refused', async () => {
  assert.equal((await call(null, 'GET', '/assets')).status, 401);
  assert.equal((await call('nobody', 'GET', '/assets')).status, 401);
  const users = (await call('admin', 'GET', '/users')).body;
  const viewer = users.find((u) => u.role === 'viewer');
  const save = (active) => call('admin', 'PUT', `/users/${viewer.id}`, { full_name: viewer.full_name, role: 'viewer', active });
  assert.equal((await save(false)).status, 200);
  assert.equal((await call('viewer', 'GET', '/assets')).status, 403);
  await save(true);
  assert.equal((await call('viewer', 'GET', '/assets')).status, 200);
});

test('every role is limited to its own actions', async () => {
  const { id } = await newAsset();
  const editing = [
    ['POST', '/assets'], ['PUT', `/assets/${id}`], ['PUT', `/assets/${id}/purchase`], ['POST', `/assets/${id}/issue`],
    ['POST', `/assets/${id}/return`], ['POST', `/assets/${id}/transfer`], ['POST', `/assets/${id}/move`],
    ['POST', `/assets/${id}/maintenance`], ['PUT', '/maintenance/1'], ['POST', `/assets/${id}/attachments`],
    ['POST', '/assets/import'], ['GET', '/assets/import/template'], ['POST', '/people'], ['PUT', '/people/1'],
    ['POST', '/vendors'], ['PUT', '/vendors/1'],
  ];
  const administration = [
    ['POST', `/assets/${id}/retire`], ['POST', `/assets/${id}/restore`], ['POST', '/asset-types'], ['PUT', '/asset-types/1'],
    ['POST', '/locations'], ['PUT', '/locations/1'], ['GET', '/users'], ['POST', '/users'], ['PUT', '/users/x'],
    ['POST', '/users/x/reset-link'], ['GET', '/audit-log'],
  ];
  const body = (method) => (method === 'GET' ? undefined : {});
  for (const [method, path] of [...editing, ...administration]) {
    assert.equal((await call('viewer', method, path, body(method))).status, 403, `viewer ${method} ${path}`);
  }
  for (const [method, path] of administration) {
    assert.equal((await call('it_staff', method, path, body(method))).status, 403, `it_staff ${method} ${path}`);
  }
  for (const [method, path] of editing) {
    assert.notEqual((await call('it_staff', method, path, body(method))).status, 403, `it_staff ${method} ${path}`);
  }
});

test('asset numbers follow the type and are never reused', async () => {
  const first = await newAsset();
  const second = await newAsset();
  assert.match(first.asset_number, /^LAP-\d{4}$/);
  assert.equal(Number(second.asset_number.slice(4)), Number(first.asset_number.slice(4)) + 1);
  const type = types.LAP;
  const renamed = await call('admin', 'PUT', `/asset-types/${type.id}`, { name: type.name, code: 'XYZ', fields: type.fields, active: true });
  assert.equal(renamed.status, 409);
});

test('serial numbers are unique within a make, ignoring capitals', async () => {
  await newAsset({ make: 'Acme', serial_number: 'ABC1' });
  const same = await call('it_staff', 'POST', '/assets', {
    type_id: types.LAP.id, make: 'ACME', model: 'M', serial_number: 'abc1', custom_values: { ram: '8 GB' },
  });
  assert.equal(same.status, 409);
  assert.ok(same.body.fields.serial_number);
  await newAsset({ make: 'Other', serial_number: 'ABC1' });
  await newAsset({ make: 'Acme', serial_number: '' });
  await newAsset({ make: 'Acme', serial_number: '' });
});

test('extra fields are checked against the asset type', async () => {
  const create = (custom_values) => call('it_staff', 'POST', '/assets', { type_id: types.LAP.id, make: 'A', model: 'B', custom_values });
  assert.equal((await create({})).body.fields['custom_values.ram'], 'Required');
  assert.match((await create({ ram: '7 GB' })).body.fields['custom_values.ram'], /Choose one of/);
  const { id } = await newAsset({ custom_values: { ram: '16 GB', unknown: 'ignored' } });
  assert.deepEqual((await getAsset(id)).custom_values, { ram: '16 GB' });
});

test('issue, transfer and return keep one custodian and the full history', async () => {
  const { id } = await newAsset();
  assert.equal((await getAsset(id)).status, 'in_stock');
  assert.equal((await issue(id, people.E001, addDays(now, -10))).status, 200);
  assert.equal((await issue(id, people.E002)).status, 409);
  const transfer = (person, date) => call('it_staff', 'POST', `/assets/${id}/transfer`, { person_id: person.id, transferred_on: date, condition: 'fair' });
  assert.equal((await transfer(people.E001, now)).status, 400, 'same person');
  assert.equal((await transfer(people.E002, addDays(now, -11))).status, 400, 'before the issue date');
  assert.equal((await getAsset(id)).custodian_code, 'E001', 'a refused transfer changes nothing');
  assert.equal((await transfer(people.E002, addDays(now, -5))).status, 200);
  let asset = await getAsset(id);
  assert.equal(asset.status, 'assigned');
  assert.equal(asset.custodian_code, 'E002');
  assert.equal(asset.assignments.length, 2);
  assert.equal(asset.assignments.filter((a) => !a.returned_on).length, 1);
  assert.equal((await call('it_staff', 'POST', `/assets/${id}/return`, { returned_on: now, return_condition: 'poor' })).status, 200);
  asset = await getAsset(id);
  assert.equal(asset.status, 'in_stock');
  assert.equal(asset.condition, 'poor');
  assert.equal((await issue(id, people.E001, addDays(now, -3))).status, 400, 'overlaps the previous custodian');
});

test('two people issuing the same asset at once cannot both succeed', async () => {
  const { id } = await newAsset();
  const results = await Promise.all([issue(id, people.E001), issue(id, people.E002)]);
  assert.deepEqual(results.map((r) => r.status).sort(), [200, 409]);
});

test('inactive people and future dates are refused, and holders cannot be deactivated', async () => {
  const { id } = await newAsset();
  assert.equal((await issue(id, people.E005)).status, 400);
  assert.equal((await issue(id, people.E001, addDays(now, 1))).status, 400);
  await issue(id, people.E004);
  const { employee_code, full_name, email, department } = people.E004;
  assert.equal((await call('it_staff', 'PUT', `/people/${people.E004.id}`, { employee_code, full_name, email, department, active: false })).status, 409);
});

test('an open repair shows as under repair and keeps the custodian', async () => {
  const { id } = await newAsset();
  await issue(id, people.E001);
  assert.equal((await repair(id)).status, 201);
  let asset = await getAsset(id);
  assert.equal(asset.status, 'under_repair');
  assert.equal(asset.custodian_code, 'E001');
  const entry = { type: 'repair', issue: 'Broken', cost: 250, opened_on: now };
  const repairId = asset.maintenance[0].id;
  assert.equal((await call('it_staff', 'PUT', `/maintenance/${repairId}`, { ...entry, closed_on: addDays(now, -1) })).status, 400);
  assert.equal((await call('it_staff', 'PUT', `/maintenance/${repairId}`, { ...entry, closed_on: now })).status, 200);
  asset = await getAsset(id);
  assert.equal(asset.status, 'assigned');
  assert.equal(asset.repair_cost, 250);
});

test('retiring needs the asset returned and repairs closed, and can be undone', async () => {
  const { id } = await newAsset();
  const retire = (lifecycle = 'retired') => call('admin', 'POST', `/assets/${id}/retire`, { lifecycle, lifecycle_date: now, lifecycle_note: 'Old' });
  await issue(id, people.E001);
  assert.equal((await retire()).status, 409);
  await call('it_staff', 'POST', `/assets/${id}/return`, { returned_on: now, return_condition: 'good' });
  await repair(id);
  assert.equal((await retire()).status, 409);
  const { maintenance } = await getAsset(id);
  await call('it_staff', 'PUT', `/maintenance/${maintenance[0].id}`, { type: 'repair', issue: 'Broken', opened_on: now, closed_on: now });
  assert.equal((await retire()).status, 200);
  assert.equal((await getAsset(id)).status, 'retired');
  assert.equal((await issue(id, people.E001)).status, 409);
  assert.equal((await repair(id)).status, 409);
  assert.equal((await call('admin', 'POST', `/assets/${id}/restore`)).status, 200);
  await issue(id, people.E001);
  assert.equal((await retire('lost')).status, 200);
  const lost = await getAsset(id);
  assert.equal(lost.status, 'lost');
  assert.equal(lost.custodian_code, 'E001');
});

test('moves change the location and keep the history', async () => {
  const [from, to] = locations;
  const { id } = await newAsset({ location_id: from.id });
  const move = () => call('it_staff', 'POST', `/assets/${id}/move`, { to_location_id: to.id, moved_on: now, reason: 'Office move' });
  assert.equal((await move()).status, 200);
  assert.equal((await move()).status, 400);
  const asset = await getAsset(id);
  assert.equal(asset.location_name, to.name);
  assert.equal(asset.moves.length, 2);
  assert.equal(asset.moves[0].from_name, from.name);
});

test('purchase totals are calculated and warranty dates checked', async () => {
  const { id } = await newAsset({ purchase: { cost: '1000.50', tax: '180', purchase_date: now } });
  assert.equal((await getAsset(id)).total, 1180.5);
  const save = (extra) => call('it_staff', 'PUT', `/assets/${id}/purchase`, { cost: 500, tax: 0, ...extra });
  assert.equal((await save({ warranty_start: now, warranty_end: addDays(now, -1) })).status, 400);
  assert.equal((await save({ cost: -1 })).status, 400);
  assert.equal((await save({ warranty_start: now, warranty_end: addDays(now, 365) })).status, 200);
  assert.equal((await getAsset(id)).total, 500);
});

test('the audit trail records who changed what and cannot be edited', async () => {
  const { id } = await newAsset({ model: 'Before' });
  await call('it_staff', 'PUT', `/assets/${id}`, { make: 'Test', model: 'After', custom_values: { ram: '8 GB' } });
  const [latest] = (await call('viewer', 'GET', `/assets/${id}/history`)).body;
  assert.equal(latest.actor_name, 'Demo IT Staff');
  assert.equal(latest.old_data.model, 'Before');
  assert.equal(latest.new_data.model, 'After');
  await issue(id, people.E001);
  const custody = (await call('viewer', 'GET', `/assets/${id}/history`)).body.find((row) => row.table_name === 'assignments');
  assert.equal(custody.new_data.person, 'Asha Sample', 'names are shown in place of ids');
  await assert.rejects(ctx.db.query('delete from audit_log'), /cannot be changed/);
});

test('search, filters and export agree', async () => {
  const unique = `Zeta${Date.now()}`;
  await newAsset({ model: `${unique} One`, notes: '=1+1' });
  await newAsset({ model: `${unique} Two` });
  const list = (await call('viewer', 'GET', `/assets?q=${unique}&sort=asset_number&dir=asc`)).body;
  assert.equal(list.total, 2);
  assert.ok(list.rows[0].asset_number < list.rows[1].asset_number);
  assert.equal((await call('viewer', 'GET', '/assets?q=%25')).body.total, 0, 'a % is searched as text');
  assert.equal((await call('viewer', 'GET', '/assets?sort=drop%20table&page=abc&status=x')).status, 200);
  const csv = (await call('viewer', 'GET', `/assets/export?q=${unique}`)).body;
  assert.equal(csv.trim().split('\r\n').length, 3);
  assert.match(csv, /'=1\+1/, 'formulas are made harmless');
});

test('exports of repairs and the audit log include every page', async () => {
  const log = (await call('admin', 'GET', '/audit-log?all=1')).body;
  assert.ok(log.total > log.page_size);
  assert.equal(log.rows.length, log.total);
  const repairs = (await call('viewer', 'GET', '/maintenance?state=closed&all=1')).body;
  assert.equal(repairs.rows.length, repairs.total);
  assert.ok(repairs.rows.every((row) => row.closed_on));
  assert.equal((await call('viewer', 'GET', '/audit-log?all=1')).status, 403);
});

test('CSV import is previewed, then saved completely or not at all', async () => {
  const csv = (second) => `type_code,make,model,serial_number,site,building,floor,room,vendor,cost,ram
LAP,Imp,One,IMP-1,Head Office,Main Building,Floor 3,IT Store,Contoso Networks,100,8 GB
LAP,Imp,Two,${second},,,,,,,16 GB`;
  const send = (text, commit) => call('it_staff', 'POST', '/assets/import', { csv: text, commit });
  const count = async () => (await call('viewer', 'GET', '/assets?q=Imp')).body.total;

  const bad = await send(csv('imp-1'), true);
  assert.equal(bad.body.failed, 1);
  assert.equal(bad.body.imported, false);
  assert.equal(bad.body.rows[1].line, 3);
  assert.equal(await count(), 0);

  const preview = await send(csv('IMP-2'), false);
  assert.equal(preview.body.failed, 0);
  assert.equal(await count(), 0);

  assert.equal((await send(csv('IMP-2'), true)).body.imported, true);
  assert.equal(await count(), 2);
  assert.equal((await send('make\nX', false)).status, 400);
  const template = (await call('it_staff', 'GET', '/assets/import/template')).body;
  assert.match(template, /type_code,make,model/);
});

test('files are checked by content, not by name', async () => {
  const { id } = await newAsset();
  const send = (content, name) => {
    const form = new FormData();
    form.append('category', 'invoice');
    form.append('file', new Blob([content], { type: 'application/pdf' }), name);
    return call('it_staff', 'POST', `/assets/${id}/attachments`, form);
  };
  assert.equal((await send('<script>', 'fake.pdf')).status, 400);
  assert.equal((await send('%PDF-1.7 sample', 'चालान.pdf')).status, 201);
  assert.equal((await send(new Uint8Array(11 * 1024 * 1024), 'big.pdf')).status, 400);
  const { attachments } = await getAsset(id);
  assert.equal(attachments.length, 1);
  assert.equal(attachments[0].file_name, 'चालान.pdf');
  assert.equal(attachments[0].storage_path, undefined);
  assert.ok((await call('viewer', 'GET', `/attachments/${attachments[0].id}/url`)).body.url);
});

test('admins manage users but cannot lock themselves out', async () => {
  const invite = () => call('admin', 'POST', '/users', { email: 'New@Example.com', full_name: 'New User', role: 'viewer' });
  const created = await invite();
  assert.equal(created.status, 201);
  assert.ok(created.body.link);
  assert.equal((await invite()).status, 400);
  const me = (await call('admin', 'GET', '/me')).body;
  assert.equal((await call('admin', 'PUT', `/users/${me.id}`, { full_name: 'Me', role: 'viewer', active: true })).status, 409);
});

test('dashboard totals match the database', async () => {
  const { body } = await call('viewer', 'GET', '/dashboard');
  const { rows } = await ctx.db.query(`select count(*)::integer as n, sum(p.cost + p.tax) as value
    from assets a left join purchases p on p.asset_id = a.id where a.lifecycle = 'active'`);
  assert.equal(body.assets, rows[0].n);
  assert.equal(body.value, rows[0].value);
  const { in_stock = 0, assigned = 0, under_repair = 0 } = body.by_status;
  assert.equal(in_stock + assigned + under_repair, body.assets);
  assert.equal(body.by_type.reduce((sum, t) => sum + t.count, 0), body.assets);
  assert.equal(body.repair_spend.length, 12);
  assert.ok(body.warranties.length >= 4);
});

test('browser roles have no rights on any table', async () => {
  const { rows } = await ctx.db.query(`select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relkind = 'r' and not c.relrowsecurity`);
  assert.deepEqual(rows, []);
  const grants = await ctx.db.query(`select table_name from information_schema.role_table_grants
    where grantee in ('anon', 'authenticated') and table_schema = 'public'`);
  assert.deepEqual(grants.rows, []);
});

test('wrong addresses and ids give a clear answer', async () => {
  assert.equal((await call('viewer', 'GET', '/nothing')).status, 404);
  assert.equal((await call('viewer', 'GET', '/assets/abc')).status, 404);
  assert.equal((await call('viewer', 'GET', '/assets/99999')).status, 404);
});
