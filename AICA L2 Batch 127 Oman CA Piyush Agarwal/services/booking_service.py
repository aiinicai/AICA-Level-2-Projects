"""Validation, duplicate checks, saving and reading of bookings.

All SQL is parameterised. A booking and all of its booking_dos rows are saved
in one transaction, so a failure leaves nothing half saved. Emails are
generated after the booking is committed, one per DO.
"""

import re
from datetime import date, datetime

import config
from services import do_lookup, email_service, route_service
from services.formatting import booking_ref, parse_booking_ref

TRUCK_PATTERN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9 -]*[A-Za-z0-9])?$")
PHONE_PATTERN = re.compile(r"^\+?\d{8,15}$")

TRANSPORT_FIELDS = [
    "transporter_name",
    "truck_number",
    "trailer_number",
    "driver_name",
    "driver_phone",
    "driver_licence",
    "expected_arrival",
]


class BookingError(Exception):
    """Raised when a booking cannot be saved. .errors maps field -> message."""

    def __init__(self, errors):
        super().__init__("; ".join(errors.values()))
        self.errors = errors


# --------------------------------------------------------------------------
# DO checks
# --------------------------------------------------------------------------

def find_booking_for_do(conn, do_number):
    """Booking id that already carries this DO, or None."""
    row = conn.execute(
        "SELECT booking_id FROM booking_dos WHERE do_number = ?",
        (do_lookup.normalise_do_number(do_number),),
    ).fetchone()
    return row["booking_id"] if row else None


def check_do(conn, do_number, already_added=()):
    """Check one DO before it is added to a booking.

    Returns (do_record, error_message). Exactly one of them is None.
    """
    number = do_lookup.normalise_do_number(do_number)
    if not number:
        return None, "Enter a DO number."
    if number in {do_lookup.normalise_do_number(n) for n in already_added}:
        return None, f"DO {number} is already added to this booking."
    record = do_lookup.get_delivery_order(conn, number)
    if record is None:
        return None, f"DO number {number} not found."
    existing = find_booking_for_do(conn, number)
    if existing is not None:
        return None, (
            f"DO {number} is already on booking {booking_ref(existing)}. "
            "One DO can belong to only one booking."
        )
    return record, None


def route_warning(dos):
    """Warning text when the DOs are on more than one corridor, else None."""
    if route_service.is_mixed_route(dos):
        corridors = ", ".join(route_service.corridors_of(dos))
        return (
            f"These DOs are not on the same route (corridors: {corridors}). "
            "You can still save the booking if this is intended."
        )
    return None


# --------------------------------------------------------------------------
# Field validation
# --------------------------------------------------------------------------

def _clean(value):
    return (value or "").strip()


def validate_transport(form, today=None):
    """Validate the shared transport fields.

    Returns (cleaned_dict, errors_dict). errors_dict is empty when valid.
    """
    today = today or date.today()
    data = {field: _clean(form.get(field)) for field in TRANSPORT_FIELDS}
    errors = {}

    if not data["transporter_name"]:
        errors["transporter_name"] = "Transporter name is required."

    truck = data["truck_number"]
    if not truck:
        errors["truck_number"] = "Truck number is required."
    elif not (3 <= len(truck) <= 15) or not TRUCK_PATTERN.match(truck):
        errors["truck_number"] = (
            "Truck number must be 3 to 15 characters: letters and digits, "
            "with optional hyphens or spaces."
        )

    if not data["driver_name"]:
        errors["driver_name"] = "Driver name is required."

    phone = data["driver_phone"]
    if not phone:
        errors["driver_phone"] = "Driver phone is required."
    elif not PHONE_PATTERN.match(phone):
        errors["driver_phone"] = (
            "Driver phone must be 8 to 15 digits, with an optional leading +. "
            "No letters or spaces."
        )

    if not data["driver_licence"]:
        errors["driver_licence"] = "Driver licence number is required."

    arrival = data["expected_arrival"]
    if not arrival:
        errors["expected_arrival"] = "Expected arrival date is required."
    else:
        try:
            arrival_date = datetime.strptime(arrival, "%Y-%m-%d").date()
        except ValueError:
            errors["expected_arrival"] = "Enter the date as YYYY-MM-DD."
        else:
            if arrival_date < today:
                errors["expected_arrival"] = "Expected arrival cannot be earlier than today."

    return data, errors


def validate_booking(conn, pickup_location, do_numbers, form, today=None):
    """Validate a full booking. Returns (dos, transport, errors)."""
    errors = {}
    if not pickup_location:
        errors["pickup_location"] = "Choose a pickup warehouse."
    elif config.get_warehouse(pickup_location) is None:
        errors["pickup_location"] = "Pickup warehouse must be one of: " + ", ".join(
            config.WAREHOUSE_NAMES
        ) + "."

    dos = []
    do_errors = []
    if not do_numbers:
        do_errors.append("Add at least one DO.")
    added = []
    for number in do_numbers:
        record, error = check_do(conn, number, already_added=added)
        if error:
            do_errors.append(error)
        else:
            dos.append(record)
        added.append(number)
    if do_errors:
        errors["dos"] = " ".join(do_errors)

    transport, transport_errors = validate_transport(form, today)
    errors.update(transport_errors)
    return dos, transport, errors


# --------------------------------------------------------------------------
# Saving
# --------------------------------------------------------------------------

