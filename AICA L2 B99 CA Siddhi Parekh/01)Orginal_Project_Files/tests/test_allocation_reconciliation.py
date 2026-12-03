"""Reproduce the reported counts without using the actual confidential workbooks."""
import tempfile,unittest,io
from pathlib import Path
import xlsxwriter,openpyxl
from peerlens.single_reviewer import LocalSession
from peerlens.intake import read_file,row_one_mapping
from peerlens.reporting import excel_bytes,pdf_bytes,build_reports
from peerlens.backups import make_backup,restore_backup
from test_standard_udin import HEADERS

class AllocationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.session=LocalSession(self.root/'local');self.s=self.session.new_workspace();self.s.confidentiality=True;self.e=self.s.engine
        for i in range(4):
            self.s.partner_save(dict(name=f'QA Partner {i+1}',membership_no=f'00000{i+1}',role='Partner',branch_id='B1',joined_on='2020-04-01',left_on=None,assurance_status='yes'))
        for y in self.s.years():
            d={k:'' for k in ('total_pu_revenue','assurance_function_revenue','tax_paise','other_paise','staff','articles')};d['revenue_from_assurance_clients']='40000000';self.s.finance_save(y['fy'],d,unit='rupees')
    def tearDown(self):self.s.db.close();self.tmp.cleanup()
    def add(self,i,n,partner,branch,service='Tax Audit',signed='15-07-2024',year=''):
        p=self.root/f'QA_{i}.xlsx';w=xlsxwriter.Workbook(p);sh=w.add_worksheet('Working');sh.write_row(0,0,HEADERS)
        for j in range(n):sh.write_row(j+1,0,[j+1,f'00000000QA{i*1000+j:08}',f'Fabricated Client {i}-{j}',branch,partner,service,signed,100+j,20,30])
        w.close();digest,ss=read_file(p,saved_values=True);name,rows=ss[0];m,reason=row_one_mapping(rows);self.assertFalse(reason);return self.e.import_sheet(p,digest,name,rows,0,m,year=year)
    def test_reported_317_row_case_bulk_resolution_and_outputs(self):
        for i,n in enumerate((46,36,128,107)):
            self.assertEqual(self.add(i,n,f'Unmatched name {i}' if i<3 else 'QA Partner 4','Unmatched office','QA description'),n)
        e=self.e;self.assertEqual(len(e.rows),317);self.assertEqual(sum(r[2] for r in e.import_status()),317);expected=set(e.expected());self.assertEqual(sum(r[2] for r in e.import_status() if (r[0],r[1]) in expected),107);self.assertEqual(len(e.eligible()),0)
        self.assertEqual(sum(r[2] for r in e.import_status() if r[-1]=='Unassigned partner'),210);self.assertEqual(len(e.allocation_groups()),4);self.assertEqual(dict(e.unclassified_groups()),{'QA description':317})
        for g in e.allocation_groups():
            i=int(Path(g['source']).stem.split('_')[1]);p=next(p for p in self.s.partners() if p['name']==f'QA Partner {i+1}');self.assertEqual(e.allocate_group(g['key'],p['id'],'B1',reason='Verified fictional source allocation'),g['rows'])
        self.assertEqual(e.classify_group('QA description','Tax Audit','Verified fictional service'),317);self.assertEqual(len(e.eligible()),317);self.assertEqual(sum(r[2] for r in e.import_status() if (r[0],r[1]) in expected),317);self.assertEqual(len(e.unresolved()),0);self.assertEqual(e.minimum(e.eligible())[0],10)
        self.assertEqual(e.rows[0]['source_partner'],'Unmatched name 0');self.assertEqual(e.rows[0]['source_branch'],'Unmatched office');self.assertEqual(e.rows[0]['signed'],'2024-07-15');e.generate(42,12);self.assertEqual(len(build_reports(self.s)['Final Sample Selection'][1]),12);wb=openpyxl.load_workbook(io.BytesIO(excel_bytes(self.s,'Final Sample Selection')),read_only=True);self.assertEqual(wb['Final Sample Selection'].max_row,17);wb.close();self.assertTrue(pdf_bytes(self.s,'Final Sample Selection').startswith(b'%PDF'))
        p=make_backup(self.s,self.session,'fabricated-reconciliation-passphrase','QA corrected allocation');restored=restore_backup(p,'fabricated-reconciliation-passphrase',self.session)
        try:self.assertEqual(sum(r[2] for r in restored.engine.import_status()),317);self.assertEqual(len(restored.engine.selected),12);self.assertEqual(restored.engine.rows[0]['source_partner'],'Unmatched name 0')
        finally:restored.db.close()
    def test_unknown_and_unexpected_year_visible_and_restriction_correction(self):
        self.add(0,2,'QA Partner 1','Head Office',signed='');self.add(1,3,'QA Partner 1','Head Office',signed='15-07-2026');self.add(2,4,'QA Partner 1','Head Office',signed='15-07-2024',year='2023-24')
        e=self.e;self.assertEqual(sum(r[2] for r in e.import_status()),9);self.assertTrue(any(r[-1]=='Signing date missing / invalid' and r[2]==2 for r in e.import_status()));self.assertTrue(any(r[-1]=='Outside expected partner-year' and r[2]==3 for r in e.import_status()));self.assertEqual(len(e.eligible()),0)
        g=next(g for g in e.allocation_groups() if g['file_year']);self.assertEqual(e.allocate_group(g['key'],clear_year=True,reason='File has verified signing dates'),4);self.assertEqual(len(e.eligible()),4);self.assertEqual(e.rows[-1]['year'],'2024-25');self.assertEqual(e.rows[-1]['signed'],'2024-07-15')
        with self.assertRaises(ValueError):e.allocate_group(g['key'],partner='invalid',reason='QA')
        with self.assertRaises(ValueError):e.classify_group('Tax Audit','Certification','')
        e.generate(42,4);self.assertTrue(e.selected);g=next(g for g in e.allocation_groups() if g['source']=='QA_2.xlsx');pid=next(p['id'] for p in self.s.partners() if p['name']=='QA Partner 2');e.allocate_group(g['key'],partner=pid,reason='Verified corrected partner');self.assertFalse(e.selected)
