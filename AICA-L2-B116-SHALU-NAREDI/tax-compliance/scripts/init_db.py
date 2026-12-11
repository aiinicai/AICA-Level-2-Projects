"""Create all tables (dev bootstrap). Prefer alembic upgrade head in production."""

import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (
    os.path.join(ROOT, "packages/core/src"),
    os.path.join(ROOT, "packages/msme/src"),
    os.path.join(ROOT, "packages/tds_recon/src"),
    os.path.join(ROOT, "packages/gst_rag/src"),
):
    sys.path.insert(0, p)

from sqlalchemy import create_engine

from tax_core.config import get_settings
from tax_core.db import Base
from tax_core import models as _c  # noqa: F401
from tax_msme import models as _m  # noqa: F401
from tax_tds import models as _t  # noqa: F401
from tax_gst import models as _g  # noqa: F401

if __name__ == "__main__":
    engine = create_engine(get_settings().sync_database_url)
    Base.metadata.create_all(engine)
    print("Database tables created.")