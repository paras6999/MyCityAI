"""Give every complaint the ward from the official boundaries (after changing the wards file).

Run from municipal/backend:
    python -m app.reassign_wards
Complaints a ward rep moved by hand (`ward_check.moved`) keep their ward.
"""

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import Complaint
from app.services.complaints import ward_at


def reassign(db) -> tuple[int, int]:
    changed = outside = 0
    for complaint in db.scalars(select(Complaint)):
        if (complaint.ward_check or {}).get("moved"):
            continue
        accuracy = (complaint.photo_meta or {}).get("accuracy_m")
        ward_id, check = ward_at(db, complaint.lat, complaint.lng, accuracy)
        if ward_id is None:
            outside += 1
        if ward_id != complaint.ward_id:
            changed += 1
        complaint.ward_id = ward_id
        complaint.ward_check = check
    db.commit()
    return changed, outside


if __name__ == "__main__":
    with SessionLocal() as session:
        moved, outside = reassign(session)
        print(f"Wards updated: {moved} complaints changed ward, {outside} are outside KMC limits.")
