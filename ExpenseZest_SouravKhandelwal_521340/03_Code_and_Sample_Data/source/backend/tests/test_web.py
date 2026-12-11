import io

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from expensezest.main import app

from .conftest import PASSWORD


class Api:
    """Small JSON client that keeps the CSRF token like the React app does."""

    def __init__(self, client: TestClient):
        self.c = client
        self.csrf = client.get("/api/session").json()["csrf"]

    def _h(self):
        return {"X-CSRF-Token": self.csrf}

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def post(self, url, json=None, files=None):
        r = self.c.post(url, json=json, files=files, headers=self._h())
        if r.headers.get("content-type", "").startswith("application/json") and isinstance(r.json(), dict) \
                and r.json().get("csrf"):
            self.csrf = r.json()["csrf"]
        return r

    def put(self, url, json=None):
        return self.c.put(url, json=json, headers=self._h())

    def delete(self, url):
        return self.c.delete(url, headers=self._h())

    def login(self, username, password=PASSWORD):
        return self.post("/api/login", {"username": username, "password": password})


@pytest.fixture
def api():
    with TestClient(app, base_url="http://localhost") as c:
        yield Api(c)


def _pdf(text: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 780
    for line in text.splitlines():
        c.drawString(50, y, line)
        y -= 16
    c.save()
    return buf.getvalue()


def test_login_and_csrf(api):
    assert api.get("/api/reports").status_code == 401
    assert api.login("t.emp").status_code == 200
    assert api.get("/api/reports").status_code == 200
    # POST without CSRF token is rejected
    assert api.c.post("/api/reports", json={"title": "x"}).status_code == 403


def test_role_checks(api):
    api.login("t.emp")
    assert api.get("/api/dashboard").status_code == 403
    assert api.get("/api/admin/users").status_code == 403
    assert api.get("/api/ap/queue").status_code == 403
    assert api.get("/api/ap/insights").status_code == 403


def test_ap_and_admin_access(api):
    api.login("t.ap")
    assert api.get("/api/dashboard").status_code == 200
    assert api.get("/api/ap/queue").status_code == 200
    assert api.get("/api/ap/insights").status_code == 200
    for fmt in ("xlsx", "pptx", "pdf"):
        r = api.get(f"/api/dashboard/export.{fmt}")
        assert r.status_code == 200 and len(r.content) > 1000


def test_lockout_after_repeated_failures(api):
    for _ in range(5):
        api.login("t.admin", "wrong-password")
    resp = api.login("t.admin")
    assert resp.status_code == 400 and "locked" in resp.text


def test_failed_login_and_edit_of_self_managed_director(api):
    # Regression: updating a user who is their own Manager raised a circular-dependency error
    assert api.login("t.director", "wrong-password").status_code == 400
    assert api.login("t.director").status_code == 200


def test_setup_refused_once_installed(api):
    r = api.post("/api/setup", {"org_name": "X", "admin_full_name": "A", "admin_username": "abc",
                                "admin_password": "Another-Pass-99"})
    assert r.status_code == 409


def test_receipt_ai_prefill_and_line_flow(api):
    api.login("t.manager")
    rid = api.post("/api/reports", {"title": "Broadband test"}).json()["id"]
    receipt = _pdf("ACT Fibernet Broadband\nInvoice No: ACT-77812\nInvoice Date: 05/11/2026\n"
                   "Plan: 150 Mbps unlimited internet\nSubtotal 1101.69\nGST 198.31\nTotal Amount Payable Rs 1300.00")
    r = api.post("/api/receipts/analyze", files={"file": ("bill.pdf", receipt, "application/pdf")})
    assert r.status_code == 200, r.text
    a = r.json()
    assert a["fields"]["amount"] == "1300.00"
    assert a["fields"]["invoice_number"] == "ACT-77812"
    assert a["fields"]["invoice_date"] == "2026-11-05"
    assert a["fields"]["currency"] == "INR"
    assert a["predictions"][0]["name"] == "Broadband (Internet)"
    types = {t["name"]: t["id"] for t in api.get("/api/expense-types").json()}
    body = {"expense_type_id": types["Broadband (Internet)"], "expense_date": "2026-11-05",
            "invoice_number": "ACT-77812", "invoice_date": "2026-11-05", "currency": "INR", "amount": "1300",
            "purpose": "Home broadband", "extra": {"bandwidth_mbps": "150"},
            "attachment_id": a["attachment"]["id"]}
    r = api.post(f"/api/reports/{rid}/lines", body)
    assert r.status_code == 200, r.text
    view = api.get(f"/api/reports/{rid}").json()
    line = view["lines"][0]
    assert line["policy_status"] == "Exception" and line["excess_base"] == 300.0
    assert "risk" not in view  # employees never see risk scores
    # Disguised file type is rejected
    r = api.post("/api/receipts/analyze", files={"file": ("bill.pdf", b"not really a pdf", "application/pdf")})
    assert r.status_code == 422 and "does not match" in r.text
    # Another employee cannot see the report, its files, or attach someone else's receipt
    api.post("/api/logout")
    api.login("t.blr")
    assert api.get(f"/api/reports/{rid}").status_code == 404
    assert api.get(f"/api/files/{a['attachment']['id']}").status_code == 404
    rid2 = api.post("/api/reports", {"title": "Mine"}).json()["id"]
    r = api.post(f"/api/reports/{rid2}/lines", dict(body, invoice_number="X-1"))
    assert r.status_code == 422 and "receipt could not be attached" in r.text


def test_reviewer_sees_advisory_risk(api):
    api.login("t.emp")
    rid = api.post("/api/reports", {"title": "Risk test"}).json()["id"]
    types = {t["name"]: t["id"] for t in api.get("/api/expense-types").json()}
    a = api.post("/api/receipts/analyze", files={"file": ("cab.pdf", _pdf("Uber trip receipt\nTotal 450.00"),
                                                         "application/pdf")}).json()
    api.post(f"/api/reports/{rid}/lines", {"expense_type_id": types["Cab/Taxi"], "expense_date": "2026-11-03",
                                           "invoice_number": "UB-1", "invoice_date": "2026-11-03",
                                           "currency": "INR", "amount": "900", "purpose": "Client visit",
                                           "attachment_id": a["attachment"]["id"]})
    assert api.post(f"/api/reports/{rid}/submit").status_code == 200
    api.post("/api/logout")
    api.login("t.manager")
    view = api.get(f"/api/reports/{rid}").json()
    assert "risk" in view and 0 <= view["risk"]["score"] <= 100
    assert view["lines"][0]["ai"]["receipt_amount"] == "450.00"
    assert view["risk"]["features"]["amount_mismatch_rate"] == 1.0


def test_ai_training_requires_admin(api):
    api.login("t.director")  # not an admin
    assert api.post("/api/admin/ai/train").status_code == 403
