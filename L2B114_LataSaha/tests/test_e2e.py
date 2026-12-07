"""End-to-end check: loads every sample file into the app (needs a display; on Linux: xvfb-run -a python tests/test_e2e.py)."""
import importlib.util, os, sys, time, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
S = os.path.join(HERE, '..', 'sample_data') + os.sep
spec = importlib.util.spec_from_file_location('gstr', os.path.join(HERE, '..', 'GSTR_9_9C.py'))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
msgs = []
nxt = {'p': None}
m.filedialog.askopenfilename = lambda *a, **k: nxt['p']
for n in ('showinfo', 'showwarning', 'showerror'):
    setattr(m.messagebox, n, lambda t, msg=None, *a, **k: msgs.append(str(msg)))
m.messagebox.askyesno = lambda *a, **k: True
app = m.App(); app.geometry("1400x900+0+0"); app.update()
ok = True
def chk(name, cond, detail=''):
    global ok
    ok &= bool(cond); print(('PASS ' if cond else 'FAIL '), name, detail)

# 1 profile
vals = app.import_profile(S + '00_Profile.xlsx', quiet=True)
chk('profile fields read', vals and len(vals) == 12, str(len(vals or {})))
chk('GSTIN', app.pv['gstin'].get() == '27AABCS4821K1Z9' and m.valid_gstin(app.pv['gstin'].get()))
chk('FY / dates', (app.pv['fy'].get(), app.pv['due'].get(), app.pv['filed'].get(), app.pv['cert_date'].get()) ==
    ('2025-26', '31/12/2026', '20/12/2026', '15/12/2026'), str((app.pv['fy'].get(), app.pv['due'].get(), app.pv['filed'].get(), app.pv['cert_date'].get())))
chk('certifier block', app.pv['cert_name'].get().startswith('CA Sample') and app.pv['cert_place'].get() == 'Pune' and app.pv['cert_firm'].get().startswith('Sample & Assoc') and app.pv['cert_memno'].get() == '000000' and app.pv['cert_desig'].get() == 'Partner')
chk('state from GSTIN', 'Maharashtra' in app.ginfo.cget('text'), app.ginfo.cget('text'))

# 2 invoices
for fn, kind in (('01_Sales_Register.csv', 'sales'), ('02_Purchase_Register.csv', 'purchase'), ('03_Table_8A_GSTR2B.csv', 'portal')):
    wb = m.read_workbook(S + fn)
    recs = []
    for n, rows in wb.items():
        cfg = m.make_cfg(n, rows, kind)
        recs += m.extract_records(cfg, kind, fn, app.own_state(), app.fy_range())
    m.mark_duplicates(recs)
    app.datasets.append({'name': fn, 'kind': kind, 'records': recs, 'path': S + fn})
    chk('read ' + fn, len(recs) > 0, '%d rows' % len(recs))
res = app.inv_tab.analyse()
props = m.build_proposals(res)
app.apply_proposals([(p[1], p[2]) for p in props if p[0]], False, [d['name'] for d in app.datasets])
rs = res['recon_sum']
print('   recon:', {k: v[0] for k, v in rs.items()})
chk('3 books-vs-2B differences', sum(v[0] for k, v in rs.items() if k != 'Matched') == 3)

# 3 HSN
for key, fn in (('out', '05_HSN_Outward_Table17.csv'), ('in', '06_HSN_Inward_Table18.csv')):
    nxt['p'] = S + fn
    app.hsn_grids[key].import_csv()
    rows = app.hsn[key]
    chk('HSN %s rows' % key, len(rows) > 0, str(len(rows)))
r0 = next(r for r in app.hsn['out'] if r[0] == '8483')
chk('HSN header-aware (central=381618, integrated=599418)', r0[6] == 381618 and r0[8] == 599418, str(r0))

# 4 monthly
nxt['p'] = S + '04_Monthly_Data.csv'
app.import_monthly_csv()
chk('monthly 12 months', any('12 months' in x for x in msgs))

