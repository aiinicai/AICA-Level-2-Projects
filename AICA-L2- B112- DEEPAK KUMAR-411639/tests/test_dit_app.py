"""
Comprehensive Unit & Integration Tests for D I T & Company. Task Delegation App.
Tests authentication, RBAC, recurring task auto-generation, billable rates,
email-to-task conversion, billing app connector, and analytics.
"""

import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from database.db import init_db
from services.auth_service import (
    admin_reset_user_password,
    get_auth_logs,
    has_any_users,
    login_user,
    register_user,
    reset_user_password,
)
from services.billing_service import (
    build_billing_payload,
    get_billable_tasks,
    get_billing_sync_logs,
    mark_tasks_as_billed,
    push_tasks_to_billing_app,
    update_billing_config,
)
from services.email_service import (
    create_task_from_email,
    get_email_import_logs,
    parse_email_bytes_or_text,
)
from services.employee_service import add_employee, list_employees
from services.recurring_service import get_recurring_rules, process_due_recurring_tasks
from services.task_service import (
    add_task_template,
    admin_update_task,
    create_task,
    employee_update_task,
    get_dashboard_metrics,
    get_member_wise_summary,
    get_task_templates,
    get_task_wise_summary,
    get_tasks_for_user,
)


class TestDITTaskDelegationApp(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "test_dit.db")
        init_db(self.db_path)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_auth_first_user_admin_and_allowlist_enforcement(self):
        """First user becomes Admin; unlisted emails cannot sign up; pre-added employees can sign up & log in."""
        self.assertFalse(has_any_users(self.db_path))

        # 1. First user becomes Admin
        ok, msg, admin = register_user(
            email="partner@ditcompany.in",
            password="SecurePassword123",
            full_name="CA. Devendra",
            role="Partner",
            db_path=self.db_path,
        )
        self.assertTrue(ok, msg)
        self.assertEqual(admin["is_admin"], 1)
        self.assertEqual(admin["role"], "Partner")
        self.assertTrue(has_any_users(self.db_path))

        # 2. Unlisted email attempt MUST be rejected
        ok_rej, msg_rej, user_rej = register_user(
            email="stranger@gmail.com",
            password="Password123",
            full_name="Stranger",
            db_path=self.db_path,
        )
        self.assertFalse(ok_rej)
        self.assertIsNone(user_rej)
        self.assertIn("Denied", msg_rej)

        # 3. Admin adds an Article and an Accountant
        ok_emp, _ = add_employee(
            email="article1@ditcompany.in",
            full_name="Rohan Article",
            role="Articles",
            added_by="partner@ditcompany.in",
            db_path=self.db_path,
        )
        self.assertTrue(ok_emp)

        # 4. Pre-approved employee signs up
        ok_emp_su, _, emp_user = register_user(
            email="article1@ditcompany.in",
            password="ArticlePass99",
            full_name="Rohan Article",
            db_path=self.db_path,
        )
        self.assertTrue(ok_emp_su)
        self.assertEqual(emp_user["is_admin"], 0)
        self.assertEqual(emp_user["role"], "Articles")
        self.assertEqual(emp_user["hourly_rate"], 400.0)

        # 5. Employee logs in
        ok_li, _, logged = login_user("article1@ditcompany.in", "ArticlePass99", db_path=self.db_path)
        self.assertTrue(ok_li)
        self.assertEqual(logged["email"], "article1@ditcompany.in")

        # 6. Verify all auth events logged in DB
        logs = get_auth_logs(db_path=self.db_path)
        events = [l["event_type"] for l in logs]
        self.assertIn("SIGNUP_ADMIN", events)
        self.assertIn("SIGNUP_REJECTED", events)
        self.assertIn("SIGNUP_EMPLOYEE", events)
        self.assertIn("SIGNIN_SUCCESS", events)

    def test_password_reset_self_service_and_admin(self):
        """Users can reset forgotten passwords with verified identity; Admin can reset employee passwords."""
        register_user("admin@ditcompany.in", "OldPass123", "Deepak Kumar", "Partner", db_path=self.db_path)
        add_employee("staff@ditcompany.in", "Saloni", "Paid Assistant", added_by="admin@ditcompany.in", db_path=self.db_path)
        register_user("staff@ditcompany.in", "StaffOld99", "Saloni", db_path=self.db_path)

        # Wrong full name must fail
        ok_bad, _ = reset_user_password("admin@ditcompany.in", "Wrong Name", "Partner", "NewPass999", db_path=self.db_path)
        self.assertFalse(ok_bad)

        # Matching email + full name + role succeeds
        ok_good, _ = reset_user_password("admin@ditcompany.in", "deepak kumar", "Partner", "NewPass999", db_path=self.db_path)
        self.assertTrue(ok_good)

        # Old password rejected, new password accepted
        ok_old, _, _ = login_user("admin@ditcompany.in", "OldPass123", db_path=self.db_path)
        self.assertFalse(ok_old)
        ok_new, _, _ = login_user("admin@ditcompany.in", "NewPass999", db_path=self.db_path)
        self.assertTrue(ok_new)

        # Admin reset for employee
        ok_adm, _ = admin_reset_user_password("staff@ditcompany.in", "TempReset123", "admin@ditcompany.in", db_path=self.db_path)
        self.assertTrue(ok_adm)
        ok_emp_new, _, _ = login_user("staff@ditcompany.in", "TempReset123", db_path=self.db_path)
        self.assertTrue(ok_emp_new)

    def test_strict_employee_task_isolation_and_editing(self):
        """Employees see & edit ONLY their own pending tasks and cannot access/edit others' tasks."""
        register_user("admin@ditcompany.in", "AdminPass1", "CA. Admin", "Partner", db_path=self.db_path)
        add_employee("emp1@ditcompany.in", "Emp One", "Accountant", added_by="admin@ditcompany.in", db_path=self.db_path)
        add_employee("emp2@ditcompany.in", "Emp Two", "Manager", added_by="admin@ditcompany.in", db_path=self.db_path)

        create_task(
            title="GSTR-3B Return",
            category="GST",
            client_name="Alpha Traders",
            assigned_to_email="emp1@ditcompany.in",
            assigned_by_email="admin@ditcompany.in",
            due_date=date.today().isoformat(),
            estimated_hours=3.0,
            db_path=self.db_path,
        )
        create_task(
            title="Tax Audit u/s 44AB",
            category="Tax Audit",
            client_name="Beta Corp",
            assigned_to_email="emp2@ditcompany.in",
            assigned_by_email="admin@ditcompany.in",
            due_date=date.today().isoformat(),
            estimated_hours=10.0,
            db_path=self.db_path,
        )

        # Emp1 sees ONLY Alpha Traders task
        emp1_tasks = get_tasks_for_user("emp1@ditcompany.in", is_admin=False, db_path=self.db_path)
        self.assertEqual(len(emp1_tasks), 1)
        self.assertEqual(emp1_tasks[0]["client_name"], "Alpha Traders")

        # Admin sees BOTH tasks
        admin_tasks = get_tasks_for_user("admin@ditcompany.in", is_admin=True, db_path=self.db_path)
        self.assertEqual(len(admin_tasks), 2)
        beta_code = next(t["task_code"] for t in admin_tasks if t["client_name"] == "Beta Corp")
        alpha_code = emp1_tasks[0]["task_code"]

        # Emp1 CANNOT edit Emp2's task
        ok_cross, msg_cross = employee_update_task(
            beta_code, "emp1@ditcompany.in", "In Progress", 2.0, "Attempt", db_path=self.db_path
        )
        self.assertFalse(ok_cross)
        self.assertIn("Access Denied", msg_cross)

        # Emp1 CAN edit their own pending task & mark it Completed
        ok_own, _ = employee_update_task(
            alpha_code, "emp1@ditcompany.in", "Completed", 4.0, "Filed GSTR-3B", db_path=self.db_path
        )
        self.assertTrue(ok_own)

        # Completed task cannot be edited again by employee
        ok_reedit, _ = employee_update_task(
            alpha_code, "emp1@ditcompany.in", "Pending", 1.0, "Undo", db_path=self.db_path
        )
        self.assertFalse(ok_reedit)

    def test_role_based_billable_amounts_and_reassignment(self):
        """Billable rate & fee dynamically follow who handles the work."""
        register_user("partner@ditcompany.in", "Pass12345", "CA. Partner", "Partner", db_path=self.db_path)
        add_employee("article@ditcompany.in", "Article A", "Articles", added_by="partner@ditcompany.in", db_path=self.db_path)
        add_employee("manager@ditcompany.in", "Manager M", "Manager", added_by="partner@ditcompany.in", db_path=self.db_path)

        ok, _, code = create_task(
            title="Monthly Bookkeeping",
            category="Accounting",
            client_name="Zenith Retail",
            assigned_to_email="article@ditcompany.in",
            assigned_by_email="partner@ditcompany.in",
            due_date=date.today().isoformat(),
            estimated_hours=5.0,
            is_billable=True,
            db_path=self.db_path,
        )
        self.assertTrue(ok)
        # Articles rate is 400/hr -> 5 * 400 = 2000
        tasks = get_tasks_for_user("partner@ditcompany.in", is_admin=True, db_path=self.db_path)
        self.assertEqual(tasks[0]["hourly_rate"], 400.0)
        self.assertEqual(tasks[0]["billable_amount"], 2000.0)

        # Reassign to Manager (2500/hr) -> 5 * 2500 = 12500
        admin_update_task(code, assigned_to_email="manager@ditcompany.in", db_path=self.db_path)
        tasks_after = get_tasks_for_user("partner@ditcompany.in", is_admin=True, db_path=self.db_path)
        self.assertEqual(tasks_after[0]["hourly_rate"], 2500.0)
        self.assertEqual(tasks_after[0]["billable_amount"], 12500.0)

    def test_preloaded_ca_templates_and_custom_addition(self):
        """Verify standard CA firm task library is pre-populated and extensible."""
        templates = get_task_templates(db_path=self.db_path)
        self.assertGreaterEqual(len(templates), 15)

        ok, _ = add_task_template(
            title="FEMA FLA Annual Return",
            category="ROC / MCA",
            description="RBI FLAIR portal filing before July 15",
            default_frequency="Annually",
            default_hours=4.0,
            is_billable=1,
            created_by="admin@ditcompany.in",
            db_path=self.db_path,
        )
        self.assertTrue(ok)
        self.assertEqual(len(get_task_templates(db_path=self.db_path)), len(templates) + 1)

    def test_automatic_recurring_task_generation(self):
        """Repetitive tasks create recurring rules and auto-generate next cycle when due without duplicates."""
        register_user("admin@ditcompany.in", "AdminPass1", "CA. Admin", "Partner", db_path=self.db_path)
        add_employee("staff@ditcompany.in", "Staff S", "Paid Assistant", added_by="admin@ditcompany.in", db_path=self.db_path)

        past_due = (date.today() - timedelta(days=32)).isoformat()
        ok, _, _ = create_task(
            title="GSTR-1 Filing",
            category="GST",
            client_name="Sunrise Exports",
            assigned_to_email="staff@ditcompany.in",
            assigned_by_email="admin@ditcompany.in",
            due_date=past_due,
            is_repetitive=True,
            frequency="Monthly",
            estimated_hours=2.0,
            db_path=self.db_path,
        )
        self.assertTrue(ok)

        rules = get_recurring_rules(db_path=self.db_path)
        self.assertEqual(len(rules), 1)

        # Trigger automatic generation as of today
        generated = process_due_recurring_tasks(as_of_date=date.today().isoformat(), db_path=self.db_path)
        self.assertGreaterEqual(len(generated), 1)

        # Running a second time on same day should NOT duplicate tasks
        generated_again = process_due_recurring_tasks(as_of_date=date.today().isoformat(), db_path=self.db_path)
        self.assertEqual(len(generated_again), 0)

    def test_email_parsing_and_task_creation(self):
        """Verify email content parsing and task creation with email logs."""
        register_user("admin@ditcompany.in", "AdminPass1", "CA. Admin", "Partner", db_path=self.db_path)
        add_employee("tax@ditcompany.in", "Tax Lead", "Tax Consultant", added_by="admin@ditcompany.in", db_path=self.db_path)

        raw_email = (
            "From: CFO <cfo@apexinfra.com>\n"
            "Subject: URGENT: GST DRC-01 Scrutiny Notice Reply\n"
            "Date: Mon, 14 Dec 2026 09:00:00 +0530\n\n"
            "Client: Apex Infra Ltd\n"
            "Please prepare reply to GST notice before 2026-12-25."
        )
        parsed = parse_email_bytes_or_text(raw_email)
        self.assertEqual(parsed["suggested_client"], "Apex Infra Ltd")
        self.assertEqual(parsed["suggested_priority"], "Urgent")
        self.assertEqual(parsed["suggested_due_date"], "2026-12-25")

        ok, _, code = create_task_from_email(
            parsed_email=parsed,
            title=parsed["suggested_title"],
            category=parsed["suggested_category"],
            client_name=parsed["suggested_client"],
            assigned_to_email="tax@ditcompany.in",
            assigned_by_email="admin@ditcompany.in",
            due_date=parsed["suggested_due_date"],
            priority=parsed["suggested_priority"],
            estimated_hours=4.0,
            is_billable=True,
            db_path=self.db_path,
        )
        self.assertTrue(ok)
        logs = get_email_import_logs(db_path=self.db_path)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["created_task_code"], code)

    def test_billing_app_connector_and_exports(self):
        """Verify billing payload computation, HTTP API push, invoice marking, and analytics."""
        register_user("admin@ditcompany.in", "AdminPass1", "CA. Admin", "Partner", db_path=self.db_path)
        add_employee("mgr@ditcompany.in", "Manager A", "Manager", added_by="admin@ditcompany.in", db_path=self.db_path)

        _, _, code = create_task(
            title="Statutory Audit u/s 143",
            category="Statutory Audit",
            client_name="Kaveri Industries",
            assigned_to_email="mgr@ditcompany.in",
            assigned_by_email="admin@ditcompany.in",
            due_date=date.today().isoformat(),
            estimated_hours=10.0,
            is_billable=True,
            db_path=self.db_path,
        )
        # Complete task by employee -> transitions to Ready to Bill
        employee_update_task(code, "mgr@ditcompany.in", "Completed", 12.0, "Signed audit report", db_path=self.db_path)

        billable = get_billable_tasks(billing_status="Ready to Bill", db_path=self.db_path)
        self.assertEqual(len(billable), 1)
        # 12 hrs * 2500 = 30,000 + 18% GST (5,400) = 35,400
        self.assertEqual(billable[0]["base_amount_inr"], 30000.0)
        self.assertEqual(billable[0]["grand_total_inr"], 35400.0)

        # Configure REST webhook and mock requests.post
        update_billing_config(
            app_name="Zoho Billing",
            integration_mode="REST Webhook / API",
            api_endpoint_url="https://mock-billing.ditcompany.in/api/invoices",
            api_key="secret_token",
            firm_gstin="07AABCD1234E1Z5",
            default_sac_code="998221",
            gst_rate_pct=18.0,
            db_path=self.db_path,
        )

        mock_resp = MagicMock()
        mock_resp.status_code = 201
        with patch("services.billing_service.requests.post", return_value=mock_resp) as mock_post:
            ok_push, _, payload = push_tasks_to_billing_app([code], synced_by="admin@ditcompany.in", db_path=self.db_path)
            self.assertTrue(ok_push)
            mock_post.assert_called_once()
            self.assertEqual(payload["grand_total_inr"], 35400.0)

        # Mark billed with final invoice number
        ok_bill, _ = mark_tasks_as_billed([code], "DIT/2026-27/001", db_path=self.db_path)
        self.assertTrue(ok_bill)
        self.assertEqual(len(get_billing_sync_logs(db_path=self.db_path)), 1)

        # Verify Dashboard / Member / Task summaries
        dash = get_dashboard_metrics(db_path=self.db_path)
        self.assertEqual(dash["completed_tasks"], 1)
        self.assertEqual(dash["billed_value"], 30000.0)
        self.assertGreaterEqual(len(get_member_wise_summary(db_path=self.db_path)), 2)
        self.assertEqual(len(get_task_wise_summary(db_path=self.db_path)), 1)


if __name__ == "__main__":
    unittest.main()
