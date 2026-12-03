"""Release resource/compatibility checks, not Windows executable tests."""
import unittest,ast,os
from pathlib import Path
from peerlens.vault import load_project,verify_audit
from peerlens.reporting import status
from peerlens.engine import group
ROOT=Path(__file__).resolve().parent.parent
FIXTURE=Path(os.environ.get('PEERLENS_FIXTURE_DIR',str(ROOT.parent/'PeerLens_Synthetic_UDIN')))
DEMO=Path(os.environ.get('PEERLENS_DEMO_PROJECT',str(ROOT.parent/'PeerLens_V0.9_Sample_Reports'/'PeerLens_Demo_Approved.peer')))
class ReleaseTests(unittest.TestCase):
    def test_python_syntax(self):
        for p in [ROOT/'main.py',ROOT/'collect_licenses.py',*ROOT.joinpath('peerlens').glob('*.py'),*ROOT.joinpath('tests').glob('*.py')]:ast.parse(p.read_text(encoding='utf-8'),filename=str(p))
    def test_resource_presence(self):
        for name in ('theme.qss','schema.sql','rules_baseline.json','PeerLens.ico','PeerLens.png','quick_guide.txt'):
            self.assertGreater((ROOT/'resources'/name).stat().st_size,0)
        self.assertEqual((ROOT/'resources'/'PeerLens.ico').read_bytes()[:4],b'\x00\x00\x01\x00')
    def test_spec_syntax_and_boundary(self):
        spec=(ROOT/'PeerLens_Assurance.spec').read_text();ast.parse(spec)
        self.assertIn("str(root/'resources')",spec);self.assertNotIn("root/'design'",spec);self.assertNotIn("root/'tests'",spec);self.assertIn('exclude_binaries=True',spec);self.assertIn('upx=False',spec)
    def test_fixture_files(self):
        self.assertEqual(len(list(FIXTURE.glob('*.xlsx'))),15);self.assertTrue((FIXTURE/'Expected_Results.json').exists())
    def test_existing_approved_project_compatibility(self):
        if not DEMO.exists():self.skipTest('Place the original demo report directory beside the application or set PEERLENS_DEMO_PROJECT.')
        s=load_project(DEMO,'Synthetic-demo-passphrase-2026')
        try:
            e=s.engine;self.assertEqual(e.counts()['raw'],1500);self.assertEqual(e.counts()['groups'],579);self.assertEqual(len({group(r) for r in e.eligible() if r['id'] in e.selected}),16);self.assertEqual(e.minimum(e.eligible())[0],15);self.assertEqual(status(s),'APPROVED DEMO');self.assertTrue(verify_audit(s));self.assertEqual(s.project()['mode'],'demo')
        finally:s.db.close()
    def test_release_scripts(self):
        self.assertIn('PyInstaller==6.16.0',(ROOT/'requirements-build.txt').read_text());self.assertIn('requirements-build.txt',(ROOT/'build_exe.bat').read_text());self.assertNotIn('pip install',(ROOT/'run_application.bat').read_text());self.assertIn('independent validation',(ROOT/'resources'/'quick_guide.txt').read_text().lower())
