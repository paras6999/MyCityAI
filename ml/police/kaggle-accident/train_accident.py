"""Police accident detector — Kaggle script (GPU + Internet on).

Trains YOLOv8n (small, so it runs on the CPU server) on the public Kaggle dataset
"Road Accidents Detection (YOLO)" (vigorindustries/master-dataset, CDLA-Sharing 1.0),
starting from COCO weights. Writes to /kaggle/working (Output tab): accident-yolov8n.pt,
its sha256, the class names and test metrics. Used by police/backend (ACCIDENT_MODEL).
"""

import glob
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

WORK = Path("/kaggle/working")
TEMP = Path("/kaggle/temp")
NAME = "accident-v1"

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ultralytics"], check=True)
from ultralytics import YOLO  # noqa: E402

yamls = sorted(glob.glob("/kaggle/input/**/data.yaml", recursive=True), key=len, reverse=True)
src = Path(yamls[0]).parent  # the innermost copy (the dataset has a nested duplicate yaml)
data_dir = TEMP / "accidents"
if not data_dir.exists():
    shutil.copytree(src, data_dir)
cfg = yaml.safe_load((data_dir / "data.yaml").read_text())
splits = {s: (data_dir / s / "images") for s in ("train", "valid", "test") if (data_dir / s / "images").exists()}
cfg.update({"path": str(data_dir), "train": "train/images", "val": "valid/images"})
if "test" in splits:
    cfg["test"] = "test/images"
cfg.pop("roboflow", None)
(data_dir / "data.yaml").write_text(yaml.safe_dump(cfg))
counts = {s: len(list(p.glob("*"))) for s, p in splits.items()}
print("classes:", cfg.get("names"), "images:", counts)

runs = WORK / "runs"
model = YOLO("yolov8n.pt")
model.train(
    data=str(data_dir / "data.yaml"),
    epochs=60, imgsz=640, batch=32, device=0, patience=15,
    mixup=0.1, scale=0.5, fliplr=0.5, flipud=0.0, hsv_v=0.3, degrees=5,
    project=str(runs), name=NAME, exist_ok=True, workers=4,
)  # fmt: skip

best_path = runs / NAME / "weights" / "best.pt"
best = YOLO(str(best_path))
summary = {"dataset": "vigorindustries/master-dataset", "images": counts, "classes": cfg.get("names")}
for split in ("val", "test"):
    if split == "test" and "test" not in cfg:
        continue
    m = best.val(data=str(data_dir / "data.yaml"), split=split, imgsz=640, device=0, plots=False)
    summary[split] = {
        "mAP50": round(float(m.box.map50), 3),
        "mAP50_95": round(float(m.box.map), 3),
        "precision": round(float(m.box.mp), 3),
        "recall": round(float(m.box.mr), 3),
        "per_class_mAP50": {str(best.names[i]): round(float(v), 3) for i, v in enumerate(m.box.ap50)},
    }
out = WORK / "accident-yolov8n.pt"
shutil.copy(best_path, out)
summary["sha256"] = hashlib.sha256(out.read_bytes()).hexdigest()
(WORK / "accident_metrics.json").write_text(json.dumps(summary, indent=2))
print(json.dumps(summary, indent=2))