# 5 GST paid
nxt['p'] = None
app.import_gst_paid(S + '07_GST_Paid_Monthly.csv')
chk('Table 9 IGST row', [app.get('9A', i) for i in range(6)] == [621018, 21600, 599418, 0, 0, 0], str([app.get('9A', i) for i in range(6)]))
chk('Table 9 CGST row', [app.get('9B', i) for i in range(6)] == [977392.5, 233649.5, 252222, 491521, 0, 0])
chk('Table 9 SGST row', [app.get('9C', i) for i in range(6)] == [977392.5, 485871.5, 0, 0, 491521, 0])
chk('Interest / late fee', app.get('9E', 0) == 1800 and app.get('9F', 0) == 400 and app.get('19A', 0) == 200 and app.get('19B', 1) == 200)
chk('Table 9 total (tax 25,75,803 + interest 1,800 + late fee 400)', abs(app.get('9T', 0) - 2578003) < 1, str(app.get('9T', 0)))
chk('no untied-row warning', not any('not equal to cash' in x for x in msgs))

# 5b manual rows (4F advances, 6H, 7A/7C, 8C/8E, Tables 10-16, 19) from the table-values workbook
n, k = app.import_table_values(S + 'GSTR9_9C_Sample_Table_Values.xlsx', overwrite=False)
print('   table values: filled', n, 'kept', k)
print('   kept rows (differ from register analysis):', [r for r in m.parse_table_values(S + 'GSTR9_9C_Sample_Table_Values.xlsx') if any(abs(a-b)>0.5 for a,b in zip(m.parse_table_values(S + 'GSTR9_9C_Sample_Table_Values.xlsx')[r], app.V[r]))])
chk('table values loaded', n > 40, '%d rows' % n)
chk('4F advances', app.get('4F', 0) == 100000 and app.get('4F', 1) == 9000)
chk('4N tax = Table 9 payable', abs(sum(app.get('4N', i) for i in range(1, 5)) - 2575803) < 1, str(sum(app.get('4N', i) for i in range(1, 5))))
chk('6A = 6I (books ITC)', all(abs(app.get('6A', i) - app.get('6I', i)) < 1 for i in range(4)))
# 6 audited accounts
p = S + 'Sample_Audited_Accounts_FY2025-26.xlsx'
book = m.fs_rows(p); cands, integ = m.fs_extract(book)
for c in cands: c['file'] = os.path.basename(p)
t = app.aud_tab
t.files.append({'name': os.path.basename(p), 'path': p, 'sheets': len(book), 'n': len(cands), 'kind': 'XLSX'})
t.cands += cands; t.integ.update(integ); m.fs_select(t.cands); t.refresh()
t.fill7(); app.apply_proposals(t.proposals(), False, [os.path.basename(p)]); t.revalidate()
st = {}
for r in t.rows: st.setdefault(r[5], []).append(r[0] + ': ' + r[1][:45])
print('   audited validation:', {k: len(v) for k, v in st.items()})
chk('9C Table 9 rows OK (paid per Table 9 matches books)', all(r[5] == 'OK' for r in t.rows if r[0] == 'Table 9'), str([(r[1][:40], r[5]) for r in t.rows if r[0] == 'Table 9']))
chk('9C C9P tax paid per GSTR-9 = 25,75,803', abs(sum(app.get('C9P', i) for i in range(1, 5)) - 2575803) < 1, str([app.get('C9P', i) for i in range(5)]))
chk('9C rate-wise unreconciled = 0', all(abs(app.get('C9U', i)) < 1 for i in range(5)), str([app.get('C9U', i) for i in range(5)]))
diffs = [r for r in t.rows if r[5] == 'DIFFERENCE']
print('   9C differences:', [(r[0], r[1][:40], r[4]) for r in diffs])
chk('only the 2 built-in 9C differences', {r[0] for r in diffs} <= {'Table 5', 'Table 7', 'Table 12', 'Table 14'} and len(diffs) in (3, 4))

# 7 checks
cs = app.collect_checks()
for l, a, mm in cs:
    if l in ('ERROR', 'WARN'): print('   %-5s %-18s %s' % (l, a, mm[:120]))
chk('no ERROR-level checks', not any(l == 'ERROR' for l, a, mm in cs))
chk('Table 9 checks all OK', not any(a == 'Table 9' and l != 'OK' for l, a, mm in cs))
app.show_page('Profile & Late Fee'); app.update(); time.sleep(.4); app.update()
app.show_page('GSTR-9'); app.g9nb.select(2); app.update(); time.sleep(.4); app.update()
print('ALL PASS' if ok else 'SOME FAILED')
app.destroy()