def _insert_booking(conn, booking_id, pickup_location, transport, created_at, do_numbers):
    """Insert a booking and its DO links in one transaction. Returns booking_id."""
    with conn:  # commits on success, rolls back on any exception
        cursor = conn.execute(
            """INSERT INTO bookings (booking_id, pickup_location, transporter_name,
                   truck_number, trailer_number, driver_name, driver_phone,
                   driver_licence, expected_arrival, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                booking_id,
                pickup_location,
                transport["transporter_name"],
                transport["truck_number"],
                transport["trailer_number"] or None,
                transport["driver_name"],
                transport["driver_phone"],
                transport["driver_licence"],
                transport["expected_arrival"],
                created_at,
            ),
        )
        new_id = cursor.lastrowid if booking_id is None else booking_id
        conn.executemany(
            "INSERT INTO booking_dos (booking_id, do_number, email_status) VALUES (?, ?, ?)",
            [(new_id, n, email_service.STATUS_PENDING) for n in do_numbers],
        )
    return new_id


def create_booking(conn, pickup_location, do_numbers, form, outbox_dir, today=None,
                   email_mode="preview"):
    """Validate and save a booking, then create one email per DO.

    Returns a dict: booking_id, booking_ref, warning, email_statuses.
    Raises BookingError with field messages if validation fails.
    """
    dos, transport, errors = validate_booking(conn, pickup_location, do_numbers, form, today)
    if errors:
        raise BookingError(errors)

    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        booking_id = _insert_booking(
            conn, None, pickup_location, transport, created_at,
            [d["do_number"] for d in dos],
        )
    except Exception as exc:  # e.g. a DO booked by someone else a moment ago
        if "UNIQUE" in str(exc).upper():
            raise BookingError({"dos": "One of these DOs was just booked by another user. "
                                       "Refresh and try again."}) from exc
        raise

    booking = get_booking(conn, booking_id)
    statuses = email_service.send_booking_emails(conn, booking, outbox_dir, email_mode)
    return {
        "booking_id": booking_id,
        "booking_ref": booking_ref(booking_id),
        "warning": route_warning(dos),
        "email_statuses": statuses,
    }


def import_existing_bookings(conn, rows, outbox_dir):
    """Load mock_existing_bookings.csv rows (one row per DO) at first start.

    The booking reference, dates and created_at come from the file, so the
    expected-arrival-not-in-the-past rule is not applied to this history.
    DO existence and the one-booking-per-DO rule still are.
    """
    grouped = {}
    for row in rows:
        grouped.setdefault(row["booking_ref"], []).append(row)

    for ref, group in grouped.items():
        first = group[0]
        booking_id = parse_booking_ref(ref)
        do_numbers = [do_lookup.normalise_do_number(r["do_number"]) for r in group]
        for number in do_numbers:
            record, error = check_do(conn, number)
            if error:
                raise ValueError(f"mock_existing_bookings.csv, {ref}: {error}")
        transport = {field: _clean(first.get(field)) for field in TRANSPORT_FIELDS}
        _insert_booking(conn, booking_id, first["pickup_location"], transport,
                        first["created_at"], do_numbers)
        email_service.send_booking_emails(conn, get_booking(conn, booking_id), outbox_dir)


def retry_failed_emails(conn, booking_id, outbox_dir, email_mode="preview"):
    """Re-create the email for every DO on the booking whose status is Failed."""
    booking = get_booking(conn, booking_id)
    if booking is None:
        return {}
    failed = [d["do_number"] for d in booking["dos"]
              if d["email_status"] == email_service.STATUS_FAILED]
    if not failed:
        return {}
    return email_service.send_booking_emails(conn, booking, outbox_dir, email_mode,
                                             only_do_numbers=failed)


# --------------------------------------------------------------------------
# Reading
# --------------------------------------------------------------------------

def get_booking(conn, booking_id):
    """Return a booking dict with its DOs, email status per DO and route link."""
    row = conn.execute("SELECT * FROM bookings WHERE booking_id = ?", (booking_id,)).fetchone()
    if row is None:
        return None
    booking = dict(row)
    booking["booking_ref"] = booking_ref(booking_id)
    links = conn.execute(
        "SELECT do_number, email_status, email_file FROM booking_dos "
        "WHERE booking_id = ? ORDER BY id",
        (booking_id,),
    ).fetchall()
    dos = []
    for link in links:
        record = do_lookup.get_delivery_order(conn, link["do_number"]) or {
            "do_number": link["do_number"]
        }
        record["email_status"] = link["email_status"]
        record["email_file"] = link["email_file"]
        dos.append(record)
    booking["dos"] = dos
    booking["route_url"] = route_service.build_route_url(conn, booking["pickup_location"], dos)
    return booking


def list_bookings(conn, search=None):
    """All bookings, newest first, optionally filtered by customer or salesperson.

    The filter is a case-insensitive "contains" match on any DO's customer
    name or salesperson name.
    """
    sql = "SELECT b.booking_id FROM bookings b"
    params = []
    term = _clean(search)
    if term:
        sql += """
            WHERE b.booking_id IN (
                SELECT bd.booking_id FROM booking_dos bd
                JOIN delivery_orders d ON d.do_number = bd.do_number
                WHERE d.customer_name LIKE ? ESCAPE '\\'
                   OR d.salesperson_name LIKE ? ESCAPE '\\')
        """
        escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{escaped}%"
        params = [like, like]
    sql += " ORDER BY b.created_at DESC, b.booking_id DESC"
    return [get_booking(conn, r["booking_id"]) for r in conn.execute(sql, params).fetchall()]
