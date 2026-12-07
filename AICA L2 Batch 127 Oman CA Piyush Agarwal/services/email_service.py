"""Email creation and delivery (preview mode only in stage 1).

One email is built per DO and goes only to that DO's salesperson. The email
shows that DO's own details. Other DOs sharing the trailer are listed by DO
number only, never with their customer, salesperson or other details.

In preview mode the email is saved as an HTML file in the outbox folder and
no message leaves the machine. STAGE 2 NOTE: a real SMTP sender can be added
inside deliver() behind the same signature, selected by config EMAIL_MODE.
"""

import os

from jinja2 import Environment, FileSystemLoader, select_autoescape

from services.formatting import booking_ref, dash_if_blank, display_date

TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")

_env = Environment(
    loader=FileSystemLoader(TEMPLATE_DIR),
    autoescape=select_autoescape(["html"]),
)
_env.filters["display_date"] = display_date
_env.filters["dash"] = dash_if_blank

STATUS_PREVIEW = "Preview"
STATUS_FAILED = "Failed"
STATUS_PENDING = "Pending"


def email_filename(booking_id, do_number):
    """Outbox file name, for example 'TB-0001_DO-2026-0006.html'."""
    return f"{booking_ref(booking_id)}_{do_number}.html"


def build_subject(do_record, booking):
    return (
        f"Truck Booked for DO {do_record['do_number']} | "
        f"{do_record['customer_name']} | Expected {display_date(booking['expected_arrival'])}"
    )


def build_email(booking, do_record, other_do_numbers, route_url):
    """Return a dict with to, subject and html for one DO.

    booking: dict with the shared transport fields and booking_id.
    do_record: dict of this DO (see services.do_lookup).
    other_do_numbers: DO numbers of the other DOs on the same trailer.
    route_url: the View Route link, or None.
    """
    subject = build_subject(do_record, booking)
    html = _env.get_template("email/booking_email.html").render(
        subject=subject,
        to=do_record["salesperson_email"],
        booking=booking,
        ref=booking_ref(booking["booking_id"]),
        do=do_record,
        other_do_numbers=list(other_do_numbers),
        route_url=route_url,
    )
    return {"to": do_record["salesperson_email"], "subject": subject, "html": html}


def deliver(message, outbox_dir, filename, mode="preview"):
    """Deliver one email and return its status.

    Stage 1 implements "preview" only: the HTML is written to outbox_dir.
    Stage 2 can add an "smtp" branch here without changing any caller.
    """
    if mode != "preview":
        raise NotImplementedError("Only preview mode is available in stage 1.")
    os.makedirs(outbox_dir, exist_ok=True)
    with open(os.path.join(outbox_dir, filename), "w", encoding="utf-8") as handle:
        handle.write(message["html"])
    return STATUS_PREVIEW


def send_booking_emails(conn, booking, outbox_dir, mode="preview", only_do_numbers=None):
    """Create one email per DO on the booking and record the status of each.

    booking must include 'dos' (list of DO dicts) and 'route_url'.
    only_do_numbers limits the run to some DOs, used to retry failed emails.
    A failure on one DO is recorded as Failed and does not stop the others.
    Returns a dict of do_number -> status.
    """
    statuses = {}
    all_numbers = [d["do_number"] for d in booking["dos"]]
    for do_record in booking["dos"]:
        number = do_record["do_number"]
        if only_do_numbers is not None and number not in only_do_numbers:
            continue
        others = [n for n in all_numbers if n != number]
        filename = email_filename(booking["booking_id"], number)
        try:
            message = build_email(booking, do_record, others, booking.get("route_url"))
            status = deliver(message, outbox_dir, filename, mode)
        except Exception:  # noqa: BLE001 - record any failure against the DO
            status, filename = STATUS_FAILED, None
        conn.execute(
            "UPDATE booking_dos SET email_status = ?, email_file = ? "
            "WHERE booking_id = ? AND do_number = ?",
            (status, filename, booking["booking_id"], number),
        )
        statuses[number] = status
    conn.commit()
    return statuses
