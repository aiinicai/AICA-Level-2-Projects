"""Regression checks for the fixed row-1 professional worksheet intake."""
import tempfile, unittest
from pathlib import Path
import xlsxwriter
from peerlens.intake import row_one_mapping, read_file
from peerlens.mapping_ui import mapping_error
from test_standard_udin import HEADERS, KEYS
from peerlens.single_reviewer import LocalSession

class RowOneTests(unittest.TestCase):
    def test_exact_row_one(self):
        mapping,reason=row_one_mapping([HEADERS,['irrelevant']])
        self.assertFalse(reason);self.assertEqual(mapping,dict(zip(KEYS,range(10))))
        self.assertFalse(mapping_error(mapping,'',''))
    def test_no_guessing_later_rows(self):
        for rows in ([],[[]],[['Particulars','2023-24','2024-25','2025-26']], [['Particulars','2023-24'],HEADERS], [HEADERS+['UDIN']]):
            mapping,reason=row_one_mapping(rows);self.assertEqual(mapping,{});self.assertTrue(reason)
    def test_mixed_worksheets_import(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'Fabricated_mixed.xlsx';w=xlsxwriter.Workbook(p)
            a=w.add_worksheet('Financial Summary');a.write_row(0,0,['Particulars','2023-24','2024-25','2025-26']);a.write_row(1,0,['Revenue',100,200,300])
            b=w.add_worksheet('Working');b.write_row(0,0,HEADERS)
            for j in range(15):b.write_row(j+1,0,[j+1,f'00000000QA{j:08}',f'Fabricated Client {j}','Head Office','Fabricated Partner','Tax Audit',f'15-07-{2022+j//5}',100+j,20,-10])
            c=w.add_worksheet('Other summary');c.write_row(0,0,['Title']);c.write_row(1,0,HEADERS);w.close()
            before=p.read_bytes();digest,sheets=read_file(p);s=LocalSession(root/'local').new_workspace()
            try:
                s.partner_save(dict(name='Fabricated Partner',membership_no='000001',role='Partner',branch_id='B1',joined_on='2020-04-01',left_on=None,assurance_status='yes'))
                # Use the current actual master label for this synthetic input.
                self.assertEqual(s.branches()[0]['name'],'Head Office')
                added=0;skipped=[]
                for name,rows in sheets:
                    mapping,reason=row_one_mapping(rows)
                    if reason:skipped.append(name);continue
                    added+=s.engine.import_sheet(p,digest,name,rows,0,mapping)
                self.assertEqual(skipped,['Financial Summary','Other summary']);self.assertEqual(added,15);self.assertEqual(s.engine.counts()['raw'],15);self.assertEqual(s.engine.counts()['exceptions'],0);self.assertEqual(s.engine.mappings[0][2],1);self.assertEqual(p.read_bytes(),before)
            finally:s.db.close()
