"""Release-candidate checks. All identifiers are constructed fictional test values."""
import io,tempfile,unittest
from pathlib import Path
from openpyxl import load_workbook
from peerlens.store import Store
from peerlens.focused import enable_focus
from peerlens.professional import ProfessionalAuth,blank_professional,CREATOR
from peerlens.vault import save_project,load_project,verify_audit
from peerlens.reporting import excel_bytes,pdf_bytes,export_report,build_reports
from peerlens.intake import read_file,detect
from test_focused import setup_demo,create_combined,load_combined
import xlsxwriter

class ProfessionalTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def test_private_professional_auth(self):
        a=ProfessionalAuth(self.root/'auth.json');self.assertFalse(a.verify('DEMO-REVIEWER-01','demopass'))
        with self.assertRaises(ValueError):a.setup('Reviewer','long-private-test-password','')
        a.setup('Reviewer','long-private-test-password','FICTIONAL QA RECORD (test only)');self.assertTrue(a.verify('Reviewer','long-private-test-password'));self.assertFalse(a.verify('DEMO-REVIEWER-01','demopass'));self.assertFalse(a.verify('Reviewer','wrong'))
        a.change('long-private-test-password','changed-private-password');self.assertTrue(a.verify('Reviewer','changed-private-password'));self.assertNotIn('changed-private-password',a.path.read_text())
    def test_blank_professional_workspace(self):
        s=blank_professional('QA reviewer','FICTIONAL QA RECORD (test only)')
        try:self.assertEqual(s.project()['mode'],'professional');self.assertEqual(s.partners(),[]);self.assertEqual(s.engine.rows,[]);self.assertEqual(s.metrics()['fixture'],0);self.assertFalse(s.confidentiality);self.assertTrue(verify_audit(s))
        finally:s.db.close()
    def test_empty_export_and_stale_guard(self):
        s=Store();setup_demo(s)
        try:
            for kind in ('xlsx','pdf'):
                target=self.root/('empty.'+kind)
                with self.assertRaisesRegex(ValueError,'No valid samples'):export_report(s,target,kind,'Final Sample Selection')
                self.assertFalse(target.exists())
            create_combined(self.root);load_combined(s,self.root);s.engine.generate(42,12);self.assertTrue(excel_bytes(s,'Final Sample Selection').startswith(b'PK'))
            s.engine.touch('Financial basis changed')
            with self.assertRaisesRegex(ValueError,'No valid samples'):pdf_bytes(s,'Final Sample Selection')
        finally:s.db.close()
    def test_professional_full_pipeline_fabricated_values(self):
        s=blank_professional('QA reviewer','FICTIONAL QA RECORD (test only)')
        try:
            # No actual UDIN or PAN is used: fabricated strings of matching syntax only.
            with s.db:
                s.db.execute("UPDATE project SET pu_name='Fictional QA unit',frn='QA ONLY',review_start='2022-04-01',review_end='2025-03-31'")
            for i in range(3):
                s.partner_save(dict(name=f'Fictional Partner {i+1}',membership_no=f'00000{i+1}',role='Partner',branch_id='B1',joined_on='2020-04-01',left_on=None,assurance_status='yes'))
            for y in s.years():
                d={k:'' for k in ('total_pu_revenue','assurance_function_revenue','tax_paise','other_paise','staff','articles')};d['revenue_from_assurance_clients']='400';s.finance_save(y['fy'],d)
            e=s.engine
            with self.assertRaises(ValueError):e.import_sheet('demo.xlsx','bad','Sheet',[['UDIN','Description'],['DEMO-UDIN-001','Tax Audit']],0,{'udin':0,'description':1})
            for i,p in enumerate(s.partners()):
                f=self.root/f'QA{i}.xlsx';w=xlsxwriter.Workbook(f);sh=w.add_worksheet();sh.write_row(0,0,['UDIN','Client Name','PAN','Signing Date','Document Description','UDIN Status'])
                for j in range(15):
                    n=i*15+j;sh.write_row(j+1,0,[f'00000000QA{n:08}',f'Fictional QA {n}',f'ZZZPZ{n:04}Z',f'15-07-{2022+j//5}',('Tax Audit','Statutory Audit','Certification')[j%3],'Active'])
                w.close();digest,sheets=read_file(f);name,rows=sheets[0];h,m=detect(rows);e.import_sheet(f,digest,name,rows,h,m,p['id'],'','B1')
            self.assertEqual(e.counts()['raw'],45);self.assertEqual(e.counts()['groups'],45);self.assertEqual(e.counts()['exceptions'],0);self.assertEqual(e.minimum(e.eligible())[0],10)
            for n,expected in [(0,10),(12,12),(15,15)]:e.generate(42,n);self.assertEqual(len(e.selected),expected)
            e.generate(42,12);e.approve('Reviewed fabricated QA population; external criteria remain unassessed.')
            with self.assertRaisesRegex(ValueError,'confidentiality'):excel_bytes(s,'Final Sample Selection')
            s.confidentiality=True;book=load_workbook(io.BytesIO(excel_bytes(s,'Final Sample Selection')),read_only=True);sh=book['Final Sample Selection'];self.assertIn(CREATOR,sh.cell(4,1).value);self.assertEqual(sh.max_row,17);book.close()
            self.assertTrue(pdf_bytes(s,'Final Sample Selection').startswith(b'%PDF'));self.assertEqual(len(build_reports(s)['Final Sample Selection'][1]),12)
            f=self.root/'professional.peer';save_project(s,f,'fictional-test-passphrase');self.assertNotIn(b'Fictional QA unit',f.read_bytes())
            with self.assertRaises(ValueError):load_project(f,'fictional-test-passphrase')
            with self.assertRaises(ValueError):load_project(f,'wrong','professional')
            r=load_project(f,'fictional-test-passphrase','professional')
            try:self.assertEqual(len(r.engine.selected),12);self.assertEqual(r.project()['reviewer_id'],'QA reviewer');self.assertTrue(verify_audit(r))
            finally:r.db.close()
            demo=enable_focus(Store());g=self.root/'demo.peer';save_project(demo,g,'fictional-test-passphrase');demo.db.close()
            with self.assertRaises(ValueError):load_project(g,'fictional-test-passphrase','professional')
        finally:s.db.close()
