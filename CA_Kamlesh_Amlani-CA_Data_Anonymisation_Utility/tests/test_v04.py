import unittest,tempfile
from pathlib import Path
from core.engine import Finance,Blocked,load
from core.reconcile import reconcile,restore_amount
from core.preview import preview
class V04(unittest.TestCase):
 def test_total(self): self.assertEqual(reconcile({'details':['10.25','-2.25'],'total':'8.00'},Finance())['status'],'matched')
 def test_mismatch(self): self.assertRaises(Blocked,reconcile,{'details':['10.25'],'total':'10.26'},Finance())
 def test_reverse(self): self.assertEqual(restore_amount('-20.50',Finance()),'-10.25')
 def test_reverse_rounding(self): self.assertRaises(Blocked,restore_amount,'1.01',Finance())
 def test_duplicate(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'a.json';p.write_text('{"name":"A","name":"B"}');self.assertRaises(Blocked,load,p)
 def test_preview(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'a.csv';p.write_text('name,amount\nSynthetic,10\n');self.assertIn('Synthetic | 10',preview(p))
