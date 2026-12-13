"""Open the local BusinessTwin app from its Windows shortcut."""
from contextlib import closing
import ctypes
import errno
from http.client import HTTPConnection, HTTPException
import msvcrt
import os
from pathlib import Path
import subprocess
import sys
import time


PROJECT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 8502
LOG_DIR = PROJECT / "local_data"
ICON_PATH = "/app/static/BusinessTwin.ico"


def serves_business_twin(icon):
    with closing(HTTPConnection(HOST, PORT, timeout=1)) as connection:
        try:
            connection.request("GET", "/_stcore/health")
            health = connection.getresponse()
            if health.status != 200 or health.read(3) != b"ok":
                return False
            connection.request("GET", ICON_PATH)
            asset = connection.getresponse()
            return asset.status == 200 and asset.read(len(icon) + 1) == icon
        except (OSError, HTTPException):
            return False


def start_server(icon, log_path):
    python = Path(sys.executable).with_name("pythonw.exe")
    with log_path.open("wb") as log:
        server = subprocess.Popen(
            [
                str(python), "-m", "streamlit", "run", "app.py",
                "--server.headless=true", f"--server.address={HOST}", f"--server.port={PORT}",
            ],
            cwd=PROJECT,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if serves_business_twin(icon):
                return
            if server.poll() is not None:
                raise RuntimeError(f"BusinessTwin could not start on port {PORT}.\n\nDetails: {log_path}")
            time.sleep(0.4)
        raise RuntimeError(f"BusinessTwin took too long to start.\n\nDetails: {log_path}")
    except Exception:
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=5)
        raise


def launch():
    LOG_DIR.mkdir(exist_ok=True)
    icon = (PROJECT / "static" / "BusinessTwin.ico").read_bytes()
    with (LOG_DIR / "quiet-launch.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            if error.errno == errno.EACCES:
                return  # An earlier click is already opening the app.
            raise
        if not serves_business_twin(icon):
            start_server(icon, LOG_DIR / "quiet-launch.log")
        os.startfile(f"http://{HOST}:{PORT}/")


if __name__ == "__main__":
    try:
        launch()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        ctypes.windll.user32.MessageBoxW(None, str(error), "BusinessTwin AI", 0x10)
