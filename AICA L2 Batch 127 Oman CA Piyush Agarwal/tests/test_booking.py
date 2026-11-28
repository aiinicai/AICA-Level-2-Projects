"""Automated tests for Truck Booking Notifier (stage 1).

Every test runs on a temporary SQLite database and outbox folder (see
conftest.py), with the three mock CSV files loaded as on a first start.
Existing mock bookings: TB-0001 = DO-2026-0006 + DO-2026-0014 (Muscat),
TB-0002 = DO-2026-0019 (Sohar).
"""

import os
import time
from datetime import date, timedelta
from urllib.parse import unquote

import pytest

from services import booking_service, email_service, route_service
from services.booking_service import BookingError


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def read_email(outbox, booking_id, do_number):
    path = os.path.join(outbox, email_service.email_filename(booking_id, do_number))
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def book(conn, outbox, transport, do_numbers, warehouse="Sohar Warehouse"):
    return booking_service.create_booking(conn, warehouse, do_numbers, transport, outbox)


# ---------------------------------------------------------------------------
# Mock data and first start
# ---------------------------------------------------------------------------

def test_mock_data_loaded_on_first_start(conn, outbox):
    assert count(conn, "delivery_orders") == 50
    assert count(conn, "city_corridors") == 10
    assert count(conn, "bookings") == 2
    assert count(conn, "booking_dos") == 3
    # Preview emails for the existing bookings are generated at load time.
    for booking_id, number in [(1, "DO-2026-0006"), (1, "DO-2026-0014"), (2, "DO-2026-0019")]:
        assert os.path.exists(os.path.join(outbox, email_service.email_filename(booking_id, number)))


def test_restart_does_not_duplicate_mock_data(app, conn):
    from app import create_app

    create_app({"DATABASE_PATH": app.config["DATABASE_PATH"],
                "OUTBOX_PATH": app.config["OUTBOX_PATH"]})
    assert count(conn, "delivery_orders") == 50
    assert count(conn, "bookings") == 2


def test_mock_emails_use_example_domain_only(conn):
    emails = [r[0] for r in conn.execute("SELECT salesperson_email FROM delivery_orders")]
    assert emails and all(e.endswith("@example.com") for e in emails)


def test_mock_do_file_meets_design_rules(conn):
    rows = [dict(r) for r in conn.execute("SELECT * FROM delivery_orders ORDER BY do_number")]
    assert [r["do_number"] for r in rows] == [f"DO-2026-{i:04d}" for i in range(1, 51)]
    assert [r["invoice_number"] for r in rows] == [f"INV-26-{1100 + i}" for i in range(1, 51)]
    assert all("2026-11-20" <= r["invoice_date"] <= "2026-11-25" for r in rows)
    per_person = {}
    for r in rows:
        per_person[r["salesperson_name"]] = per_person.get(r["salesperson_name"], 0) + 1
    assert sorted(per_person) == [f"Salesperson {x}" for x in "ABCD"]
    assert min(per_person.values()) >= 4
    cities = {r[0] for r in conn.execute("SELECT city FROM city_corridors")}
    assert all(r["customer_city"] in cities for r in rows)  # every DO has a corridor
    assert len({r["customer_name"] for r in rows}) == 50


