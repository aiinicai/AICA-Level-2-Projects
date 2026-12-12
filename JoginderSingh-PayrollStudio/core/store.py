"""Local persistence of consolidation results in a DuckDB file (data/studio.duckdb).

Tables are replaced on every run; ``audit`` is appended to. Nothing leaves the
machine. "Clear all data" deletes the file.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

import duckdb
import pandas as pd

from core.consolidate import ConsolidationResult
from core.log import get_logger
from core.paths import DB_FILE

log = get_logger("store")


@contextmanager
def connect(path: Path = DB_FILE) -> Iterator[duckdb.DuckDBPyConnection]:
    """Open (and always close) a connection."""
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path))
    try:
        yield con
    finally:
        con.close()


def _replace(con: duckdb.DuckDBPyConnection, name: str, df: pd.DataFrame) -> None:
    clean = df.copy()
    for c in clean.columns:
        if clean[c].dtype == object:
            clean[c] = clean[c].map(lambda v: None if v is None or (isinstance(v, float) and pd.isna(v)) else str(v))
    con.register("_tmp", clean)
    con.execute(f'CREATE OR REPLACE TABLE "{name}" AS SELECT * FROM _tmp')
    con.unregister("_tmp")


def audit(action: str, detail: dict, path: Path = DB_FILE) -> None:
    """Append an audit event (counts and names only, never cell values)."""
    with connect(path) as con:
        con.execute("CREATE TABLE IF NOT EXISTS audit (event_at TIMESTAMP, action VARCHAR, detail VARCHAR)")
        con.execute("INSERT INTO audit VALUES (?, ?, ?)", [datetime.now(), action, json.dumps(detail, default=str)])


def save_result(result: ConsolidationResult, path: Path = DB_FILE) -> None:
    """Persist a consolidation run."""
    fields = pd.DataFrame([f.model_dump(mode="json") for f in result.fields])
    fields["synonyms"] = fields["synonyms"].map(json.dumps)
    fields["qualifiers"] = fields["qualifiers"].map(json.dumps)
    presence = pd.DataFrame([(s, f) for s, fs in result.presence.items() for f in sorted(fs)],
                            columns=["source_id", "field_id"])
    meta = pd.DataFrame([{
        "run_at": result.run_at, "profile": result.profile_name,
        "primary_key": json.dumps(result.primary_key), "fy_start_month": result.fy_start_month,
        "rules": result.rules.model_dump_json(),
    }])
    with connect(path) as con:
        for name, df in [("fact", result.data), ("exceptions", result.exceptions),
                         ("recon_rows", result.recon_rows), ("recon_totals", result.recon_totals),
                         ("sources", result.sources), ("mapping_used", result.mapping_used),
                         ("fields", fields), ("presence", presence), ("run_meta", meta)]:
            _replace(con, name, df)
    audit("consolidate", {
        "rows": len(result.data), "sources": len(result.sources),
        "errors": result.count("error"), "warnings": result.count("warning"),
        "recon_ok": result.recon_ok, "files": list(result.sources["file"]),
    }, path)
    log.info("Saved consolidation: %d rows to %s", len(result.data), path.name)


def read_table(name: str, path: Path = DB_FILE) -> Optional[pd.DataFrame]:
    """Read a stored table, or None if it does not exist."""
    if not path.exists():
        return None
    with connect(path) as con:
        exists = con.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_name = ?", [name]).fetchone()[0]
        return con.execute(f'SELECT * FROM "{name}"').df() if exists else None


RESULT_TABLES = ["fact", "exceptions", "recon_rows", "recon_totals", "sources", "mapping_used",
                 "fields", "presence", "run_meta"]


def _none(v):
    return None if v is None or (isinstance(v, float) and pd.isna(v)) else v


def load_result(path: Path = DB_FILE) -> Optional[ConsolidationResult]:
    """Rebuild the last saved consolidation run, or None when there is none."""
    from core.models import CleaningRules, MasterField

    if not path.exists():
        return None
    with connect(path) as con:
        names = {r[0] for r in con.execute("SELECT table_name FROM information_schema.tables").fetchall()}
        if not set(RESULT_TABLES) <= names:
            return None
        t = {n: con.execute(f'SELECT * FROM "{n}"').df() for n in RESULT_TABLES}
    fields = []
    for rec in t["fields"].to_dict("records"):
        rec = {k: _none(v) for k, v in rec.items()}
        rec["synonyms"] = json.loads(rec.get("synonyms") or "[]")
        rec["qualifiers"] = json.loads(rec.get("qualifiers") or "[]")
        fields.append(MasterField(**{k: v for k, v in rec.items() if v is not None}))
    presence: dict[str, set[str]] = {}
    for s, f in t["presence"][["source_id", "field_id"]].itertuples(index=False):
        presence.setdefault(s, set()).add(f)
    meta = t["run_meta"].iloc[0]
    data = t["fact"]
    data["_period"] = pd.to_datetime(data["_period"])
    data["_key"] = data["_key"].fillna("")
    sources = t["sources"]
    sources["period"] = pd.to_datetime(sources["period"])
    for s in sources["source_id"]:
        presence.setdefault(s, set())
    result = ConsolidationResult(
        data=data, fields=fields, presence=presence, sources=sources, exceptions=t["exceptions"],
        recon_rows=t["recon_rows"], recon_totals=t["recon_totals"], mapping_used=t["mapping_used"],
        primary_key=json.loads(meta["primary_key"]), profile_name=str(meta["profile"]),
        fy_start_month=int(meta["fy_start_month"]), rules=CleaningRules.model_validate_json(meta["rules"]),
        run_at=pd.Timestamp(meta["run_at"]).to_pydatetime(),
    )
    log.info("Loaded saved consolidation: %d rows", len(data))
    return result


def clear(path: Path = DB_FILE) -> None:
    """Delete the database file."""
    for p in (path, path.with_suffix(".duckdb.wal")):
        if p.exists():
            p.unlink()
