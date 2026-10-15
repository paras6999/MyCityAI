"""official ward boundaries, multi-member wards and ward rep handling

Revision ID: 0012
Revises: 0011
Create Date: 2026-10-16 01:40:00

Ward names / centres / seats are synced from app/data/kolhapur_wards.geojson by
`python -m app.seed`; existing complaints get their ward from the new boundaries with
`python -m app.reassign_wards`.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("wards", sa.Column("seats", sa.Integer(), server_default="4", nullable=False))
    op.add_column("wards", sa.Column("areas", sa.JSON(), nullable=True))
    op.add_column("complaints", sa.Column("ward_check", sa.JSON(), nullable=True))
    op.add_column("complaints", sa.Column("rep_handled_by_id", sa.Integer(), nullable=True))
    op.add_column(
        "complaints", sa.Column("rep_handled_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_foreign_key(
        "fk_complaints_rep_handled_by_id_users",
        "complaints",
        "users",
        ["rep_handled_by_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_complaints_rep_handled_by_id_users", "complaints", type_="foreignkey")
    op.drop_column("complaints", "rep_handled_at")
    op.drop_column("complaints", "rep_handled_by_id")
    op.drop_column("complaints", "ward_check")
    op.drop_column("wards", "areas")
    op.drop_column("wards", "seats")
