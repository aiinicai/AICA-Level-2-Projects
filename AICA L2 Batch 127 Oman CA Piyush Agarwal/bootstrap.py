"""One-click start helper.

When app.py is started with a Python that does not have Flask installed (for
example by double-clicking it), this module creates a private virtual
environment once, installs requirements.txt into it, and restarts the app
with that environment. Uses only the standard library.

The environment lives outside the project folder (so it is not synced by
OneDrive or committed to Git), in the user's home folder:
  Windows: C:\\Users\\<you>\\.truck-booking-notifier\\venv
  Other:   ~/.truck-booking-notifier/venv
"""

import os
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REQUIREMENTS = os.path.join(BASE_DIR, "requirements.txt")

VENV_DIR = os.path.join(os.path.expanduser("~"), ".truck-booking-notifier", "venv")
if os.name == "nt":
    VENV_PYTHON = os.path.join(VENV_DIR, "Scripts", "python.exe")
else:
    VENV_PYTHON = os.path.join(VENV_DIR, "bin", "python")


def pause(message="Press Enter to close this window..."):
    """Keep a double-clicked console window open so messages can be read."""
    try:
        input(message)
    except EOFError:
        pass


def _venv_has_flask():
    if not os.path.exists(VENV_PYTHON):
        return False
    return subprocess.call([VENV_PYTHON, "-c", "import flask"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0


def ensure_environment():
    """Create the private environment and install requirements if needed."""
    if _venv_has_flask():
        return
    print("First-time setup: preparing the app (this takes about a minute, only once)...")
    if not os.path.exists(VENV_PYTHON):
        subprocess.check_call([sys.executable, "-m", "venv", VENV_DIR])
    subprocess.check_call([VENV_PYTHON, "-m", "pip", "install", "--quiet",
                           "--disable-pip-version-check", "-r", REQUIREMENTS])
    print("Setup complete.\n")


def relaunch(script_path):
    """Set up the environment if needed, then run script_path with it and exit."""
    if os.path.abspath(sys.executable).lower() == os.path.abspath(VENV_PYTHON).lower():
        # Already inside the private environment and Flask is still missing.
        print("Flask could not be loaded from the app environment.")
        print(f"Delete this folder and start the app again: {VENV_DIR}")
        pause()
        sys.exit(1)
    try:
        ensure_environment()
    except Exception as exc:  # noqa: BLE001 - show any setup problem to the user
        print("\nSetup failed:", exc)
        print("Check the internet connection (needed once to download Flask) and try again.")
        pause()
        sys.exit(1)
    sys.exit(subprocess.call([VENV_PYTHON, script_path]))
