"""Truck Booking Notifier - Flask app, routes and startup.

Routes stay thin: they read the form, call a service and render a template.
Run with:  python app.py   then open http://127.0.0.1:5000
"""

import os
import re
import sys
from datetime import date
from functools import wraps

# Keep the project folder clean: do not write __pycache__ folders into it.
sys.dont_write_bytecode = True

try:
    from flask import (Flask, abort, g, redirect, render_template, request,
                       send_from_directory, session, url_for)
except ImportError:
    if __name__ == "__main__":
        # Started without Flask (e.g. by double-clicking): set up once and restart.
        import bootstrap

        bootstrap.relaunch(os.path.abspath(__file__))
    raise

import config
import database
from services import booking_service, do_lookup, route_service
from services.formatting import (booking_ref, dash_if_blank, display_date,
                                 display_datetime)

EMAIL_FILE_PATTERN = re.compile(r"^TB-\d{4,}_DO-[A-Za-z0-9-]+\.html$")


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.from_object(config.Config)
    if overrides:
        app.config.update(overrides)

    app.jinja_env.filters["display_date"] = display_date
    app.jinja_env.filters["display_datetime"] = display_datetime
    app.jinja_env.filters["dash"] = dash_if_blank
    app.jinja_env.globals["booking_ref"] = booking_ref

    # Create tables and load mock data on first start.
    os.makedirs(app.config["OUTBOX_PATH"], exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(app.config["DATABASE_PATH"])), exist_ok=True)
    conn = database.get_connection(app.config["DATABASE_PATH"])
    try:
        database.init_db(conn)
        database.load_mock_data(conn, app.config["DATA_PATH"], app.config["OUTBOX_PATH"])
    finally:
        conn.close()

    @app.teardown_appcontext
    def close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    register_routes(app)
    return app


def get_db():
    from flask import current_app

    if "db" not in g:
        g.db = database.get_connection(current_app.config["DATABASE_PATH"])
    return g.db


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("home"))
        return view(*args, **kwargs)

    return wrapped


# ---------------------------------------------------------------------------
# Booking draft held in the session until the booking is submitted
# ---------------------------------------------------------------------------

def _empty_draft():
    return {
        "pickup_location": "",
        "do_numbers": [],
        "transport": {f: "" for f in booking_service.TRANSPORT_FIELDS},
    }


def _get_draft():
    draft = session.get("draft")
    if not draft:
        draft = _empty_draft()
    return draft


def _save_draft(draft):
    session["draft"] = draft
    session.modified = True


def _set_feedback(errors=None, messages=None, values=None):
    session["feedback"] = {"errors": errors or {}, "messages": messages or [],
                           "values": values or {}}


