from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

API_VERSION = "0.1.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    # Which municipal body this deployment serves: kmc | kagal | gadhinglaj (app/core/city.py)
    city: str = "kmc"
    database_url: str = "postgresql+psycopg://mycity:mycity@localhost:5433/mycity_municipal"
    # Browsers allowed to call the API: dashboard (Vite :5173) and the citizen app's web
    # build (Expo :8081). Comma-separated; add LAN addresses, e.g. "http://192.168.1.5:8081".
    # Phone apps (Expo Go / APK) are not browsers and do not need an entry.
    cors_origins: str = "http://localhost:5173,http://localhost:8081"

    jwt_secret: str = "dev-only-secret-change-me-in-production-please"
    access_token_minutes: int = 60
    refresh_token_days: int = 30

    otp_ttl_seconds: int = 300
    otp_resend_seconds: int = 30
    otp_max_attempts: int = 5
    # Staff accounts: lock after this many wrong passwords in a row, for this long
    login_max_failures: int = 5
    login_lock_minutes: int = 15
    dev_otp: str = "123456"
    # OTP by SMS (India: needs DLT registration of the sender and template with the provider).
    # none = no SMS: development uses DEV_OTP; production refuses OTP requests (503).
    sms_provider: str = "none"  # none | msg91 | twofactor
    sms_api_key: str | None = None
    # msg91: the DLT-approved OTP template id · twofactor: the template name
    sms_template: str | None = None
    # FastAPI's /docs, /redoc and /openapi.json; switch off on a public server
    api_docs: bool = True

    seed_staff_password: str = "mycity-dev"

    # Uploaded photos are stored here and served at /media
    media_dir: str = "media"
    # Optional override; defaults to <repo>/shared/constants.json
    constants_path: str | None = None

    # Push notifications via the Expo push service (works with Expo Go, no Firebase setup)
    push_enabled: bool = True
    expo_push_url: str = "https://exp.host/--/api/v2/push/send"

    # AI (Google Gemini, paid per call). Without a key the free local AI is used.
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.8-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    # fallback = ask Gemini only when neither the citizen nor our photo model knows the problem
    # always   = every photo (best summaries, highest cost) · off = never
    gemini_mode: Literal["fallback", "always", "off"] = "fallback"
    # Text embeddings for duplicate detection: local = free multilingual model on this server
    # (requirements-ml.txt), gemini = paid API, off = duplicates by place + category only
    embedding_backend: Literal["local", "gemini", "off"] = "local"
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    ai_timeout_seconds: int = 20

    # Local YOLO photo detection (needs requirements-ml.txt). Models: ml/vision/models.json
    vision_enabled: bool = True
    # Offline CLIP check when YOLO finds nothing: is this a civic photo at all (not a document,
    # selfie, screenshot, ...)? app/agents/photo_check.py
    scene_check_enabled: bool = True
    scene_model: str = "clip-ViT-B-32"
    scene_civic_threshold: float = 0.5  # below = "AI could not see a civic problem"
    scene_category_threshold: float = 0.5  # one civic description must win this clearly
    vision_models_file: str | None = None
    models_dir: str = "models"

    # Deployment rule: photos must be taken with the camera on the spot, geotagged and recent.
    # false = check and record problems but accept (development / testing with gallery photos)
    require_live_photos: bool = False
    # Demo only: accept complaints from outside the city limits and file them under the nearest
    # ward (to show the app away from the city). Keep false in real use.
    demo_any_location: bool = False
    max_photo_age_minutes: int = 15
    # 30 m: close to a ward line a vaguer fix could put the complaint in the wrong ward
    max_gps_accuracy_m: int = 30
    max_photo_distance_m: int = 100
    # Cameras store local time in EXIF; used when the photo has no time-zone offset (IST)
    photo_utc_offset_minutes: int = 330

    # Utilities agent: sensors send readings with this key (X-Sensor-Key header)
    sensor_api_key: str = "dev-sensor-key"
    # LSTM demand forecast (needs PyTorch + model from ml/forecasting); else seasonal forecast
    forecast_lstm_enabled: bool = True

    # Police bridge (API.md §11): shared secret for X-Bridge-Key and the HMAC signature.
    # Must be the same as BRIDGE_API_KEY in the police backend; change it in production.
    bridge_api_key: str = "dev-bridge-key"
    bridge_max_skew_seconds: int = 300  # X-Bridge-Timestamp must be this close to now

    # Fairness & abuse protection (API.md §6.13)
    daily_complaint_limit: int = 10  # complaints per citizen per 24 h
    appeal_days: int = 7  # citizen may appeal a rejection within this many days
    rejection_audit_rate: float = 0.1  # share of rejections sent to the ward rep for a check
    rereport_days: int = 30  # a new report near a rejected one within this time flags it

    # Background jobs (auto-close resolved complaints, SLA escalation)
    scheduler_enabled: bool = True
    scheduler_interval_seconds: int = 300
    # Daily auto-assignment of complaints no officer took (India time, HH:MM; "" = off)
    auto_assign_at: str = "09:00"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
