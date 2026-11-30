"""App/client folders and settings (JSON). Each client has its own folder, database and settings."""
import json
import os
import re
import sys

from .utils import fy_bounds


def data_root():
    base = os.environ.get("APPDATA") if sys.platform.startswith("win") else None
    base = base or os.path.expanduser("~")
    root = os.path.join(base, "VSInvoiceParser" if sys.platform.startswith("win") else ".vs_invoice_parser")
    os.makedirs(os.path.join(root, "clients"), exist_ok=True)
    return root


GLOBAL_DEFAULTS = {
    "tesseract_cmd": "",
    "llm_mode": "off",               # off | local | cloud
    "cloud_model": "claude-sonnet-5-5",
    "local_model": "llama3.1",
    "local_url": "http://localhost:11434",
    "preview_before_send": True,
    "redact": {"pan": True, "aadhaar": True, "phone": True, "email": True, "account": True,
               "ifsc": True, "upi": True, "gstin": True, "party_names": True},
}


def client_defaults():
    fs, fe = fy_bounds()
    return {
        "name": "", "gstin": "", "pan": "", "fy_start": fs, "fy_end": fe,
        "pdf_passwords": [],
        "never_cloud": False,        # per-client lock: never send anything to a cloud LLM
        "tally_company": "", "tally_host": "localhost", "tally_port": 9000,
        "purchase_ledger": "Purchases",
        "cgst_ledger": "Input CGST", "sgst_ledger": "Input SGST", "igst_ledger": "Input IGST",
        "cess_ledger": "Input Cess", "roundoff_ledger": "Round Off",
        "bank_ledgers": {},          # account number -> Tally bank ledger
        "default_bank_ledger": "",
        "bank_charges_ledger": "Bank Charges", "interest_ledger": "Interest Received",
        "cash_ledger": "Cash", "suspense_ledger": "Suspense",
        "voucher_number_mode": "invoice",   # invoice | auto
        "create_missing_ledgers": False,
        "unmapped_to_suspense": False,
        "new_party_group": "Sundry Creditors",
    }


def _load(path, defaults):
    d = json.loads(json.dumps(defaults))
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                d.update(json.load(f))
        except Exception:
            pass
    return d


def _save(path, d):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2)


def load_global():
    return _load(os.path.join(data_root(), "settings.json"), GLOBAL_DEFAULTS)


def save_global(d):
    _save(os.path.join(data_root(), "settings.json"), d)


def list_clients():
    root = os.path.join(data_root(), "clients")
    return sorted(n for n in os.listdir(root) if os.path.isdir(os.path.join(root, n)))


def client_dir(name):
    safe = re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "client"
    p = os.path.join(data_root(), "clients", safe)
    os.makedirs(p, exist_ok=True)
    return p


def load_client(name):
    d = _load(os.path.join(client_dir(name), "client.json"), client_defaults())
    d["name"] = d.get("name") or name
    return d


def save_client(name, d):
    _save(os.path.join(client_dir(name), "client.json"), d)


# API key: Windows Credential Manager via keyring if available, else environment / session only
_session_key = {"v": ""}


def get_api_key():
    try:
        import keyring
        v = keyring.get_password("VSInvoiceParser", "anthropic")
        if v:
            return v
    except Exception:
        pass
    return _session_key["v"] or os.environ.get("ANTHROPIC_API_KEY", "")


def set_api_key(v):
    _session_key["v"] = v
    try:
        import keyring
        keyring.set_password("VSInvoiceParser", "anthropic", v)
        return "saved to the system credential store"
    except Exception:
        return "kept for this session only (install 'keyring' to store it securely)"


def _safe(name):
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip()


def rename_client(old, new):
    """Rename a client folder. The caller must have closed the client's database first."""
    import shutil
    new_s = _safe(new)
    if not new_s:
        raise ValueError("Enter a name.")
    src, dst = client_dir(old), os.path.join(data_root(), "clients", new_s)
    if os.path.exists(dst):
        raise ValueError(f"A client called '{new_s}' already exists.")
    shutil.move(src, dst)
    d = load_client(new_s)
    if d.get("name") in ("", old):
        d["name"] = new_s
        save_client(new_s, d)
    return new_s


def delete_client(name):
    import shutil
    shutil.rmtree(client_dir(name), ignore_errors=False)
