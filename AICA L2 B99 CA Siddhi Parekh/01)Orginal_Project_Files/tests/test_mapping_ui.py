import unittest
from peerlens.mapping_ui import partner_suggestion, mapped_preview, mapping_error
from peerlens.intake import detect
class MappingUITests(unittest.TestCase):
    def test_partner_suggestion(self):
        p=[{'id':'P1','name':'CA Demo One'},{'id':'P10','name':'CA Demo Ten'}]
        self.assertEqual(partner_suggestion('P1_Combined_3_Years.xlsx / UDIN list',p),'P1')
        self.assertEqual(partner_suggestion('P10_Combined.xlsx',p),'P10')
        self.assertEqual(partner_suggestion('P1_P10_Combined.xlsx',p),'')
        self.assertEqual(partner_suggestion('Other.xlsx',p),'')
    def test_preview(self):
        rows=[['UDIN','Client Name','PAN','Signing Date','Document Description','UDIN Status'],['DEMO-UDIN-A','Demo Client','DEMO-PAN-A','31-03-2023','Tax Audit','Active'],['DEMO-UDIN-B','Demo Client','DEMO-PAN-B','01-04-2023','Tax Audit','Active']]+[['DEMO-UDIN-C','Demo Client','DEMO-PAN-C','bad','Tax Audit','']]*5
        h,m=detect(rows);r=mapped_preview(rows,h,m)
        self.assertEqual(len(r),5);self.assertEqual(r[0][2],'Masked');self.assertEqual(r[0][4],'2022-23');self.assertEqual(r[1][4],'2023-24');self.assertEqual(r[2][3],'Invalid / missing')
    def test_required_fields(self):
        m={'udin':0,'client':1,'signed':2,'description':3}
        self.assertEqual(mapping_error(m,'P1','B1'),'');self.assertIn('Select Partner',mapping_error(m,'','B1'));self.assertIn('Select Office',mapping_error(m,'P1',''))
        self.assertEqual(mapping_error(dict(m,partner=4,branch=5),'',''),'')
        self.assertIn('Date of Signing',mapping_error({k:v for k,v in m.items() if k!='signed'},'P1','B1'))
        self.assertIn('twice',mapping_error(dict(m,pan=1),'P1','B1'))
