"""Application settings for Truck Booking Notifier (stage 1).

Everything that might change between environments lives here: the secret key,
the database and outbox paths, the email mode and the list of pickup warehouses.
"""

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Runtime files (the demo database and the preview emails) are kept OUTSIDE the
# project folder, in the user's home folder, so the project folder never fills
# with demo files and can be uploaded to GitHub as it is:
#   Windows: C:\Users\<you>\.truck-booking-notifier\demo-data
#   Other:   ~/.truck-booking-notifier/demo-data
# Set TBN_HOME to use another folder.
RUNTIME_DIR = os.environ.get(
    "TBN_HOME", os.path.join(os.path.expanduser("~"), ".truck-booking-notifier", "demo-data")
)


class Config:
    # Used to sign the session cookie. Override with an environment variable
    # outside a local demo.
    SECRET_KEY = os.environ.get("TBN_SECRET_KEY", "dev-only-change-me")

    # SQLite database file, created on first start.
    DATABASE_PATH = os.environ.get(
        "TBN_DATABASE_PATH", os.path.join(RUNTIME_DIR, "truck_booking.db")
    )

    # Folder where preview emails are written as HTML files.
    OUTBOX_PATH = os.environ.get("TBN_OUTBOX_PATH", os.path.join(RUNTIME_DIR, "outbox"))

    # Folder holding the mock CSV files loaded on first start.
    DATA_PATH = os.path.join(BASE_DIR, "data")

    # Stage 1 supports "preview" only. Stage 2 can add "smtp" behind the same
    # email_service.deliver() function.
    EMAIL_MODE = "preview"

    # Demo mode: every time the app is started (python app.py / Start App.bat),
    # all bookings and preview emails are wiped and the mock data is reloaded,
    # so each session starts from the same clean sample state.
    # Set the environment variable TBN_RESET_ON_START=0 to keep data between runs.
    RESET_ON_START = os.environ.get("TBN_RESET_ON_START", "1") != "0"


# The three pickup warehouses. Generic names only, so the public repository
# carries no internal site information. "distance_column" is the column in the
# city_corridors table holding the distance from that warehouse.
WAREHOUSES = [
    {"name": "Muscat Warehouse", "city": "Muscat", "distance_column": "km_from_muscat"},
    {"name": "Sohar Warehouse", "city": "Sohar", "distance_column": "km_from_sohar"},
    {"name": "Salalah Warehouse", "city": "Salalah", "distance_column": "km_from_salalah"},
]

WAREHOUSE_NAMES = [w["name"] for w in WAREHOUSES]

# Country suffix used in the Google Maps link. Any city not listed is in Oman.
CITY_COUNTRY = {
    "Dubai": "UAE",
    "Abu Dhabi": "UAE",
}
DEFAULT_COUNTRY = "Oman"


def get_warehouse(name):
    """Return the warehouse dict for a name, or None if it is not one of the three."""
    for warehouse in WAREHOUSES:
        if warehouse["name"] == name:
            return warehouse
    return None
