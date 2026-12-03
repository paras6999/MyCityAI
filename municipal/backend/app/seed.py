"""Development seed data.

Run from municipal/backend:
    python -m app.seed          # official wards + staff accounts (81 ward reps)
    python -m app.seed --demo   # also a demo citizen and sample complaints
    python -m app.seed --history   # ~8 months of closed complaints for the charts / stats
    python -m app.seed --demo-photos   # recent demo reports filed like a citizen's (photo ->
                                       # AI triage), also on a server that already has data;
                                       # older open demo reports get a photo and the AI's check
    python -m app.seed --reset-demo   # wipe complaints/announcements, then --demo --history again
    python -m app.seed --reset-staff-passwords   # every staff login gets SEED_STAFF_PASSWORD
                                                 # (after copying a database to a new server)

Safe to run more than once (existing rows are left alone).
All staff accounts get the password from SEED_STAFF_PASSWORD in .env.
"""

import random
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.agents.orchestrator import run_triage
from app.core import city
from app.core.config import get_settings
from app.core.constants import load_constants
from app.core.db import SessionLocal
from app.core.security import hash_secret
from app.models import (
    AiSuggestion,
    Announcement,
    Complaint,
    StaffNotification,
    TimelineEvent,
    User,
    Ward,
)
from app.schemas.complaint import ComplaintUpdate
from app.services import geo, intake, live_photo, media
from app.services.complaints import (
    REROUTABLE,
    add_event,
    create_complaint,
    rescore,
    update_complaint,
)
from app.services.media import mime_for, save_complaint_photo

# Wards: the 20 official KMC 2025 prabhags (app/data/kolhapur_wards.geojson, services/geo.py).
# Each has 4 corporators (ward 20: 5) -> ward rep accounts wardrep.<n> (seat 1) and
# wardrep.<n>.<seat>. Names are placeholders, not the real corporators.


def ward_rep_accounts() -> list[tuple[str, str, str, None, int]]:
    accounts = []
    for shape in geo.load_shapes():
        for seat in range(1, shape.seats + 1):
            username = f"wardrep.{shape.number}" if seat == 1 else f"wardrep.{shape.number}.{seat}"
            name = f"Prabhag {shape.number} {city.current().member} {seat}"
            accounts.append((username, name, "ward_rep", None, shape.number))
    return accounts


# (username, display name, role, department, ward number)
STAFF = [
    # The administration: Commissioner / Chief Officer → heads of department → officers
    ("admin", city.current().admin_name, "admin", None, None),
    ("head.water", "Executive Engineer, Water Works", "dept_head", "water", None),
    ("head.roads", "City Engineer", "dept_head", "roads", None),
    ("head.waste", "Chief Sanitary Inspector", "dept_head", "waste", None),
    ("head.electricity", "Electrical Engineer", "dept_head", "electricity", None),
    ("head.drainage", "Executive Engineer, Drainage", "dept_head", "drainage", None),
    ("head.health", "Medical Officer of Health", "dept_head", "health", None),
    # Read-only access for the Local Fund Audit / internal audit (audit trail + all records)
    ("auditor", "Auditor (read-only)", "auditor", None, None),
    # Elected members: watch and follow up only
    ("mayor", f"{city.current().head_of_body}'s Office", "mayor", None, None),
    ("officer.water", "Er. S. Kulkarni", "officer", "water", None),
    ("officer.roads", "Er. V. Patil", "officer", "roads", None),
    ("officer.waste", "R. Jadhav", "officer", "waste", None),
    ("officer.electricity", "A. Shinde", "officer", "electricity", None),
    ("officer.drainage", "M. Pawar", "officer", "drainage", None),
    ("officer.health", "Dr. K. More", "officer", "health", None),
    # More officers per department (placeholder names until the council gives its staff list):
    # officer.<department>.2 … .4
    *[
        (f"officer.{dept}.{n}", f"{label} Officer {n}", "officer", dept, None)
        for dept, label in (
            ("water", "Water"),
            ("roads", "Roads"),
            ("waste", "Sanitation"),
            ("electricity", "Electrical"),
            ("drainage", "Drainage"),
            ("health", "Health"),
        )
        for n in (2, 3, 4)
    ],
    *ward_rep_accounts(),
]

OLD_REP_NAME = re.compile(r"Ward \d+ Representative")

DEMO_CITIZEN_PHONE = "+919800000001"

