"""
The server program. It runs on the office's main computer, holds the data,
and answers the other computers over the LAN through an encrypted connection.
"""
import base64
import hashlib
import json
import secrets
import socket
import ssl
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from payroll.service import Problem

from . import RELEASE, VERSION
from .store import Store

PORT = 47471
LONGEST = 64 * 1024                 # largest message accepted
SESSION_HOURS = 16


# -------------------------------------------- certificate and its code
def certificate(folder):
    """Made once on the server. Its fingerprint gives the connection code."""
    both = folder / "server.pem"
    if not both.exists():
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.x509.oid import NameOID
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Shardul House server")])
        now = datetime.now(timezone.utc)
        made = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=2))
                .not_valid_after(now + timedelta(days=36500)).sign(key, hashes.SHA256()))
        both.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()) + made.public_bytes(serialization.Encoding.PEM))
    return both


def code_of(der):
    """16 letters that let another computer recognise this server and no other."""
    text = base64.b32encode(hashlib.sha256(der).digest()).decode()[:16]
    return "-".join(text[i:i + 4] for i in range(0, 16, 4))


def connection_code(folder):
    text = certificate(folder).read_text()
    return code_of(ssl.PEM_cert_to_DER_cert(text[text.index("-----BEGIN CERTIFICATE"):]))


def addresses():
    """This computer's LAN address, as the other computers should type it."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))        # nothing is sent
            return s.getsockname()[0], socket.gethostname()
    except OSError:
        return "127.0.0.1", socket.gethostname()


# ------------------------------------------------------------- answers
class Desk:
    """What an employee's computer may ask for. Each works only on that employee's own data."""

    def __init__(self, store):
        self.store, self.sessions, self.lock = store, {}, threading.Lock()

    def answer(self, action, data, computer):
        if action == "hello":
            return dict(version=VERSION, release=RELEASE)
        if action == "stop":
            if not secrets.compare_digest(str(data.get("control", "")), self.store.get("control")):
                raise Problem("Not allowed.")
            return dict(stopping=True)
        if action == "login":
            u = self.store.check_login(str(data["login"]), str(data["password"]))
            token = secrets.token_urlsafe(32)
            with self.lock:
                self.sessions[token] = (u["id"], time.time() + SESSION_HOURS * 3600)
            return dict(token=token, name=u["name"], new_password=bool(u["new_password"]))
        token = str(data.get("token", ""))
        with self.lock:
            user, until = self.sessions.get(token, (None, 0))
            if time.time() > until:
                self.sessions.pop(token, None)
                raise Problem("SIGN IN AGAIN")
        u = self.store.user(user)
        if not u or not u["active"]:
            raise Problem("SIGN IN AGAIN")
        if action == "password":
            self.store.change_password(user, str(data["old"]), str(data["new"]))
            with self.lock:         # other places signed in with the old password are signed out
                self.sessions = {t: s for t, s in self.sessions.items() if s[0] != user or t == token}
            return {}
        if action == "logout":
            with self.lock:
                self.sessions.pop(token, None)
            return {}
        if u["new_password"]:
            raise Problem("Please change the temporary password first.")
        if action == "past":
            return self.store.past(user, int(data["year"]), int(data["month"]))
        if action == "begin":
            self.store.begin(user, computer)
        elif action == "finish":
            self.store.finish(user, computer)
        elif action == "back":
            self.store.back(user)
        elif action == "add_work":
            self.store.add_work(user, str(data["day"]), str(data["client"]), str(data["area"]), str(data["details"]))
        elif action == "remove_work":
            self.store.remove_work(user, int(data["id"]))
        elif action == "correction":
            self.store.ask_correction(user, str(data["day"]), data["begin"], data["finish"], str(data["reason"]))
        elif action != "state":
            raise Problem("This request is not known to the server. Please update the software.")
        return self.store.state(user)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 20

    def log_message(self, *args):
        pass

    def do_POST(self):
        try:
            size = int(self.headers.get("content-length", 0))
            if not 0 < size <= LONGEST:
                self.close_connection = True
                return self.reply(413, dict(problem="The message is too long."))
            data = json.loads(self.rfile.read(size))
            action = self.path.strip("/")
            computer = f"{str(data.get('computer', ''))[:40]} ({self.client_address[0]})"
            result = self.server.desk.answer(action, data, computer)
            self.reply(200, result)
            if action == "stop":
                threading.Thread(target=self.server.shutdown, daemon=True).start()
        except Problem as problem:
            self.reply(400, dict(problem=str(problem)))
        except (KeyError, TypeError, ValueError, AttributeError):
            self.reply(400, dict(problem="The server could not understand this request."))
        except (OSError, ssl.SSLError):
            self.close_connection = True
        except Exception:
            self.server.failed()
            self.reply(500, dict(problem="Something went wrong on the server."))

    def reply(self, code, result):
        body = json.dumps(result).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"   # on Windows a second server could share the port

    def __init__(self, folder, port=PORT, failed=lambda: None):
        self.store = Store(folder / "services.db")
        self.desk, self.failed = Desk(self.store), failed
        self.safe = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.safe.minimum_version = ssl.TLSVersion.TLSv1_2
        self.safe.load_cert_chain(certificate(folder))
        super().__init__(("", port), Handler)

    def finish_request(self, request, client_address):
        """Runs in its own thread, so one slow computer cannot hold up the others."""
        request.settimeout(20)
        try:
            with self.safe.wrap_socket(request, server_side=True) as line:
                self.RequestHandlerClass(line, client_address, self)
        except OSError:
            pass                    # the other side went away

    def handle_error(self, request, client_address):
        self.failed()


def daily_copies(folder, payroll_db):
    """One copy of each file a day, for the last 30 days, in the chosen backup folder."""
    import sqlite3
    from pathlib import Path
    target = Path(json.loads((payroll_db.one("SELECT value FROM meta WHERE key='backup_folder'") or ["null"])[0])
                  or folder / "Backups") / "Daily"
    target.mkdir(parents=True, exist_ok=True)
    today = datetime.now().strftime("%Y-%m-%d")
    for name in ("payroll.db", "services.db"):
        copy = target / f"{today} {name}"
        if not copy.exists() and (folder / name).exists():
            source, made = sqlite3.connect(str(folder / name), timeout=15), sqlite3.connect(str(copy))
            with made:
                source.backup(made)
            source.close()
            made.close()
        for old in sorted(target.glob(f"????-??-?? {name}"))[:-30]:
            old.unlink()
