"""Which municipal body this deployment serves (API.md §4.5) — public, used by the dashboard and
the citizen app for names, map centre and whether the ward map is official."""

from fastapi import APIRouter

from app.core import city

router = APIRouter(tags=["city"])


@router.get("/city")
def get_city() -> dict:
    c = city.current()
    return {
        "key": c.key,
        "name": c.name,
        "name_mr": c.name_mr,
        "town": c.town,
        "town_mr": c.town_mr,
        "code": c.code,
        "kind": c.kind,
        "head_of_body": c.head_of_body,
        "member": c.member,
        "wards_official": c.wards_official,
        "has_road_map": c.roads_file is not None,
        "center": list(c.center),
        "zoom": c.zoom,
    }
