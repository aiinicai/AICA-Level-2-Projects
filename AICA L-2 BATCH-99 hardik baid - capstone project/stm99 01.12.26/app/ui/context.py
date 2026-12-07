"""Shared application context passed across all UI pages."""
from pathlib import Path
from typing import Any, Callable
from app.db.database import DatabaseManager
from app.db.repository import Repository
from app.engine.fs_engine import FinancialStatementEngine
from app.engine.cashflow_engine import compute_cash_flow
from app.engine.validation_engine import ValidationEngine


class AppContext:
    def __init__(self, db: DatabaseManager, repo: Repository, paths: dict[str, Path], logger):
        self.db = db
        self.repo = repo
        self.paths = paths
        self.logger = logger
        self.active_client_id: int | None = None
        self.active_fy_id: int | None = None
        self.on_project_changed: Callable[[], None] | None = None
        self.navigate_to: Callable[[str], None] | None = None

    def set_active_project(self, client_id: int, fy_id: int) -> None:
        self.active_client_id = client_id
        self.active_fy_id = fy_id
        if self.on_project_changed:
            self.on_project_changed()

    def get_active_fy_folders(self) -> dict[str, Path] | None:
        if not self.active_fy_id:
            return None
        fy = self.repo.get_fy(self.active_fy_id)
        if not fy:
            return None
        from app.utils.workspace_fs import ensure_client_fy_folders
        return ensure_client_fy_folders(self.paths["clients_dir"], fy["client_code"], fy["fy_label"])

    def compute_fs(self) -> dict[str, Any] | None:
        """Run the deterministic Financial Statement Engine for the active FY."""
        if not self.active_fy_id:
            return None
        fy_id = self.active_fy_id
        entity_info = self.repo.get_entity_info(fy_id) or {}
        owners = self.repo.get_owners_partners(fy_id)
        tb_lines = self.repo.get_trial_balance(fy_id)
        mappings = self.repo.get_ledger_mappings(fy_id)
        adjustments = self.repo.list_adjustments(fy_id)
        inventory = self.repo.get_inventory_items(fy_id)
        assets = self.repo.get_fixed_assets(fy_id)
        cwip_schedule = self.repo.get_cwip_schedule(fy_id)
        policies = self.repo.get_accounting_policies(fy_id)
        disclosures = self.repo.get_disclosures(fy_id)
        as_disclosures = self.repo.get_active_as_disclosures(fy_id)
        note3_py = self.repo.get_note3_py_figures(fy_id) or {}
        as_app = self.repo.get_as_applicability(fy_id) or {}
        cf_inputs = self.repo.get_cash_flow_inputs(fy_id) or {}

        engine = FinancialStatementEngine(
            entity_info=entity_info,
            owners_partners=owners,
            tb_lines=tb_lines,
            mappings=mappings,
            adjustments=adjustments,
            inventory_items=inventory,
            fixed_assets=assets,
            accounting_policies=policies,
            disclosures=disclosures,
            as_app=as_app,
            cwip_schedule=cwip_schedule,
            as_disclosures=as_disclosures,
            note3_py=note3_py,
        )
        fs_result = engine.generate()
        cf_result = compute_cash_flow(fs_result, cf_inputs)
        val_engine = ValidationEngine(
            entity_info=entity_info,
            owners_partners=owners,
            tb_lines=tb_lines,
            mappings=mappings,
            adjustments=adjustments,
            fixed_assets=assets,
            fs_result=fs_result,
        )
        issues = val_engine.run_all_checks()
        self.repo.save_validation_results(fy_id, issues)
        self.repo.update_fy_status(fy_id, fs_status="Generated" if tb_lines else "Draft")

        return {
            "fy": self.repo.get_fy(fy_id),
            "entity_info": entity_info,
            "owners_partners": owners,
            "auditor": self.repo.get_fy_auditor(fy_id),
            "fs_result": fs_result,
            "cash_flow": cf_result,
            "disclosures": disclosures,
            "as_disclosures": fs_result.get("as_disclosures", []),
            "validation_issues": issues,
        }
