"""Static deployment checks; cmd.exe and Windows package installation not executed here."""
import unittest
from pathlib import Path, PureWindowsPath
ROOT=Path(__file__).resolve().parents[1]
class InstallationRepairTests(unittest.TestCase):
    def test_common_short_runtime(self):
        helper=(ROOT/'runtime_paths.bat').read_text()
        self.assertIn(r'%LOCALAPPDATA%\PL12R1',helper)
        self.assertIn(r'%PL_ENV%\Scripts\python.exe',helper)
        for name in ('install_dependencies.bat','run_application.bat','build_exe.bat','run_core_tests.bat','run_gui_smoke_test.bat','open_exe_folder.bat'):
            body=(ROOT/name).read_text()
            self.assertIn('runtime_paths.bat',body)
            self.assertNotIn(r'.venv\Scripts\python.exe',body)
    def test_installation_success_guard(self):
        setup=(ROOT/'install_dependencies.bat').read_text()
        self.assertIn('-m pip check',setup)
        self.assertIn('from PySide6.QtWidgets import QApplication',setup)
        self.assertLess(setup.index('-m pip check'),setup.index('echo PeerLens 1.2.0 R1 runtime verified'))
        self.assertIn('-m venv --clear "%PL_ENV%"',setup)
        for name in ('run_application.bat','build_exe.bat','run_core_tests.bat','run_gui_smoke_test.bat'):
            self.assertIn('if not exist "%PL_READY%" goto missing',(ROOT/name).read_text())
    def test_reported_path_budget(self):
        suffix=PureWindowsPath(r'Lib\site-packages\PySide6\qml\QtQuick\Controls\FluentWinUI3\dark\images\pageindicatordelegate-indicator-delegate-current-hovered@2x.png')
        old=PureWindowsPath(r'D:\My Documents\User\00 PROFESSIONAL CAPSTONE\PeerLens_Assurance_V1.2.0_Professional_Release\PeerLens_Assurance_V1.2.0\.venv')/suffix
        new=PureWindowsPath(r'C:\Users\Example\AppData\Local\PL12R1\v')/suffix
        self.assertGreaterEqual(len(str(old)),260)
        self.assertLess(len(str(new)),260)
    def test_build_uses_short_output_and_work_dirs(self):
        build=(ROOT/'build_exe.bat').read_text()
        self.assertIn(r'--workpath "%PL_ROOT%\build"',build)
        self.assertIn(r'set "OUT=%PL_ROOT%\dist"',build)
        self.assertIn(r'%PL_ROOT%\dist\PeerLens_Assurance\PeerLens_Assurance.exe',(ROOT/'open_exe_folder.bat').read_text())
