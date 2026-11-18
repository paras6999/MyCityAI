"""Set the road of existing complaints from the city's road map (after adding or updating
app/data/<city>_roads.geojson). Run from municipal/backend:  python -m app.assign_roads"""

from app.core.db import SessionLocal
from app.services import roads

if __name__ == "__main__":
    with SessionLocal() as session:
        print(f"Roads assigned to {roads.backfill(session)} complaints.")
