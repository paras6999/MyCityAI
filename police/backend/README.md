# police/backend — Police control room API (Phase 9)

FastAPI on port 9000, separate database and secrets. API: [docs/API.md §12](../../docs/API.md#12-police-system-api-internal).

```powershell
cd police\backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pip install -r requirements-ml.txt --extra-index-url https://download.pytorch.org/whl/cpu
copy .env.example .env      # set JWT_SECRET, EVIDENCE_KEY (see the comment), BRIDGE_SECRET = municipal BRIDGE_API_KEY
docker exec mycityai-db psql -U mycity -d postgres -c "CREATE DATABASE mycity_police"
.venv\Scripts\alembic upgrade head
.venv\Scripts\python -m app.seed
.venv\Scripts\python -m uvicorn app.main:app --port 9000
.venv\Scripts\python -m pytest
```

Cameras: `CAMERAS` in `.env` (`id|name|lat|lng|source;…`). For the demo the sources are free Pexels clips in `sample_cameras/` (not in git — download them again or use any traffic video); a real deployment uses `rtsp://` URLs.
Privacy: video stays in RAM; clips only with supervisor approval, encrypted, deleted after 30 days. No face recognition, no number plates.
