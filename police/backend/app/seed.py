"""Police seed: staff accounts and the cameras from CAMERAS in .env. Run from police/backend:
    python -m app.seed
All accounts get SEED_PASSWORD; `python -m app.seed --reset-passwords` applies a changed one.
Names are placeholders, not real officers."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import Camera, User

STAFF = [
    ("operator", "Control Room Operator 1", "operator"),
    ("operator2", "Control Room Operator 2", "operator"),
    ("supervisor", "Shift Supervisor (PSI)", "supervisor"),
    ("padmin", "Police Station Admin", "admin"),
]


def seed(db: Session) -> tuple[int, int]:
    settings = get_settings()
    password = hash_password(settings.seed_password)
    users = 0
    for username, name, role in STAFF:
        if db.scalar(select(User).where(User.username == username)) is None:
            db.add(User(username=username, name=name, role=role, password_hash=password))
            users += 1
    cams = 0
    for cam in settings.camera_list:
        row = db.get(Camera, cam.id)
        if row is None:
            db.add(Camera(id=cam.id, name=cam.name, lat=cam.lat, lng=cam.lng))
            cams += 1
        else:  # keep in sync with .env
            row.name, row.lat, row.lng = cam.name, cam.lat, cam.lng
    db.commit()
    return users, cams


def reset_passwords(db: Session) -> int:
    """Give every police account the password from SEED_PASSWORD (e.g. after changing it)."""
    password = hash_password(get_settings().seed_password)
    users = list(db.scalars(select(User)))
    for user in users:
        user.password_hash = password
    db.commit()
    return len(users)


if __name__ == "__main__":
    import sys

    with SessionLocal() as session:
        u, c = seed(session)
        print(f"Seed complete: {u} users and {c} cameras added.")
        if "--reset-passwords" in sys.argv:
            print(f"Passwords reset for {reset_passwords(session)} police users.")
