"""Tests for V1.1 selection-only workflow, including one three-year XLSX per partner."""
import io,tempfile,unittest
from pathlib import Path
from peerlens.store import Store
from peerlens.focused import enable_focus,FocusedEngine
from peerlens.intake import read_file,detect
from peerlens.engine import group
from peerlens.reporting import excel_bytes,pdf_bytes,status,build_reports,FOCUSED_REPORT_NAMES
from peerlens.vault import save_project,load_project
import xlsxwriter
from openpyxl import load_workbook

def setup_demo(s):
    for p in ('P4','P5'):s.partner_delete(p)
    s.branch_delete('B3')
    for y in s.years():
        d={k:'' for k in ('total_pu_revenue','assurance_function_revenue','tax_paise','other_paise','staff','articles')};d['revenue_from_assurance_clients']='400';s.finance_save(y['fy'],d)
    enable_focus(s)

def create_combined(folder):
    """45 fictional source rows; 45 distinct client/service groups across 3 partners/3 years."""
    for p in range(1,4):
        f=Path(folder)/f'P{p}_Combined_3_Years.xlsx';w=xlsxwriter.Workbook(str(f));sh=w.add_worksheet('UDIN list');headers=['UDIN','Client Name','PAN','Signing Date','Document Description','UDIN Status'];sh.write_row(0,0,headers)
        for i in range(15):
            yr=2022+i//5;code=f'P{p}-{i+1:02}';sh.write_row(i+1,0,[f'DEMO-UDIN-{code}',f'Demo Client {code}',f'DEMO-PAN-{code}',f'15-07-{yr}',('Statutory Audit','Tax Audit','Certification','Internal Audit','Stock Audit')[i%5],'Active'])
        sh.set_column(0,2,24);sh.set_column(3,5,25);w.close()

def load_combined(s,folder):
    for p in range(1,4):
        f=Path(folder)/f'P{p}_Combined_3_Years.xlsx';d,ss=read_file(f)
        for sh,rows in ss:
            h,m=detect(rows);s.engine.import_sheet(f,d,sh,rows,h,m,f'P{p}','','B1' if p<3 else 'B2')

class FocusTests(unittest.TestCase):
    def setUp(self):
        self.s=Store();setup_demo(self.s);self.tmp=tempfile.TemporaryDirectory();create_combined(self.tmp.name);load_combined(self.s,self.tmp.name);self.e=self.s.engine
    def tearDown(self):self.s.db.close();self.tmp.cleanup()
    def test_combined_3_workbooks_and_9_partner_years(self):
        self.assertEqual(len(self.e.files),3);self.assertEqual(self.e.counts()['raw'],45);self.assertEqual(self.e.counts()['groups'],45);self.assertEqual(self.e.counts()['exceptions'],0);self.assertEqual(len(self.e.import_status()),9);self.assertTrue(all(r[-1]=='Received' for r in self.e.import_status()))
    def test_minimum_and_requested_counts(self):
        self.assertEqual(self.e.minimum(self.e.eligible())[0],10)
        for n,wanted in [(0,10),(12,12),(15,15)]:
            self.e.generate(42,n);selected=[r for r in self.e.eligible() if r['id'] in self.e.selected];self.assertEqual(len({group(r) for r in selected}),wanted);self.assertEqual(len({r['partner'] for r in selected}),3);self.assertEqual(len({r['year'] for r in selected}),3);self.assertEqual(len({r['service'] for r in selected}),5)
        with self.assertRaises(ValueError):self.e.generate(42,9)
    def test_no_form1_and_provisional_approval(self):
        self.e.generate(42,12);self.assertFalse(self.e.declared);self.assertFalse(self.e.form1);self.assertTrue(any(x[0]=='R10' and x[2]=='Not assessed' for x in self.e.results()));self.e.approve('Reviewed available demo records; external criteria not verified.');self.assertEqual(status(self.s),'FINALISED PROVISIONAL DEMO')
    def test_exports_and_vault(self):
        self.e.generate(42,15);self.e.approve('Synthetic selection; limitations acknowledged.');reports=build_reports(self.s);self.assertEqual(list(reports),FOCUSED_REPORT_NAMES);self.assertEqual(len(reports['Final Sample Selection'][1]),15);self.assertTrue(all(r[4]=='Not assessed' for r in reports['ICAI Annexure C'][1]));w=load_workbook(io.BytesIO(excel_bytes(self.s)),read_only=True);self.assertEqual(w.sheetnames,FOCUSED_REPORT_NAMES);w.close();self.assertTrue(pdf_bytes(self.s).startswith(b'%PDF'))
        f=Path(self.tmp.name)/'selection.peer';save_project(self.s,f,'Sample-only-passphrase');other=load_project(f,'Sample-only-passphrase')
        try:self.assertIsInstance(other.engine,FocusedEngine);self.assertEqual(other.engine.requested,15);self.assertEqual(status(other),'FINALISED PROVISIONAL DEMO')
        finally:other.db.close()
    def test_no_financial_input_requires_manual_target(self):
        self.s.db.execute("UPDATE financial_fact SET amount_paise=NULL WHERE measure='revenue_from_assurance_clients'");self.assertIsNone(self.e.minimum(self.e.eligible())[0]);self.e.generate(42,12);self.assertEqual(len(self.e.selected),12);self.assertTrue(any(r[0]=='R11' and r[2]=='Not assessed' for r in self.e.results()))
    def test_remove_below_requested(self):
        self.e.generate(42,12);self.e.modify(remove=next(iter(self.e.selected)),reason='Synthetic test');self.assertTrue(any(r[0]=='TARGET' and r[2]=='Unmet' for r in self.e.results()))
