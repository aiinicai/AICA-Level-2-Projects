"""Regression: standard row-1 layout, cached formulas, incomplete rows and reports."""
import io, tempfile, unittest
from pathlib import Path
from decimal import Decimal
import xlsxwriter, openpyxl
from peerlens.intake import read_file, row_one_mapping
from peerlens.mapping_ui import mapping_error, mapped_preview
from peerlens.single_reviewer import LocalSession
from peerlens.reporting import excel_bytes,pdf_bytes,build_reports
from peerlens.backups import make_backup,restore_backup
from test_standard_udin import HEADERS

class PartialIntakeTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.session=LocalSession(self.root/'local');self.s=self.session.new_workspace();self.s.confidentiality=True;self.e=self.s.engine
  self.s.partner_save(dict(name='Fabricated Partner',membership_no='000001',role='Partner',branch_id='B1',joined_on='2020-04-01',left_on=None,assurance_status='yes'))
  for y in self.s.years():
   d={k:'' for k in ('total_pu_revenue','assurance_function_revenue','tax_paise','other_paise','staff','articles')};d['revenue_from_assurance_clients']='40000000';self.s.finance_save(y['fy'],d,unit='rupees')
 def tearDown(self):self.s.db.close();self.temp.cleanup()
 def row(self,n):return [n+1,f'00000000QA{n:08}',f'Fabricated Client {n}','Head Office','Fabricated Partner','Statutory Audit' if n%2 else 'Tax Audit',f'15-07-{2022+n%3}',100+n,20,-10]
 def add(self,path):
  raw=path.read_bytes();digest,ss=read_file(path,saved_values=True);n=0
  for name,rows in ss:
   m,reason=row_one_mapping(rows)
   if not reason:n+=self.e.import_sheet(path,digest,name,rows,0,m)
  self.assertEqual(path.read_bytes(),raw);return n
 def test_cached_formula_and_optional_blanks(self):
  p=self.root/'cached.xlsx';w=xlsxwriter.Workbook(p);sh=w.add_worksheet('Working');sh.write_row(0,0,HEADERS)
  for n in range(15):
   sh.write_row(n+1,0,self.row(n));sh.write_formula(n+1,0,'=ROW()-1',None,n+1)
  sh.write_formula(2,7,'=1000+200',None,1200);sh.write_formula(3,8,'=1+1',None,'');sh.write_blank(4,9,None);sh.write_formula(5,7,'=1/0',None,'#DIV/0!');w.close()
  self.assertEqual(self.add(p),15);self.assertEqual(self.e.rows[1]['turnover'],Decimal('12'));self.assertIsNone(self.e.rows[2]['borrowing']);self.assertIsNone(self.e.rows[4]['turnover']);self.assertTrue(self.e.rows[0]['intake_notes']);self.assertEqual(self.e.counts()['exceptions'],0)
  self.e.generate(42,12);self.assertEqual(len(self.e.selected),12);self.assertEqual(len(build_reports(self.s)['Final Sample Selection'][1]),12);self.assertTrue(excel_bytes(self.s,'Final Sample Selection').startswith(b'PK'));self.assertTrue(pdf_bytes(self.s,'Final Sample Selection').startswith(b'%PDF'))
  self.assertIn(self.e.rows[1]['id'],self.e.selected);self.assertTrue(any(x[1]=='Import notes / saved formula values' for x in self.e.results()))
 def test_no_cache_invalid_and_incomplete_rows_retained_and_restored(self):
  p=self.root/'partial.xlsx';w=openpyxl.Workbook();sh=w.active;sh.title='Working';sh.append(HEADERS)
  for n in range(15):sh.append(self.row(n))
  sh['H2']='=2+3';sh['B3']='=CONCAT("NOT","CACHED")';sh['B4']='';sh['B5']='invalid-id';sh['G6']=None;sh['F7']=None;sh['D8']=None;sh['C9']=None;sh['I10']='#N/A';sh.append([16]+[None]*9);w.save(p);w.close()
  self.assertEqual(self.add(p),15);self.assertIsNone(self.e.rows[0]['turnover']);self.assertEqual(self.e.rows[1]['udin'],'');self.assertEqual(self.e.rows[3]['udin'],'INVALID-ID');self.assertEqual(self.e.counts()['exceptions'],7);self.assertEqual(len(self.e.eligible()),8)
  self.assertIn('Missing/invalid UDIN; confirm number',self.e.issues()[self.e.rows[2]['id']]);self.assertNotIn('Conflicting duplicate UDIN',self.e.issues()[self.e.rows[2]['id']]);self.assertIsNone(self.e.rows[8]['borrowing'])
  self.e.generate(42);self.assertTrue(self.e.selected);self.assertTrue(pdf_bytes(self.s,'Final Sample Selection').startswith(b'%PDF'))
  with self.assertRaises(ValueError):self.e.approve('Incomplete population')
  saved=make_backup(self.s,self.session,'fabricated-backup-passphrase','Incomplete population test');r=restore_backup(saved,'fabricated-backup-passphrase',self.session)
  try:self.assertEqual(r.engine.counts(),self.e.counts());self.assertEqual(r.engine.rows[1]['intake_notes'],self.e.rows[1]['intake_notes']);self.assertEqual(r.engine.selected,self.e.selected)
  finally:r.db.close()
  self.e.correction(self.e.rows[2]['id'],{'udin':self.row(2)[1]},'Verified fabricated UDIN');self.assertNotIn(self.e.rows[2]['id'],self.e.issues())
 def test_partial_column_mapping_and_raw_csv_formula(self):
  p=self.root/'partial.csv';p.write_text('UDIN,Name of Client\n00000000QA00000001,Fabricated Client\n,Other Fabricated Client\n=1+1,Third Fabricated Client\n',encoding='utf-8')
  self.assertEqual(mapping_error({'udin':0,'client':1},'','',partial=True),'');self.assertTrue(mapping_error({'udin':0,'client':0},'','',partial=True));self.assertEqual(self.add(p),3);self.assertEqual(self.e.counts()['exceptions'],3);self.assertEqual(self.e.rows[2]['udin'],'');self.assertFalse(self.e.eligible())
 def test_preview_cached_date(self):
  p=self.root/'dates.xlsx';w=xlsxwriter.Workbook(p);sh=w.add_worksheet();sh.write_row(0,0,HEADERS);sh.write_row(1,0,self.row(0));sh.write_formula(1,6,'=DATE(2022,7,15)',w.add_format({'num_format':'dd-mm-yyyy'}),44757);w.close();_,ss=read_file(p,saved_values=True);rows=ss[0][1];m,_=row_one_mapping(rows);self.assertEqual(mapped_preview(rows,0,m)[0][3],'15-07-2022');self.assertEqual(self.add(p),1);self.assertEqual(self.e.rows[0]['signed'],'2022-07-15')