# (category, ward number, hours ago, priority, final status, description)
DEMO_COMPLAINTS = [
    ("pipeline_burst", 7, 2, 96, "assigned", "Main pipeline burst, water flooding the road"),
    ("no_water_supply", 12, 30, 88, "in_progress", "No water supply for 3 days in our lane"),
    ("contaminated_water", 3, 8, 85, "in_progress", "Tap water is yellow and smells bad"),
    ("water_leakage", 15, 5, 71, "new", "Leakage near the school gate"),
    ("water_leakage", 9, 20, 58, "new", "Low pressure and a small leak at the valve"),
    ("pothole", 12, 26, 82, "assigned", "Big pothole near bus stop, two-wheelers falling at night"),
    ("pothole", 4, 60, 64, "new", "Pothole outside Tarabai Park garden"),
    ("road_damage", 11, 10, 45, "new", "Road surface broken after cable work"),
    ("fallen_tree", 9, 3, 77, "new", "Tree fell across the Rankala lake road"),
    ("garbage", 12, 30, 74, "new", "Garbage not collected for 5 days"),
    ("illegal_dumping", 7, 12, 52, "assigned", "Construction debris dumped on footpath"),
    ("streetlight", 12, 80, 40, "in_progress", "Street light not working on 3rd lane"),
    ("power_outage", 13, 4, 90, "new", "Power cut in the whole colony since morning"),
    ("drainage_overflow", 12, 22, 79, "new", "Drainage overflowing onto the road"),
    ("waterlogging", 2, 6, 68, "new", "Water collects near the underpass after rain"),
    ("stray_animals", 16, 40, 35, "new", "Stray dogs chasing children near the park"),
    ("other", 10, 1, 30, "new", "Broken bench in the public garden"),
]


# Real photos from the civic-v1 training data (open licences, see data/demo_photos/SOURCES.md).
# <category>-<n>.jpg are used in turn for any report of that category; <category>-<name>.jpg
# (e.g. the open manhole) only when a report asks for it. Categories without a file
# (no_water_supply, streetlight, ...) get none.
DEMO_PHOTO_DIR = Path(__file__).parent / "data" / "demo_photos"

# Recent reports for --demo-photos: (category, ward number, hours ago, status, description,
# specific photo or None).
RECENT_DEMO = [
    ("pothole", 1, 2, "new", "Deep pothole full of rain water near the bus stand", None),
    ("fallen_tree", 2, 4, "new", "Tree fell across the road after last night's wind", None),
    ("drainage_overflow", 3, 7, "assigned", "Drain chamber overflowing onto the main road", None),
    (
        "pipeline_burst",
        4,
        11,
        "in_progress",
        "Water pipeline cracked, water wasting since morning",
        None,
    ),
    ("garbage", 5, 15, "new", "Garbage bags piled on the footpath, not picked up for days", None),
    ("road_damage", 6, 20, "assigned", "Road surface broken and uneven, bikes skidding", None),
    ("illegal_dumping", 7, 24, "new", "Building debris dumped on the open plot by the road", None),
    ("water_leakage", 8, 29, "in_progress", "Pipe joint leaking, water spraying on the road", None),
    ("waterlogging", 9, 33, "new", "Road under water after rain, chamber overflowing", None),
    # the photo models file an open manhole under drainage (ml/vision/models.json)
    ("drainage_overflow", 10, 38, "new", "Open manhole without a lid on the footpath", "manhole"),
    ("pothole", 11, 44, "new", "Potholes near the school gate, vehicles swerving", None),
]


def demo_photo(category: str, n: int = 0, name: str | None = None) -> Path | None:
    if name:
        path = DEMO_PHOTO_DIR / f"{category}-{name}.jpg"
        return path if path.is_file() else None
    files = sorted(p for p in DEMO_PHOTO_DIR.glob(f"{category}-*.jpg") if p.stem[-1].isdigit())
    return files[n % len(files)] if files else None


def attach_demo_photo(complaint: Complaint, n: int = 0, name: str | None = None) -> bool:
    """Store a sample photo for the complaint's category as its photo. Caller commits."""
    path = demo_photo(complaint.category, n, name)
    if path is None:
        return False
    complaint.photo_path = save_complaint_photo(complaint.id, "photo", path.read_bytes(), "jpg")
    return True


def _demo_citizen(db: Session) -> User:
    citizen = db.scalar(select(User).where(User.phone == DEMO_CITIZEN_PHONE))
    if citizen is None:
        citizen = User(phone=DEMO_CITIZEN_PHONE, name="Demo Citizen", role="citizen", language="en")
        db.add(citizen)
        db.flush()
    return citizen


def _demo_progress(db: Session, complaint: Complaint, status: str, officers: dict) -> None:
    officer = officers.get(complaint.department)
    if status in ("assigned", "in_progress") and officer:
        update_complaint(db, complaint, officer, ComplaintUpdate(assigned_to_id=officer.id))
    if status == "in_progress" and officer:
        update_complaint(
            db, complaint, officer, ComplaintUpdate(status="in_progress", note="Team on site")
        )


