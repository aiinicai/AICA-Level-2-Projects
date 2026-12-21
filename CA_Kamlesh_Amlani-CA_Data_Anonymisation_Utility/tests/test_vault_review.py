import unittest,tempfile
from pathlib import Path
from core.engine import Mapping,Finance
from core.vault import save_vault,load_vault,restore_text
from core.review import manifest,approve
class Tests(unittest.TestCase):
 def test_vault(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'private.vault';m=Mapping();m.add('Synthetic Person');save_vault(p,m,'test password');self.assertNotIn(b'Synthetic Person',p.read_bytes());self.assertEqual(load_vault(p,'test password'),m.values);self.assertEqual(restore_text(m.replace('Synthetic Person'),load_vault(p,'test password')),'Synthetic Person')
   with self.assertRaises(ValueError):load_vault(p,'wrong')
   with self.assertRaises(FileExistsError):save_vault(p,m,'test password')
   b=bytearray(p.read_bytes());b[-1]^=1;p.write_bytes(b)
   with self.assertRaises(ValueError):load_vault(p,'test password')
 def test_blank(self):
  with tempfile.TemporaryDirectory() as t:
   with self.assertRaises(ValueError):save_vault(Path(t)/'x',Mapping(),'')
 def test_review(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);a=p/'output_001.txt';a.write_text('synthetic');h=manifest(p)
   with self.assertRaises(ValueError):approve(p,h,False)
   a.write_text('changed')
   with self.assertRaises(ValueError):approve(p,h,True)
   approve(p,manifest(p),True);self.assertTrue((p/'local_review_approval.json').exists())
