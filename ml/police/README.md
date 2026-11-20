# Police models

Used by `police/backend` (video analytics in RAM, docs/Architecture.md §5.4).

| Model | Use | Source |
|---|---|---|
| `yolov8n-coco.pt` | vehicles + people (counts, congestion, crowd) | Ultralytics COCO, no training |
| `accident-yolov8n.pt` (v1) | accident (one class) | trained here: `kaggle-accident/train_accident.py` |

## Accident model v1 (2026-11-20)
Dataset: Kaggle `vigorindustries/master-dataset` "Road Accidents Detection (YOLO)" (CDLA-Sharing 1.0), 88 classes → kept only `accident`.
Train 2,097 accident + 3,195 other images; val 314 + 521; test 324 + 536. YOLOv8n from COCO, 60 epochs, Kaggle T4.

| Split | mAP@0.5 | mAP@0.5:0.95 | Precision | Recall |
|---|---|---|---|---|
| val | 0.811 | 0.543 | 0.735 | 0.793 |
| test | 0.652 | 0.374 | 0.771 | 0.568 |

sha256 `f8b69991ac2a145f5e1f6a4f6d49bcdd0bad7443c5047356ed711e112a699969`

**On our demo videos** (1 frame/s, conf ≥ 0.5): wrecked car on a street detected in 15/21 s; a drone (top-down) highway accident 0/11 s (not in the training data); but dense normal traffic also triggered it (busy intersection 9/11 s, traffic jam 14/40 s).
So v1 is enabled **per camera** (`ACCIDENT_CAMERAS`) only where it was tested, with threshold 0.6 and 3 detections in a row (`ACCIDENT_MIN_HITS`).

**v2 (training):** YOLOv8s, all non-accident images kept as negatives (v1 capped them), 80 epochs — aimed at the dense-traffic false alarms. Re-test on the demo videos before enabling it on all cameras.
