import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["TJC_SMARTFILING_HOME"] = tempfile.mkdtemp(prefix="tjc_home_")

_ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def make_gstin(state: str, pan: str, entity: str = "1") -> str:
    body = f"{state}{pan}{entity}Z"
    total = 0
    for i, ch in enumerate(body):
        v = _ALNUM.index(ch) * (1 if i % 2 == 0 else 2)
        total += v // 36 + v % 36
    return body + _ALNUM[(36 - total % 36) % 36]


def make_pdf(path: Path, text: str, password: str | None = None, pages: list[str] | None = None) -> Path:
    import fitz
    doc = fitz.open()
    for t in (pages or [text]):
        page = doc.new_page()
        y = 50
        for line in t.splitlines():
            page.insert_text((40, y), line, fontsize=9)
            y += 12
    kw = {}
    if password:
        kw = dict(encryption=fitz.PDF_ENCRYPT_AES_256, user_pw=password, owner_pw=password + "o")
    doc.save(str(path), **kw)
    doc.close()
    old = path.stat().st_mtime - 3600
    os.utime(path, (old, old))
    return path


@pytest.fixture
def env(tmp_path):
    """Fresh database + client root + download folder for each test."""
    from database.database_manager import Database, load_settings
    db = Database(tmp_path / "test.db")
    clients = tmp_path / "Clients"
    dl = tmp_path / "Common Downloads"
    reports = tmp_path / "Reports"
    for p in (clients, dl, reports):
        p.mkdir()
    settings = load_settings(db)
    settings.update(download_folder=str(dl), client_root=str(clients), report_dir=str(reports),
                    min_file_age_seconds=0, ocr_enabled=False)
    yield {"db": db, "clients": clients, "dl": dl, "reports": reports, "settings": settings, "tmp": tmp_path}
    db.close()


ABC_PAN, XYZ_PAN, PQR_PAN = "AABCA1234F", "AAFFX5678K", "AAJCP4321M"
ABC_GSTIN = make_gstin("27", ABC_PAN)
ABC_GSTIN_2 = make_gstin("24", ABC_PAN)
XYZ_GSTIN = make_gstin("27", XYZ_PAN)
PQR_GSTIN = make_gstin("24", PQR_PAN)


def invoice_text(supplier, sgstin, buyer, bgstin, inv="105", dt="05/12/2026", total="1,18,000.00"):
    return f"""{supplier}
Plot 12, Industrial Estate, Surat
GSTIN: {sgstin}
TAX INVOICE
Invoice No: {inv}        Invoice Date: {dt}
Bill To:
{buyer}
GSTIN: {bgstin}
Place of Supply: Maharashtra
Description        HSN     Qty   Rate     Taxable Value
Fabric             5208    100   1000.00  1,00,000.00
CGST 9%  9,000.00   SGST 9%  9,000.00
Grand Total  {total}
"""


def setup_clients(env, verified=True):
    from core.client_master import ClientMaster
    from core.client_index import ClientIndex
    for n in ("ABC Limited", "XYZ Traders", "Nem Fashion LLP", "Rajesh Shah"):
        (env["clients"] / n).mkdir()
    (env["clients"] / "_Admin").mkdir()
    m = ClientMaster(env["db"])
    ClientIndex(env["db"], m).reconcile(env["clients"], 1, env["settings"]["excluded_folders"])
    ids = {r["folder_name"]: r["id"] for r in m.list_clients()}
    if verified:
        for cid in ids.values():
            m.verify(cid)
    m.add_identifier(ids["ABC Limited"], "GSTIN", ABC_GSTIN)
    m.add_identifier(ids["ABC Limited"], "PAN", ABC_PAN)
    m.add_identifier(ids["XYZ Traders"], "GSTIN", XYZ_GSTIN)
    m.add_identifier(ids["Rajesh Shah"], "BANK_ACCOUNT", "50100123454589", label="HDFC")
    return m, ids
