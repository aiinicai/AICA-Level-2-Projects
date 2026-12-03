"""Multi-reviewer professional-format fabricated stress/backup tests; no actual client records."""
import unittest,tempfile,hashlib,io
from pathlib import Path
from openpyxl import load_workbook
from xlsxwriter import Workbook
from peerlens.accounts import Accounts
from peerlens.professional import blank_professional,ProfessionalAuth
from peerlens.backups import make_backup,restore_backup,is_versioned_backup
from peerlens.vault import verify_audit
from peerlens.intake import read_file,detect
from peerlens.reporting import excel_bytes,pdf_bytes
PW='Fabricated-local-test-password-2026'; ADMIN='QA administrator'; REF='Fabricated QA reference for unit tests only'; PROJECT='Fabricated-project-passphrase'
class FirmTests(unittest.TestCase):
    def test_accounts_and_legacy_migration(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);old=ProfessionalAuth(root/'auth.json');old.setup(ADMIN,PW,REF);d=Accounts(root);self.assertTrue(d.configured());self.assertFalse(d.path.exists());self.assertIsNone(d.login(ADMIN,'wrong'));self.assertFalse(d.path.exists())
            a=d.login(ADMIN,PW);self.assertEqual(a.record()['role'],'administrator');self.assertTrue(d.path.exists())
            for i in range(8):d.add(ADMIN,PW,f'QA reviewer {i}',PW+str(i))
            self.assertEqual(len(d.list_users(ADMIN)),9);b=d.login('qa reviewer 7',PW+'7');self.assertEqual(b.record()['user'],'QA reviewer 7');self.assertNotEqual(a.backup_dir(),b.backup_dir());self.assertFalse(a.verify('QA reviewer 7',PW+'7'))
            with self.assertRaises(ValueError):d.add('QA reviewer 7',PW+'7','other reviewer',PW)
            with self.assertRaises(ValueError):d.add(ADMIN,PW,'qa reviewer 7',PW)
            d.set_active(ADMIN,PW,'QA reviewer 7',False);self.assertIsNone(d.login('QA reviewer 7',PW+'7'));d.set_active(ADMIN,PW,'QA reviewer 7',True)
            b=d.login('QA reviewer 7',PW+'7');b.change(PW+'7',PW+'new');self.assertIsNone(d.login('QA reviewer 7',PW+'7'));self.assertIsNotNone(d.login('QA reviewer 7',PW+'new'));self.assertNotIn(PW,d.path.read_text())
    def test_large_workbooks_and_versioned_backup(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);d=Accounts(root/'accounts');d.setup(ADMIN,PW,REF);d.add(ADMIN,PW,'QA other',PW+'2');a=d.login(ADMIN,PW);b=d.login('QA other',PW+'2');s=blank_professional(ADMIN,REF)
            try:
                s.confidentiality=True
                for i in range(12):s.partner_save(dict(name=f'Fabricated Partner {i}',membership_no=f'000{i:03}',role='Partner',branch_id='B1',joined_on='2020-04-01',left_on=None,assurance_status='yes'))
                for y in s.years():
                    f={k:'' for k in ('total_pu_revenue','assurance_function_revenue','tax_paise','other_paise','staff','articles')};f['revenue_from_assurance_clients']='400';s.finance_save(y['fy'],f)
                e=s.engine
                for i,p in enumerate(s.partners()):
                    path=root/f'combined_{i}.xlsx';w=Workbook(path);sh=w.add_worksheet();sh.write_row(0,0,['UDIN','Client Name','PAN','Signing Date','Document Description','UDIN Status'])
                    for j in range(600):
                        n=i*600+j;sh.write_row(j+1,0,[f'00000000QA{n:08}',f'Fabricated Client {n}',f'ZZZPZ{n:04}Z',f'15-07-{2022+j%3}',('Tax Audit','Statutory Audit','Certification')[j%3],'Active'])
                    w.close();digest,sheets=read_file(path);name,rows=sheets[0];h,m=detect(rows);self.assertEqual(e.import_sheet(path,digest,name,rows,h,m,p['id'],'','B1'),600);self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),digest)
                self.assertEqual(e.counts()['raw'],7200);self.assertEqual(e.counts()['groups'],7200);self.assertEqual(e.counts()['exceptions'],0);self.assertEqual(len(e.expected()),36);self.assertEqual(len(s.partners()),12);self.assertEqual(e.minimum(e.eligible())[0],10)
                e.generate(42,15);self.assertEqual(len(e.selected),15);e.approve('Reviewed fabricated test; external criteria not assessed.');old=dict(e.selected)
                wb=load_workbook(io.BytesIO(excel_bytes(s,'Final Sample Selection')),read_only=True);self.assertEqual(wb['Final Sample Selection'].max_row,20);wb.close();self.assertTrue(pdf_bytes(s,'Final Sample Selection').startswith(b'%PDF'))
                v1=make_backup(s,a,PROJECT,'Submitted sample set',reference='QA-PRB-01');self.assertTrue(is_versioned_backup(v1));raw=v1.read_bytes();self.assertNotIn(b'Fabricated Client',raw)
                with self.assertRaises(ValueError):restore_backup(v1,PROJECT,b)
                with self.assertRaises(ValueError):restore_backup(v1,'wrong',a)
                r=restore_backup(v1,PROJECT,a)
                try:
                    self.assertEqual(r.engine.selected,old);self.assertTrue(r.engine.approved);self.assertEqual(r.engine.counts()['raw'],7200);self.assertTrue(verify_audit(r));r.engine.generate(43,18);r.engine.approve('Fabricated PRB revision');self.assertEqual(len(r.engine.selected),18)
                    v2=make_backup(r,a,PROJECT,'Revised after scrutiny',reference='QA-PRB-01');self.assertNotEqual(v1,v2);self.assertEqual(v1.read_bytes(),raw)
                    v3=restore_backup(v2,PROJECT,a)
                    try:self.assertEqual(len(v3.engine.selected),18);self.assertTrue(verify_audit(v3))
                    finally:v3.db.close()
                finally:r.db.close()
            finally:s.db.close()
    def test_standalone_professional_shell_and_preserved_runtime(self):
        root=Path(__file__).resolve().parents[1];shell=(root/'peerlens/shell.py').read_text();self.assertNotIn('Demo Mode',shell);self.assertNotIn('demo_auth',shell);self.assertNotIn('self.mode=',shell);self.assertIn('LocalSession()',shell);self.assertIn("self.navigate('dashboard',force=True)",shell);self.assertNotIn('class Login',shell);self.assertNotIn('self.login',shell)
        self.assertNotIn('ps[:5]',(root/'peerlens/pages.py').read_text());self.assertIn('Create backup',(root/'peerlens/stage4_pages.py').read_text());self.assertIn('Retrieve older backup',(root/'peerlens/stage4_pages.py').read_text())
