from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from apps.cases import bulk
from apps.cases.models import Case
from apps.core.middleware import acting_as
from apps.masters.models import Authority, BulkUpload, ProceedingType

H = ["Assessee *", "PAN (auto)", "Group", "Proceeding Type *", "Period Needed (auto)", "Assessment Year", "Tax Year",
     "Block Period", "Search Date", "Authority", "Accountable Partner (username) *", "Restricted (Y/N)",
     "Restricted Users (usernames)", "Status", "Description"]


def xlsx(rows, with_instructions=True):
    wb = Workbook()
    if with_instructions:
        wb.active.title = "Instructions"
        ws = wb.create_sheet("Cases")
    else:
        ws = wb.active
    ws.append(H)
    for r in rows:
        ws.append(list(r) + [""] * (len(H) - len(r)))
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def row(assessee="Synthetic Person | AAAPA1234A", proc="REASSESS – Reassessment", ay="2023-24", partner="p1", **kw):
    r = dict(zip(H, [""] * len(H)))
    r.update({"Assessee *": assessee, "Proceeding Type *": proc, "Assessment Year": ay,
              "Accountable Partner (username) *": partner})
    r.update({k.replace("_", " "): v for k, v in kw.items()})
    return [r[h] for h in H]


@pytest.fixture
def search_pt(base, people):
    with acting_as(people["p1"]):
        return ProceedingType.objects.create(code="SR-01", name="Search and seizure", case_prefix="SR01",
                                             period_kind="SEARCH_DATE")


def test_template_has_dropdowns_and_live_lists(base, people, search_pt):
    wb = load_workbook(BytesIO(bulk.template_workbook()))
    assert wb.sheetnames == ["Instructions", "Cases", "Lists"]
    ws = wb["Cases"]
    assert [c.value for c in ws[1]][0] == "Assessee *"
    formulas = {dv.formula1 for dv in ws.data_validations.dataValidation}
    assert {"=lstAssessee", "=lstProc", "=lstPartner", "=lstAY", "=lstStatus"} <= formulas
    lists = wb["Lists"]
    col_a = [c.value for c in lists["A"]][1:]
    assert "Synthetic Person | AAAPA1234A" in col_a
    assert "SR-01 – Search and seizure" in [c.value for c in lists["C"]]
    assert {"p1", "p2", "p3"} <= {c.value for c in lists["G"]}


def test_parse_classifies_rows(base, people, search_pt, case_factory):
    case_factory(ay="2020-21")
    rows, err = bulk.parse(xlsx([
        row(),                                                           # valid
        row(ay="2020-21"),                                               # already exists
        row(ay="2023-24"),                                               # same as row 2 in file
        row(assessee="Nobody | ZZZPZ9999Z"),                             # unknown PAN
        row(ay=""),                                                      # AY needed
        row(proc="SR-01 – Search and seizure", ay="", Search_Date="15-03-2024", Authority="ITO Ward 1(1)"),  # warn: new authority
        row(partner="s1"),                                               # not a partner
        row(assessee="BBBFB1234B", Group="G1"),                          # assessee not in group
        row(ay="2023-2024"),                                             # bad AY
    ]), people["p1"])
    assert err is None
    st = [r["status"] for r in rows]
    assert st == ["VALID", "DUPLICATE", "ERROR", "ERROR", "ERROR", "WARN", "ERROR", "ERROR", "ERROR"]
    assert "Same case as row 2" in rows[2]["messages"][0]
    assert "Assessment Year is required" in rows[4]["messages"][0]


def test_missing_columns(base, people):
    wb = Workbook()
    wb.active.append(["Name"])
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    rows, err = bulk.parse(buf, people["p1"])
    assert "Missing columns" in err


def test_restricted_needs_right(base, people):
    rows, _ = bulk.parse(xlsx([row(**{"Restricted (Y/N)": "Y", "Restricted Users (usernames)": "j1"})]), people["s1"])
    assert rows[0]["status"] == "ERROR"
    rows, _ = bulk.parse(xlsx([row(**{"Restricted (Y/N)": "Y", "Restricted Users (usernames)": "j1, s1"})]), people["p1"])
    assert rows[0]["status"] == "VALID"


