# 🧪 ml — training & evaluation

Notebooks and scripts for the AI models. **No datasets or weights in git** — store them on Google Drive / Hugging Face and list links here.

**Start with [docs/ML.md](../docs/ML.md)** — which classes to train, datasets, labelling, Colab training, and how to deploy a model to the backend via [`vision/models.json`](vision/models.json).

| Folder | Model | Used by |
|---|---|---|
| `vision/` | YOLOv8: potholes, garbage, waterlogging (complaints); accidents, congestion, crowds (police) | municipal + police backends |
| `nlp/` | Complaint classifier (Sentence-BERT all-MiniLM-L6-v2) | municipal backend |
| `forecasting/` | LSTM demand forecast, Isolation Forest anomalies (simulated sensors) — see [forecasting/README.md](forecasting/README.md) | municipal backend |

## Datasets (add links)
| Dataset | Link | Notes |
|---|---|---|
| RDD2022, **India images only** (7,706 photos, YOLO export) | https://huggingface.co/datasets/dronefreak/RDD2022 | **CC BY-SA 4.0** — cite the RDD2022 paper (Arya et al., 2022). D00/D10/D20 → `road_crack`. **Its India "pothole" (class 3) boxes are faded lane markings — checked by eye, dropped.** Used in civic-v0 for cracks only |
| Ryukijano/Pothole-detection-Yolov8 (HF, from Roboflow `project-ssayl/potholes-detection-d4rma`) | https://huggingface.co/datasets/Ryukijano/Pothole-detection-Yolov8 | HF card: OpenRAIL; Roboflow source: CC BY 4.0. ~665 photos → `pothole`. Used in civic-v0 |
| Garbage pile (Roboflow Universe) | | |
| Fallen tree (Roboflow Universe) | | |
| Waterlogging / flood (Roboflow Universe) | | |
| ~~keremberke/garbage-object-detection~~ | | **Not suitable**: single items (bottles, cardboard), not street garbage piles |
| ~~delima87/manhole_covers_dataset~~ | | **Not suitable**: closed manhole covers only (we need *open* manholes) |
| RWF-2000 (fights, police CCTV) | | Phase 9 |

## Trained weights (add links)
| Model | Version | Link | mAP / F1 |
|---|---|---|---|
| Pothole placeholder (peterhdd, Apache-2.0) — **retired 2026-10-15** | HF best.pt | https://huggingface.co/peterhdd/pothole-detection-yolov8 | pothole mAP@0.5 0.293 on civic-v0 test; false positive on hills |
| YOLOv8n COCO (animals only) | v8.3.0 | https://github.com/ultralytics/assets/releases | COCO |
| **mycityai-yolov8s-v0** (ours, **in use**) | v0 · sha256 `589689368f1d…bc3db` | *(add team Drive link)* — never commit `.pt` | mAP@0.5 **0.432** (pothole 0.345, road_crack 0.520) |
| mycityai-yolov8s-v1 (ours, all 11 classes) | — | *(when trained)* | *(fill in)* |

### v0 results (civic-v0 test split, 507 photos, never seen in training)
Trained on Kaggle (Tesla T4), YOLOv8s from COCO weights, 640 px, `ml/vision/train_kaggle.ipynb`.

| Class | Test photos | Boxes | Precision | Recall | mAP@0.5 | mAP@0.5:0.95 |
|---|---|---|---|---|---|---|
| all | 507 | 791 | 0.619 | 0.389 | 0.432 | 0.169 |
| pothole | 100 | 269 | 0.586 | 0.312 | 0.345 | 0.124 |
| road_crack | 347 | 522 | 0.651 | 0.465 | 0.520 | 0.214 |

Inference ~10.5 ms / photo on T4, ~300 ms on a laptop CPU.

**Placeholder vs ours — potholes only, same 100 test photos** (`ultralytics val`, pothole boxes only):

| Pothole model | Precision | Recall | mAP@0.5 | mAP@0.5:0.95 |
|---|---|---|---|---|
| HF placeholder | 0.439 | 0.335 | 0.293 | 0.119 |
| **mycityai v0** | **0.586** | 0.312 | **0.345** | **0.124** |

Caveat: part of the pothole test set comes from the same source as our training data (different photos), which favours our model a little. A test on our own Kolhapur photos is the fair comparison for v1.

**Real complaint photos** (backend, `min_confidence` 0.5): pothole photos → 2 potholes found (63–88 %); hills + repaired road → nothing (placeholder said "pothole 49 %"); unrelated street/bus photo → nothing (ours scores it 47 %, hence the 0.5 threshold).

**Next (v1):** more pothole data (Indian roads, Roboflow + Kolhapur photos) — pothole recall 0.31 is the weakest point — and the 9 missing classes.
