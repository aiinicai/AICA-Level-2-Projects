"""Targeted intake revision: retain other partners/years, source bookkeeping and backups."""
import tempfile, unittest, hashlib, io, copy
from pathlib import Path
import xlsxwriter,openpyxl
from peerlens.single_reviewer import LocalSession
from peerlens.intake import read_file,row_one_mapping
from peerlens.reporting import excel_bytes,pdf_bytes,ensure_exportable
from peerlens.backups import make_backup,restore_backup
from peerlens.vault import verify_audit
from test_standard_udin import HEADERS

class TargetedRevisionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.session=LocalSession(self.root/'local');self.s=self.session.new_workspace();self.s.confidentiality=True;self.e=self.s.engine
        for i in range(3):
            self.s.partner_save(dict(name=f'QA Partner {i+1}',membership_no=f'00000{i+1}',role='Partner',branch_id='B1',joined_on='2020-04-01',left_on=None,assurance_status='yes'))
        self.pids=[p['id'] for p in self.s.partners()]
        for y in self.s.years():
            d={k:'' for k in ('total_pu_revenue','assurance_function_revenue','tax_paise','other_paise','staff','articles')};d['revenue_from_assurance_clients']='40000000';self.s.finance_save(y['fy'],d,unit='rupees')
    def tearDown(self):self.s.db.close();self.tmp.cleanup()
    def create(self,path,partner_indices=(0,1,2),years=(2022,2023,2024),extra=0):
        w=xlsxwriter.Workbook(str(path));ws=w.add_worksheet('Working');ws.write_row(0,0,HEADERS);i=1
        for p in partner_indices:
            for y in years:
                for j in range(5+extra):
                    ws.write_row(i,0,[i,f'00000000QA{p*100000+(y-2022)*100+j:08}',f'Client {p}-{y}-{j}','Head Office',f'QA Partner {p+1}','Statutory Audit' if j==0 else 'Tax Audit',f'15-07-{y}',100+j+extra,20,30]);i+=1
        w.close();return path
    def add(self,path,scope=None):
        digest,ss=read_file(path,saved_values=True);name,rows=ss[0];m,reason=row_one_mapping(rows);self.assertFalse(reason);return self.e.import_sheet(path,digest,name,rows,0,m,scope=scope)
    def test_partner_all_years_and_revised_combined(self):
        path=self.create(self.root/'combined.xlsx');self.assertEqual(self.add(path),45);other=copy.deepcopy([r for r in self.e.rows if r['partner']!=self.pids[0]])
        self.e.generate(42,12);self.assertTrue(self.e.selected);self.e.set_fact('R02','Applicable','QA evidence');self.e.generate(42,12)
        # Unrelated NIL marker remains unaffected; affected one removed.
        self.e.nil[(self.pids[1],'2090-91')]='Unrelated QA';self.e.nil[(self.pids[0],'2022-23')]='Obsolete QA'
        self.assertEqual(self.e.remove_scope(self.pids[0],reason='Revised partner file'),15);self.assertEqual(self.e.rows,other);self.assertEqual(self.e.mappings[0][-1],30);self.assertFalse(self.e.selected);self.assertFalse(self.e.approved);self.assertEqual(self.e.facts['R02'][0],'Information Pending');self.assertIn((self.pids[1],'2090-91'),self.e.nil);self.assertNotIn((self.pids[0],'2022-23'),self.e.nil);self.assertRaises(ValueError,ensure_exportable,self.s,'Final Sample Selection')
        self.create(path,extra=1);self.assertEqual(self.add(path,(self.pids[0],None)),18);self.assertEqual(self.e.last_scope_skipped,36);self.assertEqual(len(self.e.rows),48);self.assertEqual(len({r['udin'] for r in self.e.rows}),48);self.assertEqual(sum(m[-1] for m in self.e.mappings),48);self.assertEqual(self.e.rows[:30],other);self.assertEqual(sum(r[2] for r in self.e.import_status()),48)
        self.e.generate(42,12);self.assertEqual(len(self.e.selected),12);self.assertTrue(excel_bytes(self.s,'Final Sample Selection').startswith(b'PK'));self.assertTrue(pdf_bytes(self.s,'Final Sample Selection').startswith(b'%PDF'));self.assertTrue(verify_audit(self.s))
    def test_year_only_and_identical_file_reimport(self):
        path=self.create(self.root/'combined.xlsx');self.add(path);before=copy.deepcopy(self.e.rows);pid=self.pids[0];year='2023-24'
        self.assertEqual(self.e.remove_scope(pid,year,'QA year revision'),5);self.assertEqual(len(self.e.rows),40);self.assertEqual(self.e.mappings[0][-1],40)
        self.assertEqual(self.add(path,(pid,year)),5);self.assertEqual(self.e.last_scope_skipped,40);self.assertEqual(len(self.e.rows),45);self.assertEqual(len(self.e.mappings),1);self.assertEqual(self.e.mappings[0][-1],45);self.assertEqual({r['id'] for r in self.e.rows},{r['id'] for r in before});self.assertEqual(self.add(path,(pid,year)),0);self.assertEqual(self.add(path),0)
    def test_full_source_removal_and_reimport(self):
        a=self.create(self.root/'p1.xlsx',(0,));b=self.create(self.root/'p2.xlsx',(1,));self.add(a);self.add(b);key=self.e.source_sets()[0][0];self.assertEqual(self.e.remove_source(key,'QA corrected source'),15);self.assertNotIn(key,self.e.files);self.assertEqual(len(self.e.mappings),1);self.assertEqual(self.e.mappings[0][0],'p2.xlsx');self.assertEqual(self.add(a),15);self.assertEqual(len(self.e.rows),30);self.assertEqual(sum(m[-1] for m in self.e.mappings),30)
    def test_backup_before_and_after_removal_and_legacy_keys(self):
        a=self.create(self.root/'combined.xlsx');self.add(a);self.e.generate(42,12);original_selection=dict(self.e.selected);self.e.mapping_keys=[] # exercise legacy reconstruction
        old=make_backup(self.s,self.session,'qa-targeted-revision-passphrase','Before revision');oldbytes=old.read_bytes();self.e.remove_scope(self.pids[0],'2023-24','QA revision');new=make_backup(self.s,self.session,'qa-targeted-revision-passphrase','After removal');r=restore_backup(new,'qa-targeted-revision-passphrase',self.session);original=restore_backup(old,'qa-targeted-revision-passphrase',self.session)
        try:
            self.assertEqual(len(original.engine.rows),45);self.assertEqual(original.engine.selected,original_selection);self.assertEqual(len(r.engine.rows),40);self.assertFalse(r.engine.selected);self.assertEqual(r.engine.mappings[0][-1],40);self.assertEqual(r.engine.mapping_keys,self.e.mapping_keys);self.assertEqual(old.read_bytes(),oldbytes);self.assertTrue(verify_audit(r))
        finally:r.db.close();original.db.close()
    def test_empty_scope_and_missing_reason_no_mutation(self):
        self.add(self.create(self.root/'one.xlsx',(0,)));before=copy.deepcopy(self.e.rows)
        for args in [(self.pids[0],None,''),(self.pids[1],None,'QA'),('invalid',None,'QA')]:
            with self.assertRaises(ValueError):self.e.remove_scope(*args)
        self.assertEqual(self.e.rows,before)
    def test_unknown_year_scope_and_unallocated_source(self):
        a=self.create(self.root/'one.xlsx',(0,));self.add(a);r=self.e.rows[0];r['year']='';r['signed']='';other=self.e.rows[1];other['partner']='';self.assertEqual(self.e.remove_scope(self.pids[0],'','QA unknown year'),1);self.assertIn(other,self.e.rows);key=self.e.source_sets()[0][0];self.assertEqual(self.e.remove_source(key,'QA unallocated source'),14);self.assertFalse(self.e.rows);self.assertFalse(self.e.mappings);self.assertFalse(self.e.files)
