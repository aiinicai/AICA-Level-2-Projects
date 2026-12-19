"""Standalone Windows Client Installer Wizard for GSTR-1 & TallyPrime Pipeline.

Packages the pre-built application bundle (app_payload.zip) into a single
self-contained Setup.exe that clients can run without Python installed.
Supports interactive GUI installation and silent CLI mode (/S /D=<path>).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import winreg
import zipfile
from pathlib import Path
from tkinter import BooleanVar, StringVar, filedialog, messagebox, ttk
import tkinter as tk


APP_NAME = "GSTR-1 & TallyPrime Pipeline"
EXE_NAME = "GSTR1_Tally_Pipeline.exe"
REG_UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\GSTR1_Tally_Pipeline"


def _bundle_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def default_install_dir() -> Path:
    local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local_app) / "GSTR1_Tally_Pipeline"


def _desktop_dir() -> Path:
    for cand in (Path.home() / "OneDrive" / "Desktop", Path.home() / "Desktop"):
        if cand.exists():
            return cand
    return Path.home() / "Desktop"


def _start_menu_dir() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def _create_shortcut(lnk_path: Path, target_exe: Path, work_dir: Path) -> None:
    lnk_path.parent.mkdir(parents=True, exist_ok=True)
    ps_script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{str(lnk_path).replace(chr(39), chr(39)*2)}'); "
        f"$s.TargetPath = '{str(target_exe).replace(chr(39), chr(39)*2)}'; "
        f"$s.WorkingDirectory = '{str(work_dir).replace(chr(39), chr(39)*2)}'; "
        f"$s.IconLocation = '{str(target_exe).replace(chr(39), chr(39)*2)},0'; "
        f"$s.Description = '{APP_NAME}'; "
        "$s.Save()"
    )
    flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
    subprocess.run(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
        check=False,
        capture_output=True,
        creationflags=flags,
    )


def _write_uninstaller(install_dir: Path, desktop_lnk: Path | None, start_lnk: Path | None) -> Path:
    uninst = install_dir / "Uninstall.bat"
    del_desktop = f'if exist "{desktop_lnk}" del /f /q "{desktop_lnk}"\n' if desktop_lnk else ""
    del_start = f'if exist "{start_lnk}" del /f /q "{start_lnk}"\n' if start_lnk else ""
    content = (
        "@echo off\n"
        "taskkill /F /IM GSTR1_Tally_Pipeline.exe >nul 2>&1\n"
        f"{del_desktop}"
        f"{del_start}"
        f'reg delete "HKCU\\{REG_UNINSTALL_KEY}" /f >nul 2>&1\n'
        "cd /d %TEMP%\n"
        f'start "" /b cmd /c "timeout /t 2 /nobreak >nul & rmdir /s /q ""{install_dir}"""\n'
    )
    uninst.write_text(content, encoding="utf-8")
    return uninst


def _register_uninstall_entry(install_dir: Path, exe_path: Path, uninstaller_path: Path) -> None:
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_UNINSTALL_KEY) as key:
            winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, "2.0")
            winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, "AICA GST Pipeline")
            winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(install_dir))
            winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, str(exe_path))
            winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, f'"{uninstaller_path}"')
            winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)
    except OSError:
        pass


def perform_install(
    install_dir: Path,
    create_desktop: bool = True,
    create_start_menu: bool = True,
    progress_cb=None,
) -> Path:
    """Extract bundled application into install_dir cleanly while preserving any existing DB."""
    payload_zip = _bundle_root() / "app_payload.zip"
    if not payload_zip.exists():
        raise FileNotFoundError(f"Installer payload not found: {payload_zip}")

    install_dir = install_dir.resolve()
    install_dir.mkdir(parents=True, exist_ok=True)
    (install_dir / "05_Database").mkdir(exist_ok=True)
    (install_dir / "06_Exports").mkdir(exist_ok=True)

    # Stop any running instance inside target install_dir cleanly
    flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
    subprocess.run(["taskkill", "/F", "/IM", EXE_NAME], capture_output=True, creationflags=flags)

    # Clear previous runtime _internal on upgrade (never touching 05_Database or 06_Exports)
    old_internal = install_dir / "_internal"
    if old_internal.exists():
        shutil.rmtree(old_internal, ignore_errors=True)

    with zipfile.ZipFile(payload_zip, "r") as zf:
        members = zf.infolist()
        total = max(1, len(members))
        for idx, member in enumerate(members, 1):
            zf.extract(member, install_dir)
            if progress_cb and (idx % 15 == 0 or idx == total):
                progress_cb(int(idx * 85 / total), f"Extracting files ({idx}/{total})...")

    exe_path = install_dir / EXE_NAME
    if not exe_path.exists():
        raise RuntimeError(f"Extracted bundle did not contain {EXE_NAME}")

    if progress_cb:
        progress_cb(90, "Creating shortcuts...")
    desktop_lnk = _desktop_dir() / f"{APP_NAME}.lnk" if create_desktop else None
    start_lnk = _start_menu_dir() / f"{APP_NAME}.lnk" if create_start_menu else None
    if desktop_lnk:
        _create_shortcut(desktop_lnk, exe_path, install_dir)
    if start_lnk:
        _create_shortcut(start_lnk, exe_path, install_dir)

    if progress_cb:
        progress_cb(96, "Registering uninstaller...")
    uninstaller = _write_uninstaller(install_dir, desktop_lnk, start_lnk)
    _register_uninstall_entry(install_dir, exe_path, uninstaller)
    if progress_cb:
        progress_cb(100, "Installation complete!")
    return exe_path


