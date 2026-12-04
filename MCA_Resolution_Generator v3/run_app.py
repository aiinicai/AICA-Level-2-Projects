"""
Launcher for the Windows .exe build of the
MCA Secretarial & Board Resolution Generator v3.0 (CA Himansu Sekhar Pati).

PyInstaller bundles this file. It starts the Streamlit server with the app
and opens the browser. Keep the console window open while you work.
"""
import os
import sys
import threading
import time
import webbrowser

# These imports are never executed; they tell PyInstaller which libraries the
# app needs, because the app file itself is bundled as data.
if False:  # noqa: SIM108
    import pandas, openpyxl, docx, requests          # noqa: F401,E401
    import anthropic, openai                          # noqa: F401,E401
    from google import genai                          # noqa: F401
    from google.genai import types                    # noqa: F401

from streamlit.web import cli as stcli

APP_FILE = "mca_resolution_generator_v3.py"
PORT = "8501"


def resource(name: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def open_browser():
    time.sleep(6)
    webbrowser.open(f"http://localhost:{PORT}")


if __name__ == "__main__":
    print("MCA Secretarial & Board Resolution Generator v3.0")
    print("Starting... your browser will open shortly.")
    print("Keep this window open while you work. Close it to stop the app.\n")
    threading.Thread(target=open_browser, daemon=True).start()
    sys.argv = ["streamlit", "run", resource(APP_FILE),
                "--global.developmentMode=false", "--server.headless=true",
                f"--server.port={PORT}", "--browser.gatherUsageStats=false"]
    sys.exit(stcli.main())
