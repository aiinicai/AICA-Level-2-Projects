"""Build the portable Windows edition: a folder (and zip) that runs with no install.

    dist\\PayrollStudio-<version>-portable.zip, which holds one folder:
        PayrollStudio\\
            Payroll Studio.exe      launcher (tray icon, opens the browser)
            python\\                 official embeddable Python + all packages
            app\\                    the Studio program files
            READ ME FIRST.txt
    dist\\PayrollStudio-<version>-setup.exe   (only if Inno Setup 6 is installed)

The folder is assembled in a short staging path (%LOCALAPPDATA%\\PayrollStudioBuild)
because some package files sit deep inside it and Windows limits paths to 260
characters; a long project path would break the build. The staged folder is
kept after the build so it can be tested directly.

Run on a Windows computer with internet (packages and Python are downloaded
once and cached in build\\cache). The computer it runs on does not need the
Python version being bundled; any Python 3.11+ with pip can run this script.

    python tools\\build_portable.py                 # Python 3.14 (default)
    python tools\\build_portable.py --python 3.12   # another series
    python tools\\build_portable.py --no-zip --no-installer
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import __version__  # noqa: E402
from tools.make_release import release_files  # noqa: E402

PY_FTP = "https://www.python.org/ftp/python/"
CACHE = ROOT / "build" / "cache"
DIST = ROOT / "dist"
STAGE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PayrollStudioBuild"
FOLDER = "PayrollStudio"
MAX_PATH = 259
CSC = Path(os.environ.get("WINDIR", r"C:\Windows")) / r"Microsoft.NET\Framework64\v4.0.30319\csc.exe"
ISCC_CANDIDATES = [
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Inno Setup 6" / "ISCC.exe",
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Inno Setup 6" / "ISCC.exe",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
]
APP_NAME = "Payroll Studio"


def step(msg: str) -> None:
    print(f"\n== {msg}", flush=True)


def fetch(url: str, dest: Path) -> Path:
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    tmp.replace(dest)
    return dest


def latest_embed(series: str) -> tuple[str, str]:
    """Newest release of a series (e.g. 3.14) that has a Windows embeddable zip."""
    with urllib.request.urlopen(PY_FTP, timeout=60) as r:
        listing = r.read().decode("utf-8", "ignore")
    versions = sorted({m for m in re.findall(r'href="(\d+\.\d+\.\d+)/"', listing) if m.startswith(series + ".")},
                      key=lambda v: tuple(int(x) for x in v.split(".")), reverse=True)
    for v in versions:
        url = f"{PY_FTP}{v}/python-{v}-embed-amd64.zip"
        try:
            urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30).close()
            return v, url
        except Exception:  # noqa: BLE001 - try the previous release
            continue
    raise SystemExit(f"No Windows embeddable Python found for {series} on python.org")


def make_icon(path: Path) -> Path:
    """App icon: teal rounded square with three white bars (drawn, no image files needed)."""
    from PIL import Image, ImageDraw

    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([8, 8, size - 8, size - 8], radius=52, fill=(15, 118, 110, 255))
    for i, h in enumerate((0.38, 0.62, 0.86)):
        x0 = 52 + i * 56
        d.rounded_rectangle([x0, int(size - 44 - h * 150), x0 + 38, size - 44], radius=8, fill=(255, 255, 255, 255))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return path


def build_python(out: Path, series: str, offline_wheels: Path | None) -> str:
    version, url = None, None
    if offline_wheels is None:
        try:
            version, url = latest_embed(series)
        except Exception as exc:  # noqa: BLE001 - no internet / blocked: use the cached copy
            print(f"python.org not reachable ({type(exc).__name__}); using the cached Python download.")
    if version is None:
        cached = sorted(CACHE.glob(f"python-{series}.*-embed-amd64.zip"))
        if not cached:
            raise SystemExit("Offline build needs a cached embeddable Python in build\\cache")
        zpath = cached[-1]
        version = zpath.name.split("-")[1]
    else:
        zpath = fetch(url, CACHE / f"python-{version}-embed-amd64.zip")
    print(f"Python {version} embeddable ({zpath.stat().st_size / 1e6:.1f} MB), "
          f"sha256 {hashlib.sha256(zpath.read_bytes()).hexdigest()[:16]}...")
    pydir = out / "python"
    with zipfile.ZipFile(zpath) as z:
        z.extractall(pydir)
    # The ._pth file fixes sys.path: standard library, the packages folder and the app folder.
    pth = next(pydir.glob("python*._pth"))
    stdlib_zip = next(pydir.glob("python*.zip")).name
    pth.write_text(f"{stdlib_zip}\n.\nLib\\site-packages\n..\\app\nimport site\n", encoding="ascii")

    step("Installing packages (exact tested versions from requirements.lock.txt)")
    major_minor = ".".join(version.split(".")[:2])
    cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-compile",
           "--no-deps", "--only-binary=:all:", "--platform", "win_amd64", "--implementation", "cp",
           "--python-version", major_minor, "--target", str(pydir / "Lib" / "site-packages"),
           "-r", str(ROOT / "requirements.lock.txt")]
    if offline_wheels:
        cmd += ["--no-index", "--find-links", str(offline_wheels)]
    subprocess.run(cmd, check=True)
    return version


def trim(pydir: Path) -> None:
    """Remove files the app never uses (saves ~100 MB): caches, bundled tests, type stubs."""
    sp = pydir / "Lib" / "site-packages"
    removed = 0
    for p in list(sp.rglob("*")):
        if not p.exists():
            continue
        if p.is_dir() and (p.name == "__pycache__" or (p.name == "tests" and p.parent.name in {
                "pandas", "numpy", "matplotlib", "pyarrow", "plotly", "pydantic", "openpyxl", "reportlab"})):
            removed += sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
            shutil.rmtree(p, ignore_errors=True)
        elif p.is_file() and p.suffix in {".pyi", ".pyx", ".pxd", ".c", ".cpp", ".h", ".hpp"}:
            removed += p.stat().st_size
            p.unlink()
    print(f"Trimmed {removed / 1e6:.0f} MB")


def copy_app(out: Path) -> None:
    app = out / "app"
    for rel in release_files(ROOT):
        if (rel.parts[0] in {"tools"} or rel.name.endswith(".bat") or rel.name == ".gitignore"
                or rel.as_posix() == "tests/test_release.py"):
            continue  # build tools, source-install launchers and their tests are not part of the portable app
        dst = app / Path(*rel.parts)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / Path(*rel.parts), dst)


def deepest(out: Path) -> int:
    """Length of the longest path inside the folder, counted from (and including) the separator after it."""
    return max(len(str(p)) - len(str(out)) for p in out.rglob("*"))


def build_launcher(out: Path, icon: Path, max_base: int) -> Path:
    if not CSC.exists():
        raise SystemExit(f"C# compiler not found at {CSC} (part of Windows / .NET Framework 4)")
    src = (ROOT / "tools" / "launcher" / "PayrollStudioLauncher.cs").read_text(encoding="utf-8")
    work = ROOT / "build" / "launcher"
    work.mkdir(parents=True, exist_ok=True)
    cs = work / "PayrollStudioLauncher.cs"
    cs.write_text(src.replace("@VERSION@", __version__).replace("@MAXBASE@", str(max_base)), encoding="utf-8")
    exe = out / f"{APP_NAME}.exe"
    subprocess.run([str(CSC), "/nologo", "/target:winexe", "/optimize+", f"/win32icon:{icon}",
                    "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll", f"/out:{exe}", str(cs)], check=True)
    return exe


def write_readme(out: Path, py_version: str) -> None:
    (out / "READ ME FIRST.txt").write_text(f"""\
