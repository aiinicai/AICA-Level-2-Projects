import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from docvault.app_paths import AppPaths  # noqa: E402
from docvault.core.context import AppContext  # noqa: E402


@pytest.fixture(scope="session")
def template_home(tmp_path_factory):
    """Bootstraps one application home (database + baseline model) and reuses copies of it."""
    home = tmp_path_factory.mktemp("template_home")
    ctx = AppContext(AppPaths(home))
    ctx.close()
    return home


@pytest.fixture
def ctx(template_home, tmp_path):
    home = tmp_path / "home"
    shutil.copytree(template_home, home)
    os.environ["DOCVAULT_HOME"] = str(home)
    c = AppContext(AppPaths(home))
    yield c
    c.close()


@pytest.fixture
def src(tmp_path):
    """A small source repository with mixed content."""
    s = tmp_path / "source"
    (s / "sub" / "deeper").mkdir(parents=True)
    (s / "a.txt").write_text("Statement of Account. Opening balance 100. Closing balance 200. IFSC SMPL0001234",
                             encoding="utf-8")
    (s / "sub" / "b.txt").write_text("Dear Sir, Subject: documents. Yours faithfully", encoding="utf-8")
    (s / "sub" / "deeper" / "c.csv").write_text("Date,Narration,Debit,Credit\n01/04/2023,Opening balance,,5", encoding="utf-8")
    (s / "sub" / "dup_of_a.txt").write_bytes((s / "a.txt").read_bytes())
    return s


def snapshot(folder: Path) -> dict:
    """Content hash + mtime + size of every file and the set of directories (for read-only checks)."""
    import hashlib
    out = {}
    for p in sorted(folder.rglob("*")):
        st = p.stat()
        if p.is_file():
            out[str(p)] = ("f", hashlib.sha256(p.read_bytes()).hexdigest(), st.st_size, st.st_mtime_ns)
        else:
            out[str(p)] = ("d",)
    return out