def test_reset_demo_data_restores_clean_start(app, conn, outbox, transport):
    from app import create_app
    import config
    import database

    # By default the demo database and preview emails live outside the project
    # folder, so the folder can be uploaded to GitHub as it is.
    project = os.path.normcase(os.path.abspath(config.BASE_DIR)) + os.sep
    for path in (config.Config.DATABASE_PATH, config.Config.OUTBOX_PATH):
        assert not os.path.normcase(os.path.abspath(path)).startswith(project), path

    book(conn, outbox, transport, ["DO-2026-0001"])
    conn.close()
    sample_dir = os.path.join(outbox, "sample")
    os.makedirs(sample_dir)
    open(os.path.join(sample_dir, "keep.html"), "w").close()

    database.reset_demo_data(app.config["DATABASE_PATH"], outbox)
    assert not os.path.exists(app.config["DATABASE_PATH"])
    assert [f for f in os.listdir(outbox) if f.endswith(".html")] == []
    assert os.path.exists(os.path.join(sample_dir, "keep.html"))  # sample kept

    create_app({"DATABASE_PATH": app.config["DATABASE_PATH"], "OUTBOX_PATH": outbox})
    fresh = database.get_connection(app.config["DATABASE_PATH"])
    try:
        assert count(fresh, "delivery_orders") == 50
        assert [r[0] for r in fresh.execute("SELECT booking_id FROM bookings ORDER BY 1")] == [1, 2]
        assert booking_service.find_booking_for_do(fresh, "DO-2026-0001") is None
    finally:
        fresh.close()


# ---------------------------------------------------------------------------
# Valid bookings and emails
# ---------------------------------------------------------------------------

def test_valid_single_do_booking_creates_record_and_one_email(conn, outbox, transport):
    result = book(conn, outbox, transport, ["DO-2026-0001"])
    assert result["booking_ref"] == "TB-0003"  # TB-0001 and TB-0002 come from mock data
    assert result["warning"] is None
    assert count(conn, "bookings") == 3
    row = conn.execute("SELECT * FROM booking_dos WHERE do_number = 'DO-2026-0001'").fetchone()
    assert row["booking_id"] == result["booking_id"]
    assert row["email_status"] == "Preview"
    files = [f for f in os.listdir(outbox) if f.startswith("TB-0003_")]
    assert files == ["TB-0003_DO-2026-0001.html"]
    html = read_email(outbox, result["booking_id"], "DO-2026-0001")
    assert "To:</td><td>sales.a@example.com" in html
    assert "Truck Booked for DO DO-2026-0001 | Gulf Infra Contracting LLC | Expected" in html
    assert "Dear Salesperson A," in html
    assert "also carrying" not in html  # no other DOs on this trailer


def test_three_dos_three_salespeople_create_three_emails(conn, outbox, transport):
    dos = ["DO-2026-0001", "DO-2026-0013", "DO-2026-0016"]  # A, B, D - all Sohar
    result = book(conn, outbox, transport, dos)
    booking_id = result["booking_id"]
    assert count(conn, "bookings") == 3
    rows = conn.execute("SELECT do_number FROM booking_dos WHERE booking_id = ?",
                        (booking_id,)).fetchall()
    assert sorted(r[0] for r in rows) == sorted(dos)
    expected_to = {"DO-2026-0001": "sales.a@example.com",
                   "DO-2026-0013": "sales.b@example.com",
                   "DO-2026-0016": "sales.d@example.com"}
    for number, address in expected_to.items():
        html = read_email(outbox, booking_id, number)
        assert f"To:</td><td>{address}" in html
        for other_address in set(expected_to.values()) - {address}:
            assert other_address not in html


def test_two_dos_same_salesperson_create_two_separate_emails(conn, outbox, transport):
    result = book(conn, outbox, transport, ["DO-2026-0001", "DO-2026-0004"])  # both A
    first = read_email(outbox, result["booking_id"], "DO-2026-0001")
    second = read_email(outbox, result["booking_id"], "DO-2026-0004")
    assert "sales.a@example.com" in first and "sales.a@example.com" in second
    assert "Gulf Infra Contracting LLC" in first and "Horizon Utilities Co" not in first
    assert "Horizon Utilities Co" in second and "Gulf Infra Contracting LLC" not in second


def test_email_lists_other_do_numbers_but_no_other_details(conn, outbox, transport):
    dos = ["DO-2026-0001", "DO-2026-0013", "DO-2026-0016"]
    result = book(conn, outbox, transport, dos)
    html = read_email(outbox, result["booking_id"], "DO-2026-0001")
    assert "DO-2026-0013" in html and "DO-2026-0016" in html
    for leaked in ["Northern Industrial Park Services", "Harbour Side Engineering",
                   "Salesperson B", "Salesperson D", "INV-26-1113", "INV-26-1116",
                   "sales.b@example.com", "sales.d@example.com"]:
        assert leaked not in html


