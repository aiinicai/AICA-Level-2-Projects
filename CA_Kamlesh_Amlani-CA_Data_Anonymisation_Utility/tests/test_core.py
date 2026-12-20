import unittest,tempfile,json
from pathlib import Path
from core.engine import *
class Tests(unittest.TestCase):
 def test_mapping(self):
  m=Mapping();m.values={'ABC':'XYZ','AB':'Q','XYZ':'R'};self.assertEqual(m.replace('ABC AB XYZ'),'XYZ Q R')
 def test_finance(self):
  f=Finance();self.assertEqual(Decimal(f.transform('10.25'))+Decimal(f.transform('-2.25')),Decimal(f.transform('8.00')))
 def test_batch(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);a=p/'a.txt';b=p/'b.json';a.write_text('pan^name^amount\nABCDE1234F^Synthetic Person^10.25\n');b.write_text(json.dumps({'pan':'ABCDE1234F','name':'Synthetic Person','amount':10.25}));h=digest(a);r=run_batch([a,b],p/'out',Mapping(),Finance());j=json.loads((r/'output_002.json').read_text());self.assertIn(j['pan'],(r/'output_001.txt').read_text());self.assertEqual(j['amount'],20.5);self.assertEqual(digest(a),h)
 def test_unknown(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);a=p/'a.json';a.write_text('{"mystery":123}');self.assertRaises(Blocked,run_batch,[a],p/'out',Mapping());self.assertEqual(list((p/'out').iterdir()),[])
 def test_xlsx(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);a=p/'a.xlsx';w=Workbook();w.active.append(['name','amount']);w.active.append(['Synthetic Person',10]);w.save(a);r=run_batch([a],p/'out',Mapping(),Finance());self.assertEqual(load_workbook(r/'output_001.xlsx').active['B2'].value,20)
if __name__=='__main__':unittest.main()
