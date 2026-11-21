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
DEMO_ID = "DEMO"  # camera made from an uploaded test video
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
    moving_pps: float | None = None  # the same movement in pixels per second
    accident_conf: float | None = None  # trained accident model, highest confidence
    accident_boxes: list = field(default_factory=list)  # (x1, y1, x2, y2, conf)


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
        self, sustain_s: float, cooldown_s: float, vehicles: int, people: int, accident=False,
        slow_pps: float = 12.0, accident_threshold: float = 0.5,
    ):  # fmt: skip
        self.sustain_s, self.cooldown_s = sustain_s, cooldown_s
        self.accident = accident
        self.slow_pps, self.accident_threshold = slow_pps, accident_threshold
        self.vehicles, self.people = vehicles, people
        self.since: dict[str, float | None] = {"congestion": None, "crowd": None, "accident": None}
        self.last_alert: dict[str, float] = {}

    def check(self, obs: Observation, now: float) -> list[tuple[str, float, dict]]:
        if obs.moving_pps is not None:
            slow = obs.moving_pps < self.slow_pps
        else:
            slow = obs.moving_px is not None and obs.moving_px < 2.5
        model_accident = obs.accident_conf is not None and obs.accident_conf >= self.accident_threshold
        conditions = {
            "congestion": obs.vehicles >= self.vehicles and slow,
            "crowd": obs.people >= self.people,
            # experimental: two overlapping vehicles that both stopped, while it is not a jam
            "accident": model_accident
            or self.accident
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
            # the trained accident model needs less time: two detections a few seconds apart
            need = 0.0 if kind == "accident" and model_accident else self.sustain_s
            sustained = now - self.since[kind] >= need
            cooled = now - self.last_alert.get(kind, -math.inf) >= self.cooldown_s
            if sustained and cooled:
                self.last_alert[kind] = now
                details = {"vehicles": obs.vehicles, "people": obs.people}
                if obs.speed_kmph is not None:
                    details["est_speed_kmph"] = round(obs.speed_kmph, 1)
                confidence = {
                    "congestion": min(0.99, 0.6 + 0.03 * (obs.vehicles - self.vehicles)),
                    "crowd": min(0.99, 0.6 + 0.02 * (obs.people - self.people)),
                    "accident": obs.accident_conf if model_accident else 0.5,
                }[kind]
                if kind == "accident":
                    details["source"] = "accident model" if model_accident else "experimental rule"
                fired.append((kind, round(confidence, 2), details))
        return fired


class Detector:
    """One shared YOLO model; calls are serialised (CPU)."""

    def __init__(self, model_path: str):
        from ultralytics import YOLO  # optional dependency (requirements-ml.txt)

        self.model = YOLO(model_path)
        self.lock = threading.Lock()

    def detect_named(self, frame, names: set[str], conf: float):
        """Boxes of the given class names (trained accident model): (x1, y1, x2, y2, conf)."""
        with self.lock:
            result = self.model.predict(frame, imgsz=640, conf=conf, verbose=False)[0]
        out = []
        for box, cls, c in zip(
            result.boxes.xyxy.tolist(), result.boxes.cls.tolist(), result.boxes.conf.tolist(), strict=False
        ):
            if str(self.model.names[int(cls)]).lower() in names:
                out.append((*box, float(c)))
        return out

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
    def __init__(
        self, cam: CameraConfig, detector: Detector | None, on_alert: AlertCallback,
        accident_detector: Detector | None = None,
    ):  # fmt: skip
        super().__init__(name=f"camera-{cam.id}", daemon=True)
        s = get_settings()
        self.cam, self.detector, self.on_alert = cam, detector, on_alert
        allowed = {c.strip() for c in s.accident_cameras.split(",") if c.strip()}
        on = not allowed or cam.id in allowed or cam.id == DEMO_ID
        self.accident_detector = accident_detector if on else None
        self.accident_min_hits = s.accident_min_hits
        self._accident_hits = 0
        self.accident_names = {n.strip().lower() for n in s.accident_classes.split(",") if n.strip()}
        self.accident_threshold = s.accident_threshold
        self.accident_every = s.accident_every_seconds
        self._accident: tuple[float, float | None, list] = (0.0, None, [])  # at, conf, boxes
        self.fps = s.analytics_fps
        self.buffer: deque[Frame] = deque(maxlen=max(1, int(s.buffer_seconds * self.fps)))
        self.display_fps = max(self.fps, s.display_fps)
        self.display_max_width = s.display_max_width
        self.viewed_at = 0.0  # last time a live view asked for a frame
        self.latest: Frame | None = None
        self.observation: Observation | None = None
        self.rules = Rules(
            s.alert_sustain_seconds, s.alert_cooldown_minutes * 60,
            s.congestion_vehicles, s.crowd_people, s.accident_rule,
            s.slow_pixels_per_second, s.accident_threshold,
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
        for x1, y1, x2, y2, conf in obs.accident_boxes:
            cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), (38, 38, 220), 2)
            cv2.putText(frame, f"ACCIDENT {conf:.2f}", (int(x1), max(34, int(y1) - 4)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (38, 38, 220), 1)  # fmt: skip
        stamp = datetime.now(UTC).astimezone().strftime("%d-%m %H:%M:%S")
        text = f"{self.cam.id}  vehicles {obs.vehicles}  people {obs.people}  {stamp}"
        cv2.rectangle(frame, (0, 0), (frame.shape[1], 22), (17, 26, 46), -1)
        cv2.putText(frame, text, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (226, 232, 240), 1)
        return frame

    def _publish(self, cv2, frame, obs: Observation, keep: bool) -> None:
        """Annotate, shrink for the live view, JPEG-encode. `keep` = also into the RAM buffer
        (analysed frames only, so the evidence buffer stays small)."""
        frame = self._annotate(frame, obs)
        if frame.shape[1] > self.display_max_width:
            scale = self.display_max_width / frame.shape[1]
            frame = cv2.resize(frame, (self.display_max_width, int(frame.shape[0] * scale)),
                               interpolation=cv2.INTER_AREA)  # fmt: skip
        ok, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if ok:
            shot = Frame(time.time(), jpeg.tobytes())
            self.latest = shot
            if keep:
                self.buffer.append(shot)

    def run(self) -> None:
        import cv2

        source = (
            str(get_settings().path(self.cam.source)) if "://" not in self.cam.source else self.cam.source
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
            # Show frames at display_fps; run the AI on every `analyse_every`-th shown frame.
            step = max(1, round(video_fps / self.display_fps))
            analyse_every = max(1, round(self.display_fps / self.fps))
            index = shown = 0
            while not self.stop_event.is_set():
                started = time.time()
                index += 1
                if index % step:
                    if not cap.grab():  # skipped frame: no need to decode it
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)  # loop the sample video
                    continue
                ok, frame = cap.read()
                if not ok:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)  # loop the sample video
                    continue
                analyse = shown % analyse_every == 0
                shown += 1
                if not analyse:
                    # in-between frame: only for the live view, and only if someone watches
                    if self.observation is not None and time.time() - self.viewed_at < 5:
                        self._publish(cv2, frame, self.observation, keep=False)
                    self.stop_event.wait(max(0.0, 1 / self.display_fps - (time.time() - started)))
                    continue
                boxes = self.detector.detect(frame) if self.detector else []
                if self.accident_detector and time.time() - self._accident[0] >= self.accident_every:
                    found = self.accident_detector.detect_named(
                        frame, self.accident_names, self.accident_threshold
                    )
                    best = max((b[4] for b in found), default=None)
                    self._accident_hits = self._accident_hits + 1 if best is not None else 0
                    # report only after enough detections in a row
                    if self._accident_hits < self.accident_min_hits:
                        best = None
                    self._accident = (time.time(), best, found)
                # a detection counts until the next accident-model run
                fresh = time.time() - self._accident[0] <= self.accident_every * 1.5
                accident_conf = self._accident[1] if fresh else None
                accident_boxes = self._accident[2] if fresh else []
                moving, flagged = self._movement(boxes)
                speed = moving * METRES_PER_PIXEL * self.fps * 3.6 if moving is not None else None
                obs = Observation(
                    vehicles=sum(1 for b in boxes if b[4] in VEHICLES),
                    people=sum(1 for b in boxes if b[4] == PERSON),
                    moving_px=moving,
                    speed_kmph=speed,
                    boxes=flagged,
                    moving_pps=moving * self.fps if moving is not None else None,
                    accident_conf=accident_conf,
                    accident_boxes=accident_boxes,
                )
                self.observation = obs
                self._publish(cv2, frame, obs, keep=True)
                for kind, confidence, details in self.rules.check(obs, time.time()):
                    try:
                        self.on_alert(self.cam.id, kind, confidence, details, self.snapshot(), False)
                    except Exception:
                        logger.exception("Camera %s: alert handling failed", self.cam.id)
                # keep roughly real time for a file source
                self.stop_event.wait(max(0.0, 1 / self.display_fps - (time.time() - started)))
            cap.release()
        self.online = False


