"""road of each complaint (same-road suggestions, API.md §6.16)

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-19 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("complaints", sa.Column("road_key", sa.String(length=40), nullable=True))
    op.add_column("complaints", sa.Column("road_name", sa.String(length=120), nullable=True))
    op.create_index("ix_complaints_road_key", "complaints", ["road_key"])


def downgrade() -> None:
    op.drop_index("ix_complaints_road_key", "complaints")
    op.drop_column("complaints", "road_name")
    op.drop_column("complaints", "road_key")
