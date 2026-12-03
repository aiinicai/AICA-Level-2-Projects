import csv, hashlib, json, os, tempfile, unittest
from pathlib import Path
from decimal import Decimal
from peerlens.store import Store
from peerlens.intake import detect, classify, parse_date, read_file, fy_of
from peerlens.engine import band, group
from peerlens.fixture_evidence import apply_fixture_evidence
from fixture_definition import HEADERS, fixture

ROOT=Path(__file__).resolve().parent.parent
FIXTURE=Path(os.environ.get('PEERLENS_FIXTURE_DIR',str(ROOT.parent/'PeerLens_Synthetic_UDIN')))

def load_fixture(e):
    for p in sorted(FIXTURE.glob('*.xlsx')):
        digest,sheets=read_file(p)
        for name,rows in sheets:
            header,m=detect(rows);e.import_sheet(p,digest,name,rows,header,m)

class EngineTests(unittest.TestCase):
    def setUp(self):self.s=Store();self.e=self.s.engine;self.first=fixture()[0][0][2][0][:]
    def tearDown(self):self.s.db.close()
    def add(self,rows):
        allrows=[HEADERS]+rows;h,m=detect(allrows);return self.e.import_sheet('Demo.xlsx','a'*64,'Sheet',allrows,h,m)
    def test_boundary_bands(self):
        for val,n in [('0',10),('4.999999',10),('5',15),('9.99999',15),('10',20),('19.9999',20),('20',25),('29.9999',25),('30',30),('49.99999',30),('50',50)]:self.assertEqual(band(Decimal(val)),n)
    def test_signing_date_basis(self):
        self.add([self.first]);r=self.e.rows[0];self.assertEqual(r['year'],'2022-23');self.assertEqual(r['fy'],'2021-22');self.assertEqual(fy_of(parse_date('31-03-2023')),'2022-23')
    def test_header_detection_and_classification(self):
        h,m=detect([['Title'],[],HEADERS,self.first]);self.assertEqual(h,2);self.assertEqual(len(m),19);self.assertEqual(classify('3CB u/s 44AB'),'Tax Audit');self.assertEqual(classify('Central Statutory Audit - Bank'),'Central Statutory Audit - Bank');self.assertEqual(classify('Tax Audit and Internal Audit'),'Unclassified')
    def test_exact_duplicate(self):
        self.add([self.first,self.first]);self.assertEqual(self.e.counts()['raw'],2);self.assertEqual(self.e.counts()['unique'],1);self.assertEqual(self.e.counts()['engagements'],1);self.assertEqual(self.e.counts()['exceptions'],0)
    def test_conflicting_duplicate(self):
        other=self.first[:];other[8]='Tax Audit';self.add([self.first,other]);self.assertEqual(self.e.counts()['engagements'],0);self.assertEqual(len(self.e.unresolved()),2)
    def test_same_engagement_multiple_udins(self):
        other=self.first[:];other[0]='DEMO-UDIN-OTHER';self.add([self.first,other]);self.assertEqual(self.e.counts()['unique'],2);self.assertEqual(self.e.counts()['engagements'],1)
    def test_group_across_year_and_service(self):
        b=self.first[:];b[0]='DEMO-UDIN-OTHER';b[5]='15-07-2023';b[10]='DEMO-ENG-OTHER';c=b[:];c[0]='DEMO-UDIN-OTHER2';c[8]='Tax Audit';c[10]='DEMO-ENG-OTHER2';self.add([self.first,b,c]);self.assertEqual(self.e.counts()['groups'],2);self.assertEqual(self.e.counts()['engagements'],3)
    def test_revoke_confirmed_without_false_active(self):
        self.first[9]='Revoked';self.add([self.first]);r=self.e.rows[0];self.assertEqual(len(self.e.unresolved()),1);self.e.correction(r['id'],{'confirmed_revoked':True},'Verified synthetic underlying engagement');self.assertEqual(self.e.counts()['engagements'],1);self.assertEqual(r['status'],'revoked')
    def test_missing_identity_blocks(self):
        self.first[2]='';self.add([self.first]);self.assertEqual(self.e.counts()['exceptions'],1);r=self.e.rows[0];self.e.correction(r['id'],{'identifier':'DEMO-CLIENT-TEST'},'Verified synthetic identity');self.assertEqual(self.e.counts()['engagements'],1)
    def test_real_identifier_rejected_transactionally(self):
        b=self.first[:];b[0]='123456789012345678';with_error=False
        with self.assertRaises(ValueError):self.add([self.first,b])
        self.assertEqual(len(self.e.rows),0)
    def test_formula_rejected(self):
        self.first[1]='=1+1'
        with self.assertRaises(ValueError):self.add([self.first])
        self.assertEqual(len(self.e.rows),0)
    def test_readonly_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'synthetic.csv'
            with p.open('w',encoding='utf-8',newline='') as f:csv.writer(f).writerows([HEADERS,self.first])
            before=p.read_bytes();d,ss=read_file(p);h,m=detect(ss[0][1]);self.e.import_sheet(p,d,ss[0][0],ss[0][1],h,m);self.assertEqual(before,p.read_bytes());self.assertEqual(d,hashlib.sha256(before).hexdigest());self.assertEqual(self.e.counts()['raw'],1)
    def test_duplicate_file_sheet_hash(self):
        self.assertEqual(self.add([self.first]),1);self.assertEqual(self.add([self.first]),0);self.assertEqual(len(self.e.rows),1)
    def test_pending_prevents_approval(self):
        self.add([self.first]);self.e.generate();self.assertTrue(any(x[2]=='Pending' for x in self.e.results()))
        with self.assertRaises(ValueError):self.e.approve('Demo review rationale')
        self.assertFalse(self.e.approved)
    def test_nil_evidence_and_conflict(self):
        self.add([self.first]);
        with self.assertRaises(ValueError):self.e.set_nil('P1','2022-23','Test')
        self.e.set_nil('P2','2022-23','Synthetic NIL declaration');self.assertIn(('P2','2022-23',0,0,'Matched'),self.e.reconciliation())
    def test_age_full_population(self):
        self.add([self.first]);self.e.age='>3 FY'
        for f in self.s.finance():self.s.db.execute('UPDATE financial_fact SET amount_paise=4800000000 WHERE measure=? AND fy=?',('revenue_from_assurance_clients',f['fy']))
        self.assertEqual(self.e.minimum(self.e.eligible())[:2],(1,True));self.e.generate();self.assertEqual(len(self.e.selected),1)
        self.e.age='1–3 FY';self.assertIn('18-month',self.e.minimum(self.e.eligible())[2])
    def test_exact_15_percent_included(self):
        self.first[14]=15;self.add([self.first]);self.assertTrue(any(r[0]=='R06' for r in self.e.constraints(self.e.eligible())))
    def test_small_special_population_full_instances(self):
        b=self.first[:];b[0]='DEMO-UDIN-TWO';b[5]='15-07-2023';b[10]='DEMO-ENG-TWO';self.add([self.first,b]);self.e.generate();self.assertEqual(len([r for r in self.e.constraints(self.e.eligible()) if r[0]=='R03']),2);self.assertEqual(len(self.e.selected),2)
    def test_master_changes_guard(self):
        self.add([self.first]);d=self.s.project();d['pu_name']='Changed'
        with self.assertRaises(ValueError):self.s.profile_save(d)
    def test_recon_independent_mismatch(self):
        self.add([self.first]);self.e.set_recon('P1','2022-23',2,'Fictional Form 1');self.assertIn(('P1','2022-23',1,2,'Pending / difference'),self.e.reconciliation())

