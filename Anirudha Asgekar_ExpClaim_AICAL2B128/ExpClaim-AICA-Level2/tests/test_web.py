import io
import re

import pytest

from expclaim import sample
from expclaim.web import create_app


def _csrf(client, url):
    html = client.get(url).get_data(as_text=True)
    return re.search(r'name="_csrf" value="([0-9a-f]+)"', html).group(1)


@pytest.fixture
def client(demo):
    p, con = demo
    app = create_app(p["root"], testing=True)
    c = app.test_client()
    tok = _csrf(c, "/login")
    assert c.post("/login", data={"password": "demo1234", "_csrf": tok}).status_code == 302
    c.get("/?ym=2026-11")
    return c


def test_login_required_and_wrong_password(demo):
    p, _ = demo
    c = create_app(p["root"], testing=True).test_client()
    assert c.get("/").headers["Location"].endswith("/login")
    tok = _csrf(c, "/login")
    assert "Wrong password" in c.post("/login", data={"password": "x", "_csrf": tok}, follow_redirects=True).get_data(as_text=True)


def test_csrf_rejected(client):
    assert client.post("/claims", data={"action": "generate"}).status_code == 400


def test_first_run_setup(tmp_path):
    c = create_app(tmp_path / "fresh", testing=True).test_client()
    assert c.get("/").headers["Location"].endswith("/setup")
    tok = _csrf(c, "/setup")
    r = c.post("/setup", data={"password": "longpassword1", "password2": "longpassword1", "claimant": "X", "_csrf": tok})
    assert r.status_code == 302


@pytest.mark.parametrize("url", ["/", "/import", "/upi", "/review", "/lines", "/claims", "/reports", "/log", "/backlog",
                                 "/retention", "/settings", "/firm", "/masters/banks", "/masters/cards",
                                 "/masters/upi", "/masters/fastags", "/masters/clients", "/masters/categories",
                                 "/txn/1"])
def test_pages_render(client, url):
    assert client.get(url).status_code == 200


def test_account_number_masked_on_screen(client):
    html = client.get("/masters/banks").get_data(as_text=True)
    assert "XXXXXXXX5678" in html and "001234565678" not in html


def test_import_via_web_skips_duplicates(client):
    tok = _csrf(client, "/import")
    r = client.post("/import", data={"source": "bank:1", "_csrf": tok,
                                     "file": (io.BytesIO(sample.bank_csv()), "again.csv")},
                    content_type="multipart/form-data", follow_redirects=True)
    assert "0 added, 10 already in the app" in r.get_data(as_text=True)


def test_review_confirm_requires_tags(client, demo):
    _, con = demo
    pending = [r["id"] for r in con.execute("SELECT id FROM transactions WHERE review_status='pending' AND kind='expense'")]
    tok = _csrf(client, "/review")
    client.post("/review", data={"ids": pending, "_csrf": tok})
    assert con.execute("SELECT COUNT(*) FROM transactions WHERE review_status='pending' AND kind='expense' "
                       "AND category_id IS NULL").fetchone()[0] > 0      # untagged lines stay pending


def test_claim_and_frozen_line(client, demo):
    _, con = demo
    tok = _csrf(client, "/claims")
    r = client.post("/claims", data={"action": "generate", "advance": "0", "_csrf": tok}, follow_redirects=True)
    assert "CLM-2026-11 generated" in r.get_data(as_text=True)
    tid = con.execute("SELECT txn_id FROM claim_lines LIMIT 1").fetchone()[0]
    r = client.post(f"/txn/{tid}", data={"purpose": "changed", "_csrf": tok, "action": "save"}, follow_redirects=True)
    assert "cannot be edited" in r.get_data(as_text=True)
    rid = con.execute("SELECT id FROM report_log LIMIT 1").fetchone()[0]
    assert client.get(f"/file/report/{rid}").status_code == 200


def test_category_scope_enforced(client, demo):
    _, con = demo
    tid = con.execute("SELECT id FROM transactions WHERE payee='AMAZON SHOPPING'").fetchone()[0]
    groceries = con.execute("SELECT id FROM categories WHERE name='Groceries'").fetchone()[0]
    tok = _csrf(client, f"/txn/{tid}")
    r = client.post(f"/txn/{tid}", data={"firm_personal": "Firm", "category_id": groceries, "kind": "expense",
                                         "_csrf": tok, "action": "save"}, follow_redirects=True)
    assert "cannot be used for a Firm line" in r.get_data(as_text=True)


def test_invalid_master_rejected(client):
    tok = _csrf(client, "/masters/cards")
    r = client.post("/masters/cards", data={"issuer": "X", "last4": "4111111111111111", "statement_day": "5",
                                            "_csrf": tok}, follow_redirects=True)
    assert "last four digits" in r.get_data(as_text=True)


def test_report_engine_three_tiles_and_firm_report(client, demo):
    _, con = demo
    html = client.get("/reports").get_data(as_text=True)
    assert "<h1>Report Engine</h1>" in html and html.count('class="card"') == 3
    assert "Recoverable from Client" in html and "Firm Admin Expenses" in html
    assert ">Report Engine</a>" in html and "Client / personal reports" not in html
    tok = _csrf(client, "/reports")
    r = client.post("/reports", data={"action": "firm", "date_from": "2026-11-01", "date_to": "2026-11-30",
                                      "_csrf": tok}, follow_redirects=True)
    assert "firm-expenses_2026-11-01_2026-11-30" in r.get_data(as_text=True)
    rid = con.execute("SELECT id FROM report_log WHERE report_type LIKE 'Firm expenses%'").fetchone()[0]
    assert client.get(f"/file/report/{rid}").status_code == 200
    assert client.get(f"/file/report/{rid}/xlsx").status_code == 200
    r = client.post("/reports", data={"action": "firm", "date_from": "2026-11-30", "date_to": "2026-11-01",
                                      "_csrf": tok}, follow_redirects=True)
    assert "after" in r.get_data(as_text=True)