def test_email_contains_required_details_and_neutral_wording(conn, outbox, transport):
    result = book(conn, outbox, transport, ["DO-2026-0007"])
    html = read_email(outbox, result["booking_id"], "DO-2026-0007")
    for text in ["DO-2026-0007", "INV-26-1107", "Batinah Farms Irrigation, Barka",
                 "HDPE PE100 Pipe 110mm SDR11, 1800 Metres", "Sohar Warehouse",
                 "Test Haulage", "ABC 1234 / TR-55", "Test Driver, +96891234567",
                 "LIC-777", result["booking_ref"], "View Route",
                 "may move with loading and road conditions", "Logistics Team"]:
        assert text in html, text


# ---------------------------------------------------------------------------
# DO rules
# ---------------------------------------------------------------------------

def test_unknown_do_rejected(conn, outbox, transport):
    record, error = booking_service.check_do(conn, "DO-9999-0000")
    assert record is None and "not found" in error
    with pytest.raises(BookingError) as exc:
        book(conn, outbox, transport, ["DO-9999-0000"])
    assert "not found" in exc.value.errors["dos"]
    assert count(conn, "bookings") == 2


def test_duplicate_do_rejected_with_existing_reference(conn, outbox, transport):
    result = book(conn, outbox, transport, ["DO-2026-0001"])
    record, error = booking_service.check_do(conn, "DO-2026-0001")
    assert record is None and result["booking_ref"] in error
    with pytest.raises(BookingError) as exc:
        book(conn, outbox, transport, ["DO-2026-0001"])
    assert result["booking_ref"] in exc.value.errors["dos"]
    assert count(conn, "bookings") == 3


def test_do_from_existing_bookings_file_rejected(conn, outbox, transport):
    record, error = booking_service.check_do(conn, "DO-2026-0019")
    assert record is None and "TB-0002" in error
    with pytest.raises(BookingError) as exc:
        book(conn, outbox, transport, ["DO-2026-0006"], warehouse="Muscat Warehouse")
    assert "TB-0001" in exc.value.errors["dos"]


def test_same_do_twice_in_one_booking_rejected(conn, outbox, transport):
    record, error = booking_service.check_do(conn, "DO-2026-0001", ["DO-2026-0001"])
    assert record is None and "already added" in error
    with pytest.raises(BookingError) as exc:
        book(conn, outbox, transport, ["DO-2026-0001", "DO-2026-0001"])
    assert "already added" in exc.value.errors["dos"]
    assert count(conn, "bookings") == 2


def test_failed_booking_saves_nothing(conn, outbox, transport):
    """A valid DO next to an invalid one must not be saved on its own."""
    with pytest.raises(BookingError):
        book(conn, outbox, transport, ["DO-2026-0001", "DO-2026-0019"])
    assert count(conn, "bookings") == 2
    assert count(conn, "booking_dos") == 3


def test_missing_pickup_warehouse_rejected(conn, outbox, transport):
    with pytest.raises(BookingError) as exc:
        book(conn, outbox, transport, ["DO-2026-0001"], warehouse="")
    assert "pickup_location" in exc.value.errors


def test_unknown_pickup_warehouse_rejected(conn, outbox, transport):
    with pytest.raises(BookingError) as exc:
        book(conn, outbox, transport, ["DO-2026-0001"], warehouse="Some Other Site")
    assert "pickup_location" in exc.value.errors


def test_no_dos_rejected(conn, outbox, transport):
    with pytest.raises(BookingError) as exc:
        book(conn, outbox, transport, [])
    assert "at least one DO" in exc.value.errors["dos"]


def test_mixed_corridors_warn_but_save(conn, outbox, transport):
    result = book(conn, outbox, transport, ["DO-2026-0001", "DO-2026-0002"])  # North + South
    assert result["warning"] and "not on the same route" in result["warning"]
    assert count(conn, "booking_dos") == 5