@unittest.skipUnless((FIXTURE/'Expected_Results.json').exists(),'Extract separate synthetic dataset beside project or set PEERLENS_FIXTURE_DIR.')
class FullFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.s=Store();cls.e=cls.s.engine;load_fixture(cls.e);cls.manifest=json.loads((FIXTURE/'Expected_Results.json').read_text())
    @classmethod
    def tearDownClass(cls):cls.s.db.close()
    def test_01_import_counts(self):
        self.assertEqual(len(list(FIXTURE.glob('*.xlsx'))),15);self.assertEqual(len(self.e.mappings),16);self.assertEqual(self.e.counts(),{'raw':1500,'unique':1499,'clients':574,'engagements':1494,'groups':579,'exceptions':3})
        self.assertEqual({r['source']:r['hash'] for r in self.e.rows},self.manifest['source_hashes'])
    def test_02_resolve_and_sample(self):
        apply_fixture_evidence(self.e,FIXTURE/'Expected_Results.json');self.assertEqual(self.e.counts()['engagements'],1497);self.assertEqual(self.e.counts()['exceptions'],0);self.assertEqual(self.e.minimum(self.e.eligible())[:2],(15,False));self.assertTrue(all(r[-1]=='Matched' for r in self.e.reconciliation()+self.e.category_recon()))
        self.e.generate(42);a=set(self.e.selected);self.e.generate(42);self.assertEqual(a,set(self.e.selected));self.assertEqual(len(a),16);self.assertEqual(len({group(r) for r in self.e.eligible() if r['id'] in a}),16)
        highest=next(r['id'] for r in self.e.eligible() if r['turnover']==9999);self.assertIn(highest,a);self.assertTrue(all(x[2] not in ('Pending','Unmet') for x in self.e.results() if x[0]!='R01'));self.e.approve('Synthetic review rationale; representative coverage verified.');self.assertTrue(self.e.approved)
        self.e.modify(remove=highest,reason='Test mandatory removal');self.assertFalse(self.e.approved);self.assertTrue(any(x[0]=='R02' and x[2]=='Unmet' for x in self.e.results()));
        with self.assertRaises(ValueError):self.e.approve('Must fail after mandatory removal.')
        self.e.modify(add=highest,reason='Restore mandatory sample');self.e.approve('Restored mandatory item and verified synthetic mix.');self.assertTrue(self.e.approved)

if __name__=='__main__':unittest.main()