def _backdate_events(db: Session, complaint: Complaint) -> None:
    """Timeline events are stamped "now"; a backdated demo report's own events move to its time."""
    db.flush()
    for event in db.scalars(
        select(TimelineEvent).where(TimelineEvent.complaint_id == complaint.id)
    ):
        event.created_at = complaint.created_at


def file_demo_report(
    db: Session,
    citizen: User,
    photo: Path,
    *,
    lat: float,
    lng: float,
    description: str,
    address: str,
    when: datetime,
) -> tuple[Complaint, Complaint | None]:
    """File a demo report the way the citizen app does: a camera photo taken on the spot,
    no category chosen, so the AI triage (YOLO, CLIP, keywords) decides. Caller commits."""
    image = photo.read_bytes()
    accuracy_m = 8.0
    check = live_photo.check_live_photo(
        image,
        lat=lat,
        lng=lng,
        captured_at=when - timedelta(minutes=1),
        accuracy_m=accuracy_m,
        capture_source="camera",
        now=when,
    )
    complaint, merged_into = intake.file_complaint(
        db,
        citizen,
        image=image,
        extension="jpg",
        lat=lat,
        lng=lng,
        photo_check=check,
        description=description,
        address=address,
        accuracy_m=accuracy_m,
        created_at=when,
    )
    _backdate_events(db, complaint)
    rescore(complaint)  # it has been waiting since `when`
    return complaint, merged_into


def triage_demo_reports(db: Session) -> list[tuple[Complaint, str]]:
    """Demo reports stored before demo data went through the AI (photo but no `ai`): run the
    triage a citizen's photo gets and keep its result. A report nobody has started on moves to
    the AI's category (as if filed with it); one already in progress keeps its own.
    Returns (report, category before). Caller commits."""
    citizen = _demo_citizen(db)
    reports = db.scalars(
        select(Complaint)
        .where(Complaint.reporter_id == citizen.id, Complaint.photo_path.is_not(None))
        .order_by(Complaint.id)
    ).all()
    done = []
    for complaint in (c for c in reports if not c.ai):
        path = media.media_root() / complaint.photo_path
        if not path.is_file():
            continue
        triage = run_triage(
            db,
            image=path.read_bytes(),
            mime_type=mime_for(path.suffix.lstrip(".")),
            description=complaint.description,
            lat=complaint.lat,
            lng=complaint.lng,
        )  # its duplicate check finds the report itself: ignored
        before = complaint.category
        complaint.ai = triage.ai_info
        complaint.embedding = triage.embedding
        note = f"AI: {triage.category} ({round(100 * triage.confidence)}% confident)"
        if triage.category != before and complaint.status in REROUTABLE:
            note += f"; re-filed from {before}"
            if triage.department != complaint.department:
                complaint.assigned_to_id = None
                if complaint.status == "assigned":
                    complaint.status = "new"
                    add_event(
                        db,
                        complaint,
                        "status_changed",
                        from_status="assigned",
                        to_status="new",
                        note="Moved to another department",
                    )
            complaint.category = triage.category
            complaint.department = triage.department
        created = db.scalar(
            select(func.min(TimelineEvent.created_at)).where(
                TimelineEvent.complaint_id == complaint.id
            )
        )
        db.add(
            TimelineEvent(
                complaint_id=complaint.id,
                type="classified",
                note=note,
                created_at=created or complaint.created_at,
            )
        )
        rescore(complaint)
        done.append((complaint, before))
    return done


