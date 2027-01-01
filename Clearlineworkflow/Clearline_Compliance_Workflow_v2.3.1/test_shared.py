"""End-to-end local HTTP, database migration and authorization checks."""
from contextlib import closing
import concurrent.futures
import json
from pathlib import Path
import secrets
import sqlite3
from tempfile import TemporaryDirectory
from threading import Lock, Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from server import Handler, ThreadingHTTPServer, initialize, password_fields, ensure_setup_people

class SharedWorkspaceTest(unittest.TestCase):
    def test_permissions_and_persistence(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "workspace.sqlite3"
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("""CREATE TABLE actions (id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL, program TEXT NOT NULL, owner INTEGER REFERENCES people(id),
                    due TEXT NOT NULL, status TEXT NOT NULL, priority TEXT NOT NULL, notes TEXT NOT NULL)""")
                db.execute("INSERT INTO actions VALUES (1,'Existing work','SEZ',NULL,'2020-01-01','To do','High','')")
            initialize(path, False)
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("INSERT INTO accounts(username,role,salt,password,display_name,is_setup_admin) VALUES ('admin@example.test','administrator',?,?,'Test Admin',1)",
                           password_fields("admin-test-password"))
                ensure_setup_people(db)
            with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
                server.database, server.demo, server.shared, server.pilot = path, False, True, False
                server.origin = "https://clearline.example.test"
                server.login_lock, server.login_attempts = Lock(), {}
                server.dummy_salt = secrets.token_bytes(16)
                thread = Thread(target=server.serve_forever)
                thread.start()
                try:
                    self.exercise(server)
                finally:
                    server.shutdown()
                    thread.join()
            # Restart/migration is idempotent, records and sequence survive.
            initialize(path, False)
            with closing(sqlite3.connect(path)) as db:
                self.assertGreater(db.execute("SELECT count(*) FROM actions").fetchone()[0], 1)
                self.assertGreater(db.execute("SELECT count(*) FROM auth_events WHERE event='sign_up' AND outcome='success'").fetchone()[0], 1)
                self.assertGreater(db.execute("SELECT count(*) FROM audit_events WHERE operation='update'").fetchone()[0], 0)
                self.assertEqual(db.execute("SELECT count(*) FROM invitations").fetchone()[0], 1)
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
                self.assertNotIn(b"staff-a-test-password", path.read_bytes())

    def test_legacy_email_and_status_upgrade(self):
        with TemporaryDirectory() as directory:
            p=Path(directory)/"legacy.sqlite3"
            initialize(p,False)
            with closing(sqlite3.connect(p)) as db,db:
                person=db.execute("INSERT INTO people(name) VALUES ('Legacy email staff')").lastrowid
                legacy=db.execute("INSERT INTO people(name) VALUES ('Legacy username staff')").lastrowid
                db.execute("INSERT INTO accounts(username,role,person,salt,password) VALUES ('legacy@example.test','employee',?,?,?)",(person,*password_fields("legacy-test-password")))
                db.execute("INSERT INTO accounts(username,role,person,salt,password) VALUES ('legacyusername','employee',?,?,?)",(legacy,*password_fields("legacy-test-password")))
                db.execute("INSERT INTO actions(title,program,owner,due,status,priority,notes,category) VALUES ('Old task','SEZ',?,'2026-12-01','Open','High','','MPR')",(person,))
                db.execute("INSERT INTO actions(title,program,owner,due,status,priority,notes,category) VALUES ('Closed task','SEZ',?,'2026-12-01','Closed','High','','APR')",(person,))
            initialize(p,False)
            initialize(p,False)
            with closing(sqlite3.connect(p)) as db:
                self.assertEqual(db.execute("SELECT email FROM people WHERE id=?",(person,)).fetchone()[0],"legacy@example.test")
                self.assertIsNone(db.execute("SELECT email FROM people WHERE id=?",(legacy,)).fetchone()[0])
                self.assertEqual(db.execute("SELECT status FROM actions ORDER BY id").fetchall(),[("In Progress",),("Closed",)])
                self.assertEqual(db.execute("SELECT count(*) FROM audit_events WHERE operation='status_migration'").fetchone()[0],1)
                self.assertEqual(db.execute("SELECT revision FROM actions WHERE id=1").fetchone()[0],1)

    def test_v22_roles_and_setup_owner_migration(self):
        with TemporaryDirectory() as directory:
            p=Path(directory)/"v22.sqlite3"
            initialize(p,False)
            with closing(sqlite3.connect(p)) as db, db:
                db.executescript("""
                DROP TABLE accounts;
                CREATE TABLE accounts(id INTEGER PRIMARY KEY,username TEXT UNIQUE NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('manager','employee')),person INTEGER UNIQUE REFERENCES people(id),
                salt BLOB NOT NULL,password BLOB NOT NULL,temporary INTEGER NOT NULL DEFAULT 0,display_name TEXT NOT NULL DEFAULT '');
                DROP TABLE invitations;
                CREATE TABLE invitations(person INTEGER PRIMARY KEY REFERENCES people(id),email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                role TEXT NOT NULL CHECK(role IN ('manager','employee')),code_hash BLOB NOT NULL,expires INTEGER NOT NULL,
                issued_by TEXT NOT NULL,issued_at TEXT NOT NULL);
                """)
                db.execute("INSERT INTO people(id,name,email) VALUES (1,'Legacy Admin','other@example.test'),(2,'Staff','staff@example.test'),(3,'Pending admin','pending@example.test')")
                db.execute("INSERT INTO accounts VALUES (10,'bootstrap@example.test','manager',NULL,?,?,0,'Legacy Admin')",password_fields("bootstrap-password"))
                db.execute("INSERT INTO accounts VALUES (11,'other@example.test','manager',1,?,?,0,''),(12,'staff@example.test','employee',2,?,?,0,'')",(*password_fields("other-admin-password"),*password_fields("staff-test-password")))
                db.execute("INSERT INTO invitations VALUES (3,'pending@example.test','manager',?,9999999999,'bootstrap@example.test','2026-12-22')",(b"invite-hash",))
                db.execute("INSERT INTO sessions VALUES (?,10,9999999999)",(b"session-hash",))
                db.execute("INSERT INTO password_resets(account,requested_at) VALUES (10,'2026-12-22')")
            initialize(p,False)
            initialize(p,False)
            with closing(sqlite3.connect(p)) as db:
                self.assertEqual(db.execute("SELECT role FROM accounts ORDER BY id").fetchall(),[("administrator",),("administrator",),("employee",)])
                self.assertEqual(db.execute("SELECT role,code_hash FROM invitations").fetchone(),("administrator",b"invite-hash"))
                self.assertEqual(db.execute("SELECT count(*) FROM people").fetchone()[0],4)
                owner=db.execute("SELECT person FROM accounts WHERE id=10 AND is_setup_admin=1").fetchone()[0]
                self.assertEqual(db.execute("SELECT email FROM people WHERE id=?",(owner,)).fetchone()[0],"bootstrap@example.test")
                self.assertEqual(db.execute("SELECT account FROM sessions").fetchone()[0],10)
                self.assertEqual(db.execute("SELECT account FROM password_resets").fetchone()[0],10)
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])

    def exercise(self, server):
        def req(route, data=None, cookie=None, expect=200, origin=None):
            headers = {"Origin": origin or server.origin}
            if cookie:
                headers["Cookie"] = cookie
            if data is not None:
                headers["Content-Type"] = "application/json"
            request = Request(f"http://127.0.0.1:{server.server_port}/api/{route}",
                              data=json.dumps(data).encode() if data is not None else None, headers=headers)
            try:
                response = urlopen(request, timeout=15)
            except HTTPError as error:
                response = error
            with response:
                body = json.loads(response.read())
                self.assertEqual(response.code, expect, body)
                return body, response.headers.get("Set-Cookie")
        def login(email, password):
            _, cookie = req("login", {"username": email, "password": password})
            for flag in ("HttpOnly", "SameSite=Strict", "; Secure"):
                self.assertIn(flag, cookie)
            return cookie.split(";")[0]
        def workspace(cookie):
            return req("workspace", cookie=cookie)[0]
        def signup(email, code, password, expect=200, **extra):
            return req("signup", dict(username=email, code=code, password=password, confirm=password, **extra), expect=expect)
        req("workspace", expect=401)
        req("audit", expect=403)
        req("pilot-login", {"username": "pilot-admin"}, expect=401)
        req("login", {"username": "admin@example.test", "password": "bad"}, expect=401)
        signup("unknown@example.test", "fake", "staff-a-test-password", 403)
        admin = login("admin@example.test", "admin-test-password")
        req("people", {"name": "Wrong origin"}, admin, 403, "https://wrong.example.test")
        req("clients", {"name": "Pilot Client", "type": "FTWZ", "location": "Chennai"}, admin)
        req("clients", {"name": "Second Client", "type": "SEZ", "location": "Chennai"}, admin)
        req("people", {"name": "Missing email"}, admin, 400)
        invited_a = req("people", {"name":"Staff A","email":"STAFF-A@example.test","role":"employee"}, admin)[0]
        invited_b = req("people", {"name":"Staff B","email":"staff-b@example.test","role":"employee"}, admin)[0]
        req("people", {"name":"Duplicate email","email":"staff-a@example.test"}, admin, 400)
        w = workspace(admin)
        self.assertEqual(w["user"]["name"],"Test Admin")
        self.assertEqual(w["statuses"], ["In Progress","Closed"])
        self.assertEqual(w["actions"][0]["status"], "In Progress")
        migration = req("task-history?id=1",cookie=admin)[0]["events"]
        self.assertEqual(migration[0]["operation"],"status_migration")
        self.assertEqual(migration[0]["changes"][0]["to"],"In Progress")
        self.assertEqual(w["actions"][0]["task_id"], "ACT-001")
        self.assertEqual(w["actions"][0]["revision"], 1)
        client = w["clients"][0]["id"]
        a, b = invited_a["person"], invited_b["person"]
        admin_person = w["user"]["person"]
        self.assertIsNotNone(admin_person)
        self.assertEqual(w["user"]["role"], "administrator")
        req("accounts", {"person": a, "username": "not-email"}, admin, 400)
        invite_a = invited_a["invitationCode"]
        invite_b = invited_b["invitationCode"]
        self.assertEqual(next(p for p in w["people"] if p["id"]==a)["email"],"staff-a@example.test")
        req("accounts", {"person": b, "username": "staff-a@example.test"}, admin, 400)
        signup("staff-a@example.test", "wrong-code", "staff-a-test-password", 403)
        signup("unknown@example.test", invite_a, "staff-a-test-password", 403)
        signup("staff-a@example.test", invite_a, "staff-a-test-password", role="administrator")
        signup("staff-a@example.test", invite_a, "staff-a-test-password", 403)
        signup("staff-b@example.test", invite_b, "staff-b-test-password")
        staff_a = login("staff-a@example.test", "staff-a-test-password")
        staff_b = login("staff-b@example.test", "staff-b-test-password")
        self.assertEqual(workspace(staff_a)["user"]["role"], "employee")
        self.assertEqual(workspace(staff_a)["user"]["name"], "Staff A")
        # Reset requests do not disclose the existence of user accounts.
        known = req("forgot-password", {"username":"staff-b@example.test"})[0]
        unknown = req("forgot-password", {"username":"unknown@example.test"})[0]
        self.assertEqual(known,unknown)
        self.assertTrue(next(p for p in workspace(admin)["people"] if p["id"]==b)["reset_requested"])
        req("issue-reset", {"username":"staff-b@example.test"}, staff_a, 403)
        req("reset-password", {"username":"staff-b@example.test","code":"bad","password":"staff-b-new-password","confirm":"staff-b-new-password"}, expect=403)
        reset_code = req("issue-reset", {"username":"staff-b@example.test"}, admin)[0]["resetCode"]
        new_password = "staff-b-new-password"
        reset_body = {"username":"staff-b@example.test","code":reset_code,"password":new_password,"confirm":new_password}
        req("reset-password", {**reset_body,"confirm":"different"}, expect=400)
        req("reset-password", reset_body)
        req("reset-password", reset_body, expect=403)
        req("workspace", cookie=staff_b, expect=401)
        req("login", {"username":"staff-b@example.test","password":"staff-b-test-password"}, expect=401)
        staff_b = login("staff-b@example.test",new_password)
        self.assertFalse(next(p for p in workspace(admin)["people"] if p["id"]==b)["reset_requested"])
        self.assertNotIn(reset_code,json.dumps(req("audit",cookie=admin)[0]))
        self.assertNotIn(new_password,json.dumps(req("audit",cookie=admin)[0]))
        # Try a second issued code with an expired timestamp.
        expired=req("issue-reset",{"username":"staff-b@example.test"},admin)[0]["resetCode"]
        with closing(sqlite3.connect(server.database)) as db, db:
            db.execute("UPDATE password_resets SET expires=0")
        req("reset-password", {**reset_body,"code":expired}, expect=403)
        req("profile", {"name":"Not allowed"},staff_a,403)
        req("profile", {"name":"Test Admin Renamed"},admin)
        self.assertEqual(workspace(admin)["user"]["name"],"Test Admin Renamed")
        self.assertEqual(len(workspace(staff_a)["assignablePeople"]), 3)
        self.assertIn(admin_person,[p["id"] for p in workspace(staff_a)["assignablePeople"]])
        self.assertEqual(len(workspace(staff_a)["assignableClients"]), 2)
        self.assertEqual({p["id"] for p in workspace(staff_a)["people"]}, {a,b,admin_person})
        self.assertTrue(all(set(p)=={"id","name"} for p in workspace(staff_a)["people"]))
        new = dict(title="Sample task", program="FTWZ", due="2027-01-01", owner=b, status="In Progress",
                   priority="High", category="MPR", note="Created by staff A", client=client)
        req("actions", {**new,"status":"Open"},staff_a,400)
        assigned_b = req("actions", new, staff_a)[0]
        self.assertEqual(assigned_b["task_id"], "ACT-002")
        self.assertIn(assigned_b["id"],[t["id"] for t in workspace(staff_a)["actions"]])
        mine = req("actions", {**new, "owner": a}, staff_a)[0]
        self.assertEqual(mine["task_id"], "ACT-003")
        task_a = next(t for t in workspace(staff_a)["actions"] if t["id"]==mine["id"])
        task_b = next(t for t in workspace(staff_b)["actions"] if t["id"]==assigned_b["id"])
        self.assertEqual(task_b["id"], assigned_b["id"])
        # Task history is visible to every signed-in user.
        req(f"task-history?id={task_b['id']}",cookie=staff_a)
        events_b=req(f"task-history?id={task_b['id']}",cookie=staff_b)[0]["events"]
        self.assertEqual(events_b[0]["actor_name"],"Staff A")
        req("actions",{**task_b,"owner":a},admin)
        req(f"task-history?id={task_b['id']}",cookie=staff_b)
        reassigned=req(f"task-history?id={task_b['id']}",cookie=staff_a)[0]["events"]
        self.assertTrue(any(c["field"]=="Assigned to" and c["from"]=="Staff B" and c["to"]=="Staff A" for c in reassigned[0]["changes"]))
        self.assertTrue(reassigned[0]["created_at"].endswith("+00:00"))
        # Restore original allocation so existing checks continue on the same assignments.
        current_b=next(t for t in workspace(admin)["actions"] if t["id"]==task_b["id"])
        req("actions",{**current_b,"owner":b},admin)
        task_b=next(t for t in workspace(staff_b)["actions"] if t["id"]==assigned_b["id"])
        self.assertEqual(task_a["id"], mine["id"])
        req("actions", {**task_b, "status": "Closed"}, staff_a, 400)
        req("actions", {**new, "status": "Closed"}, staff_a, 400)
        req("audit", cookie=staff_a, expect=403)
        req("people", {"name": "Forbidden"}, staff_a, 403)
        req("clients", {"name": "Forbidden"}, staff_a, 403)
        req("accounts", {"person": b, "username": "staff-b@example.test"}, staff_a, 403)
        req("settings", {"workspace name": "Forbidden"}, staff_a, 403)
        req("delete", {"kind": "action", "id": task_a["id"], "revision": task_a["revision"]}, staff_a, 403)
        req("actions", {**task_a, "title": "Edited own task", "owner": a, "status": "In Progress", "note": "Review done"}, staff_a)
        edited = next(t for t in workspace(staff_a)["actions"] if t["id"]==mine["id"])
        self.assertEqual(edited["title"], "Edited own task")
        self.assertEqual(edited["owner"], a)
        req("actions", {**task_a, "status": "Closed"}, staff_a, 400)
        req("actions", {"id": edited["id"], "revision": edited["revision"], "status": "Closed", "note": "Complete"}, staff_a)
        self.assertEqual(next(t for t in workspace(staff_a)["actions"] if t["id"] == edited["id"])["status"], "Closed")
        req("actions", {"id": edited["id"], "revision": edited["revision"]+1, "status": "Open"}, staff_a, 400)
        closed = next(x for x in workspace(admin)["actions"] if x["id"] == edited["id"])
        self.assertEqual(closed["status"], "Closed")
        closure=req(f"task-history?id={closed['id']}",cookie=admin)[0]["events"]
        self.assertTrue(any(c["field"]=="Status" and c["from"]=="In Progress" and c["to"]=="Closed" for c in closure[0]["changes"]))
        req(f"task-history?id={closed['id']}",cookie=staff_a)
        # All roles can assign to the real setup administrator. Staff may reassign
        # their own open tasks, but not close another person's task.
        admin_task = req("actions", {**new, "owner": admin_person}, staff_a)[0]["id"]
        target = next(t for t in workspace(staff_a)["actions"] if t["id"] == admin_task)
        self.assertEqual(target["owner"],admin_person)
        req("actions", {**target,"title":"Forged edit"},staff_a,400)
        self.assertEqual(next(t for t in workspace(admin)["actions"] if t["id"]==admin_task)["title"],new["title"])
        req("actions", {**task_b,"owner":admin_person,"status":"Closed"},staff_b,400)
        req("actions", {**task_b,"owner":admin_person},staff_b)
        req("actions", {**task_b,"title":"Forbidden after transfer"},staff_b,400)
        # Existing staff can be promoted without changing credentials, and their old session ends.
        req("role", {"person": b, "role":"manager"}, staff_a,403)
        req("role", {"person": b, "role":"manager"}, admin)
        req("workspace", cookie=staff_b, expect=401)
        manager = login("staff-b@example.test",new_password)
        self.assertEqual(workspace(manager)["user"]["role"],"manager")
        self.assertTrue(all(set(p)=={"id","name"} for p in workspace(manager)["people"]))
        self.assertEqual(len(workspace(manager)["actions"]),len(workspace(admin)["actions"]))
        target = next(t for t in workspace(manager)["actions"] if t["id"]==admin_task)
        req("actions", {**target, "title":"Manager edited admin task","status":"Closed"},manager)
        target = next(t for t in workspace(manager)["actions"] if t["id"]==admin_task)
        self.assertEqual(target["status"],"Closed")
        self.assertEqual(target["title"],"Manager edited admin task")
        req("actions", {**target,"status":"In Progress","owner":a},manager)
        req("actions", {**target,"title":"Stale edit"},manager,400)
        req("actions",{**new,"owner":admin_person},manager)
        req("delete",{"kind":"action","id":admin_task,"revision":target["revision"]},manager,403)
        req("audit",cookie=manager,expect=403)
        req("people",{"name":"Forbidden","email":"forbidden@example.test"},manager,403)
        req("clients",{"name":"Forbidden"},manager,403)
        req("role",{"person":b,"role":"administrator"},manager,403)
        req("accounts",{"person":a,"username":"staff-a@example.test","role":"administrator"},manager,403)
        req("issue-reset",{"username":"staff-a@example.test"},manager,403)
        req("settings",{"workspace name":"Forbidden"},manager,403)
        req("role",{"person":b,"role":"employee"},admin)
        req("workspace",cookie=manager,expect=401)
        staff_b = login("staff-b@example.test",new_password)
        self.assertEqual(workspace(staff_b)["user"]["role"],"employee")
        fresh = next(t for t in workspace(staff_b)["actions"] if t["id"]==admin_task)
        req("actions",{**fresh,"title":"Cannot edit after demotion"},staff_b,400)
        new_manager = req("people", {"name":"Manager C", "email":"manager@example.test","role":"manager"},admin)[0]
        signup("manager@example.test",new_manager["invitationCode"],"manager-test-password",role="administrator")
        manager_c=login("manager@example.test","manager-test-password")
        self.assertEqual(workspace(manager_c)["user"]["role"],"manager")
        req("delete", {"kind": "action", "id": closed["id"], "revision": closed["revision"]}, admin)
        # Any successful concurrent creation has a unique increasing DB ID, even after deletions.
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(lambda i: req("actions", {**new, "title": f"Concurrent {i}"}, admin)[0], range(8)))
        ids = [r["id"] for r in results]
        self.assertEqual(len(set(ids)), 8)
        self.assertGreater(min(ids), closed["id"])
        # Revoking an invitation stops an existing login immediately.
        reset = req("accounts", {"person": a, "username": "staff-a@example.test"}, admin)[0]
        self.assertIn("invitationCode", reset)
        req("workspace", cookie=staff_a, expect=401)
        req("login", {"username": "staff-a@example.test", "password": "staff-a-test-password"}, expect=401)
        events = req("audit", cookie=admin)[0]
        self.assertTrue(any(x["event"] == "sign_up" and x["outcome"] == "failed" for x in events["auth"]))
        self.assertTrue(any(x["event"] == "sign_in" and x["outcome"] == "success" for x in events["auth"]))
        self.assertTrue(any(x["operation"] == "update" and x["record_type"] == "action" for x in events["changes"]))
        self.assertNotIn(invite_a, json.dumps(events))
        self.assertNotIn("staff-a-test-password", json.dumps(events))
        req("logout", {}, admin)
        req("workspace", cookie=admin, expect=401)

if __name__ == "__main__":
    unittest.main()
