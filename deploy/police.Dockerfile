# Police control-room backend for the online demo. Build context = repo root.
# Live analytics at a low frame rate (ANALYTICS_FPS in deploy/police.env): COCO YOLO for vehicles and
# people, plus the trained accident model (models/accident-yolov8n.pt). CPU-only PyTorch.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /repo/police/backend
COPY police/backend/requirements.txt police/backend/requirements-ml.txt ./
RUN pip install -r requirements.txt \
 && pip install -r requirements-ml.txt --extra-index-url https://download.pytorch.org/whl/cpu
COPY police/backend ./

EXPOSE 9000
# schema + accounts/cameras (idempotent), then serve
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 9000 --proxy-headers --forwarded-allow-ips=*"]
