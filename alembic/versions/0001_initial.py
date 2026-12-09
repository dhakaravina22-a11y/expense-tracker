"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Tables are also created via SQLAlchemy metadata on startup for SQLite MVP.
    # This revision documents the schema for Alembic versioning.
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("users"):
        return
    from app.db import Base
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    from app.db import Base
    from app import models  # noqa: F401

    Base.metadata.drop_all(bind=op.get_bind())
