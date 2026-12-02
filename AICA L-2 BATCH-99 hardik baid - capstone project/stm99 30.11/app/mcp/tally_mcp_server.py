"""
MCP (Model Context Protocol) Server for Tally ODBC & Genius FS Utility.
Implements standard JSON-RPC 2.0 over stdio (and programmatic tool dispatch)
so both external MCP clients (Claude Desktop, Cursor, Antigravity) and the
desktop application can invoke Tally ODBC Trial Balance tools.
"""
import json
import sys
from pathlib import Path
from typing import Any

from app.config import get_data_paths
from app.db.database import DatabaseManager
from app.db.repository import Repository
from app.engine.mapping_engine import auto_map_trial_balance
from app.io.tally_odbc import (
    fetch_trial_balance_from_tally_odbc,
    list_odbc_dsns,
    test_tally_odbc_connection,
)

SERVER_INFO = {
    "name": "genius-tally-mcp",
    "version": "1.0.0",
}

MCP_TOOLS = [
    {
        "name": "list_tally_odbc_dsns",
        "description": "List available Windows ODBC DSNs, highlighting Tally ODBC drivers.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "test_tally_odbc_connection",
        "description": "Test connectivity to TallyPrime / Tally.ERP 9 ODBC Server and list open companies.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dsn": {"type": "string", "default": "TallyODBC_9000"},
                "custom_conn_str": {"type": "string", "default": ""},
            },
        },
    },
    {
        "name": "fetch_tally_trial_balance",
        "description": "Fetch Trial Balance ledgers directly from Tally via ODBC and validate Debit/Credit totals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "dsn": {"type": "string", "default": "TallyODBC_9000"},
                "custom_conn_str": {"type": "string", "default": ""},
                "company_name": {"type": "string", "default": ""},
                "debit_is_negative": {"type": "boolean", "default": True},
            },
        },
    },
    {
        "name": "list_genius_projects",
        "description": "List all Clients and Financial Year projects in Genius FS Utility.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "import_tally_tb_to_project",
        "description": "Fetch Trial Balance from Tally ODBC and import + auto-map it into a Genius FS project (fy_id).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "fy_id": {"type": "integer"},
                "dsn": {"type": "string", "default": "TallyODBC_9000"},
                "custom_conn_str": {"type": "string", "default": ""},
                "company_name": {"type": "string", "default": ""},
                "debit_is_negative": {"type": "boolean", "default": True},
                "allow_unbalanced_override": {"type": "boolean", "default": False},
            },
            "required": ["fy_id"],
        },
    },
]


class TallyMCPServer:
    """JSON-RPC 2.0 MCP Server handler for Tally ODBC & Genius FS Utility."""

    def __init__(self, db_path: Path | None = None):
        paths = get_data_paths()
        self.db = DatabaseManager(db_path or paths["db_file"])
        self.repo = Repository(self.db)

    def handle_request(self, request: dict[str, Any]) -> dict[str, Any] | None:
        req_id = request.get("id")
        method = request.get("method", "")
        params = request.get("params") or {}

        # Notifications have no id and expect no response
        if req_id is None and method.startswith("notifications/"):
            return None

        try:
            if method == "initialize":
                result = {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": SERVER_INFO,
                }
            elif method == "tools/list":
                result = {"tools": MCP_TOOLS}
            elif method == "tools/call":
                tool_name = params.get("name", "")
                args = params.get("arguments") or {}
                tool_out = self.call_tool(tool_name, args)
                result = {
                    "content": [{"type": "text", "text": json.dumps(tool_out, default=str)}],
                    "isError": False,
                }
            elif method == "ping":
                result = {}
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32000, "message": str(exc)},
            }

    def call_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "list_tally_odbc_dsns":
            return {"dsns": list_odbc_dsns()}

        if name == "test_tally_odbc_connection":
            return test_tally_odbc_connection(
                dsn=args.get("dsn", "TallyODBC_9000"),
                custom_conn_str=args.get("custom_conn_str", ""),
            )

        if name == "fetch_tally_trial_balance":
            return fetch_trial_balance_from_tally_odbc(
                dsn=args.get("dsn", "TallyODBC_9000"),
                custom_conn_str=args.get("custom_conn_str", ""),
                company_name=args.get("company_name", ""),
                debit_is_negative=bool(args.get("debit_is_negative", True)),
            )

        if name == "list_genius_projects":
            return {"projects": self.repo.list_financial_years()}

        if name == "import_tally_tb_to_project":
            fy_id = int(args["fy_id"])
            fy = self.repo.get_fy(fy_id)
            if not fy:
                raise ValueError(f"Financial Year project {fy_id} not found.")
            tb_res = fetch_trial_balance_from_tally_odbc(
                dsn=args.get("dsn", "TallyODBC_9000"),
                custom_conn_str=args.get("custom_conn_str", ""),
                company_name=args.get("company_name", ""),
                debit_is_negative=bool(args.get("debit_is_negative", True)),
            )
            if tb_res["errors"] and not args.get("allow_unbalanced_override", False):
                return {
                    "imported": False,
                    "errors": tb_res["errors"],
                    "cy_debit_total": str(tb_res["cy_debit_total"]),
                    "cy_credit_total": str(tb_res["cy_credit_total"]),
                }
            src = f"Tally ODBC ({args.get('dsn', 'TallyODBC_9000')}) via MCP"
            tb_ids = self.repo.replace_trial_balance(fy_id, tb_res["rows"], source_file=src)
            tb_saved = self.repo.get_trial_balance(fy_id)
            mappings = auto_map_trial_balance(tb_saved)
            self.repo.save_ledger_mappings(fy_id, mappings)
            unmapped_cnt = sum(1 for m in mappings if m["mapping_status"] == "Unmapped")
            return {
                "imported": True,
                "fy_id": fy_id,
                "ledgers_imported": len(tb_ids),
                "auto_mapped": len(mappings) - unmapped_cnt,
                "unmapped": unmapped_cnt,
                "cy_debit_total": str(tb_res["cy_debit_total"]),
                "cy_credit_total": str(tb_res["cy_credit_total"]),
            }

        raise ValueError(f"Unknown MCP tool: {name}")

    def serve_stdio(self) -> None:
        """Run blocking JSON-RPC 2.0 loop over stdin/stdout."""
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
            except json.JSONDecodeError as exc:
                resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
                sys.stdout.write(json.dumps(resp) + "\n")
                sys.stdout.flush()
                continue
            resp = self.handle_request(req)
            if resp is not None:
                sys.stdout.write(json.dumps(resp) + "\n")
                sys.stdout.flush()


if __name__ == "__main__":
    TallyMCPServer().serve_stdio()