def test_same_corridor_different_cities_no_warning(conn, outbox, transport):
    result = book(conn, outbox, transport, ["DO-2026-0001", "DO-2026-0004"])  # Sohar + Dubai
    assert result["warning"] is None


# ---------------------------------------------------------------------------
# Suggestions and route link
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("warehouse, corridor, open_count, first_three", [
    ("Sohar Warehouse", "North", 18, ["DO-2026-0001", "DO-2026-0013", "DO-2026-0016"]),
    ("Muscat Warehouse", "Central", 15, ["DO-2026-0033", "DO-2026-0037", "DO-2026-0041"]),
    ("Salalah Warehouse", "South", 14, ["DO-2026-0002", "DO-2026-0009", "DO-2026-0015"]),
])
def test_suggestions_open_same_corridor_nearest_first(conn, warehouse, corridor, open_count,
                                                      first_three):
    suggestions = route_service.get_suggested_dos(conn, warehouse)
    numbers = [d["do_number"] for d in suggestions]
    assert numbers[:3] == first_three
    assert len(suggestions) == open_count
    assert all(d["corridor"] == corridor for d in suggestions)
    # Nearest first, ties broken by DO number.
    keys = [(d["distance_km"], d["do_number"]) for d in suggestions]
    assert keys == sorted(keys)
    # Exactly the open DOs of that corridor, computed independently.
    expected = {r[0] for r in conn.execute(
        "SELECT d.do_number FROM delivery_orders d JOIN city_corridors c ON c.city = d.customer_city "
        "WHERE c.corridor = ? AND d.do_number NOT IN (SELECT do_number FROM booking_dos)",
        (corridor,))}
    assert set(numbers) == expected


def test_suggestions_exclude_booked_dos(conn, outbox, transport):
    booked_mock = {"DO-2026-0006", "DO-2026-0014", "DO-2026-0019"}
    for wh in ["Sohar Warehouse", "Muscat Warehouse", "Salalah Warehouse"]:
        numbers = {d["do_number"] for d in route_service.get_suggested_dos(conn, wh)}
        assert not numbers & booked_mock
    book(conn, outbox, transport, ["DO-2026-0001"])
    numbers = {d["do_number"] for d in route_service.get_suggested_dos(conn, "Sohar Warehouse")}
    assert "DO-2026-0001" not in numbers


def test_route_link_home_city_then_cities_by_distance(conn):
    dos = [booking_service.check_do(conn, n)[0]
           for n in ["DO-2026-0004", "DO-2026-0007", "DO-2026-0001", "DO-2026-0013"]]
    url = route_service.build_route_url(conn, "Sohar Warehouse", dos)
    assert url.startswith("https://www.google.com/maps/dir/")
    places = [unquote(p) for p in url[len("https://www.google.com/maps/dir/"):].split("/")]
    # Origin is the home city, then each distinct delivery city nearest first.
    assert places == ["Sohar, Oman", "Sohar, Oman", "Barka, Oman", "Dubai, UAE"]
    assert "key=" not in url and " " not in url


def test_route_link_on_saved_booking(conn, outbox, transport):
    result = book(conn, outbox, transport, ["DO-2026-0010", "DO-2026-0007"])
    booking = booking_service.get_booking(conn, result["booking_id"])
    places = [unquote(p) for p in booking["route_url"].split("/maps/dir/")[1].split("/")]
    assert places == ["Sohar, Oman", "Barka, Oman", "Abu Dhabi, UAE"]


# ---------------------------------------------------------------------------
# Transport field validation
# ---------------------------------------------------------------------------

def test_past_arrival_date_rejected(transport):
    transport["expected_arrival"] = (date.today() - timedelta(days=1)).isoformat()
    _, errors = booking_service.validate_transport(transport)
    assert "expected_arrival" in errors


