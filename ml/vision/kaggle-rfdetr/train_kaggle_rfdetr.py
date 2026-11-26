"""MyCityAI photo model: RF-DETR-Small (Apache 2.0) on civic-v1 — Kaggle script (GPU + Internet on).

Pushed with `kaggle kernels push -p ml/vision/kaggle-rfdetr`. Reads the same Kaggle dataset as
YOLOv8s v1 and the v1 kernel's output (its best model), so both are scored with ONE evaluation
(pycocotools, same 1,181 test photos) and the comparison is fair. Writes to /kaggle/working:
checkpoint_best_total.pth + sha256, comparison.json, comparison.md.

Why RF-DETR: more accurate than YOLO11/YOLO26 on COCO and built for fine-tuning small custom
datasets; Apache 2.0 (Nano–Large), so it can be sold without the AGPL issue of Ultralytics YOLO.
"""

import glob
import hashlib
import inspect
import json
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

EPOCHS = 30
WORK = Path("/kaggle/working")
TEMP = Path("/kaggle/temp")
OUT = WORK / "rfdetr"
START = time.time()

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "rfdetr[train,loggers]", "pycocotools", "ultralytics"], check=True)
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from pycocotools.coco import COCO  # noqa: E402
from pycocotools.cocoeval import COCOeval  # noqa: E402

import rfdetr  # noqa: E402
from rfdetr import RFDETRSmall  # noqa: E402

print("rfdetr", getattr(rfdetr, "__version__", "?"))

# ---------- dataset (same as v1) ----------
yamls = [y for y in glob.glob("/kaggle/input/**/data.yaml", recursive=True)]
if not yamls:
    archive = [z for z in glob.glob("/kaggle/input/**/*.zip", recursive=True) if "civic" in z][0]
    zipfile.ZipFile(archive).extractall(TEMP / "civic-v1")
    yamls = glob.glob(str(TEMP / "civic-v1" / "**" / "data.yaml"), recursive=True)
data_dir = TEMP / "civic-v1-data"
if not data_dir.exists():
    shutil.copytree(Path(yamls[0]).parent, data_dir)
NAMES = [
    "pothole", "road_crack", "garbage_pile", "overflowing_bin", "construction_debris", "fallen_tree",
    "broken_streetlight", "waterlogging", "drain_overflow", "open_manhole", "water_leak",
]  # fmt: skip
print("Dataset:", data_dir, sorted(p.name for p in data_dir.iterdir()))

# ---------- train ----------
model = RFDETRSmall()
kwargs = dict(dataset_dir=str(data_dir), epochs=EPOCHS, batch_size="auto", output_dir=str(OUT))
params = inspect.signature(model.train).parameters
extra = dict(early_stopping=True, early_stopping_patience=6)
if any(p.kind == p.VAR_KEYWORD for p in params.values()) or all(k in params for k in extra):
    kwargs.update(extra)
print("train", kwargs)
model.train(**kwargs)
print(f"training took {(time.time() - START) / 3600:.2f} h")

best = OUT / "checkpoint_best_total.pth"
final = WORK / "mycityai-rfdetr-small-v1.pth"
shutil.copy(best, final)
digest = hashlib.sha256(final.read_bytes()).hexdigest()
(WORK / "mycityai-rfdetr-small-v1.sha256").write_text(digest + "\n")
print("Model:", final, "sha256:", digest)

