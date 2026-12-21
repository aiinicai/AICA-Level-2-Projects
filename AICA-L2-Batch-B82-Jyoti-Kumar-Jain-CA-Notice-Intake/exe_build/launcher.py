"""CA Office Notice Intake - portable demo launcher (the entry point of the Windows .exe).

What it does, every time it starts:
  1. Keeps ALL its data in one folder next to the .exe: "CA_Notice_Data" (database, filed notices,
     working copies, keys). Nothing is written to C:\\ProgramData and no database server is needed.
  2. Creates / updates the SQLite database (Django migrations).
  3. On the very first start, loads two synthetic sample records and sets up the
     "CA_Notice_Data\\Incoming Notices" folder; copies the sample files to "CA_Notice_Data\\Sample files".
  4. Starts the background worker (reads files dropped into the Incoming Notices folder).
  5. Starts the web server on this computer only (http://127.0.0.1:8765) and opens the browser.

No Gmail App Password, API key or database password is stored in the code or in the .exe.
Close the black window (or press Ctrl+C) to stop the app.

Run from source instead of the .exe:   python exe_build\\launcher.py
Options:  --port 8765   --no-browser   --no-worker   --data "D:\\Some Folder"
"""
import argparse
import os
import secrets
import shutil
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
# Where the code, templates and static files are (inside the .exe bundle when frozen)
APP_ROOT = Path(getattr(sys, "_MEIPASS", "")) if FROZEN else Path(__file__).resolve().parent.parent
# Where the user's data folder goes: next to the .exe (or the project folder when run from source)
HOME = Path(sys.executable).resolve().parent if FROZEN else APP_ROOT


def parse_args():
    p = argparse.ArgumentParser(description="CA Office Notice Intake - portable demo")
    p.add_argument("--port", type=int, default=int(os.environ.get("CA_DEMO_PORT", "8765")))
    p.add_argument("--data", default=os.environ.get("CA_DEMO_DATA", str(HOME / "CA_Notice_Data")))
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--no-worker", action="store_true")
    return p.parse_args()


def free_port(preferred):
    for port in [preferred] + list(range(preferred + 1, preferred + 20)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise SystemExit("No free port found near %s" % preferred)


def prepare_environment(data: Path):
    for sub in ("vault", "staging", "evidence", "Incoming Notices", "Sample files"):
        (data / sub).mkdir(parents=True, exist_ok=True)
    secret_file = data / "django_secret.txt"
    if not secret_file.exists():
        secret_file.write_text(secrets.token_urlsafe(50))
    env = {
        "DJANGO_SETTINGS_MODULE": "ca_notice.settings",
        "CA_DB_ENGINE": "sqlite",
        "CA_SQLITE_PATH": str(data / "ca_notice_demo.sqlite3"),
        "CA_SECRET_KEY_FILE": str(secret_file),
        "CA_SECRETS_KEY_FILE": str(data / "secrets.key"),   # used only if someone adds a Gmail ID in the demo
        "CA_DEBUG": "0",
        "CA_HTTPS": "0",                                     # plain http on this computer only
        "CA_ALLOWED_HOSTS": "localhost,127.0.0.1",
        "CA_VAULT_ROOT": str(data / "vault"),
        "CA_STAGING_ROOT": str(data / "staging"),
        "CA_EVIDENCE_ROOT": str(data / "evidence"),
        "CA_WORKER_POLL_SECONDS": "20",
        "CA_LOG_LEVEL": "WARNING",
    }
    tesseract = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if tesseract.exists():
        env["CA_TESSERACT_CMD"] = str(tesseract)   # optional: only needed for scanned notices
    for k, v in env.items():
        os.environ.setdefault(k, v)


def first_run(data: Path):
    from django.core.management import call_command

    from apps.accounts.models import User

    call_command("migrate", interactive=False, verbosity=0)
    if not User.objects.exists():
        print("First start: loading two synthetic sample records ...")
        call_command("seed_sample", incoming=str(data / "Incoming Notices"))
        samples = APP_ROOT / "sample_data"
        if samples.exists():
            for f in samples.iterdir():
                if f.is_file():
                    shutil.copy2(f, data / "Sample files" / f.name)


def start_worker():
    def run():
        from django.core.management import call_command
        try:
            call_command("run_worker")
        except Exception as e:  # noqa: BLE001
            print("Background worker stopped:", type(e).__name__)
    threading.Thread(target=run, name="worker", daemon=True).start()


def main():
    try:
        sys.stdout.reconfigure(line_buffering=True)   # show messages at once in the console window
    except (AttributeError, ValueError):
        pass
    args = parse_args()
    data = Path(args.data).resolve()
    prepare_environment(data)
    sys.path.insert(0, str(APP_ROOT))
    os.chdir(APP_ROOT)

    import django
    django.setup()
    first_run(data)
    if not args.no_worker:
        start_worker()

    from django.contrib.staticfiles.handlers import StaticFilesHandler
    from django.core.wsgi import get_wsgi_application
    from waitress import serve

    port = free_port(args.port)
    url = f"http://127.0.0.1:{port}/"
    print("=" * 66)
    print(" CA Office Notice Intake - portable demo")
    print(f" Open: {url}")
    print(" Demo login: demo_partner   Password: Demo-Only-Pass-2026")
    print(f" Data folder: {data}")
    print(" Drop a notice PDF into 'Incoming Notices' in that folder to see it")
    print(" arrive in the Verification Inbox within a minute.")
    print(" Close this window to stop the app.")
    print("=" * 66)
    if not args.no_browser:
        threading.Thread(target=lambda: (time.sleep(1.5), webbrowser.open(url)), daemon=True).start()
    serve(StaticFilesHandler(get_wsgi_application()), host="127.0.0.1", port=port, threads=6)


if __name__ == "__main__":
    main()