Payroll Consolidation & Analytics Studio {__version__}  (portable edition)
=====================================================================

START
  Double-click "{APP_NAME}.exe". After a few seconds the app opens in your
  web browser. A small teal icon appears near the clock (notification area);
  right-click it to open the app again, open your data folder, or quit.

  The first time, Windows may show "Windows protected your PC". Click
  "More info" and then "Run anyway". (The program is not code-signed.)

STOP
  Right-click the teal icon near the clock and choose "Quit {APP_NAME}".
  Closing the browser tab alone leaves the app running in the background.

PRIVACY
  Everything runs on this computer only. Nothing is sent over the internet.
  Your data, settings and logs are kept in:
      %LOCALAPPDATA%\\PayrollStudio
  Use "Clear all data" in the app's sidebar to remove uploaded data.

MOVING OR REMOVING
  Keep this whole folder together. It can live anywhere with a short path
  (Desktop, Documents, D:\\Apps, a USB drive). Avoid deeply nested folders:
  Windows limits file paths to 260 characters, and the program tells you if
  its folder is too deep. To remove the program, delete this folder; to remove your data
  too, also delete %LOCALAPPDATA%\\PayrollStudio.

REQUIREMENTS
  Windows 10 or 11, 64-bit. About 500 MB of disk space. No internet, no admin
  rights and no Python installation are needed.