def register_routes(app):

    @app.route("/")
    def home():
        return render_template("home.html")

    @app.route("/login", methods=["POST"])
    def login():
        session.clear()
        session["logged_in"] = True
        return redirect(url_for("booking"))

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("home"))

    @app.route("/booking", methods=["GET", "POST"])
    @login_required
    def booking():
        conn = get_db()
        draft = _get_draft()

        if request.method == "POST":
            form = request.form
            draft["pickup_location"] = form.get("pickup_location", "").strip()
            for field in booking_service.TRANSPORT_FIELDS:
                if field in form:
                    draft["transport"][field] = form.get(field, "").strip()

            action = form.get("action", "refresh")
            add_do = form.get("add_do")
            remove_do = form.get("remove_do")
            manual_do = form.get("manual_do", "").strip()
            errors, messages, values = {}, [], {}

            if action == "clear":
                draft = _empty_draft()
            elif remove_do:
                draft["do_numbers"] = [n for n in draft["do_numbers"] if n != remove_do]
                messages.append(f"DO {remove_do} removed.")
            elif add_do or action == "add_manual" or (action == "refresh" and manual_do):
                number = add_do or manual_do
                field = "suggested_do" if add_do else "manual_do"
                if not draft["pickup_location"]:
                    errors["pickup_location"] = "Choose a pickup warehouse first."
                    values["manual_do"] = manual_do
                else:
                    record, error = booking_service.check_do(conn, number, draft["do_numbers"])
                    if error:
                        errors[field] = error
                        if not add_do:
                            values["manual_do"] = manual_do
                    else:
                        draft["do_numbers"].append(record["do_number"])
                        messages.append(f"DO {record['do_number']} added.")
            elif action == "submit":
                try:
                    result = booking_service.create_booking(
                        conn,
                        draft["pickup_location"],
                        draft["do_numbers"],
                        draft["transport"],
                        app.config["OUTBOX_PATH"],
                        email_mode=app.config["EMAIL_MODE"],
                    )
                except booking_service.BookingError as exc:
                    errors = exc.errors
                else:
                    session.pop("draft", None)
                    return redirect(url_for("confirmation", booking_id=result["booking_id"], new=1))

            _save_draft(draft)
            _set_feedback(errors, messages, values)
            return redirect(url_for("booking"))

        feedback = session.pop("feedback", None) or {"errors": {}, "messages": [], "values": {}}
        added = do_lookup.get_delivery_orders(conn, draft["do_numbers"])
        warehouse = draft["pickup_location"]
        suggestions = route_service.get_suggested_dos(conn, warehouse) if warehouse else []
        for record in added:
            record["distance_km"] = route_service.distance_from_warehouse(
                conn, warehouse, record["customer_city"]) if warehouse else None
        return render_template(
            "booking.html",
            warehouses=config.WAREHOUSES,
            draft=draft,
            added=added,
            added_numbers=set(draft["do_numbers"]),
            suggestions=suggestions,
            corridor=route_service.get_warehouse_corridor(conn, warehouse),
            warning=booking_service.route_warning(added),
            route_url=route_service.build_route_url(conn, warehouse, added),
            errors=feedback["errors"],
            messages=feedback["messages"],
            values=feedback["values"],
            today=date.today().isoformat(),
        )

    @app.route("/booking/<int:booking_id>")
    @login_required
    def confirmation(booking_id):
        conn = get_db()
        record = booking_service.get_booking(conn, booking_id)
        if record is None:
            abort(404)
        return render_template("confirmation.html", booking=record,
                               warning=booking_service.route_warning(record["dos"]))

    @app.route("/history")
    @login_required
    def history():
        search = request.args.get("q", "").strip()
        bookings = booking_service.list_bookings(get_db(), search)
        return render_template("history.html", bookings=bookings, search=search)

    @app.route("/history/<int:booking_id>/retry", methods=["POST"])
    @login_required
    def retry_emails(booking_id):
        booking_service.retry_failed_emails(get_db(), booking_id, app.config["OUTBOX_PATH"],
                                            app.config["EMAIL_MODE"])
        return redirect(url_for("history"))

    @app.route("/outbox/<path:filename>")
    @login_required
    def outbox_file(filename):
        if not EMAIL_FILE_PATTERN.match(filename):
            abort(404)
        return send_from_directory(app.config["OUTBOX_PATH"], filename)

    @app.errorhandler(404)
    def not_found(_exc):
        return render_template("404.html"), 404


HOST, PORT = "127.0.0.1", 5000
URL = f"http://localhost:{PORT}"


def _already_running():
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((HOST, PORT)) == 0


def main():
    import threading
    import webbrowser

    from bootstrap import pause

    if _already_running():
        print(f"The app is already running. Opening {URL} in your browser.")
        webbrowser.open(URL)
        return
    try:
        if config.Config.RESET_ON_START:
            database.reset_demo_data(config.Config.DATABASE_PATH, config.Config.OUTBOX_PATH)
            print("Fresh start: previous bookings cleared, sample data reloaded.")
        application = create_app()
    except Exception as exc:  # noqa: BLE001 - show startup problems instead of closing
        print("The app could not start:", exc)
        pause()
        sys.exit(1)
    print("=" * 64)
    print(" Truck Booking Notifier is running.")
    print(f" Open {URL} in your browser (it should open by itself).")
    print(" Keep this window open while using the app. Close it to stop.")
    if config.Config.RESET_ON_START:
        print(" Bookings made now are cleared the next time the app starts.")
    print("=" * 64)
    threading.Timer(1.5, lambda: webbrowser.open(URL)).start()
    try:
        application.run(host=HOST, port=PORT, debug=False)
    except Exception as exc:  # noqa: BLE001
        print("The app stopped with an error:", exc)
        pause()
        sys.exit(1)


if __name__ == "__main__":
    main()
