from conftest import ABC_GSTIN, ABC_GSTIN_2, PQR_GSTIN, XYZ_GSTIN, invoice_text, setup_clients
from core.client_recognition import ClientRecognizer, RecognitionIndex
from core.invoice_classifier import BUYER, SUPPLIER, decide_invoice, extract_parties


def _decide(env, text):
    ix = RecognitionIndex(env["db"])
    rec = ClientRecognizer(ix)
    parties = extract_parties(text)
    pm = {i: [m for m in rec.match_party(p) if m.strong and m.score >= 80] for i, p in enumerate(parties)}
    return decide_invoice(parties, pm), parties


def test_party_roles():
    parties = extract_parties(invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN))
    roles = {p.role: p for p in parties}
    assert roles[SUPPLIER].basis == "layout" and roles[SUPPLIER].gstins == [PQR_GSTIN]
    assert roles[BUYER].gstins == [ABC_GSTIN] and roles[BUYER].name == "ABC Limited"


def test_purchase_invoice(env):
    setup_clients(env)
    d, _ = _decide(env, invoice_text("PQR Mills Pvt Ltd", PQR_GSTIN, "ABC Limited", ABC_GSTIN))
    assert d.category == "purchase_invoice" and d.client_id is not None
    assert d.counterparty_name.startswith("PQR Mills")


def test_sales_invoice_with_explicit_labels(env):
    m, ids = setup_clients(env)
    text = f"""Details of Supplier
ABC Limited
GSTIN: {ABC_GSTIN}
TAX INVOICE  Invoice No: 201  Invoice Date: 05/12/2026
Details of Receiver (Billed to)
PQR Mills Pvt Ltd
GSTIN: {PQR_GSTIN}
Grand Total 59,000.00"""
    d, _ = _decide(env, text)
    assert d.category == "sales_invoice" and d.client_id == ids["ABC Limited"]
    assert d.counterparty_gstin == PQR_GSTIN


def test_both_parties_clients_needs_confirmation(env):
    setup_clients(env)
    d, _ = _decide(env, invoice_text("XYZ Traders", XYZ_GSTIN, "ABC Limited", ABC_GSTIN))
    assert d.category is None and d.error_code == "E004"


def test_neither_party_matches(env):
    setup_clients(env)
    d, _ = _decide(env, invoice_text("PQR Mills", PQR_GSTIN, "Unknown Buyer Co", "24AAACU9999A1Z1"))
    assert d.error_code == "E001"


def test_branch_transfer_flagged(env):
    setup_clients(env)
    d, _ = _decide(env, invoice_text("ABC Limited", ABC_GSTIN, "ABC Limited Gujarat Branch", ABC_GSTIN_2))
    assert d.error_code == "E004" and "same client" in d.reason


def test_unlabelled_gstins_are_not_assigned(env):
    setup_clients(env)
    text = f"TAX INVOICE\nGSTIN {PQR_GSTIN}\nGSTIN {ABC_GSTIN}\nInvoice No 5 Invoice Date 05/12/2026"
    d, parties = _decide(env, text)
    assert parties == [] and d.error_code == "E001"
