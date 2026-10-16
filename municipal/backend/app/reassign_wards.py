"""Bring stored data in line with the official ward boundaries (after changing the wards file).

Run from municipal/backend:
    python -m app.reassign_wards
- every complaint gets the ward that contains its location (complaints a ward rep moved by
  hand, `ward_check.moved`, keep their ward)
- sensors that are no longer inside their own ward are moved to the ward's centre point, so
  their work orders land in the right ward
"""

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import Complaint, Sensor, Ward
from app.services import geo
from app.services.complaints import ward_at

# water and power meters of a ward sit next to each other, not on the same spot (~45 m)
SENSOR_OFFSET = {"water_flow": 0.0004, "power_load": -0.0004}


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


def move_sensors(db) -> int:
    wards = {w.id: w for w in db.scalars(select(Ward))}
    moved = 0
    for sensor in db.scalars(select(Sensor)):
        ward = wards.get(sensor.ward_id)
        if ward is None or ward.center_lat is None:
            continue
        hit = geo.locate(sensor.lat, sensor.lng)
        if hit is not None and hit.number == ward.number:
            continue
        sensor.lat = ward.center_lat
        sensor.lng = ward.center_lng + SENSOR_OFFSET.get(sensor.kind, 0.0)
        moved += 1
    db.commit()
    return moved


if __name__ == "__main__":
    with SessionLocal() as session:
        changed, outside = reassign(session)
        sensors = move_sensors(session)
        print(
            f"Wards updated: {changed} complaints changed ward, {outside} are outside KMC limits; "
            f"{sensors} sensors moved into their ward."
        )
