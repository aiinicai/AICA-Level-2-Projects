"""Effective-dated, versioned rate table with VERIFY flags."""
import json
from datetime import date
from decimal import Decimal as D
from pathlib import Path

DEFAULT_PATH = Path(__file__).with_name("rates_2026_27.json")


def tax_year_label(on):
    y = on.year if on.month >= 4 else on.year - 1
    return f"{y}-{str(y + 1)[-2:]}"


class RateTable:
    def __init__(self, data, confirmed=None):
        self.data = data
        self.confirmed = confirmed or {}

    @classmethod
    def load(cls, path=None, confirmed_path=None):
        data = json.loads(Path(path or DEFAULT_PATH).read_text(encoding="utf-8"))
        confirmed = {}
        if confirmed_path and Path(confirmed_path).exists():
            confirmed = json.loads(Path(confirmed_path).read_text(encoding="utf-8"))
        return cls(data, confirmed)

    @property
    def version(self):
        return self.data["version"]

    def param(self, name, on):
        best = None
        for e in self.data["params"][name]:
            f = date.fromisoformat(e["from"])
            if f <= on and (best is None or f > best[0]):
                best = (f, e["value"])
        if best is None:
            raise KeyError(f"no value for {name} on {on}")
        return D(str(best[1]))

    def tax_params(self, regime, on):
        fy = tax_year_label(on)
        blk = self.data["tax"].get(fy)
        if blk is None:
            raise KeyError(f"no tax slabs loaded for FY {fy}; update the rate table")
        return blk[regime.lower()]

    def verify_items(self):
        out = []
        for v in self.data.get("verify", []):
            v = dict(v)
            if v["id"] in self.confirmed:
                v["checked_on"] = self.confirmed[v["id"]]
            out.append(v)
        return out

    def unchecked_verify(self, today, grace_days=30):
        """VERIFY items not checked and older than the grace period (blocks approval)."""
        bad = []
        for v in self.verify_items():
            if v.get("checked_on"):
                continue
            if (today - date.fromisoformat(v["entered_on"])).days > grace_days:
                bad.append(v["id"])
        return bad

    def pending_verify(self):
        return [v["id"] for v in self.verify_items() if not v.get("checked_on")]

    @staticmethod
    def confirm(item_id, checked_on, confirmed_path):
        p = Path(confirmed_path)
        cur = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        cur[item_id] = checked_on.isoformat()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cur, indent=2), encoding="utf-8")
