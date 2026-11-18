"""dept_head role: escalations follow the administration (officer → head of department →
Chief Officer / Commissioner); elected members (ward rep, mayor) only watch and follow up.

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-19 10:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "role IN ('citizen', 'officer', 'ward_rep', 'mayor', 'admin')"
NEW = "role IN ('citizen', 'officer', 'dept_head', 'ward_rep', 'mayor', 'admin')"


def upgrade() -> None:
    op.drop_constraint("role_valid", "users", type_="check")
    op.create_check_constraint("role_valid", "users", NEW)


def downgrade() -> None:
    op.execute("DELETE FROM users WHERE role = 'dept_head'")
    op.drop_constraint("role_valid", "users", type_="check")
    op.create_check_constraint("role_valid", "users", OLD)
