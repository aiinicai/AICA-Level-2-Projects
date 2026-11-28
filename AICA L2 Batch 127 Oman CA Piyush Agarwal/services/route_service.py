"""Corridor and distance logic, DO suggestions and the Google Maps route link.

STAGE 2 NOTE: the suggestion list here is a simple nearest-first sort using a
fixed table of illustrative distances, and the route is a plain Google Maps
web link. Stage 2 can replace the link with an embedded Google Maps route
using the Maps API, with real route optimisation and trailer load capacity.
"""

from urllib.parse import quote

import config
from services import do_lookup

MAPS_DIRECTIONS_BASE = "https://www.google.com/maps/dir/"


def get_city_info(conn, city):
    """Return the corridor row for a city as a dict, or None if not mapped."""
    row = conn.execute(
        "SELECT city, corridor, km_from_muscat, km_from_sohar, km_from_salalah "
        "FROM city_corridors WHERE city = ?",
        (city,),
    ).fetchone()
    return dict(row) if row else None


def get_warehouse_corridor(conn, warehouse):
    """Return the corridor of a warehouse's home city, for example 'North'."""
    wh = config.get_warehouse(warehouse)
    if wh is None:
        return None
    info = get_city_info(conn, wh["city"])
    return info["corridor"] if info else None


def distance_from_warehouse(conn, warehouse, city):
    """Illustrative planning distance in km, or None if unknown."""
    wh = config.get_warehouse(warehouse)
    info = get_city_info(conn, city)
    if wh is None or info is None:
        return None
    return info[wh["distance_column"]]


def get_suggested_dos(conn, warehouse):
    """Open DOs on the warehouse's corridor, nearest first.

    Ties on distance are broken by DO number so the order is stable.
    Each DO dict gains a 'distance_km' key.
    """
    dos = do_lookup.get_open_dos_for_corridor(conn, warehouse)
    for record in dos:
        record["distance_km"] = distance_from_warehouse(
            conn, warehouse, record["customer_city"]
        )
    dos.sort(key=lambda d: (d["distance_km"] is None, d["distance_km"] or 0, d["do_number"]))
    return dos


def corridors_of(dos):
    """Distinct corridors of a list of DO dicts, in first-seen order."""
    seen = []
    for record in dos:
        corridor = record.get("corridor") or "Unmapped"
        if corridor not in seen:
            seen.append(corridor)
    return seen


def is_mixed_route(dos):
    """True when the DOs belong to more than one corridor."""
    return len(corridors_of(dos)) > 1


def _place(city):
    country = config.CITY_COUNTRY.get(city, config.DEFAULT_COUNTRY)
    return f"{city}, {country}"


def ordered_delivery_cities(conn, warehouse, dos):
    """Distinct delivery cities, nearest to the warehouse first (ties by name)."""
    cities = []
    for record in dos:
        if record["customer_city"] not in cities:
            cities.append(record["customer_city"])

    def sort_key(city):
        km = distance_from_warehouse(conn, warehouse, city)
        return (km is None, km or 0, city)

    return sorted(cities, key=sort_key)


def build_route_url(conn, warehouse, dos):
    """Plain Google Maps directions link, no API key and no scripts.

    Format: https://www.google.com/maps/dir/<origin>/<stop 1>/.../<destination>
    The origin is the warehouse's home city, followed by each distinct delivery
    city in order of increasing distance from that warehouse. Returns None when
    the warehouse is unknown or there are no DOs.
    """
    wh = config.get_warehouse(warehouse)
    if wh is None or not dos:
        return None
    places = [wh["city"]] + ordered_delivery_cities(conn, warehouse, dos)
    return MAPS_DIRECTIONS_BASE + "/".join(quote(_place(p), safe="") for p in places)