def seed_demo_photos(db: Session, places: int | None = None) -> tuple[int, int, int]:
    """(new recent reports, older reports given a photo, reports run through the AI).
    Recent reports are filed like a citizen's, once per two days; older open demo reports
    without a photo get one for their category; demo reports never checked by the AI are.
    `places` fixes the random spots (tests)."""
    citizen = _demo_citizen(db)
    now = datetime.now(UTC)
    texts = [row[4] for row in RECENT_DEMO]
    already = db.scalar(
        select(func.count(Complaint.id)).where(
            Complaint.reporter_id == citizen.id,
            Complaint.description.in_(texts),
            Complaint.created_at >= now - timedelta(days=2),
        )
    )
    added = 0
    if not already:
        wards = {w.number: w for w in db.scalars(select(Ward))}
        numbers = sorted(wards)
        officers = {u.department: u for u in db.scalars(select(User).where(User.role == "officer"))}
        rng = random.Random(places)
        # the row's category only picks the photo: the AI files the report
        for n, (category, ward_number, hours_ago, status, description, name) in enumerate(
            RECENT_DEMO
        ):
            photo = demo_photo(category, n, name)
            if photo is None:
                continue
            ward = wards.get(ward_number) or wards[numbers[(ward_number - 1) % len(numbers)]]
            complaint, merged_into = file_demo_report(
                db,
                citizen,
                photo,
                lat=ward.center_lat + rng.uniform(-0.0025, 0.0025),
                lng=ward.center_lng + rng.uniform(-0.0025, 0.0025),
                description=description,
                address=f"Near {ward.name}",
                when=now - timedelta(hours=hours_ago, minutes=rng.randint(0, 50)),
            )
            if merged_into is None:
                _demo_progress(db, complaint, status, officers)
            added += 1
    db.flush()  # sessions do not autoflush: the new reports' photos must be visible below

    older = db.scalars(
        select(Complaint)
        .where(
            Complaint.reporter_id == citizen.id,
            Complaint.photo_path.is_(None),
            Complaint.status.not_in(("closed", "rejected", "merged")),
        )
        .order_by(Complaint.id)
    ).all()
    given = sum(attach_demo_photo(complaint, i) for i, complaint in enumerate(older))
    db.flush()
    triaged = len(triage_demo_reports(db))
    db.commit()
    return added, given, triaged


def seed(db: Session) -> tuple[int, int]:
    added_wards = 0
    for shape in geo.load_shapes():
        ward = db.scalar(select(Ward).where(Ward.number == shape.number))
        if ward is None:
            ward = Ward(number=shape.number)
            db.add(ward)
            added_wards += 1
        # always in sync with the official boundaries file
        ward.name = shape.name
        ward.seats = shape.seats
        ward.areas = list(shape.areas)
        ward.center_lat, ward.center_lng = shape.center
    db.flush()

    ward_ids = {w.number: w.id for w in db.scalars(select(Ward))}
    password_hash = hash_secret(get_settings().seed_staff_password)
    added_users = 0
    for username, name, role, department, ward_number in STAFF:
        existing = db.scalar(select(User).where(User.username == username))
        if existing is not None and (
            OLD_REP_NAME.fullmatch(existing.name or "") or existing.name == "System Admin"
        ):
            existing.name = name  # older sample names ("Ward 12 Representative", "System Admin")
        if existing is None:
            db.add(
                User(
                    username=username,
                    name=name,
                    role=role,
                    department=department,
                    ward_id=ward_ids.get(ward_number) if ward_number else None,
                    password_hash=password_hash,
                    language="en",
                )
            )
            added_users += 1
    db.commit()
    return added_wards, added_users


def seed_demo(db: Session) -> int:
    """Sample complaints for trying the dashboard. Skipped if any complaints exist."""
    if db.scalar(select(func.count(Complaint.id))):
        return 0
    citizen = _demo_citizen(db)

    wards = {w.number: w for w in db.scalars(select(Ward))}
    officers = {u.department: u for u in db.scalars(select(User).where(User.role == "officer"))}
    rng = random.Random(42)
    now = datetime.now(UTC)

    numbers = sorted(wards)
    for n, (category, ward_number, hours_ago, priority, status, description) in enumerate(
        DEMO_COMPLAINTS
    ):
        # the sample list uses Kolhapur ward numbers; smaller councils wrap around
        ward = wards.get(ward_number) or wards[numbers[(ward_number - 1) % len(numbers)]]
        complaint = create_complaint(
            db,
            reporter=citizen,
            category=category,
            lat=ward.center_lat + rng.uniform(-0.002, 0.002),
            lng=ward.center_lng + rng.uniform(-0.002, 0.002),
            description=description,
            address=f"Near {ward.name}",
            created_at=now - timedelta(hours=hours_ago),
        )
        complaint.priority_score = priority  # stands in for the AI score until Phase 4
        attach_demo_photo(complaint, n)
        _demo_progress(db, complaint, status, officers)
    db.commit()
    return len(DEMO_COMPLAINTS)


HISTORY_SIZE = 400
HISTORY_DAYS = 240


