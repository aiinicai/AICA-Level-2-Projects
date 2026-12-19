"""The only networking in the app: checks on THIS PC (127.0.0.1) - is a port free, and is IndAS FS Studio already
running on it. Nothing here can reach another computer or the internet (tests/test_engine.py checks this file)."""
import socket

LOCAL = "127.0.0.1"


def port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((LOCAL, port))
            return True
        except OSError:
            return False


def ping(port, app_id):
    """True when our own app answers on this PC's port."""
    try:
        with socket.create_connection((LOCAL, port), timeout=1.5) as s:
            s.sendall(f"GET /_ping HTTP/1.0\r\nHost: {LOCAL}\r\n\r\n".encode())
            data = b""
            while chunk := s.recv(4096):
                data += chunk
        return data.split(b"\r\n\r\n", 1)[-1].decode(errors="ignore").strip() == app_id
    except OSError:
        return False
