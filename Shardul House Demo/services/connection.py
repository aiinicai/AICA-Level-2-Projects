"""How an employee's screen talks to the server."""
import http.client
import json
import socket
import ssl

from payroll.service import Problem

from . import VERSION
from .server import PORT, code_of


class SignInAgain(Problem):
    pass


class NoServer(Problem):
    pass


class Connection:
    def __init__(self, address, code, port=PORT, timeout=8):
        self.address, self.code = address.strip(), "".join(ch for ch in code.upper() if ch.isalnum())
        self.port, self.timeout, self.token, self.last = port, timeout, "", ""
        self.safe = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self.safe.minimum_version = ssl.TLSVersion.TLSv1_2
        self.safe.check_hostname = False        # the code below is checked in place of a name
        self.safe.verify_mode = ssl.CERT_NONE

    def find(self):
        """
        The server's present address, from its computer name. Only IPv4 is looked up:
        the server listens there, and trying IPv6 first would make every click slow.
        """
        try:
            return socket.getaddrinfo(self.address, self.port, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
        except (OSError, UnicodeError):
            raise NoServer(f"No computer named '{self.address}' was found on the network. Please check the name, and that "
                           "the server computer is on and connected to the same network.")

    def connect(self):
        """Uses the last known address; looks the name up again if it has changed."""
        for known in ([self.last] if self.last else []) + [None]:
            self.last = known or self.find()
            line = http.client.HTTPSConnection(self.last, self.port, timeout=self.timeout, context=self.safe)
            try:
                line.connect()
                return line
            except OSError:
                line.close()
                self.last = ""
                if known is None:
                    raise

    def ask(self, action, **data):
        line = None
        try:
            line = self.connect()
            if code_of(line.sock.getpeercert(True)).replace("-", "") != self.code:
                raise NoServer("The connection code does not match this server. Please check the address and the code.")
            line.request("POST", "/" + action, json.dumps(dict(data, token=self.token, computer=socket.gethostname())),
                         {"content-type": "application/json"})
            answer = line.getresponse()
            result = json.loads(answer.read())
        except (OSError, http.client.HTTPException, ValueError):
            raise NoServer("The server could not be reached. Please check that the server computer is on "
                           "and '3 Allow office computers' was run on it once.")
        finally:
            if line:
                line.close()
        if answer.status != 200:
            if result.get("problem") == "SIGN IN AGAIN":
                raise SignInAgain("Please sign in again.")
            raise Problem(result.get("problem", "The server did not accept this."))
        return result

    def check(self):
        if self.ask("hello")["version"] != VERSION:
            raise NoServer("This computer and the server have different versions of the software. "
                           "Please copy the latest version to this computer.")

    def login(self, login, password):
        answer = self.ask("login", login=login, password=password)
        self.token = answer["token"]
        return answer