def seed_history(db: Session) -> int:
    """Past complaints (closed, some late, some rejected) so the mayor dashboard and public
    stats have something to show. Skipped if complaints older than 30 days already exist."""
    now = datetime.now(UTC)
    if db.scalar(
        select(func.count(Complaint.id)).where(Complaint.created_at < now - timedelta(days=30))
    ):
        return 0
    citizen = db.scalar(select(User).where(User.phone == DEMO_CITIZEN_PHONE))
    if citizen is None:
        citizen = User(phone=DEMO_CITIZEN_PHONE, name="Demo Citizen", role="citizen", language="en")
        db.add(citizen)
        db.flush()

    rng = random.Random(7)
    wards = list(db.scalars(select(Ward)))
    # Some wards / departments are faster than others, so the heatmap and ranking differ.
    ward_speed = {w.id: rng.uniform(0.6, 1.6) for w in wards}
    officers = {u.department: u for u in db.scalars(select(User).where(User.role == "officer"))}
    categories = [c for c in load_constants()["categories"] if c != "other"]

    for _ in range(HISTORY_SIZE):
        ward = rng.choice(wards)
        created = now - timedelta(days=rng.uniform(31, HISTORY_DAYS), hours=rng.uniform(0, 24))
        complaint = create_complaint(
            db,
            reporter=citizen,
            category=rng.choice(categories),
            lat=ward.center_lat + rng.uniform(-0.003, 0.003),
            lng=ward.center_lng + rng.uniform(-0.003, 0.003),
            description=None,
            address=f"Near {ward.name}",
            created_at=created,
        )
        complaint.priority_score = rng.randint(15, 60)
        if rng.random() < 0.06:
            complaint.status = "rejected"
            continue
        officer = officers.get(complaint.department)
        if officer and rng.random() < (ward_speed[ward.id] - 1.0) * 0.6:
            # Slow wards keep a backlog: stuck for weeks, already with the mayor.
            complaint.status = "in_progress"
            complaint.assigned_to_id = officer.id
            complaint.sla_breached_at = created + timedelta(hours=complaint.sla_hours)
            complaint.sla_due_at = complaint.sla_breached_at + timedelta(hours=48)
            complaint.escalation_level = 2
            continue
        hours = complaint.sla_hours * ward_speed[ward.id] * rng.uniform(0.3, 1.3)
        complaint.status = "closed"
        complaint.resolved_at = created + timedelta(hours=hours)
        complaint.updated_at = complaint.resolved_at
        if hours > complaint.sla_hours:
            complaint.sla_breached_at = created + timedelta(hours=complaint.sla_hours)
            complaint.escalation_level = 1 if hours < complaint.sla_hours + 24 else 2
        if rng.random() < 0.7:
            rating = max(1, min(5, round(5.4 - ward_speed[ward.id] - rng.uniform(0, 1.2))))
            complaint.feedback = {
                "action": "confirm",
                "rating": rating,
                "comment": None,
                "created_at": complaint.resolved_at.isoformat(),
            }
    db.commit()
    return HISTORY_SIZE


def reset_staff_passwords(db: Session) -> int:
    """Give every staff account the password from SEED_STAFF_PASSWORD (citizens use OTP)."""
    result = db.execute(
        update(User)
        .where(User.role != "citizen")
        .values(password_hash=hash_secret(get_settings().seed_staff_password))
    )
    db.commit()
    return result.rowcount


def reset_demo(db: Session) -> int:
    """Delete every complaint (with its timeline, notifications and AI suggestions) and every
    announcement, and unblock citizens, so a demo starts from the same clean data each time.
    Wards, staff, citizens, sensors and readings are kept. Refuses to run in production."""
    if get_settings().is_production:
        raise SystemExit("Refusing to reset demo data: APP_ENV is production.")
    removed = db.scalar(select(func.count(Complaint.id))) or 0
    db.execute(update(Complaint).values(merged_into_id=None))
    for model in (StaffNotification, TimelineEvent, AiSuggestion, Complaint, Announcement):
        db.execute(delete(model))
    db.execute(
        update(User)
        .where(User.role == "citizen")
        .values(blocked_at=None, blocked_reason=None, language="en")
    )
    db.commit()
    return removed


if __name__ == "__main__":
    with SessionLocal() as session:
        wards, users = seed(session)
        print(f"Seed complete: {wards} wards and {users} staff users added.")
        if "--reset-staff-passwords" in sys.argv:
            print(f"Passwords reset for {reset_staff_passwords(session)} staff users.")
        if "--reset-demo" in sys.argv:
            print(f"Reset: {reset_demo(session)} complaints removed.")
            sys.argv += ["--demo", "--history"]
        if "--demo" in sys.argv:
            print(f"Demo data: {seed_demo(session)} complaints added.")
        if "--history" in sys.argv:
            print(f"History: {seed_history(session)} past complaints added.")
        if "--demo-photos" in sys.argv:
            added, given, triaged = seed_demo_photos(session)
            print(
                f"Demo photos: {added} recent reports filed through the AI, "
                f"{given} older reports got a photo, {triaged} older reports checked by the AI."
            )
