"""Delivery Order (DO) lookup.

STAGE 2 NOTE: this module is the single place that reads DO data. In stage 2,
replace the SQL below with an SAP connection (for example an OData or RFC call)
and keep the same function names and return shape. Nothing else in the app
reads the delivery_orders table directly.

Each DO is returned as a plain dict with these keys:
do_number, invoice_number, invoice_date, customer_name, customer_city,
material_description, quantity, uom, salesperson_name, salesperson_email,
plus corridor (from the city corridor table, None if the city is not mapped).
"""

import config

_DO_SELECT = """
    SELECT d.do_number, d.invoice_number, d.invoice_date, d.customer_name,
           d.customer_city, d.material_description, d.quantity, d.uom,
           d.salesperson_name, d.salesperson_email, c.corridor
    FROM delivery_orders d
    LEFT JOIN city_corridors c ON c.city = d.customer_city
"""


def _clean_quantity(value):
    """Show 1200 rather than 1200.0, but keep real decimals such as 12.5."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _to_dict(row):
    record = dict(row)
    record["quantity"] = _clean_quantity(record["quantity"])
    return record


def normalise_do_number(do_number):
    """Trim spaces and upper-case, so ' do-2026-0001 ' finds DO-2026-0001."""
    return (do_number or "").strip().upper()


def get_delivery_order(conn, do_number):
    """Return one DO as a dict, or None if it does not exist."""
    row = conn.execute(
        _DO_SELECT + " WHERE d.do_number = ?", (normalise_do_number(do_number),)
    ).fetchone()
    return _to_dict(row) if row else None


def get_delivery_orders(conn, do_numbers):
    """Return a list of DO dicts in the same order as do_numbers (missing ones skipped)."""
    result = []
    for do_number in do_numbers:
        record = get_delivery_order(conn, do_number)
        if record:
            result.append(record)
    return result


def get_open_dos_for_corridor(conn, warehouse):
    """Return open DOs whose delivery city is in the same corridor as the warehouse.

    "Open" means the DO is not on any saved booking. The result is unsorted;
    services.route_service orders it nearest first.
    """
    wh = config.get_warehouse(warehouse)
    if wh is None:
        return []
    rows = conn.execute(
        _DO_SELECT
        + """
        WHERE c.corridor = (SELECT corridor FROM city_corridors WHERE city = ?)
          AND d.do_number NOT IN (SELECT do_number FROM booking_dos)
        """,
        (wh["city"],),
    ).fetchall()
    return [_to_dict(r) for r in rows]
