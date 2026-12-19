"""Pipeline Orchestrator Service bridging the Logical Layer and Database Layer."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from config import (
    DEFAULT_APP_NAME,
    DEFAULT_APP_TAGLINE,
    EXPORTS_DIR,
    PROJECT_ROOT,
    SAMPLE_DATA_DIR,
    SAMPLE_INVOICES_DIR,
    ensure_runtime_dirs,
)
from database import (
    AuthLicenseRepository,
    ClientRepository,
    CompanyFormatRepository,
    DatabaseManager,
    ExportLogRepository,
    InvoiceRepository,
    LedgerMappingRepository,
    TallyColumnMappingRepository,
    TallyLedgerRepository,
    seed_default_data,
    seed_general_formats_for_client,
)
from .duplicate_detector import DuplicateIndex, detect_duplicate_against_pool
from .excel_exporter import export_invoices_to_excel
from .gst_validator import extract_invoice_month_key, validate_invoice
from .gstr1_json_builder import build_gstr1_json_string
from .ledger_mapper import (
    SmartLedgerMapper,
    _dominant_gst_rate,
    auto_map_tally_column_defaults,
    build_tally_fuzzy_index,
    find_best_tally_fuzzy_match,
    reconcile_ledger_with_tally,
)
from .licensing import (
    LicenseValidationResult,
    hash_password,
    mask_license_key,
    validate_license_key,
    verify_password,
)
from .models import InvoiceLineItem, InvoiceRecord
from .pdf_extractor import (
    FORMAT_FUZZY_THRESHOLD,
    _dict_to_invoice_record,
    classify_and_extract_best_format,
    extract_invoice_from_text,
    extract_invoices_from_pdf,
    extract_pdf_pages,
    get_pdf_page_count,
    merge_page_table_hints,
    render_document_preview_png,
)
from .tally_xml_builder import (
    build_tally_sales_xml,
    fetch_live_tally_companies,
    fetch_tally_ledger_names_only,
    push_xml_to_tally,
)


class PipelineService:
    """High-level application service consumed by the PyQt6 UI or CLI."""

    def __init__(self, db_manager: DatabaseManager | None = None) -> None:
        ensure_runtime_dirs()
        self.db = db_manager or DatabaseManager()
        self.auth = AuthLicenseRepository(self.db)
        self.clients = ClientRepository(self.db)
        self.formats = CompanyFormatRepository(self.db)
        self.mappings = LedgerMappingRepository(self.db)
        self.tally_ledgers = TallyLedgerRepository(self.db)
        self.tally_col_mappings = TallyColumnMappingRepository(self.db)
        self.invoices = InvoiceRepository(self.db)
        self.export_logs = ExportLogRepository(self.db)
        self.mapper = SmartLedgerMapper(self.mappings)
        self.default_client_id = seed_default_data(self.db)

    # --- Multi-Company Profiles & Pull-Only Tally Company Binding ---

    def get_clients(self) -> list[dict[str, Any]]:
        return self.clients.list_clients()

    def get_client(self, client_id: int) -> dict[str, Any]:
        client = self.clients.get_by_id(client_id)
        if not client:
            raise ValueError(f"Client id={client_id} not found")
        return client

    def save_client(
        self,
        gstin: str,
        legal_name: str,
        state_code: str,
        tally_company_name: str = "",
        trade_name: str = "",
        tally_url: str = "http://localhost:9000",
        gross_turnover: float = 0.0,
    ) -> int:
        client_id = self.clients.upsert_client(
            gstin=gstin,
            legal_name=legal_name,
            state_code=state_code,
            tally_company_name=tally_company_name,
            trade_name=trade_name,
            tally_url=tally_url,
            gross_turnover=gross_turnover,
        )
        seed_general_formats_for_client(self.formats, client_id)
        return client_id

    def check_live_tally_companies(
        self, tally_url: str | None = None, client_id: int | None = None
    ) -> dict[str, Any]:
        """Query live TallyPrime XML Server for open companies and active company."""
        url = tally_url
        if not url and client_id is not None:
            url = self.get_client(client_id).get("tally_url")
        return fetch_live_tally_companies(url or "http://localhost:9000")

    def bind_pulled_tally_company(
        self,
        client_id: int,
        pulled_tally_company_name: str,
        tally_url: str | None = None,
    ) -> dict[str, Any]:
        """Bind a company name that was pulled directly from TallyPrime."""
        if not pulled_tally_company_name.strip():
            raise ValueError("Pulled Tally company name cannot be empty.")
        self.clients.update_tally_company(client_id, pulled_tally_company_name, tally_url=tally_url)
        return self.get_client(client_id)

    # --- Pull Tally Ledger Names Only & Tally Column Mapping ---

    def pull_tally_ledger_names_only(
        self,
        client_id: int,
        tally_url: str | None = None,
    ) -> dict[str, Any]:
        """Pull ONLY ledger names (no balances/transactions) from TallyPrime and persist per company."""
        client = self.get_client(client_id)
        url = (tally_url or client.get("tally_url") or "http://localhost:9000").strip()
        company_name = (client.get("tally_company_name") or "").strip()
        res = fetch_tally_ledger_names_only(tally_url=url, tally_company_name=company_name)
        if res["online"] and res["ledgers"]:
            saved_cnt = self.tally_ledgers.replace_for_client(client_id, res["ledgers"])
            res["count"] = saved_cnt
            # Auto-map Tally column defaults and working invoices without manual help
            pulled_list = self.get_tally_ledgers(client_id)
            cur_cols = self.get_tally_column_mappings(client_id)
            auto_cols = auto_map_tally_column_defaults(pulled_list, cur_cols)
            if auto_cols:
                self.save_tally_column_mappings(client_id, auto_cols)
            self.apply_tally_mappings_to_working_invoices(client_id)
        return res

    def get_tally_ledgers(self, client_id: int) -> list[dict[str, Any]]:
        return self.tally_ledgers.list_for_client(client_id)

    def get_tally_column_mappings(self, client_id: int) -> list[dict[str, Any]]:
        return self.tally_col_mappings.list_for_client(client_id)

    def save_tally_column_mappings(
        self,
        client_id: int,
        mappings: list[dict[str, str]],
    ) -> list[dict[str, Any]]:
        for m in mappings:
            if m.get("tally_field"):
                self.tally_col_mappings.upsert_mapping(
                    client_id=client_id,
                    tally_field=m["tally_field"],
                    invoice_source_col=m.get("invoice_source_col", ""),
                    default_tally_ledger=m.get("default_tally_ledger", ""),
                    notes=m.get("notes", ""),
                )
        return self.tally_col_mappings.list_for_client(client_id)

    def _load_mapping_ctx(self, client_id: int) -> dict[str, Any]:
        """Preload client, Tally ledgers, fuzzy index, saved rules, and column rules once."""
        client = self.get_client(client_id)
        tally_ledgers = self.get_tally_ledgers(client_id)
        if tally_ledgers:
            cur_cols = self.get_tally_column_mappings(client_id)
            auto_cols = auto_map_tally_column_defaults(tally_ledgers, cur_cols)
            if auto_cols:
                self.save_tally_column_mappings(client_id, auto_cols)
        return {
            "client": client,
            "tally_ledgers": tally_ledgers,
            "tally_idx": build_tally_fuzzy_index(tally_ledgers),
            "preloaded_rules": self.mappings.list_for_client(client_id),
            "col_rules": {m["tally_field"]: m for m in self.get_tally_column_mappings(client_id)},
        }

    def _finalize_invoice_in_pool(
        self,
        client_id: int,
        inv: InvoiceRecord,
        ctx: dict[str, Any],
        seen_pool: list[InvoiceRecord],
        gemini_api_key: str = "",
        auto_persist_rules: bool = True,
    ) -> InvoiceRecord:
        """Shared domain pipeline step: supplier defaults -> GST validation -> >90% Tally mapping -> duplicate check."""
        client = ctx["client"]
        if not inv.supplier_gstin:
            inv.supplier_gstin = client["gstin"]
            inv.supplier_state_code = client["state_code"]
        if not inv.supplier_name:
            inv.supplier_name = client["legal_name"]

        if inv.validation_status != "ERROR" or not inv.validation_errors:
            validate_invoice(inv, client_state_code=client["state_code"])

        self._apply_remembered_mappings(
            client_id,
            inv,
            col_rules=ctx["col_rules"],
            tally_ledgers=ctx["tally_ledgers"],
            gemini_api_key=gemini_api_key,
            auto_persist=auto_persist_rules,
            preloaded_rules=ctx["preloaded_rules"],
            tally_fuzzy_index=ctx["tally_idx"],
        )

        is_dup, dup_of_id, dup_reason = detect_duplicate_against_pool(inv, seen_pool)
        if is_dup:
            inv.is_duplicate = True
            inv.duplicate_of_id = dup_of_id
            inv.duplicate_reason = dup_reason
            if inv.duplicate_decision not in ("CONSIDER", "DO_NOT_CONSIDER"):
                inv.duplicate_decision = "PENDING_REVIEW"
                inv.approved_for_export = False
            elif inv.duplicate_decision == "DO_NOT_CONSIDER":
                inv.approved_for_export = False
        else:
            inv.is_duplicate = False
            inv.duplicate_of_id = None
            inv.duplicate_reason = ""
            if inv.duplicate_decision == "PENDING_REVIEW":
                inv.duplicate_decision = "NONE"

        if inv.validation_status == "ERROR":
            inv.approved_for_export = False
        return inv

    def _apply_remembered_mappings(
        self,
        client_id: int,
        inv: InvoiceRecord,
        col_rules: dict[str, dict[str, Any]] | None = None,
        tally_ledgers: list[dict[str, Any]] | None = None,
        gemini_api_key: str = "",
        auto_persist: bool = True,
        preloaded_rules: list[dict[str, Any]] | None = None,
        tally_fuzzy_index: list[Any] | None = None,
    ) -> InvoiceRecord:
        """Autonomously classify & map Tally ledgers (>90% fuzzy/GSTIN rules) without user help."""
        rules = col_rules if col_rules is not None else {
            m["tally_field"]: m for m in self.get_tally_column_mappings(client_id)
        }
        pulled_ledgers = tally_ledgers if tally_ledgers is not None else self.get_tally_ledgers(client_id)
        sug = self.mapper.suggest_ledgers(
            client_id,
            inv,
            gemini_api_key=gemini_api_key,
            tally_ledgers=pulled_ledgers,
            preloaded_rules=preloaded_rules,
            tally_fuzzy_index=tally_fuzzy_index,
        )
        inv.party_ledger = sug.party_ledger
        inv.sales_ledger = sug.sales_ledger
        inv.cgst_ledger = sug.cgst_ledger
        inv.sgst_ledger = sug.sgst_ledger
        inv.igst_ledger = sug.igst_ledger
        inv.round_off_ledger = sug.round_off_ledger

        high_conf_party = sug.source in ("SAVED_GSTIN_RULE", "FUZZY_PARTY_90", "AUTO_TALLY_FUZZY_90")
        if rules.get("PARTYLEDGERNAME", {}).get("default_tally_ledger") and not high_conf_party:
            inv.party_ledger = rules["PARTYLEDGERNAME"]["default_tally_ledger"]
        if rules.get("SALES_LEDGER", {}).get("default_tally_ledger") and not high_conf_party:
            inv.sales_ledger = rules["SALES_LEDGER"]["default_tally_ledger"]
        if inv.supply_type == "INTRA":
            if rules.get("CGST_LEDGER", {}).get("default_tally_ledger") and sug.source not in ("SAVED_GSTIN_RULE", "FUZZY_PARTY_90"):
                inv.cgst_ledger = rules["CGST_LEDGER"]["default_tally_ledger"]
            if rules.get("SGST_LEDGER", {}).get("default_tally_ledger") and sug.source not in ("SAVED_GSTIN_RULE", "FUZZY_PARTY_90"):
                inv.sgst_ledger = rules["SGST_LEDGER"]["default_tally_ledger"]
        else:
            if rules.get("IGST_LEDGER", {}).get("default_tally_ledger") and sug.source not in ("SAVED_GSTIN_RULE", "FUZZY_PARTY_90"):
                inv.igst_ledger = rules["IGST_LEDGER"]["default_tally_ledger"]
        if rules.get("ROUNDOFF_LEDGER", {}).get("default_tally_ledger"):
            inv.round_off_ledger = rules["ROUNDOFF_LEDGER"]["default_tally_ledger"]

        # Automatically remember high-confidence (>90% or valid GSTIN) mappings for zero-click reuse
        rec_name = (inv.recipient_name or "").strip()
        if (
            auto_persist
            and inv.validation_status != "ERROR"
            and rec_name
            and rec_name != "Walk-in / Cash Customer"
            and inv.party_ledger
            and inv.sales_ledger
            and sug.source not in ("SAVED_GSTIN_RULE", "FUZZY_PARTY_90")
            and (sug.confidence > FORMAT_FUZZY_THRESHOLD or bool(inv.recipient_gstin))
        ):
            self.mapper.save_confirmed_mapping(client_id, inv)
        return inv

    def save_party_ledger_mapping_rule(
        self,
        client_id: int,
        party_name: str,
        party_gstin: str | None,
        supply_type: str,
        gst_rate: float,
        party_ledger: str,
        sales_ledger: str,
        cgst_ledger: str | None = None,
        sgst_ledger: str | None = None,
        igst_ledger: str | None = None,
    ) -> int:
        """Persist a remembered party/rate -> Tally ledger mapping rule."""
        dummy = InvoiceRecord(
            source_file="manual_rule",
            recipient_name=party_name,
            recipient_gstin=party_gstin or None,
            supply_type=supply_type,
            party_ledger=party_ledger,
            sales_ledger=sales_ledger,
            cgst_ledger=cgst_ledger,
            sgst_ledger=sgst_ledger,
            igst_ledger=igst_ledger,
            taxable_value=100.0,
        )
        dummy.line_items = [InvoiceLineItem(gst_rate=gst_rate, taxable_value=100.0)]
        return self.mapper.save_confirmed_mapping(client_id, dummy)

    def apply_tally_mappings_to_working_invoices(self, client_id: int) -> int:
        """Apply saved column default ledgers & remembered ledger rules to all saved DB invoices."""
        ctx = self._load_mapping_ctx(client_id)
        invoices = self.get_invoices(client_id)
        updated_cnt = 0
        with self.db.transaction():
            for inv in invoices:
                self._apply_remembered_mappings(
                    client_id,
                    inv,
                    col_rules=ctx["col_rules"],
                    tally_ledgers=ctx["tally_ledgers"],
                    preloaded_rules=ctx["preloaded_rules"],
                    tally_fuzzy_index=ctx["tally_idx"],
                )
                validate_invoice(inv, client_state_code=ctx["client"]["state_code"])
                self.invoices.save_invoice(client_id, inv.to_dict())
                updated_cnt += 1
        return updated_cnt

    # --- Company-Specific Invoice Format Templates ---

    def get_company_formats(self, client_id: int) -> list[dict[str, Any]]:
        return self.formats.list_for_client(client_id)

    def save_company_format(
        self,
        client_id: int,
        format_name: str,
        description: str = "",
        extraction_mode: str = "AUTO",
        is_default: bool = False,
        field_rules: dict[str, Any] | None = None,
        line_item_regex: str = "",
        llm_format_hint: str = "",
        sample_pdf_name: str = "",
        format_id: int | None = None,
        save_as_general: bool = False,
    ) -> int:
        fid = self.formats.upsert_format(
            client_id=client_id,
            format_name=format_name,
            description=description,
            extraction_mode=extraction_mode,
            is_default=is_default,
            field_rules=field_rules,
            line_item_regex=line_item_regex,
            llm_format_hint=llm_format_hint,
            sample_pdf_name=sample_pdf_name,
            format_id=format_id,
        )
        if save_as_general:
            for c in self.clients.list_clients():
                cid = int(c["id"])
                if cid != client_id:
                    self.formats.upsert_format(
                        client_id=cid,
                        format_name=format_name,
                        description=description,
                        extraction_mode=extraction_mode,
                        is_default=is_default,
                        field_rules=field_rules,
                        line_item_regex=line_item_regex,
                        llm_format_hint=llm_format_hint,
                        sample_pdf_name=sample_pdf_name,
                    )
        return fid

    def delete_company_format(self, format_id: int) -> None:
        self.formats.delete_format(format_id)

    def preview_pdf_with_format(
        self,
        client_id: int,
        pdf_path: Path | str,
        company_format: dict[str, Any],
        backend: str = "OFFLINE_HEURISTIC",
        gemini_api_key: str = "",
    ) -> tuple[str, list[InvoiceRecord]]:
        """Extract raw text and run format-aware extraction without saving to DB."""
        client = self.get_client(client_id)
        recs = extract_invoices_from_pdf(
            pdf_path,
            backend=backend,
            gemini_api_key=gemini_api_key,
            company_format=company_format,
        )
        raw_text = "\n".join(r.raw_text for r in recs if r.raw_text).strip()
        for inv in recs:
            if not inv.supplier_gstin:
                inv.supplier_gstin = client["gstin"]
                inv.supplier_state_code = client["state_code"]
            validate_invoice(inv, client_state_code=client["state_code"])
        return raw_text, recs

    # --- Invoice Ingestion, Validation, Duplicate Detection & Persistence ---

    def resolve_invoice_source_path(self, invoice: InvoiceRecord) -> Path | None:
        """Resolve local file path for an imported PDF or scanned invoice image."""
        src = (invoice.source_path or "").strip()
        if src and Path(src).exists():
            return Path(src)
        base_name = (invoice.source_file or "").split(" [Page ")[0].strip()
        if base_name:
            for cand_dir in (SAMPLE_INVOICES_DIR, SAMPLE_DATA_DIR / "sample_invoices_aksha"):
                cand = cand_dir / base_name
                if cand.exists():
                    return cand
        return None

    def get_invoice_preview_page_count(self, invoice: InvoiceRecord) -> int:
        path = self.resolve_invoice_source_path(invoice)
        return get_pdf_page_count(path) if path else 0

    def render_invoice_preview_png(
        self, invoice: InvoiceRecord, zoom: float = 2.0, page_override: int | None = None
    ) -> bytes:
        """Render the visual PNG preview of any PDF page or image invoice."""
        path = self.resolve_invoice_source_path(invoice)
        if not path:
            return b""
        pg = page_override if page_override is not None else max(1, int(invoice.page_number or 1))
        return render_document_preview_png(path, page_number=pg, zoom=zoom)

    def get_invoices(self, client_id: int, month_key: str = "") -> list[InvoiceRecord]:
        rows = self.invoices.list_by_client(client_id)
        items = [InvoiceRecord.from_dict(r) for r in rows]
        if month_key:
            return [i for i in items if extract_invoice_month_key(i.invoice_date) == month_key]
        return items

    def set_invoice_approved(self, invoice_id: int, approved: bool) -> None:
        self.invoices.set_approved_for_export(invoice_id, approved)

    def get_ledger_rules(self, client_id: int) -> list[dict[str, Any]]:
        return self.mappings.list_for_client(client_id)

    def get_ledger_rules_with_tally_fuzzy(self, client_id: int) -> list[dict[str, Any]]:
        """Return all saved ledger rules + unmapped imported invoice parties enriched with
        >90% fuzzy Tally ledger matches so every rule can be edited and saved in app memory.
        """
        saved = self.mappings.list_for_client(client_id)
        tally_ledgers = self.get_tally_ledgers(client_id)
        tally_idx = build_tally_fuzzy_index(tally_ledgers)
        invoices = self.get_invoices(client_id)

        out: list[dict[str, Any]] = []
        covered_gstins: set[str] = set()
        covered_parties: set[str] = set()

        for r in saved:
            row = dict(r)
            inv_name = (r.get("party_name_pattern") or "").strip() or (
                r["party_ledger"] if (r.get("party_gstin") or not r["rule_key"].startswith("DEFAULT_")) else ""
            )
            query = inv_name or r["party_ledger"]
            sim_ldg, sim_score = find_best_tally_fuzzy_match(
                query, tally_ledgers, min_threshold=0.90, precomputed_index=tally_idx
            )
            row["invoice_ledger_name"] = inv_name or f"Default ({r['supply_type']} @ {r['gst_rate']:g}%)"
            row["tally_similar_ledger"] = sim_ldg or ""
            row["tally_match_pct"] = f"{sim_score:.0%}" if sim_ldg else "-"
            out.append(row)
            if r.get("party_gstin"):
                covered_gstins.add(str(r["party_gstin"]).upper())
            if inv_name:
                covered_parties.add(inv_name.lower())

        # Include distinct imported invoice parties not yet explicitly saved as a rule
        for inv in invoices:
            rec_name = (inv.recipient_name or "").strip()
            rec_gstin = (inv.recipient_gstin or "").upper().strip()
            if not rec_name or rec_name == "Walk-in / Cash Customer":
                continue
            if (rec_gstin and rec_gstin in covered_gstins) or (rec_name.lower() in covered_parties):
                continue
            sim_ldg, sim_score = find_best_tally_fuzzy_match(
                rec_name, tally_ledgers, min_threshold=0.90, precomputed_index=tally_idx
            )
            rate = _dominant_gst_rate(inv)
            out.append(
                {
                    "id": None,
                    "rule_key": "",
                    "supply_type": inv.supply_type or "INTRA",
                    "gst_rate": rate,
                    "party_gstin": rec_gstin or None,
                    "party_name_pattern": rec_name,
                    "invoice_ledger_name": rec_name,
                    "tally_similar_ledger": sim_ldg or "",
                    "tally_match_pct": f"{sim_score:.0%}" if sim_ldg else "-",
                    "party_ledger": sim_ldg or inv.party_ledger or rec_name,
                    "sales_ledger": inv.sales_ledger,
                    "cgst_ledger": inv.cgst_ledger,
                    "sgst_ledger": inv.sgst_ledger,
                    "igst_ledger": inv.igst_ledger,
                    "source": "IMPORTED_INVOICE",
                    "usage_count": 0,
                }
            )
            if rec_gstin:
                covered_gstins.add(rec_gstin)
            covered_parties.add(rec_name.lower())

        return out

    def save_edited_ledger_rules(
        self, client_id: int, edited_rows: list[dict[str, Any]]
    ) -> int:
        """Persist all edited & newly matched Ledger Rules into SQLite and re-map working invoices."""
        import re as _re

        saved_cnt = 0
        for row in edited_rows:
            rule_id = row.get("id")
            supply_type = (row.get("supply_type") or "INTRA").upper().strip()
            if supply_type not in ("INTRA", "INTER"):
                supply_type = "INTRA"
            try:
                gst_rate = float(row.get("gst_rate") or 18.0)
            except (TypeError, ValueError):
                gst_rate = 18.0
            inv_name = (row.get("invoice_ledger_name") or "").strip()
            if inv_name.startswith("Default ("):
                inv_name = ""
            gstin = (row.get("party_gstin") or "").upper().strip() or None
            if gstin == "-":
                gstin = None
            party_ldg = (row.get("party_ledger") or "").strip()
            sales_ldg = (row.get("sales_ledger") or "").strip()
            if not party_ldg or not sales_ldg:
                continue
            cgst_ldg = (row.get("cgst_ledger") or "").strip() or None
            sgst_ldg = (row.get("sgst_ledger") or "").strip() or None
            igst_ldg = (row.get("igst_ledger") or "").strip() or None
            if cgst_ldg == "-":
                cgst_ldg = None
            if sgst_ldg == "-":
                sgst_ldg = None
            if igst_ldg == "-":
                igst_ldg = None

            if rule_id:
                self.mappings.update_rule_by_id(
                    rule_id=int(rule_id),
                    supply_type=supply_type,
                    gst_rate=gst_rate,
                    party_ledger=party_ldg,
                    sales_ledger=sales_ldg,
                    cgst_ledger=cgst_ldg,
                    sgst_ledger=sgst_ldg,
                    igst_ledger=igst_ldg,
                    party_gstin=gstin,
                    party_name_pattern=inv_name or None,
                    source="USER_EDITED",
                )
            else:
                rate_str = str(int(gst_rate)) if gst_rate.is_integer() else f"{gst_rate:g}"
                if gstin:
                    rkey = f"GSTIN_{gstin}_{supply_type}_{rate_str}"
                elif inv_name:
                    slug = _re.sub(r"[^A-Z0-9]+", "_", inv_name.upper()).strip("_")[:24]
                    rkey = f"PARTY_{slug}_{supply_type}_{rate_str}"
                else:
                    rkey = f"RULE_{supply_type}_{rate_str}_{saved_cnt + 1}"
                self.mappings.upsert_rule(
                    client_id=client_id,
                    rule_key=rkey,
                    supply_type=supply_type,
                    gst_rate=gst_rate,
                    party_ledger=party_ldg,
                    sales_ledger=sales_ldg,
                    cgst_ledger=cgst_ldg,
                    sgst_ledger=sgst_ldg,
                    igst_ledger=igst_ldg,
                    party_gstin=gstin,
                    party_name_pattern=inv_name or None,
                    confidence=1.0,
                    source="USER_EDITED",
                )
            saved_cnt += 1

        self.apply_tally_mappings_to_working_invoices(client_id)
        return saved_cnt

    def delete_ledger_rule(self, rule_id: int) -> None:
        self.mappings.delete_rule(rule_id)

    def get_export_logs(self, client_id: int) -> list[dict[str, Any]]:
        return self.export_logs.list_recent(client_id)

    # --- 5-Step Staged Workflow (Collect -> Map >90% -> Verify -> Deduplicated Save -> Export) ---

    def collect_invoices_staged(
        self,
        client_id: int,
        pdf_paths: list[Path | str],
        backend: str = "AUTO",
        gemini_api_key: str = "",
        ollama_url: str = "http://localhost:11434",
        ollama_model: str = "llama3.2",
        format_id: int | None = None,
        existing_staged: list[InvoiceRecord] | None = None,
        month_filter: str = "",
    ) -> list[InvoiceRecord]:
        """Step 1: Collect & parse PDFs/Images into an in-memory staging batch WITHOUT saving to DB."""
        client = self.get_client(client_id)
        company_format = (
            self.formats.get_by_id(format_id)
            if format_id
            else self.formats.get_default_for_client(client_id)
        )
        saved_formats = self.get_company_formats(client_id)
        ctx = self._load_mapping_ctx(client_id)

        db_existing = self.get_invoices(client_id)
        prior_staged = list(existing_staged or [])
        comparison_index = DuplicateIndex([*db_existing, *prior_staged])
        min_temp_id = min((int(i.id) for i in prior_staged if i.id is not None and i.id < 0), default=0)
        next_temp_id = min_temp_id - 1

        collected: list[InvoiceRecord] = []
        for p in pdf_paths:
            path = Path(p)
            try:
                extracted_list = extract_invoices_from_pdf(
                    path,
                    backend=backend,
                    gemini_api_key=gemini_api_key,
                    ollama_url=ollama_url,
                    ollama_model=ollama_model,
                    company_format=company_format,
                    saved_formats=saved_formats,
                )
            except Exception as exc:
                extracted_list = [
                    InvoiceRecord(
                        source_file=path.name,
                        format_name=(company_format or {}).get("format_name", ""),
                        supplier_name=client["legal_name"],
                        supplier_gstin=client["gstin"],
                        supplier_state_code=client["state_code"],
                        place_of_supply_code=client["state_code"],
                        extraction_method=f"{backend}_FAILED",
                        extraction_confidence=0.0,
                        validation_status="ERROR",
                        validation_errors=[
                            {
                                "severity": "ERROR",
                                "code": "EXTRACTION_EXCEPTION",
                                "message": f"Failed to extract PDF: {exc}",
                            }
                        ],
                    )
                ]

            for inv in extracted_list:
                inv.id = next_temp_id
                next_temp_id -= 1
                if month_filter:
                    # Validate early so normalized DD-MM-YYYY date can be checked against month_filter
                    if inv.validation_status != "ERROR" or not inv.validation_errors:
                        validate_invoice(inv, client_state_code=client["state_code"])
                    if extract_invoice_month_key(inv.invoice_date) != month_filter:
                        continue
                self._finalize_invoice_in_pool(
                    client_id,
                    inv,
                    ctx,
                    comparison_index,
                    gemini_api_key=gemini_api_key,
                    auto_persist_rules=False,
                )
                collected.append(inv)
                comparison_index.add(inv)

        return collected

    def get_staged_tally_fuzzy_preview(
        self, client_id: int, staged_invoices: list[InvoiceRecord]
    ) -> list[dict[str, Any]]:
        """Step 2 preview: return distinct staged parties + >90% Tally fuzzy lookup results."""
        ctx = self._load_mapping_ctx(client_id)
        tally_ledgers = ctx["tally_ledgers"]
        tally_idx = ctx["tally_idx"]
        saved_rules = ctx["preloaded_rules"]
        saved_by_key: dict[tuple[str, str, float], dict[str, Any]] = {}
        for r in saved_rules:
            k = (
                (r.get("party_gstin") or r.get("party_name_pattern") or "").strip().lower(),
                r["supply_type"],
                round(float(r["gst_rate"]), 2),
            )
            saved_by_key[k] = r

        seen_parties: set[tuple[str, str, float]] = set()
        rows: list[dict[str, Any]] = []
        for inv in staged_invoices:
            rec_name = (inv.recipient_name or "").strip()
            rec_gstin = (inv.recipient_gstin or "").upper().strip()
            rate = _dominant_gst_rate(inv)
            sup_type = inv.supply_type or "INTRA"
            key = (rec_gstin or rec_name.lower(), sup_type, round(rate, 2))
            if not key[0] or key in seen_parties:
                continue
            seen_parties.add(key)

            sim_ldg, sim_score = find_best_tally_fuzzy_match(
                rec_name or inv.party_ledger,
                tally_ledgers,
                min_threshold=0.90,
                precomputed_index=tally_idx,
            )
            existing_rule = saved_by_key.get((rec_gstin.lower(), sup_type, round(rate, 2))) or saved_by_key.get(
                (rec_name.lower(), sup_type, round(rate, 2))
            )
            rows.append(
                {
                    "id": existing_rule["id"] if existing_rule else None,
                    "invoice_ledger_name": rec_name or inv.party_ledger,
                    "party_gstin": rec_gstin,
                    "supply_type": sup_type,
                    "gst_rate": rate,
                    "tally_similar_ledger": sim_ldg or "",
                    "tally_match_pct": f"{sim_score:.0%}" if sim_ldg else "-",
                    "party_ledger": inv.party_ledger or sim_ldg or rec_name,
                    "sales_ledger": inv.sales_ledger,
                    "cgst_ledger": inv.cgst_ledger or "",
                    "sgst_ledger": inv.sgst_ledger or "",
                    "igst_ledger": inv.igst_ledger or "",
                    "status": "MATCHED (>90%)" if sim_ldg else ("RULED" if existing_rule else "NEEDS_REVIEW"),
                }
            )
        return rows

    def map_staged_invoices_with_tally(
        self,
        client_id: int,
        staged_invoices: list[InvoiceRecord],
        gemini_api_key: str = "",
        reclassify_formats: bool = True,
        format_id: int | None = None,
    ) -> list[InvoiceRecord]:
        """Step 2: Process staged invoices via saved Formats (>90%), GST rules, and Tally fuzzy lookup (>90%)."""
        ctx = self._load_mapping_ctx(client_id)
        company_format = (
            self.formats.get_by_id(format_id)
            if format_id
            else self.formats.get_default_for_client(client_id)
        )
        saved_formats = self.get_company_formats(client_id)
        fmt_name = (company_format or {}).get("format_name", "")
        db_pool = self.get_invoices(client_id)
        seen_index = DuplicateIndex(db_pool)

        mapped: list[InvoiceRecord] = []
        for idx, old_inv in enumerate(staged_invoices):
            cur = old_inv
            if (
                reclassify_formats
                and old_inv.extraction_method != "MANUAL_EDITED"
                and (old_inv.raw_text or "").strip()
                and saved_formats
            ):
                payload, chosen_fmt, _score, _ok90 = classify_and_extract_best_format(
                    old_inv.raw_text,
                    old_inv.source_file,
                    saved_formats,
                    preferred_format=company_format,
                    table_hint=None,
                    min_threshold=FORMAT_FUZZY_THRESHOLD,
                )
                chosen_fmt_name = (chosen_fmt or {}).get("format_name", fmt_name)
                rebuilt = _dict_to_invoice_record(
                    payload,
                    old_inv.source_file,
                    old_inv.extraction_method or "PYMUPDF_HEURISTIC",
                    format_name=chosen_fmt_name or old_inv.format_name,
                    source_path=old_inv.source_path,
                    page_number=old_inv.page_number,
                    raw_text=old_inv.raw_text,
                )
                rebuilt.id = old_inv.id if old_inv.id is not None else -(idx + 1)
                rebuilt.duplicate_decision = old_inv.duplicate_decision
                rebuilt.approved_for_export = old_inv.approved_for_export
                cur = rebuilt

            self._finalize_invoice_in_pool(
                client_id,
                cur,
                ctx,
                seen_index,
                gemini_api_key=gemini_api_key,
                auto_persist_rules=False,
            )
            seen_index.add(cur)
            mapped.append(cur)
        return mapped

    def revalidate_staged_invoice(
        self,
        client_id: int,
        invoice: InvoiceRecord,
        all_staged: list[InvoiceRecord],
        save_ledger_rule: bool = False,
    ) -> InvoiceRecord:
        """Step 3: Re-validate and update one staged invoice in memory BEFORE saving to DB."""
        client = self.get_client(client_id)
        validate_invoice(invoice, client_state_code=client["state_code"])
        if save_ledger_rule and invoice.party_ledger and invoice.sales_ledger:
            self.mapper.save_confirmed_mapping(client_id, invoice)

        db_pool = self.get_invoices(client_id)
        seen_pool = [r for r in (*db_pool, *all_staged) if r.id != invoice.id]
        is_dup, dup_of_id, dup_reason = detect_duplicate_against_pool(invoice, seen_pool)
        if is_dup:
            invoice.is_duplicate = True
            invoice.duplicate_of_id = dup_of_id
            invoice.duplicate_reason = dup_reason
            if invoice.duplicate_decision not in ("CONSIDER", "DO_NOT_CONSIDER"):
                invoice.duplicate_decision = "PENDING_REVIEW"
                invoice.approved_for_export = False
        else:
            invoice.is_duplicate = False
            invoice.duplicate_of_id = None
            invoice.duplicate_reason = ""
            if invoice.duplicate_decision == "PENDING_REVIEW":
                invoice.duplicate_decision = "NONE"

        if invoice.validation_status == "ERROR" or invoice.duplicate_decision in (
            "PENDING_REVIEW",
            "DO_NOT_CONSIDER",
        ):
            invoice.approved_for_export = False
        return invoice

    def scan_staged_duplicates(
        self, client_id: int, staged_invoices: list[InvoiceRecord]
    ) -> list[InvoiceRecord]:
        """Step 3: Scan staged batch against DB records and earlier staged rows."""
        seen_index = DuplicateIndex(self.get_invoices(client_id))
        flagged: list[InvoiceRecord] = []
        for inv in staged_invoices:
            is_dup, dup_of_id, dup_reason = seen_index.find_duplicate(inv)
            if is_dup and inv.duplicate_decision not in ("CONSIDER", "DO_NOT_CONSIDER"):
                inv.is_duplicate = True
                inv.duplicate_of_id = dup_of_id
                inv.duplicate_reason = dup_reason
                inv.duplicate_decision = "PENDING_REVIEW"
                inv.approved_for_export = False
                flagged.append(inv)
            elif is_dup:
                flagged.append(inv)
            seen_index.add(inv)
        return flagged

    def commit_staged_to_database(
        self,
        client_id: int,
        staged_invoices: list[InvoiceRecord],
    ) -> dict[str, int]:
        """Step 4: Save verified invoices to SQLite in canonical format WITHOUT duplicating DB rows."""
        client = self.get_client(client_id)
        committed_index = DuplicateIndex(self.get_invoices(client_id))
        saved_cnt = 0
        skipped_dup = 0
        excluded_cnt = 0

        with self.db.transaction():
            for src_inv in staged_invoices:
                if src_inv.duplicate_decision == "DO_NOT_CONSIDER":
                    excluded_cnt += 1
                    continue

                is_dup, _, _ = committed_index.find_duplicate(src_inv)
                if is_dup and src_inv.duplicate_decision != "CONSIDER":
                    skipped_dup += 1
                    continue

                payload_inv = InvoiceRecord.from_dict(src_inv.to_dict())
                payload_inv.id = None  # Force fresh INSERT into DB
                validate_invoice(payload_inv, client_state_code=client["state_code"])
                if payload_inv.validation_status == "ERROR":
                    payload_inv.approved_for_export = False
                elif payload_inv.party_ledger and payload_inv.sales_ledger:
                    # Persist verified ledger mapping rules once invoice reaches Step 4 cleanly
                    self.mapper.save_confirmed_mapping(client_id, payload_inv)
                new_id = self.invoices.save_invoice(client_id, payload_inv.to_dict())
                payload_inv.id = new_id
                committed_index.add(payload_inv)
                saved_cnt += 1

        return {"saved": saved_cnt, "skipped_duplicates": skipped_dup, "excluded": excluded_cnt}

    def ingest_pdfs(
        self,
        client_id: int,
        pdf_paths: list[Path | str],
        backend: str = "AUTO",
        gemini_api_key: str = "",
        ollama_url: str = "http://localhost:11434",
        ollama_model: str = "llama3.2",
        format_id: int | None = None,
    ) -> list[InvoiceRecord]:
        """Direct convenience pipeline (collects + persists non-duplicate records into DB)."""
        staged = self.collect_invoices_staged(
            client_id=client_id,
            pdf_paths=pdf_paths,
            backend=backend,
            gemini_api_key=gemini_api_key,
            ollama_url=ollama_url,
            ollama_model=ollama_model,
            format_id=format_id,
        )
        results: list[InvoiceRecord] = []
        with self.db.transaction():
            for inv in staged:
                inv.id = None
                inv_id = self.invoices.save_invoice(client_id, inv.to_dict())
                inv.id = inv_id
                results.append(inv)
        return results

    def set_duplicate_decision(self, client_id: int, invoice_id: int, decision: str) -> InvoiceRecord:
        """Apply user's decision ('CONSIDER' or 'DO_NOT_CONSIDER') on a duplicate invoice."""
        raw = self.invoices.get_by_id(invoice_id)
        if not raw:
            raise ValueError(f"Invoice id={invoice_id} not found")
        inv = InvoiceRecord.from_dict(raw)
        if decision not in ("CONSIDER", "DO_NOT_CONSIDER", "PENDING_REVIEW", "NONE"):
            raise ValueError(f"Invalid duplicate decision: {decision}")

        inv.duplicate_decision = decision
        if decision == "DO_NOT_CONSIDER":
            inv.approved_for_export = False
        elif decision == "CONSIDER":
            inv.approved_for_export = inv.validation_status != "ERROR"
        self.invoices.update_duplicate_decision(invoice_id, decision, inv.approved_for_export)
        return inv

    def scan_existing_duplicates(self, client_id: int) -> list[InvoiceRecord]:
        """Re-scan all stored invoices for a company in ascending ID order."""
        all_rows = list(reversed(self.get_invoices(client_id)))  # oldest first
        seen_index = DuplicateIndex()
        flagged: list[InvoiceRecord] = []
        for inv in all_rows:
            is_dup, dup_of_id, dup_reason = seen_index.find_duplicate(inv)
            if is_dup and inv.duplicate_decision not in ("CONSIDER", "DO_NOT_CONSIDER"):
                inv.is_duplicate = True
                inv.duplicate_of_id = dup_of_id
                inv.duplicate_reason = dup_reason
                inv.duplicate_decision = "PENDING_REVIEW"
                inv.approved_for_export = False
                self.invoices.save_invoice(client_id, inv.to_dict())
                flagged.append(inv)
            elif is_dup:
                flagged.append(inv)
            seen_index.add(inv)
        return flagged

    def deduplicate_database_invoices(self, client_id: int) -> int:
        """Delete duplicate rows already in SQLite unless explicitly marked CONSIDER."""
        all_rows = list(reversed(self.get_invoices(client_id)))  # oldest first
        seen_index = DuplicateIndex()
        removed = 0
        with self.db.transaction():
            for inv in all_rows:
                is_dup, _, _ = seen_index.find_duplicate(inv)
                if (is_dup and inv.duplicate_decision != "CONSIDER") or inv.duplicate_decision == "DO_NOT_CONSIDER":
                    if inv.id is not None:
                        self.invoices.delete_invoice(int(inv.id))
                        removed += 1
                    continue
                seen_index.add(inv)
        return removed

    def refresh_working_invoices(
        self,
        client_id: int,
        format_id: int | None = None,
        gemini_api_key: str = "",
        use_all_formats: bool = True,
    ) -> list[InvoiceRecord]:
        """Run through ALL saved Company Formats (>90% fuzzy/rule classification),
        re-validate GST compliance, auto-map ledgers without user help, and check duplicates.
        """
        client = self.get_client(client_id)
        company_format = (
            self.formats.get_by_id(format_id)
            if format_id
            else self.formats.get_default_for_client(client_id)
        )
        saved_formats = self.get_company_formats(client_id) if use_all_formats else (
            [company_format] if company_format else []
        )
        fmt_name = (company_format or {}).get("format_name", "")
        tally_ledgers = self.get_tally_ledgers(client_id)
        tally_idx = build_tally_fuzzy_index(tally_ledgers)
        preloaded_rules = self.mappings.list_for_client(client_id)
        if tally_ledgers:
            cur_cols = self.get_tally_column_mappings(client_id)
            auto_cols = auto_map_tally_column_defaults(tally_ledgers, cur_cols)
            if auto_cols:
                self.save_tally_column_mappings(client_id, auto_cols)
        col_rules = {m["tally_field"]: m for m in self.get_tally_column_mappings(client_id)}

        # Cache parsed PyMuPDF pages per source_path to avoid reopening multi-page PDFs 19x
        pdf_pages_cache: dict[str, list] = {}
        existing_oldest_first = list(reversed(self.get_invoices(client_id)))
        seen_pool: list[InvoiceRecord] = []
        refreshed: list[InvoiceRecord] = []

        with self.db.transaction():
            for old_inv in existing_oldest_first:
                new_inv = self._reprocess_single_invoice(
                    client=client,
                    old_inv=old_inv,
                    saved_formats=saved_formats,
                    company_format=company_format,
                    fmt_name=fmt_name,
                    pdf_pages_cache=pdf_pages_cache,
                    tally_ledgers=tally_ledgers,
                    tally_idx=tally_idx,
                    preloaded_rules=preloaded_rules,
                    col_rules=col_rules,
                    gemini_api_key=gemini_api_key,
                    seen_pool=seen_pool,
                )
                self.invoices.save_invoice(client_id, new_inv.to_dict())
                seen_pool.append(new_inv)
                refreshed.append(new_inv)

        return refreshed

    def _reprocess_single_invoice(
        self,
        *,
        client: dict[str, Any],
        old_inv: InvoiceRecord,
        saved_formats: list[dict[str, Any]],
        company_format: dict[str, Any] | None,
        fmt_name: str,
        pdf_pages_cache: dict[str, list],
        tally_ledgers: list[dict[str, Any]],
        tally_idx: list[Any],
        preloaded_rules: list[dict[str, Any]],
        col_rules: dict[str, dict[str, Any]],
        gemini_api_key: str,
        seen_pool: list[InvoiceRecord],
    ) -> InvoiceRecord:
        client_id = int(client["id"])
        new_inv = old_inv
        resolved_path = self.resolve_invoice_source_path(old_inv)
        src_path = str(resolved_path) if resolved_path else (old_inv.source_path or "").strip()
        page_no = int(old_inv.page_number or 0)

        table_hint = None
        raw_text = old_inv.raw_text or ""

        # Reload PDF table hints only when table extraction is active and file exists
        need_pdf_reload = bool(resolved_path) and (not raw_text.strip() or old_inv.extraction_method == "PYMUPDF_TABLE")
        if need_pdf_reload:
            if src_path not in pdf_pages_cache:
                try:
                    pdf_pages_cache[src_path] = extract_pdf_pages(src_path, render_scanned_images=False)
                except Exception:
                    pdf_pages_cache[src_path] = []
            pages = pdf_pages_cache[src_path]
            if pages:
                if 1 <= page_no <= len(pages):
                    _, page_txt, _, _, page_tbl = pages[page_no - 1]
                    raw_text = page_txt or raw_text
                    table_hint = page_tbl
                else:
                    raw_text = "\n".join(p[1] for p in pages if p[1]).strip() or raw_text
                    table_hint = merge_page_table_hints([p[4] for p in pages])

        if raw_text.strip() and old_inv.extraction_method != "MANUAL_EDITED":
            if saved_formats:
                payload, chosen_fmt, _score, _matched_90 = classify_and_extract_best_format(
                    raw_text,
                    old_inv.source_file,
                    saved_formats,
                    preferred_format=company_format,
                    table_hint=table_hint,
                    min_threshold=FORMAT_FUZZY_THRESHOLD,
                )
                chosen_fmt_name = (chosen_fmt or {}).get("format_name", fmt_name)
            else:
                payload = extract_invoice_from_text(
                    raw_text,
                    old_inv.source_file,
                    company_format=company_format,
                    table_hint=table_hint,
                )
                chosen_fmt_name = fmt_name
            rebuilt = _dict_to_invoice_record(
                payload,
                old_inv.source_file,
                "PYMUPDF_TABLE" if table_hint else "PYMUPDF_HEURISTIC",
                format_name=chosen_fmt_name or old_inv.format_name,
                source_path=src_path,
                page_number=page_no,
                raw_text=raw_text,
            )
            rebuilt.id = old_inv.id
            rebuilt.duplicate_decision = old_inv.duplicate_decision
            rebuilt.is_duplicate = old_inv.is_duplicate
            rebuilt.duplicate_of_id = old_inv.duplicate_of_id
            rebuilt.duplicate_reason = old_inv.duplicate_reason
            new_inv = rebuilt
        else:
            rules = (company_format or {}).get("field_rules") or {}
            if fmt_name:
                new_inv.format_name = fmt_name
            if rules.get("force_defaults"):
                for li in new_inv.line_items:
                    if rules.get("default_hsn"):
                        li.hsn_sac = str(rules["default_hsn"]).strip()
                    if rules.get("default_uqc"):
                        li.uqc = str(rules["default_uqc"]).strip().upper()
                    if rules.get("default_gst_rate"):
                        try:
                            li.gst_rate = float(str(rules["default_gst_rate"]).strip())
                        except ValueError:
                            pass

        ctx = {
            "client": client,
            "tally_ledgers": tally_ledgers,
            "tally_idx": tally_idx,
            "preloaded_rules": preloaded_rules,
            "col_rules": col_rules,
        }
        return self._finalize_invoice_in_pool(
            client_id,
            new_inv,
            ctx,
            seen_pool,
            gemini_api_key=gemini_api_key,
            auto_persist_rules=True,
        )

    def update_and_revalidate(
        self,
        client_id: int,
        invoice: InvoiceRecord,
        save_ledger_rule: bool = False,
    ) -> InvoiceRecord:
        client = self.get_client(client_id)
        validate_invoice(invoice, client_state_code=client["state_code"])
        if invoice.validation_status == "ERROR" or invoice.duplicate_decision in (
            "PENDING_REVIEW",
            "DO_NOT_CONSIDER",
        ):
            invoice.approved_for_export = False
        inv_id = self.invoices.save_invoice(client_id, invoice.to_dict())
        invoice.id = inv_id
        if save_ledger_rule and invoice.party_ledger and invoice.sales_ledger:
            self.mapper.save_confirmed_mapping(client_id, invoice)
        return invoice

    def delete_invoice(self, invoice_id: int) -> None:
        self.invoices.delete_invoice(invoice_id)

    def clear_client_invoices(self, client_id: int) -> None:
        self.invoices.clear_for_client(client_id)

    def get_exportable_invoices(self, client_id: int, month_key: str = "") -> list[InvoiceRecord]:
        return [
            inv
            for inv in self.get_invoices(client_id, month_key=month_key)
            if inv.approved_for_export
            and inv.validation_status != "ERROR"
            and inv.duplicate_decision not in ("PENDING_REVIEW", "DO_NOT_CONSIDER")
        ]

    # --- Statutory Exports & Live Tally Verification ---

    def _prepare_export_context(
        self, client_id: int, month_key: str, empty_error: str
    ) -> tuple[dict[str, Any], list[InvoiceRecord]]:
        client = self.get_client(client_id)
        exportable = self.get_exportable_invoices(client_id, month_key=month_key)
        if not exportable:
            raise ValueError(empty_error)
        return client, exportable

    def reconcile_invoices_with_tally_ledgers(
        self, client_id: int, invoices: list[InvoiceRecord], persist_db: bool = True
    ) -> list[str]:
        """Ensure invoice tax/sales/party ledgers resolve to pulled Tally ledgers before XML export."""
        tally_ledgers = self.get_tally_ledgers(client_id)
        if not tally_ledgers:
            return []
        cur_cols = self.get_tally_column_mappings(client_id)
        auto_cols = auto_map_tally_column_defaults(tally_ledgers, cur_cols)
        if auto_cols:
            self.save_tally_column_mappings(client_id, auto_cols)
        col_rules = {m["tally_field"]: m for m in self.get_tally_column_mappings(client_id)}
        by_low = {
            (e.get("ledger_name") or "").strip().lower(): (e.get("ledger_name") or "").strip()
            for e in tally_ledgers
            if (e.get("ledger_name") or "").strip()
        }

        def col_def(field: str) -> str:
            return str((col_rules.get(field) or {}).get("default_tally_ledger") or "").strip()

        changed: list[InvoiceRecord] = []
        missing: list[str] = []
        seen_missing: set[str] = set()

        for inv in invoices:
            rate = _dominant_gst_rate(inv)
            stype = inv.supply_type or "INTRA"
            orig = (
                inv.party_ledger,
                inv.sales_ledger,
                inv.cgst_ledger,
                inv.sgst_ledger,
                inv.igst_ledger,
                inv.round_off_ledger,
            )
            inv.party_ledger = (
                reconcile_ledger_with_tally(inv.party_ledger, "PARTY", tally_ledgers, col_def("PARTYLEDGERNAME"), rate, stype)
                or inv.party_ledger
            )
            inv.sales_ledger = (
                reconcile_ledger_with_tally(inv.sales_ledger, "SALES", tally_ledgers, col_def("SALES_LEDGER"), rate, stype)
                or inv.sales_ledger
            )
            if inv.cgst_amount > 0 or inv.cgst_ledger:
                inv.cgst_ledger = reconcile_ledger_with_tally(
                    inv.cgst_ledger, "CGST", tally_ledgers, col_def("CGST_LEDGER"), rate, stype
                )
            if inv.sgst_amount > 0 or inv.sgst_ledger:
                inv.sgst_ledger = reconcile_ledger_with_tally(
                    inv.sgst_ledger, "SGST", tally_ledgers, col_def("SGST_LEDGER"), rate, stype
                )
            if inv.igst_amount > 0 or inv.igst_ledger:
                inv.igst_ledger = reconcile_ledger_with_tally(
                    inv.igst_ledger, "IGST", tally_ledgers, col_def("IGST_LEDGER"), rate, stype
                )
            ro_resolved = reconcile_ledger_with_tally(
                inv.round_off_ledger, "ROUNDOFF", tally_ledgers, col_def("ROUNDOFF_LEDGER"), rate, stype
            )
            if ro_resolved:
                inv.round_off_ledger = ro_resolved

            cur = (
                inv.party_ledger,
                inv.sales_ledger,
                inv.cgst_ledger,
                inv.sgst_ledger,
                inv.igst_ledger,
                inv.round_off_ledger,
            )
            if cur != orig:
                changed.append(inv)

            active_names = [inv.party_ledger or inv.recipient_name, inv.sales_ledger]
            if inv.cgst_amount > 0:
                active_names.append(inv.cgst_ledger or col_def("CGST_LEDGER") or "Output CGST")
            if inv.sgst_amount > 0:
                active_names.append(inv.sgst_ledger or col_def("SGST_LEDGER") or "Output SGST")
            if inv.igst_amount > 0:
                active_names.append(inv.igst_ledger or col_def("IGST_LEDGER") or "Output IGST")
            running_sum = round(
                -round(float(inv.invoice_total), 2)
                + round(float(inv.taxable_value), 2)
                + round(float(inv.cgst_amount), 2)
                + round(float(inv.sgst_amount), 2)
                + round(float(inv.igst_amount), 2)
                + round(float(inv.cess_amount), 2),
                2,
            )
            if abs(-running_sum) >= 0.01:
                active_names.append(inv.round_off_ledger or col_def("ROUNDOFF_LEDGER") or "Round Off")
            for nm in active_names:
                s = (nm or "").strip()
                if s and s.lower() not in by_low and s.lower() not in seen_missing:
                    seen_missing.add(s.lower())
                    missing.append(s)

        if persist_db and changed:
            with self.db.transaction():
                for inv in changed:
                    if inv.id is not None and inv.id > 0:
                        self.invoices.save_invoice(client_id, inv.to_dict())
        return missing

    def export_tally_xml_file(
        self,
        client_id: int,
        output_path: Path | str | None = None,
        month_key: str = "",
    ) -> tuple[Path, int, str]:
        client, exportable = self._prepare_export_context(
            client_id,
            month_key=month_key,
            empty_error="No approved/valid non-excluded DB invoices ready for Tally XML export.",
        )
        self.reconcile_invoices_with_tally_ledgers(client_id, exportable, persist_db=True)

        target_company = (client.get("tally_company_name") or "").strip() or client["legal_name"]
        col_mappings = self.get_tally_column_mappings(client_id)
        xml_str, count = build_tally_sales_xml(
            exportable,
            target_company,
            column_mappings=col_mappings,
            supplier_gstin=client.get("gstin", ""),
            supplier_state_code=client.get("state_code", ""),
        )
        if output_path is None:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = EXPORTS_DIR / f"Tally_Sales_Vouchers_{client['gstin']}_{stamp}.xml"
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(xml_str, encoding="utf-8")

        self.export_logs.add_log(
            client_id=client_id,
            export_type="TALLY_XML_FILE",
            target_path_or_url=str(out),
            invoice_count=count,
            status="SUCCESS",
            response_summary=f"Exported {count} balanced Sales vouchers for '{target_company}'.",
        )
        return out, count, xml_str

    def push_tally_http(
        self,
        client_id: int,
        tally_url: str | None = None,
        verify_live_company: bool = True,
        month_key: str = "",
    ) -> tuple[bool, str, int]:
        client, exportable = self._prepare_export_context(
            client_id,
            month_key=month_key,
            empty_error="No approved/valid non-excluded DB invoices ready to push to TallyPrime.",
        )

        url = (tally_url or client.get("tally_url") or "http://localhost:9000").strip()
        target_company = (client.get("tally_company_name") or "").strip()

        if verify_live_company:
            live_status = fetch_live_tally_companies(url)
            if not live_status["online"]:
                self.export_logs.add_log(
                    client_id=client_id,
                    export_type="TALLY_HTTP_PUSH",
                    target_path_or_url=url,
                    invoice_count=len(exportable),
                    status="FAILED",
                    response_summary=live_status["message"],
                )
                return False, live_status["message"], len(exportable)

            open_companies: list[str] = live_status["open_companies"]
            active_company: str = live_status["active_company"]
            if not open_companies:
                msg = "TallyPrime is running, but no company is open. Open the target company in Tally first."
                self.export_logs.add_log(
                    client_id=client_id,
                    export_type="TALLY_HTTP_PUSH",
                    target_path_or_url=url,
                    invoice_count=len(exportable),
                    status="FAILED",
                    response_summary=msg,
                )
                return False, msg, len(exportable)

            if not target_company:
                msg = (
                    "No Tally company is bound to this client yet.\n"
                    f"Live open companies in Tally: {', '.join(open_companies)} "
                    f"(Active: {active_company or 'Unknown'}).\n"
                    "Please pull & select the Tally company on the Tally Company (Pull Only) tab first."
                )
                return False, msg, len(exportable)

            if not any(c.lower() == target_company.lower() for c in open_companies):
                msg = (
                    f"Bound Tally company '{target_company}' is NOT currently open/live in Tally!\n"
                    f"Currently open in Tally: {', '.join(open_companies)}\n"
                    f"Currently active in Tally: {active_company or 'Unknown'}"
                )
                self.export_logs.add_log(
                    client_id=client_id,
                    export_type="TALLY_HTTP_PUSH",
                    target_path_or_url=url,
                    invoice_count=len(exportable),
                    status="BLOCKED_WRONG_COMPANY",
                    response_summary=msg,
                )
                return False, msg, len(exportable)

        missing_ledgers = self.reconcile_invoices_with_tally_ledgers(client_id, exportable, persist_db=True)
        if verify_live_company and missing_ledgers:
            preview = ", ".join(missing_ledgers[:8])
            more = f" (+{len(missing_ledgers) - 8} more)" if len(missing_ledgers) > 8 else ""
            msg = (
                f"Cannot push: {len(missing_ledgers)} ledger(s) not found in '{target_company or client['legal_name']}':\n"
                f"{preview}{more}\n\n"
                "Update them in Step 2 / Step 3 or create the ledgers in Tally first."
            )
            self.export_logs.add_log(
                client_id=client_id,
                export_type="TALLY_HTTP_PUSH",
                target_path_or_url=url,
                invoice_count=len(exportable),
                status="BLOCKED_MISSING_LEDGERS",
                response_summary=msg,
            )
            return False, msg, len(exportable)

        col_mappings = self.get_tally_column_mappings(client_id)
        xml_str, count = build_tally_sales_xml(
            exportable,
            target_company or client["legal_name"],
            column_mappings=col_mappings,
            supplier_gstin=client.get("gstin", ""),
            supplier_state_code=client.get("state_code", ""),
        )
        ok, summary = push_xml_to_tally(xml_str, url)

        self.export_logs.add_log(
            client_id=client_id,
            export_type="TALLY_HTTP_PUSH",
            target_path_or_url=url,
            invoice_count=count,
            status="SUCCESS" if ok else "FAILED",
            response_summary=summary,
        )
        return ok, summary, count

    def export_gstr1_json_file(
        self,
        client_id: int,
        filing_period: str | None = None,
        output_path: Path | str | None = None,
        month_key: str = "",
    ) -> tuple[Path, int, str]:
        client, exportable = self._prepare_export_context(
            client_id,
            month_key=month_key,
            empty_error="No approved/valid non-excluded DB invoices ready for GSTR-1 JSON export.",
        )

        json_str = build_gstr1_json_string(
            exportable,
            supplier_gstin=client["gstin"],
            filing_period=filing_period,
            gross_turnover=float(client.get("gross_turnover") or 0.0),
        )
        if output_path is None:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = EXPORTS_DIR / f"GSTR1_{client['gstin']}_{stamp}.json"
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json_str, encoding="utf-8")

        self.export_logs.add_log(
            client_id=client_id,
            export_type="GSTR1_JSON",
            target_path_or_url=str(out),
            invoice_count=len(exportable),
            status="SUCCESS",
            response_summary=f"Generated GSTR-1 JSON for {len(exportable)} invoices.",
        )
        return out, len(exportable), json_str

    def export_review_excel(
        self,
        client_id: int,
        output_path: Path | str | None = None,
        invoices_subset: list[InvoiceRecord] | None = None,
        filter_summary: str = "",
    ) -> tuple[Path, int]:
        """Export Review Grid invoices (filtered or all) to a formatted .xlsx workbook."""
        client = self.get_client(client_id)
        rows = list(invoices_subset) if invoices_subset is not None else self.get_invoices(client_id)
        if not rows:
            raise ValueError("No invoices available in Review Grid to export.")
        if output_path is None:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = EXPORTS_DIR / f"Review_Grid_{client['gstin']}_{stamp}.xlsx"
        out, count = export_invoices_to_excel(rows, client, output_path, filter_summary=filter_summary)
        self.export_logs.add_log(
            client_id=client_id,
            export_type="EXCEL_REVIEW_EXPORT",
            target_path_or_url=str(out),
            invoice_count=count,
            status="SUCCESS",
            response_summary=f"Exported {count} Review Grid row(s) to Excel.",
        )
        return out, count

    # --- Authentication & Software License Activation ---

    def is_using_default_admin_password(self) -> bool:
        user = self.auth.get_user_by_username("admin")
        return bool(user and verify_password("admin123", user.get("password_hash", "")))

    def authenticate_user(self, username: str, password: str) -> dict[str, Any]:
        user = self.auth.get_user_by_username(username)
        if not user or not int(user.get("is_active", 1)):
            raise ValueError("Invalid username or account disabled.")
        if not verify_password(password, user.get("password_hash", "")):
            raise ValueError("Incorrect password.")
        self.auth.record_login(user["username"])
        refreshed = self.auth.get_user_by_username(user["username"]) or user
        return {
            "id": refreshed["id"],
            "username": refreshed["username"],
            "display_name": refreshed["display_name"],
            "role": refreshed["role"],
        }

    def register_user(
        self,
        username: str,
        password: str,
        display_name: str = "",
        role: str = "STAFF",
    ) -> dict[str, Any]:
        uname = (username or "").strip().lower()
        if len(uname) < 3:
            raise ValueError("Username must be at least 3 characters.")
        if len(password or "") < 4:
            raise ValueError("Password must be at least 4 characters.")
        if self.auth.get_user_by_username(uname):
            raise ValueError(f"Username '{uname}' already exists.")
        uid = self.auth.create_user(
            username=uname,
            password_hash=hash_password(password),
            display_name=display_name or uname,
            role=role,
        )
        return {"id": uid, "username": uname, "display_name": display_name or uname, "role": role}

    def change_user_password(self, username: str, old_password: str, new_password: str) -> None:
        user = self.auth.get_user_by_username(username)
        if not user or not verify_password(old_password, user.get("password_hash", "")):
            raise ValueError("Current password is incorrect.")
        if len(new_password or "") < 4:
            raise ValueError("New password must be at least 4 characters.")
        self.auth.update_password(username, hash_password(new_password))

    def get_active_license_status(self) -> tuple[LicenseValidationResult, dict[str, Any] | None]:
        rec = self.auth.get_active_license()
        if not rec:
            return (
                LicenseValidationResult(
                    valid=False,
                    status="MISSING",
                    reason="No license key activated. Insert a valid key to unlock the application.",
                ),
                None,
            )
        res = validate_license_key(rec["license_key"])
        return res, rec

    def activate_license_key(self, raw_key: str, licensed_to: str = "") -> LicenseValidationResult:
        res = validate_license_key(raw_key)
        if not res.valid:
            raise ValueError(res.reason)
        self.auth.save_license(
            license_key=res.normalized_key,
            plan_code=res.plan_code,
            plan_name=res.plan_name,
            issued_date=res.issued_date,
            expiry_date=res.expiry_date,
            licensed_to=licensed_to,
        )
        return res

    def get_remembered_username(self) -> str:
        return self.auth.get_setting("remembered_username", "admin")

    def set_remembered_username(self, username: str) -> None:
        self.auth.set_setting("remembered_username", (username or "").strip().lower())

    def get_software_branding(self) -> dict[str, str]:
        """Return customized software name & tagline from SQLite or optional branding.json."""
        name = self.auth.get_setting("software_name", "").strip()
        tagline = self.auth.get_setting("software_tagline", "").strip()
        if not name:
            brand_file = PROJECT_ROOT / "branding.json"
            if brand_file.exists():
                try:
                    import json

                    data = json.loads(brand_file.read_text(encoding="utf-8"))
                    name = str(data.get("software_name") or "").strip()
                    tagline = tagline or str(data.get("software_tagline") or "").strip()
                except Exception:
                    pass
        return {
            "name": name or DEFAULT_APP_NAME,
            "tagline": tagline or DEFAULT_APP_TAGLINE,
        }

    def set_software_branding(self, software_name: str, software_tagline: str = "") -> dict[str, str]:
        """Persist custom white-label software name & tagline in SQLite settings."""
        clean_name = (software_name or "").strip() or DEFAULT_APP_NAME
        clean_tagline = (software_tagline or "").strip() or DEFAULT_APP_TAGLINE
        self.auth.set_setting("software_name", clean_name)
        self.auth.set_setting("software_tagline", clean_tagline)
        return {"name": clean_name, "tagline": clean_tagline}

    @staticmethod
    def mask_key(key: str) -> str:
        return mask_license_key(key)
