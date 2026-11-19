# Municipal backend (FastAPI + local AI models). Build context = repo root:
#   docker compose -f deploy/docker-compose.prod.yml build
# The app finds shared/constants.json and ml/*/models.json by walking up from
# municipal/backend, so the image keeps the same folder layout as the repo.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
# OpenCV (used by ultralytics) needs these two system libraries
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /repo/municipal/backend
COPY municipal/backend/requirements.txt municipal/backend/requirements-ml.txt ./
# CPU-only PyTorch: the VM has no GPU and the CUDA build is ~3 GB bigger
RUN pip install -r requirements.txt \
 && pip install -r requirements-ml.txt --extra-index-url https://download.pytorch.org/whl/cpu

COPY shared /repo/shared
COPY ml/vision/models.json /repo/ml/vision/models.json
COPY ml/forecasting/models.json /repo/ml/forecasting/models.json
COPY municipal/backend /repo/municipal/backend

EXPOSE 8000
# Bring the database schema up to date, create wards + staff accounts (idempotent), then serve. Caddy in front adds HTTPS.
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=*"]
