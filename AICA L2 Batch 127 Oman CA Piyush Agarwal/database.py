"""SQLite connection, table creation and first-start loading of mock data."""

import csv
import os
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS delivery_orders (
    do_number            TEXT PRIMARY KEY,
    invoice_number       TEXT NOT NULL,
    invoice_date         TEXT NOT NULL,
    customer_name        TEXT NOT NULL,
    customer_city        TEXT NOT NULL,
    material_description TEXT NOT NULL,
    quantity             REAL NOT NULL,
    uom                  TEXT NOT NULL,
    salesperson_name     TEXT NOT NULL,
    salesperson_email    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS city_corridors (
    city            TEXT PRIMARY KEY,
    corridor        TEXT NOT NULL CHECK (corridor IN ('North', 'Central', 'South')),
    km_from_muscat  INTEGER NOT NULL,
    km_from_sohar   INTEGER NOT NULL,
    km_from_salalah INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS bookings (
    booking_id       INTEGER PRIMARY KEY,
    pickup_location  TEXT NOT NULL,
    transporter_name TEXT NOT NULL,
    truck_number     TEXT NOT NULL,
    trailer_number   TEXT,
    driver_name      TEXT NOT NULL,
    driver_phone     TEXT NOT NULL,
    driver_licence   TEXT NOT NULL,
    expected_arrival TEXT NOT NULL,
    created_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS booking_dos (
    id           INTEGER PRIMARY KEY,
    booking_id   INTEGER NOT NULL REFERENCES bookings (booking_id),
    do_number    TEXT NOT NULL UNIQUE REFERENCES delivery_orders (do_number),
    email_status TEXT NOT NULL DEFAULT 'Pending',
    email_file   TEXT
);
"""


def get_connection(db_path):
    """Open a connection with dict-like rows and foreign keys enforced."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn):
    """Create the tables if they do not exist yet."""
    conn.executescript(SCHEMA)
    conn.commit()


def reset_demo_data(db_path, outbox_path):
    """Delete the database and the preview emails so the next start is fresh.

    The committed sample email in outbox/sample/ is kept. Returns the number
    of preview emails removed.
    """
    for path in (db_path, db_path + "-journal"):
        if os.path.exists(path):
            os.remove(path)
    removed = 0
    if os.path.isdir(outbox_path):
        for name in os.listdir(outbox_path):
            full = os.path.join(outbox_path, name)
            if os.path.isfile(full) and name.lower().endswith(".html"):
                os.remove(full)
                removed += 1
    return removed


def _read_csv(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _table_is_empty(conn, table):
    # Table names come from this module only, never from user input.
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def load_mock_data(conn, data_path, outbox_path):
    """Load the three mock CSV files into empty tables.

    Each table is loaded only if it is empty, so restarting the app never
    duplicates rows or overwrites bookings made during a demo.
    """
    if _table_is_empty(conn, "delivery_orders"):
        rows = _read_csv(os.path.join(data_path, "mock_delivery_orders.csv"))
        conn.executemany(
            """INSERT INTO delivery_orders (do_number, invoice_number, invoice_date,
                   customer_name, customer_city, material_description, quantity, uom,
                   salesperson_name, salesperson_email)
               VALUES (:do_number, :invoice_number, :invoice_date, :customer_name,
                   :customer_city, :material_description, :quantity, :uom,
                   :salesperson_name, :salesperson_email)""",
            rows,
        )
        conn.commit()

    if _table_is_empty(conn, "city_corridors"):
        rows = _read_csv(os.path.join(data_path, "mock_corridors.csv"))
        conn.executemany(
            """INSERT INTO city_corridors (city, corridor, km_from_muscat,
                   km_from_sohar, km_from_salalah)
               VALUES (:city, :corridor, :km_from_muscat, :km_from_sohar,
                   :km_from_salalah)""",
            rows,
        )
        conn.commit()

    if _table_is_empty(conn, "bookings"):
        # Imported here to avoid a circular import at module load.
        from services.booking_service import import_existing_bookings

        rows = _read_csv(os.path.join(data_path, "mock_existing_bookings.csv"))
        import_existing_bookings(conn, rows, outbox_path)