class CameraManager:
    def __init__(self) -> None:
        self.workers: dict[str, CameraWorker] = {}
        self.detector: Detector | None = None
        self.accident: Detector | None = None
        self.on_alert: AlertCallback | None = None

    def start(self, on_alert: AlertCallback) -> None:
        settings = get_settings()
        detector = None
        if settings.analytics_enabled:
            try:
                detector = Detector(str(settings.path(settings.yolo_model)))
            except Exception:
                logger.exception("YOLO not available: cameras run without detection")
        accident = None
        if settings.analytics_enabled and settings.accident_model:
            path = settings.path(settings.accident_model)
            if path.exists():
                try:
                    accident = Detector(str(path))
                except Exception:
                    logger.exception("Accident model could not be loaded")
            else:
                logger.warning("ACCIDENT_MODEL %s not found: accident model off", path)
        self.detector, self.accident, self.on_alert = detector, accident, on_alert
        for cam in settings.camera_list:
            worker = CameraWorker(cam, detector, on_alert, accident)
            self.workers[cam.id] = worker
            worker.start()
        logger.info(
            "Started %d camera(s), detection %s, accident model %s",
            len(self.workers), "on" if detector else "off", "on" if accident else "off",
        )  # fmt: skip

    def stop(self) -> None:
        for worker in self.workers.values():
            worker.stop_event.set()

    def get(self, camera_id: str) -> CameraWorker | None:
        return self.workers.get(camera_id)

    def start_demo(self, cam: CameraConfig, on_alert: AlertCallback) -> CameraWorker:
        """Analyse an uploaded test video like a camera (replaces an earlier one)."""
        self.stop_demo()
        worker = CameraWorker(cam, self.detector, self.on_alert or on_alert, self.accident)
        self.workers[cam.id] = worker
        worker.start()
        return worker

    def stop_demo(self) -> bool:
        worker = self.workers.pop(DEMO_ID, None)
        if worker is None:
            return False
        worker.stop_event.set()
        worker.join(timeout=5)
        return True


cameras = CameraManager()
