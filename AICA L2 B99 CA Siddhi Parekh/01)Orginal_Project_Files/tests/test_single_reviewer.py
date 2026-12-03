import io,tempfile,unittest
from pathlib import Path
from openpyxl import load_workbook
import xlsxwriter
from peerlens.single_reviewer import LocalSession,REVIEWER
from peerlens.backups import make_backup,restore_backup
from peerlens.vault import verify_audit
from peerlens.intake import read_file,detect
from peerlens.reporting import excel_bytes,pdf_bytes,build_reports,export_report
from peerlens.professional import CREATOR

class SingleReviewerTests(unittest.TestCase):
    def test_blank_without_credentials(self):
        with tempfile.TemporaryDirectory() as td:
            a=LocalSession(td);s=a.new_workspace()
            try:
                self.assertEqual(s.project()['reviewer_id'],REVIEWER);self.assertEqual(s.project()['mode'],'professional');self.assertEqual(s.partners(),[]);self.assertEqual(s.engine.rows,[]);self.assertFalse(s.confidentiality);self.assertTrue(verify_audit(s));self.assertFalse((Path(td)/'auth.json').exists());self.assertFalse((Path(td)/'reviewers.json').exists());self.assertNotIn('validation_reference',a.record())
            finally:s.db.close()
    def test_direct_workflow_reports_backup(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);a=LocalSession(root/'local');s=a.new_workspace()
            try:
                with s.db:s.db.execute("UPDATE project SET pu_name='Fabricated Test Unit'")
                s.confidentiality=True
                for i in range(3):s.partner_save(dict(name=f'Fabricated Partner {i+1}',membership_no=f'00000{i+1}',role='Partner',branch_id='B1',joined_on='2020-04-01',left_on=None,assurance_status='yes'))
                for y in s.years():
                    d={k:'' for k in ('total_pu_revenue','assurance_function_revenue','tax_paise','other_paise','staff','articles')};d['revenue_from_assurance_clients']='400';s.finance_save(y['fy'],d)
                e=s.engine
                for i,p in enumerate(s.partners()):
                    f=root/f'Combined_P{i+1}.xlsx';w=xlsxwriter.Workbook(f);sh=w.add_worksheet();sh.write_row(0,0,['UDIN','Client Name','PAN','Signing Date','Document Description','UDIN Status'])
                    for j in range(15):
                        n=i*15+j;sh.write_row(j+1,0,[f'00000000QA{n:08}',f'Fabricated Client {n}',f'ZZZPZ{n:04}Z',f'15-07-{2022+j//5}',('Tax Audit','Statutory Audit','Certification')[j%3],'Active'])
                    w.close();digest,sheets=read_file(f);name,rows=sheets[0];h,m=detect(rows);e.import_sheet(f,digest,name,rows,h,m,p['id'],'','B1')
                self.assertEqual(e.counts()['raw'],45);self.assertEqual(e.counts()['exceptions'],0);self.assertEqual(e.minimum(e.eligible())[0],10)
                for count,n in [(0,10),(12,12),(15,15)]:
                    e.generate(42,count);self.assertEqual(len(build_reports(s)['Final Sample Selection'][1]),n)
                e.generate(42,12);e.approve('Reviewed fabricated selection; unavailable ICAI criteria require verification.')
                wb=load_workbook(io.BytesIO(excel_bytes(s,'Final Sample Selection')),read_only=True);self.assertEqual(wb['Final Sample Selection'].max_row,17);self.assertIn(CREATOR,wb['Final Sample Selection'].cell(4,1).value);wb.close();self.assertTrue(pdf_bytes(s,'Final Sample Selection').startswith(b'%PDF'))
                backup=make_backup(s,a,'fabricated-only-passphrase','Original submission test');old=backup.read_bytes();r=restore_backup(backup,'fabricated-only-passphrase',a)
                try:
                    self.assertEqual(len(r.engine.selected),12);r.engine.generate(43,15);make_backup(r,a,'fabricated-only-passphrase','Revision test');self.assertEqual(backup.read_bytes(),old)
                finally:r.db.close()
                e.touch('Inputs changed');out=root/'blank.xlsx'
                with self.assertRaises(ValueError):export_report(s,out,'xlsx','Final Sample Selection')
                self.assertFalse(out.exists())
            finally:s.db.close()
