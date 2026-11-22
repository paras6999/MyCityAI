"""MyCityAI police control-room backend (:9000). Separate from the municipal system; the only
link is the one-way bridge (services/bridge.py)."""

import asyncio
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import API_PREFIX, API_VERSION, get_settings
from app.core.errors import register_error_handlers
from app.routes import api
from app.services import alerts, evidence
from app.services.analytics import cameras
from app.services.realtime import hub

logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s - %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


def _housekeeping(stop: threading.Event) -> None:
    while not stop.wait(60):
        try:
            with alerts.session_factory() as db:
                result = evidence.housekeeping(db)
            if any(result.values()):
                logger.info("Evidence housekeeping: %s", result)
        except Exception:
            logger.exception("Evidence housekeeping failed")


def _resume_demo_video() -> None:
    """After a restart: play an uploaded demo video again, or hide its tile if the file is gone
    (uploads are not kept when the container is rebuilt)."""
    from app.core.config import CameraConfig
    from app.models import Camera
    from app.services.analytics import DEMO_ID

    try:
        with alerts.session_factory() as db:
            row = db.get(Camera, DEMO_ID)
            if row is None or not row.enabled:
                return
            files = sorted(get_settings().path(get_settings().demo_dir).glob("demo-*"))
            if files:
                cameras.start_demo(
                    CameraConfig(DEMO_ID, row.name, row.lat, row.lng, str(files[-1])),
                    alerts.on_camera_alert,
                )
            else:
                row.enabled = False
                db.commit()
    except Exception:
        logger.exception("Could not resume the demo video")


@asynccontextmanager
async def lifespan(app: FastAPI):
    hub.bind_loop(asyncio.get_running_loop())
    stop = threading.Event()
    if get_settings().camera_list:
        cameras.start(alerts.on_camera_alert)
        _resume_demo_video()
    threading.Thread(target=_housekeeping, args=(stop,), daemon=True, name="housekeeping").start()
    yield
    stop.set()
    cameras.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="MyCityAI Police Control Room API", version=API_VERSION, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    app.include_router(api.router, prefix=API_PREFIX)
    app.include_router(api.ws_router)
    return app


app = create_app()