# ---------- one evaluation for both models ----------
test_imgs = sorted(p for p in (data_dir / "test" / "images").iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp", ".webp"})
gt = {"images": [], "annotations": [], "categories": [{"id": i, "name": n} for i, n in enumerate(NAMES)]}
for i, path in enumerate(test_imgs):
    w, h = Image.open(path).size
    gt["images"].append({"id": i, "file_name": path.name, "width": w, "height": h})
    label = data_dir / "test" / "labels" / (path.stem + ".txt")
    if label.exists():
        for line in label.read_text().split("\n"):
            parts = line.split()
            if len(parts) < 5:
                continue
            c, cx, cy, bw, bh = int(parts[0]), *map(float, parts[1:5])
            gt["annotations"].append({
                "id": len(gt["annotations"]) + 1, "image_id": i, "category_id": c, "iscrowd": 0,
                "bbox": [(cx - bw / 2) * w, (cy - bh / 2) * h, bw * w, bh * h], "area": bw * w * bh * h,
            })  # fmt: skip
gt_path = TEMP / "test_gt.json"
gt_path.write_text(json.dumps(gt))
coco_gt = COCO(str(gt_path))


def score(dets, label):
    if not dets:
        return {"model": label, "mAP50": 0.0, "mAP50_95": 0.0, "per_class_AP50": {}}
    coco_dt = coco_gt.loadRes(dets)
    ev = COCOeval(coco_gt, coco_dt, "bbox")
    ev.params.maxDets = [1, 10, 100]
    ev.evaluate()
    ev.accumulate()
    ev.summarize()
    prec = ev.eval["precision"]  # [iou, recall, class, area, maxdet]
    per_class = {}
    for k, cid in enumerate(ev.params.catIds):
        p = prec[0, :, k, 0, 2]
        p = p[p > -1]
        if len(coco_gt.getAnnIds(catIds=[cid])):
            per_class[NAMES[cid]] = round(float(p.mean()) if p.size else 0.0, 3)
    return {"model": label, "mAP50": round(float(ev.stats[1]), 3), "mAP50_95": round(float(ev.stats[0]), 3),
            "per_class_AP50": per_class}  # fmt: skip


def boxes_to_dets(i, xyxy, conf, cls):
    out = []
    for (x1, y1, x2, y2), s, c in zip(xyxy, conf, cls):
        out.append({"image_id": i, "category_id": int(c), "score": float(s),
                    "bbox": [float(x1), float(y1), float(x2 - x1), float(y2 - y1)]})  # fmt: skip
    return out


results = []

# RF-DETR (best checkpoint)
trained = RFDETRSmall(pretrain_weights=str(final)) if not hasattr(RFDETRSmall, "from_checkpoint") else RFDETRSmall.from_checkpoint(str(final))
name_to_id = {n: i for i, n in enumerate(NAMES)}
dets, t0 = [], time.time()
for i, path in enumerate(test_imgs):
    d = trained.predict(Image.open(path).convert("RGB"), threshold=0.001)
    names = d.data.get("class_name") if hasattr(d, "data") and d.data else None
    cls = [name_to_id.get(str(n), -1) for n in names] if names is not None else list(d.class_id)
    keep = [j for j, c in enumerate(cls) if 0 <= c < len(NAMES)]
    dets += boxes_to_dets(i, d.xyxy[keep], d.confidence[keep], np.array(cls)[keep])
ms = (time.time() - t0) / len(test_imgs) * 1000
r = score(dets, "RF-DETR-Small (Apache 2.0)")
r["ms_per_image_gpu"] = round(ms, 1)
results.append(r)

# YOLOv8s v1 (current production model), same images, same scoring
yolo_pt = [p for p in glob.glob("/kaggle/input/**/mycityai-yolov8s-v1.pt", recursive=True)]
if yolo_pt:
    from ultralytics import YOLO

    yolo = YOLO(yolo_pt[0])
    dets, t0 = [], time.time()
    for i, path in enumerate(test_imgs):
        res = yolo.predict(str(path), conf=0.001, iou=0.6, max_det=100, verbose=False)[0]
        b = res.boxes
        dets += boxes_to_dets(i, b.xyxy.cpu().numpy(), b.conf.cpu().numpy(), b.cls.cpu().numpy())
    r = score(dets, "YOLOv8s v1 (AGPL-3.0, in production)")
    r["ms_per_image_gpu"] = round((time.time() - t0) / len(test_imgs) * 1000, 1)
    results.append(r)
else:
    print("YOLO v1 weights not found in /kaggle/input — comparison has RF-DETR only")

(WORK / "comparison.json").write_text(json.dumps(results, indent=2))
rows = ["| Model | mAP@0.5 | mAP@0.5:0.95 | ms/image (T4) |", "|---|---|---|---|"]
rows += [f"| {r['model']} | {r['mAP50']} | {r['mAP50_95']} | {r.get('ms_per_image_gpu', '')} |" for r in results]
rows += ["", "| Class | " + " | ".join(r["model"].split(" (")[0] for r in results) + " |",
         "|---|" + "---|" * len(results)]  # fmt: skip
for n in NAMES:
    if any(n in r["per_class_AP50"] for r in results):
        rows.append(f"| {n} | " + " | ".join(str(r["per_class_AP50"].get(n, "")) for r in results) + " |")
(WORK / "comparison.md").write_text("\n".join(rows) + "\n")
print("\n".join(rows))
print(f"total {(time.time() - START) / 3600:.2f} h")
