import sys, os, tempfile, unittest, io, json, zipfile, hashlib
from pathlib import Path
from decimal import Decimal
from datetime import date
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from peerlens.store import Store,DEMO_USER
from peerlens.vault import Auth,save_project,load_project,verify_audit,new_assignment,cloud_warning
from peerlens.reporting import build_reports,excel_bytes,pdf_bytes,status,REPORT_NAMES,ANNEX,export_report
from peerlens.intake import read_file,detect
from peerlens.fixture_evidence import apply_fixture_evidence
from peerlens.engine import group
from openpyxl import load_workbook
FIXTURE=Path(os.environ.get('PEERLENS_FIXTURE_DIR',str(ROOT.parent/'PeerLens_Synthetic_UDIN')))
PW='Synthetic-demo-passphrase-2026'

def populated():
    s=Store();e=s.engine
    for f in sorted(FIXTURE.glob('*.xlsx')):
        d,ss=read_file(f)
        for sh,rows in ss:
            h,m=detect(rows);e.import_sheet(f,d,sh,rows,h,m)
    apply_fixture_evidence(e,FIXTURE/'Expected_Results.json');e.generate(42);e.approve('Verified fictional service, partner, location and year coverage for capstone.');s.confidentiality=True;s.retention_days=180
    return s

class VaultTests(unittest.TestCase):
    def setUp(self):self.s=Store();self.s.log('Synthetic session');self.tmp=tempfile.TemporaryDirectory();self.p=Path(self.tmp.name)/'test.peer'
    def tearDown(self):self.s.db.close();self.tmp.cleanup()
    def test_roundtrip_empty(self):
        save_project(self.s,self.p,PW);other=load_project(self.p,PW)
        try:self.assertEqual(other.project(),self.s.project());self.assertTrue(verify_audit(other));self.assertEqual(other.engine.secret,self.s.engine.secret)
        finally:other.db.close()
    def test_wrong_password(self):
        save_project(self.s,self.p,PW)
        with self.assertRaises(ValueError):load_project(self.p,'wrong-password')
    def test_tamper(self):
        save_project(self.s,self.p,PW);b=bytearray(self.p.read_bytes());b[-1]^=1;self.p.write_bytes(b)
        with self.assertRaises(ValueError):load_project(self.p,PW)
    def test_fresh_nonce_and_salt(self):
        save_project(self.s,self.p,PW);a=self.p.read_bytes();save_project(self.s,self.p,PW);self.assertNotEqual(a,self.p.read_bytes());self.assertNotIn(b'Arvind Mehra',a);self.assertNotIn(b'SQLite format',a)
    def test_audit_tamper(self):
        self.s.db.execute("UPDATE audit_event SET action='edited'");self.assertFalse(verify_audit(self.s))
        with self.assertRaises(ValueError):save_project(self.s,self.p,PW)
    def test_auth_change(self):
        a=Auth(Path(self.tmp.name)/'auth.json');self.assertTrue(a.verify(DEMO_USER,'demopass'));self.assertFalse(a.verify(DEMO_USER,'wrong'))
        with self.assertRaises(ValueError):a.change('wrong',PW)
        a.change('demopass',PW);self.assertTrue(a.verify(DEMO_USER,PW));self.assertFalse(a.verify(DEMO_USER,'demopass'));self.assertNotIn(PW,a.path.read_text())
    def test_new_assignment(self):
        other=new_assignment('Synthetic New PU')
        try:self.assertEqual(other.project()['pu_name'],'Synthetic New PU');self.assertEqual(other.partners(),[]);self.assertEqual(other.project()['head_office'],'');self.assertEqual(other.engine.rows,[]);self.assertEqual(other.project()['mode'],'demo')
        finally:other.db.close()
    def test_non_demo_block(self):
        self.s.db.execute("UPDATE project SET mode='professional'")
        with self.assertRaises(ValueError):save_project(self.s,self.p,PW)
        with self.assertRaises(ValueError):excel_bytes(self.s)
    def test_short_password(self):
        with self.assertRaises(ValueError):save_project(self.s,self.p,'short')
    def test_cloud_warning(self):self.assertTrue(cloud_warning(Path(self.tmp.name)/'OneDrive'/'demo.peer'))
    def test_formula_injection_and_draft(self):
        self.s.db.execute("UPDATE project SET pu_name='=1+1'");wb=load_workbook(io.BytesIO(excel_bytes(self.s)),data_only=False)
        self.assertEqual(wb['Executive Summary']['B7'].value,'=1+1');self.assertEqual(wb['Executive Summary']['B7'].data_type,'s');self.assertIn('DRAFT',wb['Executive Summary']['A3'].value);wb.close()
    def test_single_report(self):
        w=load_workbook(io.BytesIO(excel_bytes(self.s,ANNEX)));self.assertEqual(w.sheetnames,[ANNEX]);w.close();self.assertTrue(pdf_bytes(self.s,ANNEX).startswith(b'%PDF'))

