"""Tests for Tally ODBC Connector & MCP Server Facility."""
import json
import sys
import types
from decimal import Decimal
from pathlib import Path

from app.db.database import DatabaseManager
from app.db.repository import Repository
from app.engine.fs_engine import FinancialStatementEngine
from app.io.tally_odbc import normalize_tally_odbc_rows, build_tally_connection_string
from app.mcp.tally_mcp_server import TallyMCPServer
from app.utils.decimal_utils import ZERO


def test_normalize_tally_odbc_rows_balanced():
    raw = [
        ("Proprietor Capital Account", "Capital Account", -1000000, -1000000),  #Wait: negative is debit? No: capital is credit (+1000000)
    ]
    # Let's test Tally default: Debit is negative, Credit is positive
    raw_tally = [
        ("Proprietor Capital Account", "Capital Account", 1000000, 1000000),   # Credit +10,00,000
        ("HDFC Bank Current Account", "Bank Accounts", -400000, -550000),      # Debit -5,50,000
        ("Plant and Machinery", "Fixed Assets", -600000, -600000),             # Debit -6,00,000
        ("Sale of Products", "Sales Accounts", 0, 500000),                     # Credit +5,00,000
        ("Salaries and Wages", "Indirect Expenses", 0, -350000),               # Debit -3,50,000
        ("Zero Balance Ledger", "Indirect Expenses", 0, 0),                    # Should be skipped
    ]
    res = normalize_tally_odbc_rows(raw_tally, debit_is_negative=True, company_name="Demo Co")
    assert res["errors"] == []
    assert len(res["rows"]) == 5
    assert res["cy_debit_total"] == Decimal("1500000")
    assert res["cy_credit_total"] == Decimal("1500000")
    assert res["cy_diff"] == ZERO


def test_normalize_tally_odbc_rows_unbalanced():
    raw_tally = [
        ("HDFC Bank Current Account", "Bank Accounts", 0, -500000),
        ("Proprietor Capital Account", "Capital Account", 0, 450000),
    ]
    res = normalize_tally_odbc_rows(raw_tally, debit_is_negative=True)
    assert len(res["errors"]) == 1
    assert "does not tally" in res["errors"][0]


def test_mcp_server_initialize_tools_and_import(tmp_path: Path):
    db_path = tmp_path / "Database" / "genius_fs.db"
    db = DatabaseManager(db_path)
    repo = Repository(db)
    cid = repo.create_client("Tally Test Ent", "Proprietorship", clients_root=tmp_path / "Clients")
    fy_id = repo.create_financial_year(cid, "2025-26", clients_root=tmp_path / "Clients")

    # Inject a mock pyodbc module for testing ODBC -> MCP -> SQLite -> FS Engine end-to-end
    sample_raw = [
        ("Proprietor Capital Account", "Capital Account", 1000000, 1000000),
        ("HDFC Bank Current Account", "Bank Accounts", -500000, -650000),
        ("Plant and Machinery", "Fixed Assets", -500000, -500000),
        ("Sale of Products", "Sales Accounts", 0, 400000),
        ("Salaries and Wages", "Indirect Expenses", 0, -250000),
    ]

    class _FakeCursor:
        def execute(self, sql):
            self.sql = sql

        def fetchall(self):
            return sample_raw

    class _FakeConn:
        def cursor(self):
            return _FakeCursor()

        def close(self):
            pass

    fake_pyodbc = types.ModuleType("pyodbc")
    fake_pyodbc.connect = lambda conn_str, timeout=10: _FakeConn()
    fake_pyodbc.dataSources = lambda: {"TallyODBC_9000": "Tally ODBC Driver"}

    old_pyodbc = sys.modules.get("pyodbc")
    sys.modules["pyodbc"] = fake_pyodbc
    try:
        server = TallyMCPServer(db_path=db_path)

        init_resp = server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        assert init_resp["result"]["serverInfo"]["name"] == "genius-tally-mcp"

        list_resp = server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tool_names = [t["name"] for t in list_resp["result"]["tools"]]
        assert "fetch_tally_trial_balance" in tool_names
        assert "import_tally_tb_to_project" in tool_names

        imp_resp = server.handle_request({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "import_tally_tb_to_project",
                "arguments": {"fy_id": fy_id, "dsn": "TallyODBC_9000"},
            },
        })
        payload = json.loads(imp_resp["result"]["content"][0]["text"])
        assert payload["imported"] is True
        assert payload["ledgers_imported"] == 5
        assert payload["unmapped"] == 0

        fs = FinancialStatementEngine(
            entity_info=repo.get_entity_info(fy_id),
            owners_partners=repo.get_owners_partners(fy_id),
            tb_lines=repo.get_trial_balance(fy_id),
            mappings=repo.get_ledger_mappings(fy_id),
            adjustments=[],
            inventory_items=[],
            fixed_assets=[],
            accounting_policies=repo.get_accounting_policies(fy_id),
            disclosures=[],
        ).generate()
        assert fs["balance_sheet"]["difference"]["cy"] == ZERO
        assert fs["profit_and_loss"]["net_profit_cy"] == Decimal("150000")
    finally:
        if old_pyodbc is not None:
            sys.modules["pyodbc"] = old_pyodbc
        else:
            sys.modules.pop("pyodbc", None)


def test_build_connection_string_ignores_folder_path():
    # Accidental folder path pasted into Custom Conn String must not be sent to SQLDriverConnect
    cs = build_tally_connection_string(
        dsn="TallyODBC64_9001",
        custom_conn_str=r"C:\2026\tally data MCP\New Tally Data",
    )
    assert "New Tally Data" not in cs
    assert cs.startswith("DSN=TallyODBC64_") or "Driver=" in cs


if __name__ == "__main__":
    import tempfile
    test_normalize_tally_odbc_rows_balanced()
    test_normalize_tally_odbc_rows_unbalanced()
    with tempfile.TemporaryDirectory() as td:
        test_mcp_server_initialize_tools_and_import(Path(td))
    print("ALL TALLY ODBC & MCP TESTS PASSED!")