def test_today_arrival_date_accepted(transport):
    transport["expected_arrival"] = date.today().isoformat()
    _, errors = booking_service.validate_transport(transport)
    assert errors == {}


def test_phone_with_letters_rejected(transport):
    transport["driver_phone"] = "9123ABCD45"
    _, errors = booking_service.validate_transport(transport)
    assert "driver_phone" in errors


@pytest.mark.parametrize("phone, ok", [
    ("+96891234567", True), ("91234567", True), ("123456789012345", True),
    ("1234567", False), ("1234567890123456", False), ("++96891234567", False),
    ("+968 9123 4567", False),
])
def test_phone_rules(transport, phone, ok):
    transport["driver_phone"] = phone
    _, errors = booking_service.validate_transport(transport)
    assert ("driver_phone" not in errors) is ok


def test_blank_truck_number_rejected(conn, outbox, transport):
    transport["truck_number"] = "  "
    with pytest.raises(BookingError) as exc:
        book(conn, outbox, transport, ["DO-2026-0001"])
    assert "truck_number" in exc.value.errors


@pytest.mark.parametrize("truck, ok", [
    ("ABC", True), ("MCT 4521", True), ("SHR-7788", True), ("A1B2C3D4E5F6G7H", True),
    ("AB", False), ("A1B2C3D4E5F6G7H8", False), ("ABC#12", False), ("-ABC1", False),
])
def test_truck_number_rules(transport, truck, ok):
    transport["truck_number"] = truck
    _, errors = booking_service.validate_transport(transport)
    assert ("truck_number" not in errors) is ok


@pytest.mark.parametrize("field", ["transporter_name", "driver_name", "driver_licence"])
def test_other_required_fields(transport, field):
    transport[field] = ""
    _, errors = booking_service.validate_transport(transport)
    assert field in errors


def test_blank_trailer_number_accepted_and_shown_as_dash(conn, outbox, transport):
    transport["trailer_number"] = ""
    result = book(conn, outbox, transport, ["DO-2026-0001"])
    html = read_email(outbox, result["booking_id"], "DO-2026-0001")
    assert "ABC 1234 / -" in html


# ---------------------------------------------------------------------------
# History
# ---------------------------------------------------------------------------

def test_history_lists_bookings_newest_first(conn, outbox, transport):
    first = book(conn, outbox, transport, ["DO-2026-0001"])
    time.sleep(1.1)  # created_at has one-second resolution
    second = book(conn, outbox, transport, ["DO-2026-0002"], warehouse="Salalah Warehouse")
    refs = [b["booking_ref"] for b in booking_service.list_bookings(conn)]
    assert refs == [second["booking_ref"], first["booking_ref"], "TB-0002", "TB-0001"]
    assert all(d["email_status"] == "Preview"
               for b in booking_service.list_bookings(conn) for d in b["dos"])


def test_booking_date_shown_in_history_confirmation_and_email(client, conn, outbox):
    history = client.get("/history").data.decode()
    assert "Booked on" in history
    assert "26 Nov 2026" in history and "27 Nov 2026" in history  # TB-0001, TB-0002 dates
    assert "Booking date" in client.get("/booking/1").data.decode()
    html = read_email(outbox, 1, "DO-2026-0006")
    assert "Booking date" in html and "26 Nov 2026" in html


def test_history_filter_by_customer_or_salesperson(conn):
    assert [b["booking_ref"] for b in booking_service.list_bookings(conn, "creekside")] == ["TB-0002"]
    assert [b["booking_ref"] for b in booking_service.list_bookings(conn, "Salesperson B")] == ["TB-0001"]
    assert booking_service.list_bookings(conn, "nobody at all") == []
    assert booking_service.list_bookings(conn, "%") == []  # wildcards are treated literally


def test_retry_failed_email(conn, outbox, transport):
    result = book(conn, outbox, transport, ["DO-2026-0001"])
    conn.execute("UPDATE booking_dos SET email_status = 'Failed', email_file = NULL "
                 "WHERE do_number = 'DO-2026-0001'")
    conn.commit()
    statuses = booking_service.retry_failed_emails(conn, result["booking_id"], outbox)
    assert statuses == {"DO-2026-0001": "Preview"}


