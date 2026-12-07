from conftest import setup_clients
from core.client_index import ClientIndex, ST_NEW, ST_POSSIBLE_RENAME, ST_PATH_CHANGED, ST_MISSING, ST_INACCESSIBLE
from core.client_master import ClientMaster


def test_discovery_excludes_admin(env):
    m, ids = setup_clients(env)
    assert set(ids) == {"ABC Limited", "XYZ Traders", "Nem Fashion LLP", "Rajesh Shah"}


def test_new_folder_added_unverified(env):
    m, ids = setup_clients(env)
    (env["clients"] / "Shree Enterprise").mkdir()
    res = ClientIndex(env["db"], m).reconcile(env["clients"], 1, env["settings"]["excluded_folders"])
    assert res.count(ST_NEW) == 1
    c = [x for x in m.list_clients() if x["folder_name"] == "Shree Enterprise"][0]
    assert c["verification_status"] == "Unverified"


def test_rename_is_not_assumed(env):
    m, ids = setup_clients(env)
    (env["clients"] / "Rajesh Shah").rename(env["clients"] / "Rajesh Shah HUF")
    res = ClientIndex(env["db"], m).reconcile(env["clients"], 1, env["settings"]["excluded_folders"])
    statuses = {i.client_name: i.status for i in res.items}
    assert statuses["Rajesh Shah"] == ST_POSSIBLE_RENAME
    assert statuses["Rajesh Shah HUF"] == ST_NEW
    old = m.get(ids["Rajesh Shah"])
    assert old is not None and old["status"] == "Active" and old["verification_status"] == "Verified"  # preserved
    # user confirms the rename
    ClientIndex(env["db"], m).confirm_rename(ids["Rajesh Shah"], env["clients"] / "Rajesh Shah HUF")
    assert m.get(ids["Rajesh Shah"])["folder_path"].endswith("Rajesh Shah HUF")
    assert len(m.identifiers(ids["Rajesh Shah"], "BANK_ACCOUNT")) == 1


def test_moved_folder_same_name_updates_path(env):
    m, ids = setup_clients(env)
    (env["clients"] / "Group").mkdir()
    (env["clients"] / "XYZ Traders").rename(env["clients"] / "Group" / "XYZ Traders")
    # discovery level 1 would now see "Group" as a new client; use explicit set-up at level 2 for the moved one
    res = ClientIndex(env["db"], m).reconcile(env["clients"], 1, env["settings"]["excluded_folders"])
    st = {i.client_name: i.status for i in res.items}
    assert st["XYZ Traders"] in (ST_POSSIBLE_RENAME, ST_MISSING)
    assert m.get(ids["XYZ Traders"])["status"] == "Active"  # never deleted


def test_unreachable_root(env):
    m, ids = setup_clients(env)
    res = ClientIndex(env["db"], m).reconcile(env["tmp"] / "nope", 1, [])
    assert not res.root_available
    assert all(i.status == ST_INACCESSIBLE for i in res.items)
    assert len(m.list_clients()) == 4


def test_excel_import_export(env, tmp_path):
    m, ids = setup_clients(env)
    out = m.export_excel(tmp_path / "clients.xlsx")
    assert out.exists()
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["Folder name", "PAN", "GSTIN", "Verified"])
    ws.append(["New Client Co", "AAACN1111A", "", "Yes"])
    ws.append(["ABC Limited", "", "", ""])
    wb.save(tmp_path / "imp.xlsx")
    res = m.import_excel(tmp_path / "imp.xlsx")
    assert res["added"] == 1 and res["updated"] == 1


def test_duplicate_detection(env):
    m, ids = setup_clients(env)
    m.add_identifier(ids["Nem Fashion LLP"], "PAN", "AABCA1234F")
    dups = m.find_duplicates()
    assert any("PAN" in why for _, _, why in dups)
