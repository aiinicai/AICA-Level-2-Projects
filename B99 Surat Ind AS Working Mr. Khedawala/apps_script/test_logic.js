// Run: node test_logic.js   (loads Code.gs with Google services stubbed and checks the date logic)
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const ctx = vm.createContext({ console, SpreadsheetApp: {}, MailApp: {}, ScriptApp: {} });
vm.runInContext(fs.readFileSync(__dirname + '/Code.gs', 'utf8'), ctx);
const run = (data, d) => vm.runInContext('buildReminders_', ctx)(data, d);
const D = vm.runInContext('(y, m, d) => new Date(y, m - 1, d)', ctx);
const lease = (o) => Object.assign({ 'Lease name': 'HO', 'Commencement date': D(2026, 4, 1), 'Term (months)': 36, 'Monthly payment': 100000, 'Payment day of month': 5, 'Notice period for renewal or exit (days)': 60, 'Status (Active/Closed)': 'Active' }, o);
const types = (r) => Array.from(r.map(x => x.type));

// payment: due on the 5th, 3 days lead
assert.deepStrictEqual(types(run({ settings: {}, leases: [lease({})] }, D(2026, 8, 2))).filter(t => t === 'Lease payment'), ['Lease payment']);
assert.strictEqual(types(run({ settings: {}, leases: [lease({})] }, D(2026, 8, 1))).filter(t => t === 'Lease payment').length, 0);
// payment day 31 in a 30-day month falls on the 30th; next month rolls over year end
assert.ok(run({ settings: {}, leases: [lease({ 'Payment day of month': 31 })] }, D(2026, 9, 28)).some(r => r.type === 'Lease payment' && r.due.getDate() === 30));
assert.ok(run({ settings: {}, leases: [lease({ 'Payment day of month': 2 })] }, D(2026, 12, 31)).some(r => r.type === 'Lease payment' && r.due.getFullYear() === 2027));
// expiry: 36 months from 1 Apr 2026 ends 31 Mar 2029; 90/30/7 day leads; one reminder per lead, even when a day is missed
const ex = (d) => run({ settings: {}, leases: [lease({})] }, d).filter(r => r.type === 'Lease expiry');
assert.strictEqual(ex(D(2029, 3, 31)).length, 1); assert.strictEqual(ex(D(2029, 3, 31))[0].daysTo, 0);
assert.strictEqual(ex(D(2028, 12, 31))[0].key.split('|')[3], '90');
assert.strictEqual(ex(D(2029, 3, 20))[0].key.split('|')[3], '30');
assert.strictEqual(ex(D(2029, 3, 28))[0].key.split('|')[3], '7');
assert.strictEqual(ex(D(2028, 6, 1)).length, 0);
assert.strictEqual(ex(D(2029, 4, 2)).length, 0);   // already expired: no reminder
// notice date: expiry minus 60 days
assert.ok(run({ settings: {}, leases: [lease({})] }, D(2029, 1, 25)).some(r => r.type === 'Lease notice date'));
// closed leases and bad rows are ignored
assert.strictEqual(run({ settings: {}, leases: [lease({ 'Status (Active/Closed)': 'Closed' }), lease({ 'Lease name': '' })] }, D(2029, 3, 28)).filter(r => r.type.startsWith('Lease')).length, 0);
// deposit
const dep = { 'Deposit name': 'HO deposit', Amount: 1000000, 'Maturity date': D(2026, 12, 31), 'Status (Active/Closed)': 'Active' };
assert.strictEqual(run({ settings: {}, deposits: [dep] }, D(2026, 12, 5)).filter(r => r.type === 'Deposit maturity').length, 1);
assert.strictEqual(run({ settings: {}, deposits: [dep] }, D(2026, 10, 1)).filter(r => r.type === 'Deposit maturity').length, 0);
// quarter end labels
const q = (d) => Array.from(run({ settings: {} }, d).filter(r => r.type === 'Quarter-end close').map(r => r.item));
assert.deepStrictEqual(q(D(2027, 3, 20)), ['Q4 FY 2026-27']); assert.deepStrictEqual(q(D(2026, 12, 20)), ['Q3 FY 2026-27']);
assert.deepStrictEqual(q(D(2026, 6, 20)), ['Q1 FY 2026-27']); assert.deepStrictEqual(q(D(2026, 5, 1)), []);
// custom settings are honoured
assert.strictEqual(run({ settings: { quarter_end_lead_days: '60' } }, D(2027, 1, 30)).filter(r => r.type === 'Quarter-end close').length, 1);
// the same situation twice produces the same key, which is what stops duplicate e-mails
assert.strictEqual(ex(D(2029, 3, 28))[0].key, ex(D(2029, 3, 29))[0].key);
console.log('apps script logic: all checks passed');
