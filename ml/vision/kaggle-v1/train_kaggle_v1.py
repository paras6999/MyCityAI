"""MyCityAI photo model v1 — Kaggle script (GPU + Internet on).

Pushed with `kaggle kernels push -p ml/vision/kaggle-v1` (see kernel-metadata.json there).
Reads the private Kaggle dataset `mycityai-civic-v1` (built by build_dataset.py --name civic-v1)
and writes to /kaggle/working (the Output tab): the model, its sha256, test metrics, charts.
Small-data settings against the overfitting seen in v0 (ml/README.md): frozen backbone layers,
mixup, scale, early stopping.
"""

import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

RUN_NAME = "v1"
MODEL = "yolov8s.pt"
EPOCHS = 100
IMGSZ = 640
BATCH = 16
WORK = Path("/kaggle/working")
TEMP = Path("/kaggle/temp")

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "ultralytics"], check=True)
from ultralytics import YOLO  # noqa: E402

# Kaggle usually unpacks an uploaded zip; handle both cases.
yamls = glob.glob("/kaggle/input/**/data.yaml", recursive=True)
if not yamls:
    archive = glob.glob("/kaggle/input/**/*.zip", recursive=True)[0]
    zipfile.ZipFile(archive).extractall(TEMP / "civic-v1")
    yamls = glob.glob(str(TEMP / "civic-v1" / "**" / "data.yaml"), recursive=True)
src = Path(yamls[0]).parent
# Copy to a writable place so Ultralytics can cache labels.
data_dir = TEMP / "civic-v1-data"
if not data_dir.exists():
    shutil.copytree(src, data_dir)
data_yaml = data_dir / "data.yaml"
print("Dataset:", data_dir)
print((data_dir / "stats.json").read_text()[:2000])

runs = WORK / "runs"
model = YOLO(MODEL)  # COCO-pretrained (transfer learning)
model.train(
    data=str(data_yaml),
    epochs=EPOCHS, imgsz=IMGSZ, batch=BATCH, device=0,
    patience=20,                       # stop when validation stops improving
    freeze=10,                         # keep the COCO backbone; train the neck + head
    mixup=0.1, scale=0.5,              # stronger augmentation (small, unbalanced data)
    fliplr=0.5, flipud=0.0,            # no upside-down roads
    hsv_v=0.25, degrees=10,
    project=str(runs), name=RUN_NAME, exist_ok=True, workers=4,
)

best = YOLO(str(runs / RUN_NAME / "weights" / "best.pt"))
report, summary = [], {}
for split in ("val", "test"):
    m = best.val(data=str(data_yaml), split=split, project=str(runs), name=f"{RUN_NAME}-{split}", exist_ok=True)
    summary[split] = {"map50": round(float(m.box.map50), 4), "map50_95": round(float(m.box.map), 4),
                      "precision": round(float(m.box.mp), 4), "recall": round(float(m.box.mr), 4), "per_class": {}}
    report.append(f"[{split}] mAP@0.5 = {m.box.map50:.3f}  mAP@0.5:0.95 = {m.box.map:.3f}  "
                  f"P = {m.box.mp:.3f}  R = {m.box.mr:.3f}")
    for i, name in best.names.items():
        if i in m.box.ap_class_index:
            k = list(m.box.ap_class_index).index(i)
            summary[split]["per_class"][name] = round(float(m.box.ap50[k]), 4)
            report.append(f"    {name:20s} mAP@0.5 = {m.box.ap50[k]:.3f}")
        else:
            report.append(f"    {name:20s} (no {split} boxes)")
text = "\n".join(report)
print(text)
(WORK / "test_metrics.txt").write_text(text + "\n")
(WORK / "metrics.json").write_text(json.dumps(summary, indent=2))

final = WORK / f"mycityai-yolov8s-{RUN_NAME}.pt"
shutil.copy(runs / RUN_NAME / "weights" / "best.pt", final)
digest = hashlib.sha256(final.read_bytes()).hexdigest()
(WORK / f"mycityai-yolov8s-{RUN_NAME}.sha256").write_text(digest + "\n")
print("Model:", final, "sha256:", digest)
os.system(f"du -sh {WORK}")
