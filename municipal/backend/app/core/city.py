"""Which municipal body this deployment serves (`CITY` in .env): its name, ward map, road map,
complaint-number prefix and map centre. One deployment = one body (API.md §4.5).

- `kmc`   Kolhapur Municipal Corporation: official 2025 prabhags (20 wards, 81 seats)
- `kagal` Kagal Nagar Parishad: APPROXIMATE prabhags drawn by the team (10 x 2 seats) until the
          council gives its official map; roads from OpenStreetMap
- `gadhinglaj` Gadhinglaj Nagar Parishad: APPROXIMATE prabhags (11 x 2 = 22 seats, the 2025
          count) made with `python -m app.build_city_map` from OpenStreetMap roads, until the
          council gives its official map
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings

DATA = Path(__file__).resolve().parent.parent / "data"


@dataclass(frozen=True)
class City:
    key: str
    name: str  # body, English
    name_mr: str
    town: str  # shown on the app's home screen
    town_mr: str
    code: str  # complaint numbers: KGL-2026-00042
    kind: str  # "corporation" | "council"
    admin_name: str  # display name of the admin account
    head_of_body: str  # mayor (corporation) / nagaradhyaksha (council)
    member: str  # corporator / nagarsevak
    wards_file: Path
    roads_file: Path | None
    wards_official: bool
    center: tuple[float, float]  # lat, lng
    zoom: int


CITIES = {
    "kmc": City(
        key="kmc",
        name="Kolhapur Municipal Corporation",
        name_mr="कोल्हापूर महानगरपालिका",
        town="Kolhapur",
        town_mr="कोल्हापूर",
        code="KMC",
        kind="corporation",
        admin_name="Municipal Commissioner",
        head_of_body="Mayor",
        member="Corporator",
        wards_file=DATA / "kolhapur_wards.geojson",
        roads_file=None,  # not downloaded: same-road suggestions fall back to distance
        wards_official=True,
        center=(16.703, 74.243),
        zoom=12,
    ),
    "kagal": City(
        key="kagal",
        name="Kagal Nagar Parishad",
        name_mr="कागल नगरपरिषद",
        town="Kagal",
        town_mr="कागल",
        code="KGL",
        kind="council",
        admin_name="Chief Officer (Mukhyadhikari)",
        head_of_body="Nagaradhyaksha",
        member="Nagarsevak",
        wards_file=DATA / "kagal_wards.geojson",
        roads_file=DATA / "kagal_roads.geojson",
        wards_official=False,
        center=(16.5776, 74.3160),
        zoom=14,
    ),
    "gadhinglaj": City(
        key="gadhinglaj",
        name="Gadhinglaj Nagar Parishad",
        name_mr="गडहिंग्लज नगरपरिषद",
        town="Gadhinglaj",
        town_mr="गडहिंग्लज",
        code="GDJ",
        kind="council",
        admin_name="Chief Officer (Mukhyadhikari)",
        head_of_body="Nagaradhyaksha",
        member="Nagarsevak",
        wards_file=DATA / "gadhinglaj_wards.geojson",
        roads_file=DATA / "gadhinglaj_roads.geojson",
        wards_official=False,
        center=(16.2229, 74.3479),
        zoom=14,
    ),
}


@lru_cache
def current() -> City:
    key = get_settings().city.lower()
    if key not in CITIES:
        raise ValueError(f"CITY must be one of {', '.join(CITIES)}, not {key!r}")
    return CITIES[key]