@unittest.skipUnless((FIXTURE/'Expected_Results.json').exists(),'Synthetic fixture not extracted')
class FullWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.s=populated()
    @classmethod
    def tearDownClass(cls):cls.s.db.close()
    def test_saved_full_workflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'review.peer';save_project(self.s,p,PW);s=load_project(p,PW)
            try:
                self.assertEqual(s.engine.rows,self.s.engine.rows);self.assertEqual(s.engine.mappings,self.s.engine.mappings);self.assertEqual(s.engine.history,self.s.engine.history);self.assertEqual(s.engine.facts,self.s.engine.facts);self.assertEqual(s.engine.selected,self.s.engine.selected);self.assertEqual(s.engine.counts(),self.s.engine.counts());self.assertTrue(s.engine.approved);self.assertEqual(s.retention_days,180);self.assertTrue(s.confidentiality);self.assertTrue(verify_audit(s));self.assertEqual(status(s),'APPROVED DEMO')
            finally:s.db.close()
    def test_annex_and_reports_reconcile(self):
        r=build_reports(self.s);self.assertEqual(len(r),18);self.assertEqual(len(r['Consolidated Engagement Register'][1]),1500);self.assertEqual(len(r['Final Sample Selection'][1]),16);self.assertEqual(len(r[ANNEX][1]),16);self.assertEqual(len(r[ANNEX][0]),11);self.assertTrue(all(sum(bool(v) for v in row[6:])==1 for row in r[ANNEX][1]));self.assertEqual(dict(r['Executive Summary'][1])['Countable selected groups'],16);self.assertEqual(dict(r['Executive Summary'][1])['Prescribed minimum'],15)
    def test_excel_all_sheets_and_cache(self):
        b=excel_bytes(self.s);w=load_workbook(io.BytesIO(b),data_only=True);self.assertEqual(len(w.sheetnames),18);summary={a:b for a,b in w['Executive Summary'].iter_rows(min_row=6,values_only=True)};self.assertEqual(summary['Selected instances'],16);self.assertEqual(summary['Source rows'],1500);w.close()
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            content=b''.join(z.read(n) for n in z.namelist() if n.endswith('.xml'));self.assertNotIn(b'DEMO-PAN-',content);self.assertNotIn(b'DEMO-UDIN-',content);self.assertNotIn(b'externalLink',content)
    def test_pdf_export(self):
        b=pdf_bytes(self.s);self.assertTrue(b.startswith(b'%PDF'));self.assertGreater(len(b),10000)
    def test_repeated_year_annex_count(self):
        s=populated();e=s.engine
        try:
            sel=[r for r in e.eligible() if r['id'] in e.selected]
            bygroup={group(r):r for r in sel}
            extra=next(r for r in e.eligible() if r['id'] not in e.selected and group(r) in bygroup and r['year']!=bygroup[group(r)]['year'])
            e.modify(add=extra['id'],reason='Demonstrate another year of the same client/service')
            report=build_reports(s);self.assertEqual(dict(report['Executive Summary'][1])['Countable selected groups'],16);self.assertEqual(len(report['Final Sample Selection'][1]),17);self.assertEqual(status(s),'DRAFT / NOT APPROVED')
            self.assertTrue(any(extra['year'] in r[5] and r[1]=='CL-'+extra['token'] for r in report[ANNEX][1]))
        finally:s.db.close()
    def test_local_core_without_python_sockets(self):
        from unittest.mock import patch
        with patch('socket.socket',side_effect=AssertionError('Network access')),patch('socket.create_connection',side_effect=AssertionError('Network access')):
            self.assertTrue(excel_bytes(self.s,ANNEX).startswith(b'PK'));self.assertTrue(pdf_bytes(self.s,ANNEX).startswith(b'%PDF'))
    def test_backup_and_export_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'backup.peer';save_project(self.s,p,PW);s=load_project(p,PW)
            try:
                x=Path(tmp)/'annex.xlsx';digest=export_report(s,x,'xlsx',ANNEX);self.assertEqual(digest,hashlib.sha256(x.read_bytes()).hexdigest());self.assertTrue(verify_audit(s));self.assertIn('report exported',s.rows('SELECT action FROM audit_event ORDER BY id DESC LIMIT 1')[0]['action'])
            finally:s.db.close()

if __name__=='__main__':unittest.main()
