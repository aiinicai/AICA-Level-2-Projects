from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from apps.core.middleware import acting_as
from apps.masters import bulk
from apps.masters.models import Assessee, BulkUpload, Group
from apps.masters.registry import MASTERS

pytestmark = pytest.mark.django_db
SPEC = MASTERS["assessee"]


def xlsx(rows, header=("Group", "Name", "Father Name", "PAN", "Status")):
    wb = Workbook()
    ws = wb.active
    ws.append(list(header))
    for r in rows:
        ws.append(list(r))
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def test_assessee_template_has_agreed_columns():
    wb = load_workbook(BytesIO(bulk.template_workbook(SPEC)))
    assert tuple(c.value for c in wb.worksheets[0][1]) == FULL_HEADER  # first five as agreed, then extras


def test_parse_classifies_rows(base):
    rows, err = bulk.parse(SPEC, xlsx([
        ("G1", "New Person", "Synthetic Father", "CCCPC1234C", "Individual"),   # valid
        ("New Demo Group", "Another", "", "DDDFD1234D", "firm"),                 # warn: new group
        ("G1", "Bad PAN", "", "XX123", "Individual"),                             # error
        ("G1", "Dup in DB", "", "AAAPA1234A", "Individual"),                      # duplicate
        ("G1", "Repeat", "", "CCCPC1234C", "Individual"),                         # in-file duplicate
        ("G1", "Mismatch", "", "EEEPE1234E", "Company"),                          # PAN 4th char mismatch
        ("", "", "", "", ""),                                                     # blank row skipped
    ]))
    assert err is None
    assert [r["status"] for r in rows] == ["VALID", "WARN", "ERROR", "DUPLICATE", "ERROR", "ERROR"]
    assert "New group" in rows[1]["messages"][0]
    assert "row 2" in rows[4]["messages"][0]


def test_missing_columns_rejected(base):
    rows, err = bulk.parse(SPEC, xlsx([("x",)], header=("Name",)))
    assert rows == [] and "Missing columns" in err


def test_commit_creates_only_valid_rows_and_new_group(base, people):
    rows, _ = bulk.parse(SPEC, xlsx([
        ("G1", "New Person", "F", "CCCPC1234C", "Individual"),
        ("Fresh Group", "Firm X", "", "DDDFD1234D", "Firm"),
        ("G1", "Bad", "", "BAD", "Individual"),
    ]))
    up = BulkUpload.objects.create(master="assessee", file_name="t.xlsx", uploaded_by=people["p1"], rows=rows)
    with acting_as(people["p1"]):
        assert bulk.commit(SPEC, up) == 2
    assert Assessee.objects.get(pan="CCCPC1234C").primary_group.code == "G1"
    assert Assessee.objects.get(pan="DDDFD1234D").primary_group.name == "Fresh Group"
    assert Group.objects.filter(name="Fresh Group").count() == 1
    report = load_workbook(BytesIO(bulk.error_report(SPEC, up))).worksheets[0]
    statuses = [r[-2].value for r in report.iter_rows(min_row=2)]
    assert "ERROR" in statuses


def test_bulk_upload_flow_via_screens(login, people, base):
    c = login(people["p1"])
    f = SimpleUploadedFile("a.xlsx", xlsx([("G1", "Screen Person", "", "FFFPF1234F", "Individual")]).read())
    r = c.post(reverse("bulk_upload", args=["assessee"]), {"file": f})
    assert r.status_code == 302
    up = BulkUpload.objects.latest("id")
    assert c.get(reverse("bulk_preview", args=[up.pk])).status_code == 200
    assert not Assessee.objects.filter(pan="FFFPF1234F").exists()  # nothing saved before confirm
    c.post(reverse("bulk_commit", args=[up.pk]))
    assert Assessee.objects.filter(pan="FFFPF1234F").exists()
    assert c.post(reverse("bulk_commit", args=[up.pk])).status_code == 302  # second commit refused politely
    assert Assessee.objects.filter(pan="FFFPF1234F").count() == 1


def test_junior_cannot_upload(login, people, base):
    c = login(people["j1"])
    assert c.get(reverse("bulk_upload", args=["assessee"])).status_code == 403


def test_other_master_templates_and_holiday_dates(base, people):
    spec = MASTERS["holiday"]
    rows, err = bulk.parse(spec, xlsx([("25-12-2026", "Christmas"), ("31/02/2026", "Bad")], header=("Date", "Name")))
    assert err is None and [r["status"] for r in rows] == ["VALID", "ERROR"]
    for key, s in MASTERS.items():
        if s.bulk:
            assert bulk.template_workbook(s)


def test_assessee_primary_group_membership(base):
    a = base["a1"]
    a.primary_group = base["g2"]
    a.save()
    links = {(m.group.code, m.is_primary) for m in a.assesseegroup_set.select_related("group")}
    assert ("G2", True) in links and ("G1", False) in links


FULL_HEADER = ("Group", "Name", "Father Name", "PAN", "Status", "Computax Code", "Business Name", "Email", "Email 2",
               "Mobile", "AO Code", "Residential Status", "TAN", "GSTIN", "CIN", "Partnership Firm(s)",
               "Partners / Directors")


def test_extra_assessee_details_import(base, people):
    rows, err = bulk.parse(SPEC, xlsx([
        ("G1", "Synthetic Trader", "Synthetic Father", "GGGPG1234G", "Individual", "01IT99", "Synthetic Stores",
         "trader@example.invalid", "not-an-email", 9876543210, "AO/SYN/1", "Resident", "ABCD12345E",
         "18GGGPG1234G1Z5", "BADCIN", "Synthetic & Co", ""),
    ], header=FULL_HEADER))
    assert err is None
    r = rows[0]
    assert r["status"] == "WARN"  # bad email and bad CIN are dropped with notes, row still imported
    assert any("CIN" in m for m in r["messages"]) and any("email" in m for m in r["messages"])
    up = BulkUpload.objects.create(master="assessee", file_name="t.xlsx", uploaded_by=people["p1"], rows=rows)
    with acting_as(people["p1"]):
        assert bulk.commit(SPEC, up) == 1
    a = Assessee.objects.get(pan="GGGPG1234G")
    assert (a.computax_code, a.mobile, a.residential_status, a.tan, a.cin) == ("01IT99", "9876543210", "RESIDENT",
                                                                               "ABCD12345E", "")
    assert a.gstin == "18GGGPG1234G1Z5" and a.firm_names == "Synthetic & Co"
    assert list(a.emails.values_list("email", flat=True)) == ["trader@example.invalid"]
    assert a.aliases.get().kind == "BUSINESS"


def test_old_five_column_file_still_works(base):
    rows, err = bulk.parse(SPEC, xlsx([("G1", "Five Col", "", "HHHPH1234H", "Individual")]))
    assert err is None and rows[0]["status"] == "VALID"
