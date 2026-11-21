"""Police backend settings (.env). Separate users, database and secrets from the municipal
system (docs/Rules.md): the only link is the one-way bridge."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

API_PREFIX = "/api/v1"
API_VERSION = "0.1.0"
ROOT = Path(__file__).resolve().parent.parent.parent  # police/backend


@dataclass(frozen=True)
class CameraConfig:
    id: str
    name: str
    lat: float
    lng: float
    source: str


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    database_url: str = "postgresql+psycopg://mycity:mycity@localhost:5433/mycity_police"
    cors_origins: str = "http://localhost:5174"

    jwt_secret: str = "dev-only-police-secret-change-me"
    access_token_minutes: int = 480  # one control-room shift
    seed_password: str = "police-dev"
    login_max_failures: int = 5
    login_lock_minutes: int = 15

    evidence_key: str = ""  # base64, 32 bytes; empty = dev key derived from jwt_secret
    evidence_dir: str = "evidence"
    evidence_retention_days: int = 30
    evidence_hold_minutes: int = 15
    buffer_seconds: int = 30

    municipal_bridge_url: str = "http://localhost:8000/api/v1/bridge"
    bridge_secret: str = "dev-bridge-key"

    analytics_enabled: bool = True
    analytics_fps: float = 4.0
    # Live view frame rate (only while someone is watching). The AI still runs at analytics_fps,
    # so a smooth picture does not cost model time.
    display_fps: float = 8.0
    display_max_width: int = 960
    yolo_model: str = "models/yolov8n-coco.pt"
    # Thresholds for text alerts (per camera, sustained for `alert_sustain_seconds`)
    congestion_vehicles: int = 6
    # 'slow' = median vehicle movement below this many pixels per second (640 px wide image)
    slow_pixels_per_second: float = 12.0
    crowd_people: int = 15
    alert_sustain_seconds: int = 8
    alert_cooldown_minutes: int = 5
    # Experimental rule (two overlapping, stopped vehicles). Off by default: stopped traffic at a
    # signal looks the same. Use the dashboard's 'Simulate' button to demo an accident.
    accident_rule: bool = False
    # Trained accident detector (ml/police/kaggle-accident). Empty = not used.
    accident_model: str = ""
    accident_classes: str = "accident"  # class names that mean an accident, comma-separated
    accident_threshold: float = 0.5
    accident_every_seconds: float = 1.0  # run the accident model this often per camera
    # Detections in a row before an accident alert (one passing frame is not enough)
    accident_min_hits: int = 3
    # Cameras where the accident model is switched on after testing (empty = all cameras).
    # Dense traffic can look like an accident to the v1 model, so it is enabled per camera.
    accident_cameras: str = ""
    cameras: str = ""
    # 'Test with your own video' (supervisor uploads a clip, analysed live as camera DEMO)
    demo_dir: str = "demo_uploads"
    demo_max_mb: int = 80

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def camera_list(self) -> list[CameraConfig]:
        result = []
        for part in self.cameras.split(";"):
            if not part.strip():
                continue
            cam_id, name, lat, lng, source = (p.strip() for p in part.split("|"))
            result.append(CameraConfig(cam_id, name, float(lat), float(lng), source))
        return result

    def path(self, value: str) -> Path:
        p = Path(value)
        return p if p.is_absolute() else ROOT / p


@lru_cache
def get_settings() -> Settings:
    return Settings()
