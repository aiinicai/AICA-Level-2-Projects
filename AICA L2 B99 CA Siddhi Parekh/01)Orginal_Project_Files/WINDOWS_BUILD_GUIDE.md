# Windows x64 build guide | PeerLens 1.3.3 Single Reviewer Edition

**Source/build package only; Windows executable not compiled here.** Use Python 3.12 x64 (recommended) or 3.13 x64. Keep earlier versions as backups. Extract to a local, non-synchronised directory. The dedicated per-user runtime is now `%LOCALAPPDATA%\PL12R1\v`. This avoids deep Qt paths under your project directory.

1. Run install_dependencies.bat and wait for INSTALLATION SUCCESSFUL. Internet may be needed for initial setup. Do not move/copy any old .venv; it is ignored. All BAT scripts depend on runtime_paths.bat.
2. Run run_application.bat and verify direct dashboard opening and fabricated-data import/reporting. No pip installation occurs on normal launch.
3. Run run_core_tests.bat and run_gui_smoke_test.bat on Windows. Keep the separate supplied test fixture folders beside the application for regression tests. No test data is bundled into the executable.
4. Run build_exe.bat. Initial build dependencies may require internet. The build and dist directories are kept in the same short local runtime root. The spec and source stay in the project folder.
5. Run open_exe_folder.bat or paste `%LOCALAPPDATA%\PL12R1\dist\PeerLens_Assurance` into File Explorer. Double-click PeerLens_Assurance.exe. Keep the entire directory, including _internal and notices. Create a desktop shortcut using right-click > Show more options > Send to > Desktop (create shortcut).
6. Test on an authorised Windows computer without Python installed; disconnect network and run the fabricated-data workflow. Only after successful verification distribute the entire one-folder output. No signed binary or installer supplied.
7. Optional: build_exe.bat onefile writes `%LOCALAPPDATA%\PL12R1\dist_onefile`; extra startup/extraction and licence checks apply.

**If installation fails:** capture the actual error. The next installer run rebuilds its own incomplete runtime under PL12R1, not your old .venv or project files. If the user profile path itself is unusually long, consult IT/support. Do not change registry settings or disable Defender/Smart App Control. If a downloaded script or executable is blocked, stop and seek approval from IT or a signed distribution.

**Direct launch from an authorised Command Prompt in the application folder, after successful installation:**

```cmd
"%LOCALAPPDATA%\PL12R1\v\Scripts\python.exe" main.py
```

Offline runtime does not require package downloads. Offline build requires verified compatible wheels obtained beforehand. See RELEASE_CHECKLIST.md before real data usage.
