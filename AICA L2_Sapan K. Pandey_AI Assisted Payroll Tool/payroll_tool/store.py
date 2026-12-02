"""Run folders, per-client state, YTD ledger and hash-chained audit log."""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path


def _safe(s, what):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", s or ""):
        raise ValueError(f"invalid {what} {s!r}: use letters, digits, - or _ only")
    return s


class Store:
    def __init__(self, root, client):
        self.root = Path(root)
        self.client = _safe(client, "client code")
        self.base = self.root / self.client
        self.state = self.base / "_state"
        self.state.mkdir(parents=True, exist_ok=True)
        self.rates_confirm_path = self.root / "rates_confirmed.json"

    # ---- json helpers ---------------------------------------------------
    def _load(self, name, default):
        p = self.state / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default

    def _save(self, name, data):
        (self.state / name).write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")

    # ---- mapping / ledger / ESIC cover ---------------------------------
    def load_mapping(self):
        return self._load("mapping.json", None)

    def save_mapping(self, mp):
        self._save("mapping.json", mp)

    def ledger(self):
        return self._load("ledger.json", {})  # {emp: {"YYYY-MM": {"gross": str, "tds": str}}}

    def save_ledger(self, led):
        self._save("ledger.json", led)

    def esic_cover(self):
        return self._load("esic_cover.json", {})  # {emp: [period keys]}

    def save_esic_cover(self, c):
        self._save("esic_cover.json", c)

    # ---- run folders ----------------------------------------------------
    def month_dir(self, month):
        return self.base / _safe(month, "month")

    def versions(self, month):
        d = self.month_dir(month)
        if not d.exists():
            return []
        return sorted(int(p.name[1:]) for p in d.iterdir() if re.fullmatch(r"v\d+", p.name))

    def next_version(self, month):
        v = self.versions(month)
        return (v[-1] + 1) if v else 1

    def run_dir(self, month, version):
        return self.month_dir(month) / f"v{version}"

    def read_run(self, month, version):
        return json.loads((self.run_dir(month, version) / "run.json").read_text(encoding="utf-8"))

    def write_run(self, month, version, data):
        (self.run_dir(month, version) / "run.json").write_text(json.dumps(data, indent=2), encoding="utf-8")

    # ---- audit chain ----------------------------------------------------
    @property
    def audit_path(self):
        return self.state / "audit.jsonl"

    def audit(self, event, user, **data):
        prev, seq = "0" * 64, 0
        if self.audit_path.exists():
            lines = self.audit_path.read_text(encoding="utf-8").splitlines()
            if lines:
                last = json.loads(lines[-1])
                prev, seq = last["hash"], last["seq"]
        rec = {"seq": seq + 1, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "event": event, "user": user, "data": data, "prev": prev}
        rec["hash"] = hashlib.sha256((prev + json.dumps(rec, sort_keys=True)).encode()).hexdigest()
        with open(self.audit_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, sort_keys=True) + "\n")

    def verify_audit(self):
        """Return (ok, message)."""
        if not self.audit_path.exists():
            return True, "no audit log yet"
        prev = "0" * 64
        for i, line in enumerate(self.audit_path.read_text(encoding="utf-8").splitlines(), 1):
            rec = json.loads(line)
            h = rec.pop("hash")
            if rec["prev"] != prev or hashlib.sha256((prev + json.dumps(rec, sort_keys=True)).encode()).hexdigest() != h:
                return False, f"audit chain broken at entry {i}"
            prev = h
        return True, f"audit chain intact ({i} entries)"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