def test_flow_via_screens(login, people, base, search_pt):
    c = login(people["s1"])
    assert c.get(reverse("case_import")).status_code == 200
    assert c.get(reverse("case_import_template")).status_code == 200
    f = SimpleUploadedFile("cases.xlsx", xlsx([
        row(), row(proc="SR-01", ay="", Search_Date="15-03-2024", Authority="ITO Ward 1(1)", Status="Closed",
                   Description="Imported"),
        row(partner="nobody")]).read())
    r = c.post(reverse("case_import"), {"file": f})
    up = BulkUpload.objects.get(master="case")
    assert r.status_code == 302 and r.url == reverse("case_import_preview", args=[up.pk])
    assert c.get(r.url).status_code == 200
    assert Case.objects.count() == 0  # nothing saved before confirm
    c.post(reverse("case_import_commit", args=[up.pk]))
    up.refresh_from_db()
    assert up.status == "COMMITTED" and up.summary["created"] == 2
    codes = sorted(Case.objects.values_list("case_code", flat=True))
    assert codes == ["148IT 101", "SR01 101"]
    sr = Case.objects.get(case_code="SR01 101")
    assert sr.search_date.isoformat() == "2024-03-15" and sr.status == "CLOSED" and sr.created_by == people["s1"]
    assert sr.authority == Authority.objects.get(name="ITO Ward 1(1)")
    assert sr.group == base["g1"]
    c.post(reverse("case_import_commit", args=[up.pk]))  # second commit refused
    assert Case.objects.count() == 2
    errs = load_workbook(BytesIO(c.get(reverse("case_import_errors", args=[up.pk])).content)).active
    assert errs.max_row == 3  # header + new-authority note + bad partner


def test_restricted_users_saved(login, people, base):
    c = login(people["p1"])
    f = SimpleUploadedFile("c.xlsx", xlsx([row(**{"Restricted (Y/N)": "Y", "Restricted Users (usernames)": "j1"})],
                                          with_instructions=False).read())
    c.post(reverse("case_import"), {"file": f})
    up = BulkUpload.objects.get(master="case")
    c.post(reverse("case_import_commit", args=[up.pk]))
    case = Case.objects.get()
    assert case.is_restricted and list(case.restricted_users.all()) == [people["j1"]]


def test_junior_cannot_import(login, people, base):
    c = login(people["j1"])
    assert c.get(reverse("case_import")).status_code == 403
    assert c.get(reverse("case_import_template")).status_code == 403


def test_new_assessee_returns_to_new_case(login, people, base):
    c = login(people["s1"])
    page = c.get(reverse("case_new")).content.decode()
    assert "+ New assessee" in page and "Import cases (Excel)" in page  # button + quick links
    r = c.post(reverse("master_new", args=["assessee"]) + "?next=" + reverse("case_new"),
               {"pan": "CCCPC1234C", "name": "New Person", "status": "INDIVIDUAL", "primary_group": base["g1"].pk,
                "is_active": "on", "next": reverse("case_new")})
    from apps.masters.models import Assessee
    a = Assessee.objects.get(pan="CCCPC1234C")
    assert r.status_code == 302 and r.url == f"{reverse('case_new')}?assessee={a.pk}"
    r = c.post(reverse("master_new", args=["assessee"]),
               {"pan": "DDDPD1234D", "name": "Other", "status": "INDIVIDUAL", "primary_group": base["g1"].pk,
                "is_active": "on", "next": "https://evil.example/"})
    assert r.url == reverse("assessee_detail", args=[Assessee.objects.get(pan="DDDPD1234D").pk])


def test_renamed_sheet_default_partner_and_pan_fallback(login, people, base):
    from apps.masters.models import Group
    Group.objects.update(accountable_partner=None)
    wb = Workbook()
    wb.active.title = "Instructions"
    wb.create_sheet("Cases").append(H)  # left empty
    ws = wb.create_sheet("Rectification")
    ws.append(H + ["Client name (as in folder)", "PAN (as in folder)"])
    ws.append(row(partner="") + ["Synthetic Person", "AAAPA1234A"])
    ws.append([""] + row(partner="")[1:] + ["Synthetic Firm", "BBBFB1234B"])   # assessee blank -> PAN column
    ws.append([""] + row(partner="", ay="2024-25")[1:] + ["Unknown", ""])      # nothing to go on
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    rows, err = bulk.parse(buf, people["p1"])
    assert err is None and [r["row"] for r in rows] == ["Rectification 2", "Rectification 3", "Rectification 4"]
    assert rows[0]["status"] == "ERROR" and "default partner" in rows[0]["messages"][0]
    buf.seek(0)
    c = login(people["p1"])
    c.post(reverse("case_import"), {"file": SimpleUploadedFile("r.xlsx", buf.read()), "default_partner": people["p2"].pk})
    up = BulkUpload.objects.get(master="case")
    assert [r["status"] for r in up.rows] == ["VALID", "WARN", "ERROR"]
    c.post(reverse("case_import_commit", args=[up.pk]))
    assert set(Case.objects.values_list("accountable_partner__username", flat=True)) == {"p2"}
    assert Case.objects.filter(assessee=base["a2"]).exists()


def test_group_partner_used_when_blank(people, base):
    rows, _ = bulk.parse(xlsx([row(partner="")]), people["s1"], default_partner=people["p3"])
    assert rows[0]["status"] == "VALID" and rows[0]["data"]["accountable_partner"] == people["p1"].pk  # G1's partner
