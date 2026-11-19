# Police control-room backend for the online demo. Build context = repo root.
# Live YOLO analytics is OFF online (ANALYTICS_ENABLED=false in deploy/police.env): cameras play,
# drills, evidence and the bridge work. Full analytics runs on a bigger server or the laptop.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /repo/police/backend
COPY police/backend/requirements.txt ./
RUN pip install -r requirements.txt
COPY police/backend ./

EXPOSE 9000
# schema + accounts/cameras (idempotent), then serve
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 9000 --proxy-headers --forwarded-allow-ips=*"]
