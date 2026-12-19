"""Configuration load/save with deep-merge over defaults."""
from __future__ import annotations
import copy, json, os, sys
from pathlib import Path
from .defaults import DEFAULT_CONFIG


def app_home() -> Path:
    env = os.environ.get("CAFM_HOME")
    base = Path(env) if env else Path(os.environ.get("APPDATA", str(Path.home()))) / "CAFM"
    base.mkdir(parents=True, exist_ok=True)
    return base


def resource_path(rel: str) -> Path:
    """Path to a bundled resource (works in source tree and PyInstaller bundle)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / rel


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if k in ("doc_types", "requirements", "satisfies") and isinstance(v, dict):
            out[k] = v          # user-owned dictionaries replace defaults wholesale
        elif isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


class Config(dict):
    def __init__(self, data: dict | None = None, path: Path | None = None):
        super().__init__(_merge(DEFAULT_CONFIG, data or {}))
        self.path = path
        home = app_home()
        if not self["database_path"]:
            self["database_path"] = str(home / "cafm.db")
        if not self["quarantine_path"]:
            self["quarantine_path"] = str(home / "Quarantine")
        if not self["destination_root"]:
            self["destination_root"] = str(Path.home() / "Documents" / "Client Documents")
        if not self["reports"]["output_dir"]:
            self["reports"]["output_dir"] = str(home / "Reports")
        if not self["watcher"]["folders"]:
            self["watcher"]["folders"] = [str(Path.home() / "Downloads")]

    @classmethod
    def load(cls, path: Path | None = None) -> "Config":
        path = path or (app_home() / "config.json")
        data = {}
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                bak = path.with_suffix(".corrupt.json")
                path.replace(bak)
        cfg = cls(data, path)
        return cfg

    def save(self, path: Path | None = None) -> None:
        path = path or self.path or (app_home() / "config.json")
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(self), indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
        self.path = path

    def backup(self, dest_dir: Path) -> Path:
        import shutil, datetime
        dest_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out = dest_dir / f"cafm_backup_{stamp}"
        out.mkdir()
        self.save()
        if self.path and self.path.exists():
            shutil.copy2(self.path, out / "config.json")
        db = Path(self["database_path"])
        if db.exists():
            import sqlite3
            src = sqlite3.connect(db)
            dst = sqlite3.connect(out / "cafm.db")
            with dst:
                src.backup(dst)
            src.close(); dst.close()
        return out
