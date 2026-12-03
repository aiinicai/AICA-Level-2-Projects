import io,tempfile,unittest
from decimal import Decimal
from pathlib import Path
import xlsxwriter
from openpyxl import load_workbook
from peerlens.intake import detect,amount_crore,read_file
from peerlens.mapping_ui import mapping_error
from peerlens.store import paise,rupees
from peerlens.single_reviewer import LocalSession
from peerlens.reporting import excel_bytes,pdf_bytes
from peerlens.engine import group
from peerlens.backups import make_backup,restore_backup
HEADERS=['S.No.','UDIN','Name of Client','Name of Branch','Name of Signing Partner','Type of Engagement','Date of Signing of Document','TURNOVER RS. IN LAKH','BORROWING RS. IN LAKH',' NETWORTH RS. IN LAKH']
KEYS=['serial','udin','client','branch','partner','description','signed','turnover','borrowing','networth']
class StandardUDINTests(unittest.TestCase):
 def test_header_mapping(self):
  h,m=detect([HEADERS]+[[None]*10]*107);self.assertEqual(h,0);self.assertEqual(m,dict(zip(KEYS,range(10))));self.assertEqual(mapping_error(m,'',''),'');self.assertEqual(detect([['Title'],[],HEADERS])[0],2)
 def test_full_rupees(self):
  self.assertEqual(paise('4,00,00,000.25',unit='rupees'),4_000_000_025);self.assertEqual(rupees(4_000_000_025),'4,00,00,000.25');self.assertEqual(paise('400'),paise('40000000',unit='rupees'))
  for bad in ['-1','1.001','NaN','bad']:
   with self.assertRaises(ValueError):paise(bad,unit='rupees')
 def test_source_units(self):
  self.assertEqual(amount_crore('1,250.50',HEADERS[7]),Decimal('12.505'));self.assertEqual(amount_crore('12.505','Turnover crore'),Decimal('12.505'));self.assertEqual(amount_crore('125050000','Turnover INR'),Decimal('12.505'));self.assertEqual(amount_crore('-250',HEADERS[9],signed=True),Decimal('-2.5'));self.assertIsNone(amount_crore('',HEADERS[8]))
 def test_end_to_end(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);a=LocalSession(root/'local');s=a.new_workspace()
   try:
    s.confidentiality=True;office=s.branches()[0]['name']
    for i in range(3):s.partner_save(dict(name=f'Fabricated Partner {i+1}',membership_no=f'00000{i+1}',role='Partner',branch_id='B1',joined_on='2020-04-01',left_on=None,assurance_status='yes'))
    for y in s.years():
     d={k:'' for k in ('total_pu_revenue','assurance_function_revenue','tax_paise','other_paise','staff','articles')};d['revenue_from_assurance_clients']='4,00,00,000';s.finance_save(y['fy'],d,unit='rupees')
    e=s.engine
    for i,p in enumerate(s.partners()):
     f=root/f'Fabricated_P{i+1}.xlsx';w=xlsxwriter.Workbook(f);sh=w.add_worksheet('Working');sh.write_row(0,0,HEADERS)
     for j in range(15):
      n=i*15+j;sh.write_row(j+1,0,[j+1,f'00000000QA{n:08}',f'Fabricated Client {n}',office,p['name'],('Tax Audit','Statutory Audit','Certification')[j%3],f'15-07-{2022+j//5}',100+n,20+n,-10+n])
     sh.write(16,0,16);w.close();digest,sheets=read_file(f);name,rows=sheets[0];h,m=detect(rows);self.assertEqual(m,dict(zip(KEYS,range(10))));self.assertEqual(e.import_sheet(f,digest,name,rows,h,m),15)
    self.assertEqual(e.counts()['raw'],45);self.assertEqual(e.counts()['exceptions'],0);self.assertEqual(e.minimum(e.eligible())[0],10);self.assertEqual(e.rows[0]['turnover'],Decimal('1'));self.assertEqual(e.rows[0]['borrowing'],Decimal('0.2'));self.assertEqual(e.rows[0]['networth'],Decimal('-0.1'));self.assertEqual(len({(r['partner'],r['year']) for r in e.rows}),9)
    for count,n in [(0,10),(12,12),(15,15)]:
     e.generate(42,count);selected=[r for r in e.eligible() if r['id'] in e.selected];self.assertEqual(len({group(r) for r in selected}),n);top=max((r for r in e.eligible() if r['service']=='Statutory Audit'),key=lambda r:r['turnover']);self.assertIn(top['id'],e.selected)
    e.generate(42,12);e.approve('Fabricated selection; unassessed criteria require independent verification.');book=load_workbook(io.BytesIO(excel_bytes(s,'Final Sample Selection')),read_only=True);self.assertEqual(book['Final Sample Selection'].max_row,17);book.close();self.assertTrue(pdf_bytes(s,'Final Sample Selection').startswith(b'%PDF'))
    saved=make_backup(s,a,'fabricated-test-passphrase','Test exact source format');restored=restore_backup(saved,'fabricated-test-passphrase',a)
    try:self.assertEqual(restored.engine.rows[0]['networth'],Decimal('-0.1'));self.assertEqual(len(restored.engine.selected),12);self.assertEqual(restored.finance()[0]['revenue_from_assurance_clients'],4_000_000_000)
    finally:restored.db.close()
   finally:s.db.close()
