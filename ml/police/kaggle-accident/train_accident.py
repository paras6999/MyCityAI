"""Police accident detector — Kaggle script (GPU + Internet on).

v1: YOLOv8n with capped negatives (false alarms on dense traffic). v2 (this file): YOLOv8s with
all negatives. Trains on the public Kaggle dataset
"Road Accidents Detection (YOLO)" (vigorindustries/master-dataset, CDLA-Sharing 1.0).
That dataset has 88 classes; we keep ONE: `accident`. Images without an accident stay in as
negatives (empty labels), so the model learns to stay quiet on normal traffic.
Writes to /kaggle/working (Output tab): accident-yolov8n.pt, its sha256 and test metrics.
Used by police/backend (ACCIDENT_MODEL, ACCIDENT_CLASSES=accident).
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

WORK = Path("/kaggle/working")
DATA = Path("/kaggle/temp/accident-only")
NAME = "accident-v2"
SPLITS = {"train": "train", "valid": "val", "val": "val", "test": "test"}

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ultralytics"], check=True)
from ultralytics import YOLO  # noqa: E402

# 1) find every <split>/images folder that has a sibling labels folder, and the class names
roots = {}
names = None
for dirpath, dirnames, _ in os.walk("/kaggle/input"):
    p = Path(dirpath)
    if p.name in SPLITS and "images" in dirnames and "labels" in dirnames:
        roots.setdefault(SPLITS[p.name], []).append(p)
    for f in ("data.yaml",):
        if names is None and (p / f).exists():
            cfg = yaml.safe_load((p / f).read_text())
            n = cfg.get("names")
            names = dict(enumerate(n)) if isinstance(n, list) else {int(k): v for k, v in n.items()}
accident_ids = {i for i, n in names.items() if str(n).lower() == "accident"}
print("splits found:", {k: [str(x) for x in v] for k, v in roots.items()})
print("accident class id(s):", accident_ids)

# 2) build a one-class copy (labels filtered, images linked)
stats = {}
seen = set()
for split, dirs in roots.items():
    out_img, out_lbl = DATA / split / "images", DATA / split / "labels"
    out_img.mkdir(parents=True, exist_ok=True)
    out_lbl.mkdir(parents=True, exist_ok=True)
    pos = neg = 0
    for d in dirs:
        for img in (d / "images").iterdir():
            key = (split, img.name)
            if key in seen:  # the dataset contains nested duplicate copies
                continue
            seen.add(key)
            lbl = d / "labels" / (img.stem + ".txt")
            lines = []
            if lbl.exists():
                for line in lbl.read_text().splitlines():
                    parts = line.split()
                    if parts and int(float(parts[0])) in accident_ids:
                        lines.append(" ".join(["0", *parts[1:5]]))
            # v2: keep ALL images without an accident as negatives (v1 capped them and then
            # mistook dense traffic for accidents)
            if not lines:
                neg += 1
            else:
                pos += 1
            os.symlink(img, out_img / img.name)
            (out_lbl / (img.stem + ".txt")).write_text("\n".join(lines))
    stats[split] = {"accident_images": pos, "other_images_kept": neg}
print("one-class dataset:", stats)

cfg = {"path": str(DATA), "train": "train/images", "val": "val/images", "names": {0: "accident"}}
if "test" in roots:
    cfg["test"] = "test/images"
(DATA / "data.yaml").write_text(yaml.safe_dump(cfg))

# 3) train from COCO weights
runs = WORK / "runs"
model = YOLO("yolov8s.pt")  # v2: bigger model, still CPU-friendly at 1 run/s
model.train(
    data=str(DATA / "data.yaml"),
    epochs=80, imgsz=640, batch=32, device=0, patience=20,
    mixup=0.1, scale=0.5, fliplr=0.5, flipud=0.0, hsv_v=0.3, degrees=5,
    project=str(runs), name=NAME, exist_ok=True, workers=4,
)  # fmt: skip

best_path = runs / NAME / "weights" / "best.pt"
best = YOLO(str(best_path))
summary = {"dataset": "vigorindustries/master-dataset (accident class only)", "images": stats}
for split in ("val", "test"):
    if split not in cfg:
        continue
    m = best.val(data=str(DATA / "data.yaml"), split=split, imgsz=640, device=0, plots=False)
    summary[split] = {
        "mAP50": round(float(m.box.map50), 3),
        "mAP50_95": round(float(m.box.map), 3),
        "precision": round(float(m.box.mp), 3),
        "recall": round(float(m.box.mr), 3),
    }
out = WORK / "accident-yolov8s-v2.pt"
shutil.copy(best_path, out)
summary["sha256"] = hashlib.sha256(out.read_bytes()).hexdigest()
(WORK / "accident_metrics.json").write_text(json.dumps(summary, indent=2))
print(json.dumps(summary, indent=2))