Built {time.strftime('%d-%b-%Y')} with Python {py_version}.
""", encoding="utf-8")


def make_zip(out: Path) -> Path:
    DIST.mkdir(parents=True, exist_ok=True)
    target = DIST / f"PayrollStudio-{__version__}-portable.zip"
    if target.exists():
        target.unlink()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(out.rglob("*")):
            if p.is_file():
                z.write(p, f"{out.name}/{p.relative_to(out).as_posix()}")
    return target


def build_installer(out: Path, icon: Path) -> Path | None:
    iscc = next((p for p in ISCC_CANDIDATES if p.exists()), None)
    if iscc is None:
        print("Inno Setup 6 not found - skipping Setup.exe (install it from jrsoftware.org and run again).")
        return None
    iss = ROOT / "tools" / "installer" / "PayrollStudio.iss"
    subprocess.run([str(iscc), "/Q", f"/DAppVersion={__version__}", f"/DSourceDir={out}",
                    f"/DOutputDir={DIST}", f"/DIconFile={icon}", str(iss)], check=True)
    return DIST / f"PayrollStudio-{__version__}-setup.exe"


def size_mb(path: Path) -> float:
    if path.is_file():
        return path.stat().st_size / 1e6
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) / 1e6


def main() -> None:
    ap = argparse.ArgumentParser(description="Build the portable Windows edition.")
    ap.add_argument("--python", default="3.14", help="Python series to bundle (default 3.14)")
    ap.add_argument("--wheelhouse", type=Path, default=None,
                    help="build offline from this wheel folder (wheels for the bundled Python version)")
    ap.add_argument("--no-zip", action="store_true")
    ap.add_argument("--no-installer", action="store_true")
    args = ap.parse_args()
    if os.name != "nt":
        raise SystemExit("The portable edition is built on Windows.")

    out = STAGE / FOLDER
    step(f"Building {FOLDER} {__version__} in {out}")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    py_version = build_python(out, args.python, args.wheelhouse)
    trim(out / "python")
    step("Copying the app")
    copy_app(out)
    deep = deepest(out)
    max_base = MAX_PATH - deep  # longest allowed path of the PayrollStudio folder itself
    print(f"Deepest file is {deep} characters below the folder: the folder path must stay under "
          f"{max_base} characters (e.g. C:\\Users\\<name>\\Desktop\\{FOLDER} is fine).")
    step("Compiling the launcher")
    icon = make_icon(ROOT / "build" / "app.ico")
    build_launcher(out, icon, max_base)
    write_readme(out, py_version)
    print(f"Folder ready: {out} ({size_mb(out):.0f} MB)")
    if not args.no_zip:
        step("Zipping")
        z = make_zip(out)
        print(f"Zip ready: {z} ({size_mb(z):.0f} MB)")
    if not args.no_installer:
        step("Installer")
        setup = build_installer(out, icon)
        if setup:
            print(f"Setup ready: {setup} ({size_mb(setup):.0f} MB)")


if __name__ == "__main__":
    main()
