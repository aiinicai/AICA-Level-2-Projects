"""initial schema

Revision ID: 001
Revises:
Create Date: 2025-01-01
"""

from typing import Sequence, Union

from alembic import op

revision: str = "001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Dev/bootstrap uses scripts/init_db.py (create_all). Run autogenerate in CI when Docker is available.
    pass


def downgrade() -> None:
    pass