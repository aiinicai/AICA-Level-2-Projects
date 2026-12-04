"""
Portable desktop entry — used by Samlaun.exe (PyInstaller).

Starts the API + built UI (default 0.0.0.0:8000 for LAN / Android phones) and opens the browser.
Keep the console window open while using the app; close it to quit.
"""
from __future__ import annotations

import os
import sys
import threading
import time
import webbrowser
from pathlib import Path


def _prepare_env() -> Path:
    # When frozen, run next to the exe so .env and data/ resolve correctly
    if getattr(sys, "frozen", False):
        root = Path(sys.executable).resolve().parent
    else:
        root = Path(__file__).resolve().parent
    os.chdir(root)
    # Ensure imports work when running as script
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return root


def main() -> None:
    root = _prepare_env()

    # Load .env into process env before Settings is cached
    env_path = root / ".env"
    if not env_path.is_file():
        # project layout: backend/run_desktop.py → ../.env
        alt = root.parent / ".env"
        if alt.is_file():
            env_path = alt
    if env_path.is_file():
        try:
            from dotenv import load_dotenv

            load_dotenv(env_path, override=False)
        except Exception:
            # Minimal .env reader
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

    import uvicorn
    from app.core.config import get_settings
    from app.paths import data_dir, web_dir

    get_settings.cache_clear()
    settings = get_settings()
    host = settings.listen_host or "0.0.0.0"
    port = int(settings.listen_port or 8000)
    browser_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{browser_host}:{port}/"

    data_dir()
    web = web_dir()
    print("=" * 56)
    print("  Samlaun Food & Beverages — Billing")
    print("=" * 56)
    print(f"  Folder:  {root}")
    print(f"  Data:    {data_dir()}")
    print(f"  UI:      {web if (web / 'index.html').is_file() else '(missing — rebuild frontend)'}")
    print(f"  Open:    {url}")
    if host in ("0.0.0.0", "::"):
        print("  Phones:  http://<this-PC-LAN-IP>:8000  (Android app)")
    print("  Keep this window open. Close it to stop Samlaun.")
    print("=" * 56)

    def _open_browser() -> None:
        time.sleep(1.4)
        try:
            webbrowser.open(url)
        except Exception:
            pass

    threading.Thread(target=_open_browser, daemon=True).start()

    uvicorn.run(
        "app.main:app",
        host=host,
        port=port,
        log_level="info",
        reload=False,
    )


if __name__ == "__main__":
    main()
