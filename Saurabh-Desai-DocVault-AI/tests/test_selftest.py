"""Built-in self-test used to verify packaged builds."""
import json

from docvault.selftest import run_self_test


def test_self_test_passes_from_source(tmp_path, monkeypatch):
    """T-PKG-01 The built-in --self-test (crypto provider, backup encryption, sample generation, FTS5, watchdog, demo → audit → plan → reports) passes."""
    monkeypatch.delenv("DOCVAULT_HOME", raising=False)
    out = tmp_path / "selftest.json"
    rc = run_self_test(out)
    report = json.loads(out.read_text(encoding="utf-8"))
    failed = [r for r in report["results"] if not r["ok"]]
    assert rc == 0 and report["ok"], failed
    assert len(report["results"]) == 6
