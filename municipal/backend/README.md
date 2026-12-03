# ⚙ municipal/backend — Municipal API + AI Agents

**Owner:** Paras · **Stack:** Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL, LangGraph · **Port:** 8000

Implements everything in [docs/API.md](../../docs/API.md) except §12 (police).

## Planned structure
```
backend/
├── app/
│   ├── main.py
│   ├── core/          config.py, security.py (JWT, roles), db.py, errors.py
│   ├── models/        SQLAlchemy models
│   ├── schemas/       Pydantic models — names match API.md
│   ├── routes/        auth, citizen*, complaints_staff, ward, mayor, announcements, stats, insights, bridge, ws
│   ├── services/      status transitions, SLA, push (FCM), media
│   └── agents/        orchestrator, classifier, vision, verification, escalation, announcement, utilities, insights
├── alembic/
├── tests/
├── requirements.txt
└── .env.example
```
`*` `routes/citizen.py` + `schemas/citizen.py` may also be edited by the citizen-app owner via PR.

## Getting started
Run all commands from `municipal/backend/`.

**1. Python environment**
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env
```

**2. Database (PostgreSQL in Docker)** — start Docker Desktop, then from the repo root:
```bash
docker compose up -d db
```
The API also starts without a database; `/health` then reports `"database": "unavailable"`.

**3. Run the API**
```bash
uvicorn app.main:app --reload --port 8000
```
- Health check: http://localhost:8000/api/v1/health
- Interactive API docs: http://localhost:8000/docs
- From a phone on the same Wi-Fi: `uvicorn app.main:app --reload --host 0.0.0.0 --port 8000`, then use `http://<laptop-ip>:8000`

**4. Tests & lint**
```bash
pytest
ruff check . && ruff format .
```

**5. Create tables and sample data** (needs the database from step 2)
```bash
alembic upgrade head
python -m app.seed
```
The seed adds 20 sample wards and these staff accounts (password = `SEED_STAFF_PASSWORD` from `.env`):

| Username | Role |
|---|---|
| `admin` | admin |
| `mayor` | mayor |
| `officer.water`, `officer.roads`, `officer.waste`, `officer.electricity`, `officer.drainage`, `officer.health` | officer (one per department) |
| `head.water`, `head.roads`, `head.waste`, `head.electricity`, `head.drainage`, `head.health` | dept_head (head of department) |
| `wardrep.7`, `wardrep.11`, `wardrep.12`, `wardrep.16` | ward_rep |

Citizens log in with any phone number; in development the OTP is always `DEV_OTP` (default `123456`).

Optional demo data (a demo citizen `+919800000001` and 17 sample complaints across departments and wards):
```bash
python -m app.seed --demo
```
Sample complaints get a real photo for their category (`app/data/demo_photos`, credits in its `SOURCES.md`).
On a server that already has data, add 11 recent reports with photos (once per two days) and give older open demo reports a photo:
```bash
python -m app.seed --demo-photos
```
The recent reports are filed like a citizen's (`app/services/intake.py`, the same code as `POST /citizen/complaints`): the photo and description go through the AI triage (YOLO → CLIP → Gemini if configured → keywords) with no category chosen, so the AI picks the category, priority and summary, and duplicates are merged. Older demo reports that have a photo but no AI result get the same check; one that nobody has started on moves to the AI's category.
Uploaded photos are saved under `MEDIA_DIR` (default `media/`, git-ignored) and served at `/media/...`.

**Photo detection (YOLO, free, offline):**
```bash
pip install -r requirements-ml.txt --extra-index-url https://download.pytorch.org/whl/cpu
```
On first start the backend downloads the models listed in `ml/vision/models.json` into `models/` (git-ignored; SHA-256 checked) and warms them up. Without these packages the backend still works and falls back to Gemini / keywords. To use the team's trained model see [docs/ML.md](../../docs/ML.md).

**AI (Gemini):** create a free key at https://aistudio.google.com/apikey and set `GEMINI_API_KEY` in `.env`. Without a key (or if Gemini fails) complaints are still classified by the keyword fallback in `app/agents/fallback.py`. The pipeline lives in `app/agents/` (see `orchestrator.py`). Tests never call the real API.

**6. New migration after changing models**
```bash
alembic revision --autogenerate -m "describe change"
alembic upgrade head
```

## Conventions
- Raise `APIError(status, "CODE", "message")` from `app/core/errors.py` — all errors use the API.md format.
- Routes are mounted under `/api/v1` in `app/main.py`.
- New models: subclass `Base` from `app/models/base.py` and import them in `app/models/__init__.py` so Alembic sees them.
- Protect routes with `CurrentUser` (any logged-in user) or `Depends(require_role("officer", ...))` from `app/core/security.py`.
- Tests use an in-memory SQLite DB with seed data (`tests/conftest.py`), so `pytest` needs no database.