# ---------------------------------------------------------------------------
# Web pages
# ---------------------------------------------------------------------------

def test_pages_redirect_home_when_not_logged_in(app):
    anonymous = app.test_client()
    for path in ["/booking", "/history", "/booking/1", "/outbox/TB-0001_DO-2026-0006.html"]:
        response = anonymous.get(path)
        assert response.status_code == 302 and response.headers["Location"].endswith("/")


def test_full_booking_flow_through_pages(client, conn, transport):
    page = client.get("/booking")
    assert b"Submit Booking" in page.data and b"disabled" in page.data

    client.post("/booking", data={"pickup_location": "Sohar Warehouse", "action": "refresh"})
    page = client.get("/booking").data.decode()
    assert "North corridor" in page and "DO-2026-0013" in page
    assert "DO-2026-0019" not in page  # already on TB-0002

    for number in ["DO-2026-0001", "DO-2026-0013"]:
        client.post("/booking", data={"pickup_location": "Sohar Warehouse", "add_do": number})
    client.post("/booking", data={"pickup_location": "Sohar Warehouse",
                                  "manual_do": "do-2026-0016", "action": "add_manual"})
    page = client.get("/booking").data.decode()
    assert "DOs on this trailer (3)" in page and "View Route" in page

    # Duplicate and unknown DOs show errors and are not added.
    client.post("/booking", data={"pickup_location": "Sohar Warehouse",
                                  "manual_do": "DO-2026-0019", "action": "add_manual"})
    page = client.get("/booking").data.decode()
    assert "already on booking TB-0002" in page and "DOs on this trailer (3)" in page
    client.post("/booking", data={"pickup_location": "Sohar Warehouse",
                                  "manual_do": "DO-0000-0000", "action": "add_manual"})
    assert "not found" in client.get("/booking").data.decode()

    response = client.post("/booking", data={"pickup_location": "Sohar Warehouse",
                                              "action": "submit", **transport})
    assert response.status_code == 302 and "/booking/3" in response.headers["Location"]
    page = client.get(response.headers["Location"]).data.decode()
    assert "TB-0003" in page and page.count("Open preview") == 3
    email = client.get("/outbox/TB-0003_DO-2026-0013.html")
    assert email.status_code == 200 and b"sales.b@example.com" in email.data

    history = client.get("/history").data.decode()
    assert history.index("TB-0003") < history.index("TB-0002") < history.index("TB-0001")


def test_submit_errors_shown_next_to_fields(client):
    client.post("/booking", data={"pickup_location": "Sohar Warehouse", "add_do": "DO-2026-0001"})
    client.post("/booking", data={"pickup_location": "Sohar Warehouse", "action": "submit",
                                  "transporter_name": "", "truck_number": "", "driver_phone": "abc"})
    page = client.get("/booking").data.decode()
    assert "Truck number is required." in page
    assert "Driver phone must be 8 to 15 digits" in page
    assert "Transporter name is required." in page


def test_mixed_corridor_warning_on_page(client):
    for number in ["DO-2026-0001", "DO-2026-0002"]:
        client.post("/booking", data={"pickup_location": "Sohar Warehouse", "add_do": number})
    assert "not on the same route" in client.get("/booking").data.decode()


def test_user_input_is_escaped(client):
    client.post("/booking", data={"pickup_location": "Sohar Warehouse",
                                  "manual_do": "<script>alert(1)</script>", "action": "add_manual"})
    page = client.get("/booking").data.decode()
    assert "<script>alert(1)</script>" not in page
    assert "&lt;SCRIPT&gt;" in page or "&lt;script&gt;" in page


def test_outbox_rejects_unsafe_file_names(client):
    assert client.get("/outbox/../config.py").status_code == 404
    assert client.get("/outbox/notes.txt").status_code == 404
