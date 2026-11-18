"""Video analytics, in RAM only (docs/Architecture.md §5.4).

One thread per camera reads frames (a video file looped as a stand-in for CCTV, or an rtsp://
URL), runs the pretrained COCO YOLO model a few times a second and turns what it counts into
TEXT alerts: congestion (many slow vehicles), crowd (many people), and an experimental
possible-accident rule. Nothing is written to disk: the last `buffer_seconds` of frames live in a
rolling RAM buffer, so a supervisor can still approve saving a clip of an alert (services/evidence).
No face recognition, no number-plate reading.
"""

import logging
import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.core.config import CameraConfig, get_settings

logger = logging.getLogger(__name__)

PERSON = 0
VEHICLES = {1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
# Rough scale for a 640 px wide street camera, to turn pixel motion into an estimated speed.
# Uncalibrated: shown as an estimate only.
METRES_PER_PIXEL = 0.05


@dataclass
class Frame:
    at: float  # unix time
    jpeg: bytes


@dataclass
class Observation:
    vehicles: int
    people: int
    moving_px: float | None  # median vehicle movement between samples, pixels
    speed_kmph: float | None
    boxes: list = field(default_factory=list)  # (x1, y1, x2, y2, cls, still)


AlertCallback = Callable[[str, str, float, dict, list[Frame], bool], None]


def iou(a, b) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union else 0.0


class Rules:
    """Sustained conditions -> one alert, then a cooldown (pure logic, unit-tested)."""

    def __init__(
        self, sustain_s: float, cooldown_s: float, vehicles: int, people: int, accident=False
    ):
        self.sustain_s, self.cooldown_s = sustain_s, cooldown_s
        self.accident = accident
        self.vehicles, self.people = vehicles, people
        self.since: dict[str, float | None] = {"congestion": None, "crowd": None, "accident": None}
        self.last_alert: dict[str, float] = {}

    def check(self, obs: Observation, now: float) -> list[tuple[str, float, dict]]:
        slow = obs.moving_px is not None and obs.moving_px < 2.5
        conditions = {
            "congestion": obs.vehicles >= self.vehicles and slow,
            "crowd": obs.people >= self.people,
            # experimental: two overlapping vehicles that both stopped, while it is not a jam
            "accident": self.accident
            and (not slow or obs.vehicles < self.vehicles)
            and any(
                a[5] and b[5] and iou(a, b) > 0.3
                for i, a in enumerate(obs.boxes)
                for b in obs.boxes[i + 1 :]
                if a[4] in VEHICLES and b[4] in VEHICLES
            ),
        }
        fired = []
        for kind, active in conditions.items():
            if not active:
                self.since[kind] = None
                continue
            if self.since[kind] is None:
                self.since[kind] = now
            sustained = now - self.since[kind] >= self.sustain_s
            cooled = now - self.last_alert.get(kind, -math.inf) >= self.cooldown_s
            if sustained and cooled:
                self.last_alert[kind] = now
                details = {"vehicles": obs.vehicles, "people": obs.people}
                if obs.speed_kmph is not None:
                    details["est_speed_kmph"] = round(obs.speed_kmph, 1)
                confidence = {
                    "congestion": min(0.99, 0.6 + 0.03 * (obs.vehicles - self.vehicles)),
                    "crowd": min(0.99, 0.6 + 0.02 * (obs.people - self.people)),
                    "accident": 0.5,  # experimental rule
                }[kind]
                fired.append((kind, round(confidence, 2), details))
        return fired


class Detector:
    """One shared YOLO model; calls are serialised (CPU)."""

    def __init__(self, model_path: str):
        from ultralytics import YOLO  # optional dependency (requirements-ml.txt)

        self.model = YOLO(model_path)
        self.lock = threading.Lock()

    def detect(self, frame):
        with self.lock:
            result = self.model.predict(
                frame, imgsz=640, conf=0.35, classes=[PERSON, *VEHICLES], verbose=False
            )[0]
        out = []
        for box, cls in zip(result.boxes.xyxy.tolist(), result.boxes.cls.tolist(), strict=False):
            out.append((*box, int(cls)))
        return out


class CameraWorker(threading.Thread):
    def __init__(self, cam: CameraConfig, detector: Detector | None, on_alert: AlertCallback):
        super().__init__(name=f"camera-{cam.id}", daemon=True)
        s = get_settings()
        self.cam, self.detector, self.on_alert = cam, detector, on_alert
        self.fps = s.analytics_fps
        self.buffer: deque[Frame] = deque(maxlen=max(1, int(s.buffer_seconds * self.fps)))
        self.latest: Frame | None = None
        self.observation: Observation | None = None
        self.rules = Rules(
            s.alert_sustain_seconds, s.alert_cooldown_minutes * 60,
            s.congestion_vehicles, s.crowd_people, s.accident_rule,
        )  # fmt: skip
        self.online = False
        self.stop_event = threading.Event()
        self._prev_centres: list[tuple[float, float]] = []

    # --- RAM buffer access (evidence, simulated alerts) ---------------------------------
    def snapshot(self) -> list[Frame]:
        return list(self.buffer)

    def simulate(self, kind: str) -> None:
        obs = self.observation or Observation(0, 0, None, None)
        details = {"vehicles": obs.vehicles, "people": obs.people}
        self.on_alert(self.cam.id, kind, 0.9, details, self.snapshot(), True)

    # --- loop ------------------------------------------------------------------------
    def _movement(self, boxes) -> tuple[float | None, list]:
        centres = [((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for b in boxes if b[4] in VEHICLES]
        moves, flagged = [], []
        for b in boxes:
            still = False
            if b[4] in VEHICLES and self._prev_centres:
                c = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
                d = min(math.dist(c, p) for p in self._prev_centres)
                if d < 40:  # same vehicle (nearest centre)
                    moves.append(d)
                    still = d < 1.0
            flagged.append((*b[:5], still))
        self._prev_centres = centres
        if not moves:
            return None, flagged
        moves.sort()
        return moves[len(moves) // 2], flagged

    def _annotate(self, frame, obs: Observation):
        import cv2

        for x1, y1, x2, y2, cls, _ in obs.boxes:
            colour = (80, 200, 255) if cls == PERSON else (60, 220, 120)
            cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), colour, 1)
        stamp = datetime.now(UTC).astimezone().strftime("%d-%m %H:%M:%S")
        text = f"{self.cam.id}  vehicles {obs.vehicles}  people {obs.people}  {stamp}"
        cv2.rectangle(frame, (0, 0), (frame.shape[1], 22), (17, 26, 46), -1)
        cv2.putText(frame, text, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (226, 232, 240), 1)
        return frame

    def run(self) -> None:
        import cv2

        source = (
            str(get_settings().path(self.cam.source))
            if "://" not in self.cam.source
            else self.cam.source
        )
        while not self.stop_event.is_set():
            cap = cv2.VideoCapture(source)
            if not cap.isOpened():
                self.online = False
                logger.warning("Camera %s: cannot open %s, retrying", self.cam.id, self.cam.source)
                self.stop_event.wait(10)
                continue
            self.online = True
            video_fps = cap.get(cv2.CAP_PROP_FPS) or 25
            step = max(1, round(video_fps / self.fps))
            index = 0
            while not self.stop_event.is_set():
                started = time.time()
                ok, frame = cap.read()
                if not ok:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)  # loop the sample video
                    continue
                index += 1
                if index % step:
                    continue
                boxes = self.detector.detect(frame) if self.detector else []
                moving, flagged = self._movement(boxes)
                speed = moving * METRES_PER_PIXEL * self.fps * 3.6 if moving is not None else None
                obs = Observation(
                    vehicles=sum(1 for b in boxes if b[4] in VEHICLES),
                    people=sum(1 for b in boxes if b[4] == PERSON),
                    moving_px=moving,
                    speed_kmph=speed,
                    boxes=flagged,
                )
                self.observation = obs
                ok, jpeg = cv2.imencode(
                    ".jpg", self._annotate(frame, obs), [cv2.IMWRITE_JPEG_QUALITY, 70]
                )
                if ok:
                    shot = Frame(time.time(), jpeg.tobytes())
                    self.latest = shot
                    self.buffer.append(shot)
                for kind, confidence, details in self.rules.check(obs, time.time()):
                    try:
                        self.on_alert(
                            self.cam.id, kind, confidence, details, self.snapshot(), False
                        )
                    except Exception:
                        logger.exception("Camera %s: alert handling failed", self.cam.id)
                # keep roughly real time for a file source
                self.stop_event.wait(max(0.0, 1 / self.fps - (time.time() - started)))
            cap.release()
        self.online = False


class CameraManager:
    def __init__(self) -> None:
        self.workers: dict[str, CameraWorker] = {}

    def start(self, on_alert: AlertCallback) -> None:
        settings = get_settings()
        detector = None
        if settings.analytics_enabled:
            try:
                detector = Detector(str(settings.path(settings.yolo_model)))
            except Exception:
                logger.exception("YOLO not available: cameras run without detection")
        for cam in settings.camera_list:
            worker = CameraWorker(cam, detector, on_alert)
            self.workers[cam.id] = worker
            worker.start()
        logger.info(
            "Started %d camera(s), detection %s", len(self.workers), "on" if detector else "off"
        )

    def stop(self) -> None:
        for worker in self.workers.values():
            worker.stop_event.set()

    def get(self, camera_id: str) -> CameraWorker | None:
        return self.workers.get(camera_id)


cameras = CameraManager()