class InstallerWizard(tk.Tk):
    """Single-click Windows setup wizard."""

    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_NAME} — Installer")
        for ico_cand in (_bundle_root() / "app_icon.ico", _bundle_root() / "assets" / "app_icon.ico"):
            if ico_cand.exists():
                try:
                    self.iconbitmap(str(ico_cand))
                    break
                except Exception:
                    pass
        w, h = 540, 360
        sw = max(w + 40, self.winfo_screenwidth())
        sh = max(h + 40, self.winfo_screenheight())
        w = min(w, sw - 40)
        h = min(h, sh - 60)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.resizable(False, False)

        self.dir_var = StringVar(value=str(default_install_dir()))
        self.desktop_var = BooleanVar(value=True)
        self.start_var = BooleanVar(value=True)
        self.launch_var = BooleanVar(value=True)
        self.status_var = StringVar(value="Ready to install GSTR-1 & TallyPrime Pipeline.")

        pad = {"padx": 18, "pady": 6}
        hdr = tk.Frame(self, bg="#1E3A8A", height=64)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(
            hdr,
            text=f"{APP_NAME} Setup",
            font=("Segoe UI", 14, "bold"),
            fg="white",
            bg="#1E3A8A",
        ).pack(anchor="w", padx=18, pady=(10, 0))
        tk.Label(
            hdr,
            text="Standalone Desktop Installer (No Python required)",
            font=("Segoe UI", 9),
            fg="#DBEAFE",
            bg="#1E3A8A",
        ).pack(anchor="w", padx=18)

        body = tk.Frame(self)
        body.pack(fill="both", expand=True, **pad)

        tk.Label(body, text="Install Folder:", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(4, 2))
        dir_row = tk.Frame(body)
        dir_row.pack(fill="x")
        tk.Entry(dir_row, textvariable=self.dir_var, font=("Segoe UI", 9)).pack(side="left", fill="x", expand=True, ipady=3)
        tk.Button(dir_row, text="Browse...", command=self._browse, width=10).pack(side="left", padx=(6, 0))

        tk.Checkbutton(body, text="Create Desktop shortcut", variable=self.desktop_var).pack(anchor="w", pady=(10, 0))
        tk.Checkbutton(body, text="Create Start Menu shortcut", variable=self.start_var).pack(anchor="w")
        tk.Checkbutton(body, text="Launch application after setup", variable=self.launch_var).pack(anchor="w")

        self.pbar = ttk.Progressbar(body, mode="determinate", maximum=100)
        self.pbar.pack(fill="x", pady=(16, 4))
        tk.Label(body, textvariable=self.status_var, font=("Segoe UI", 9), fg="#334155").pack(anchor="w")

        btns = tk.Frame(self)
        btns.pack(fill="x", padx=18, pady=(0, 14))
        self.cancel_btn = tk.Button(btns, text="Cancel", command=self.destroy, width=12)
        self.cancel_btn.pack(side="right", padx=(6, 0))
        self.install_btn = tk.Button(
            btns,
            text="Install",
            command=self._start_install,
            width=14,
            bg="#1D4ED8",
            fg="white",
            font=("Segoe UI", 9, "bold"),
        )
        self.install_btn.pack(side="right")

    def _browse(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.dir_var.get() or str(Path.home()))
        if chosen:
            self.dir_var.set(str(Path(chosen) / "GSTR1_Tally_Pipeline"))

    def _start_install(self) -> None:
        target = Path(self.dir_var.get().strip() or str(default_install_dir()))
        self.install_btn.config(state="disabled")
        self.cancel_btn.config(state="disabled")

        def worker() -> None:
            try:
                exe = perform_install(
                    target,
                    create_desktop=self.desktop_var.get(),
                    create_start_menu=self.start_var.get(),
                    progress_cb=lambda pct, txt: self.after(0, self._on_progress, pct, txt),
                )
                self.after(0, self._on_done, exe)
            except Exception as exc:
                self.after(0, self._on_error, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_progress(self, pct: int, txt: str) -> None:
        self.pbar["value"] = pct
        self.status_var.set(txt)

    def _on_done(self, exe_path: Path) -> None:
        if self.launch_var.get():
            subprocess.Popen([str(exe_path)], cwd=str(exe_path.parent))
        messagebox.showinfo("Setup Complete", f"Installed cleanly to:\n{exe_path.parent}")
        self.destroy()

    def _on_error(self, err: str) -> None:
        self.install_btn.config(state="normal")
        self.cancel_btn.config(state="normal")
        self.status_var.set("Installation failed.")
        messagebox.showerror("Installation Failed", err)


def main(argv: list[str] | None = None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    silent = any(a.upper() == "/S" for a in args)
    if silent:
        dest = default_install_dir()
        no_lnk = any(a.upper() == "/NO-SHORTCUT" for a in args)
        for a in args:
            if a.upper().startswith("/D="):
                dest = Path(a[3:].strip('"'))
        perform_install(dest, create_desktop=not no_lnk, create_start_menu=not no_lnk)
        return 0

    app = InstallerWizard()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
