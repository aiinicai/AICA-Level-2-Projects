"""Independent expected outcomes for the supplied 10 criteria; fabricated records only."""
import io,tempfile,unittest
from pathlib import Path
from decimal import Decimal
from collections import Counter
from peerlens.single_reviewer import LocalSession
from peerlens.engine import group
from peerlens.intake import row_one_mapping,classify,read_file
import xlsxwriter
from peerlens.reporting import build_reports,excel_bytes,pdf_bytes,ensure_exportable
from peerlens.backups import make_backup,restore_backup
from test_standard_udin import HEADERS

class RevisedCriteriaTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.session=LocalSession(Path(self.tmp.name)/'local');self.s=self.session.new_workspace();self.s.confidentiality=True;self.e=self.s.engine
        self.b=self.s.branch_save(dict(name='QA Branch',city='QA City',state='',address='',head='',staff=0,is_ho=False,assurance_status='yes'))
        self.ps=[self.s.partner_save(dict(name=f'QA Partner {i}',membership_no=f'00000{i}',role='Partner',branch_id='B1' if i<3 else self.b,joined_on='2020-04-01',left_on=None,assurance_status='yes')) for i in (1,2,3)]
        for y in self.s.years():
            d={k:'' for k in ('total_pu_revenue','assurance_function_revenue','revenue_from_assurance_clients','tax_paise','other_paise','staff','articles')};d['revenue_from_assurance_clients']='40000000';self.s.finance_save(y['fy'],d,unit='rupees')
    def tearDown(self):self.s.db.close();self.tmp.cleanup()
    def load(self,special=6,bank=True):
        # Distinct high statutory and higher tax, a listed branch client, both CSA types,
        # each explicit service, concentration boundary, and an advisory/tender client.
        data=[('Top statutory','Statutory Audit',0,0,2022,9000,'',None,'',''),('Top tax','Tax Audit',1,0,2023,10000,'',None,'','')]
        for i in range(special):data.append((f'Special {i}','Statutory Audit',2 if i==0 else i%3,1 if i==0 else 0,2022+i%3,500+i,('listed' if i==0 else 'central psu' if i%2 else 'central cooperative society'),None,'',''))
        if bank:data += [('Bank CSA','Central Statutory Audit - Bank',1,0,2023,500,'',None,'',''),('Insurance CSA','Central Statutory Audit - Insurance',2,1,2024,400,'',None,'','')]
        else:data += [('Bank SBA','Statutory Bank Branch Audit',1,0,2023,400,'',None,'','')]
        data += [('Tender trust','Trust Audit',0,0,2022,None,'',None,'Yes',''),('RERA client','RERA Audit',1,0,2023,None,'',None,'',''),('Forensic client','Forensic Audit',2,1,2024,None,'',None,'',''),('Concentration exact','Tax Audit',0,0,2022,50,'',15,'',''),('Advisory client','Internal Audit',1,0,2023,None,'',None,'','Yes'),('Boundary below','Tax Audit',0,0,2022,25,'',14.99,'',''),('Recurring','Statutory Audit',0,0,2022,100,'',None,'',''),('Recurring','Statutory Audit',1,0,2023,100,'',None,'',''),('Recurring','Tax Audit',2,1,2024,100,'',None,'','')]
        data += [(f'Filler {i}',('Statutory Audit','Tax Audit','Internal Audit')[i%3],i%3,0,2022+i%3,100+i,'',None,'','') for i in range(24)]
        hdr=HEADERS+['Entity type','Revenue share percent','Tender','Regulatory advisory'];rows=[hdr]
        for i,(client,svc,p,b,y,to,entity,conc,tender,adv) in enumerate(data):rows.append([i+1,f'00000000QA{i:08}',client,'QA Branch' if b else 'Head Office',f'QA Partner {p+1}',svc,f'15-07-{y}',to,None,None,entity,conc,tender,adv])
        file=Path(self.tmp.name)/'QA_rule_fixture.xlsx';w=xlsxwriter.Workbook(str(file));ws=w.add_worksheet('Working')
        for i,row in enumerate(rows):ws.write_row(i,0,row)
        w.close();digest,sheets=read_file(file,saved_values=True);sheet,rows=sheets[0]
        m,reason=row_one_mapping(rows);self.assertFalse(reason);self.e.import_sheet(file,digest,sheet,rows,0,m)
        self.assertEqual(self.e.counts()['exceptions'],0)
    def selected(self):return [r for r in self.e.eligible() if r['id'] in self.e.selected]
    def test_all_ten_and_overlap(self):
        self.load();e=self.e;e.generate(42,10);s=self.selected();names={r['client'] for r in s};services={r['service'] for r in s}
        self.assertTrue({'Top statutory','Top tax','Special 0','Bank CSA','Insurance CSA','Tender trust','RERA client','Forensic client','Concentration exact','Advisory client'}<=names)
        self.assertGreaterEqual(len({group(r) for r in s if r['entity'] in ('listed','central psu','central cooperative society')}),5)
        self.assertEqual({r['partner'] for r in s},set(self.ps));self.assertEqual({r['branch'] for r in s},{'B1',self.b});self.assertEqual({r['year'] for r in s},{'2022-23','2023-24','2024-25'});self.assertEqual(services,{r['service'] for r in e.eligible()});self.assertGreater(len({group(r) for r in s}),10)
        listed=next(r for r in s if r['client']=='Special 0');self.assertTrue(any(x.startswith('R03') for x in e.selected[listed['id']]));self.assertTrue(any(x.startswith('R07') for x in e.selected[listed['id']]))
        below=next(r for r in e.eligible() if r['client']=='Boundary below');exact=next(r for r in e.eligible() if r['client']=='Concentration exact');threshold_ids=set().union(*(q[2] for q in e.constraints(e.eligible()) if q[0]=='R06'));self.assertIn(exact['id'],threshold_ids);self.assertNotIn(below['id'],threshold_ids)
        self.assertTrue(any(r[0]=='R10' and r[2]=='Not assessed' for r in e.results()));self.assertTrue(any(r[0]=='R10' and r[2]=='Met' for r in e.results()))
        top=next(r for r in s if r['client']=='Top statutory');e.modify(remove=top['id'],reason='Negative test');self.assertTrue(any(r[0]=='R02' and r[2]=='Unmet' for r in e.results()));self.assertRaises(ValueError,e.approve,'QA')
        e.modify(add=top['id'],reason='Restore mandatory');self.assertFalse(any(r[0]=='R02' and r[2]=='Unmet' for r in e.results()))
    def test_under_five_and_sba(self):
        self.load(3,False);self.e.generate(42,10);names={r['client'] for r in self.selected()};self.assertTrue({'Special 0','Special 1','Special 2','Bank SBA'}<=names)
    def test_reproducible_and_group_count(self):
        self.load();e=self.e;e.generate(42,20);first=dict(e.selected);e.generate(42,20);self.assertEqual(first,e.selected);self.assertEqual(len({group(r) for r in self.selected()}),20)
        rs=[r for r in e.eligible() if r['client']=='Recurring'];before=len({group(r) for r in self.selected()});e.modify(add=rs[0]['id'],reason='Verify recurring');n=len({group(r) for r in self.selected()});e.modify(add=rs[1]['id'],reason='Verify second year');self.assertEqual(n,len({group(r) for r in self.selected()}));self.assertTrue(n in (before,before+1));already=group(rs[2]) in {group(r) for r in self.selected()};e.modify(add=rs[2]['id'],reason='Verify distinct service');self.assertEqual(len({group(r) for r in self.selected()}),n+(not already))
        self.assertTrue(any(x[0]=='R01' and x[2]=='Observed' for x in e.results()));self.assertTrue(excel_bytes(self.s).startswith(b'PK'));self.assertTrue(pdf_bytes(self.s).startswith(b'%PDF'))
    def test_evidence_confirmation_contradiction_and_backup(self):
        self.load();e=self.e;target=next(r for r in e.rows if r['client']=='Boundary below');e.mark_selection_evidence(target['id'],{'advisory':'Yes','concentration':'15'},'QA confirmed evidence');e.set_fact('R10','Not Applicable','QA negative test');e.generate(42,20);self.assertIn(target['id'],e.selected);self.assertTrue(any(x[0]=='R10' and x[2]=='Pending' for x in e.results()));e.set_fact('R10','Applicable','QA verified complete');e.generate(42,20);self.assertTrue(any(x[0]=='R10' and x[2]=='Confirmed by reviewer' for x in e.results()));path=make_backup(self.s,self.session,'fabricated-test-only-2026','QA evidence');r=restore_backup(path,'fabricated-test-only-2026',self.session)
        try:self.assertEqual(r.engine.selected,e.selected);self.assertEqual(r.engine.facts['R10'],e.facts['R10']);self.assertEqual(next(x for x in r.engine.rows if x['id']==target['id'])['rule_evidence'],'QA confirmed evidence')
        finally:r.db.close()
    def test_new_service_classifications(self):
        self.assertEqual(classify('RERA Audit'),'RERA Audit');self.assertEqual(classify('Forensic Audit'),'Forensic Audit');self.assertEqual(classify('VAT Audit'),'VAT Audit');self.assertEqual(classify('Unknown document'),'Unclassified')
    def test_young_firm_population_exception(self):
        self.load(3,False);e=self.e
        # 8 clients, multiple services: full population even if groups exceed 10.
        chosen={r['token'] for r in e.rows[:8]};e.rows=[r for r in e.rows if r['token'] in chosen]
        e.age='1–3 FY';n=len({group(r) for r in e.eligible()});self.assertEqual(e.minimum(e.eligible())[:2],(n,True));e.generate(42,0);self.assertEqual(set(e.selected),{r['id'] for r in e.eligible()})
    def test_missing_turnover_does_not_claim_completeness(self):
        self.load();e=self.e;top=next(r for r in e.rows if r['client']=='Top statutory');e.mark_selection_evidence(top['id'],{'turnover':''},'QA unavailable figure');e.generate(42,20);self.assertTrue(any(r[0]=='R02' and r[2]=='Not assessed' and 'lack turnover' in r[3] for r in e.results()))
        # Mark the actual statutory maximum with separately verified evidence.
        e.mark_selection_evidence(top['id'],{'highest':True},'QA highest verified externally');e.generate(42,20);self.assertIn(top['id'],e.selected)
    def test_stale_backup_selection_guard(self):
        self.load();self.e.generate(42,20);self.e.selection_rule_revision='legacy';path=make_backup(self.s,self.session,'fabricated-test-only-2026','QA old revision');r=restore_backup(path,'fabricated-test-only-2026',self.session)
        try:self.assertFalse(r.engine.approved);self.assertRaises(ValueError,ensure_exportable,r,'Final Sample Selection');r.engine.generate(42,20);ensure_exportable(r,'Final Sample Selection')
        finally:r.db.close()
