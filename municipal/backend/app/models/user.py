from datetime import UTC, datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

# Values from shared/constants.json — keep in sync.
ROLES = ("citizen", "officer", "dept_head", "ward_rep", "mayor", "admin", "auditor")
STAFF_ROLES = ("officer", "dept_head", "ward_rep", "mayor", "admin", "auditor")
# Work inside one department: field officer and the Head of Department
DEPARTMENT_ROLES = ("officer", "dept_head")
# The administration acts on complaints (API.md §6). Elected members (ward_rep = corporator /
# nagarsevak, mayor / nagaradhyaksha) watch and follow up, but never direct the staff.
ADMIN_ROLES = ("officer", "dept_head", "admin")
DEPARTMENTS = ("water", "roads", "waste", "electricity", "drainage", "health", "other")
LANGUAGES = ("en", "mr", "hi")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(_in("role", ROLES), name="role_valid"),
        CheckConstraint(
            f"department IS NULL OR {_in('department', DEPARTMENTS)}", name="dept_valid"
        ),
        CheckConstraint(_in("language", LANGUAGES), name="language_valid"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str | None] = mapped_column(String(120))
    # Citizens log in with phone + OTP; staff log in with username + password.
    phone: Mapped[str | None] = mapped_column(String(20), unique=True)
    username: Mapped[str | None] = mapped_column(String(60), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20))
    department: Mapped[str | None] = mapped_column(String(20))
    ward_id: Mapped[int | None] = mapped_column(ForeignKey("wards.id"))
    language: Mapped[str] = mapped_column(String(2), default="en")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Officers: false = on leave, skipped by the daily auto-assignment (API.md §6.4, §6.7)
    available: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Staff sign-in protection: wrong passwords in a row, and locked until (API.md §4.2)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Citizens only: blocked by a ward rep / mayor for repeated false complaints (can still log in
    # and follow their complaints, but cannot file new ones).
    blocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    blocked_reason: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
