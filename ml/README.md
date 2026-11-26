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
| mycityai-yolov8s-v0 (ours, replaced by v1 on 2026-10-21) | v0 · sha256 `589689368f1d…bc3db` | *(add team Drive link)* — never commit `.pt` | mAP@0.5 **0.432** (pothole 0.345, road_crack 0.520) |
| **mycityai-yolov8s-v1** (ours, **in use**, 10 classes) | v1 · sha256 `1513053cfedb…ec549cd` | Kaggle notebook `agenticaismartcity/mycityai-yolov8s-v1` output | civic-v1 test mAP@0.5 **0.491**; on civic-v0 test 0.467 (v0 0.423) |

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

**Overfitting check** (same model on each split, CPU, 2026-10-15):

| Split | mAP@0.5 | Precision | Recall | pothole mAP@0.5 | road_crack mAP@0.5 |
|---|---|---|---|---|---|
| train (seen in training) | 0.961 | 0.926 | 0.896 | 0.989 | 0.933 |
| valid (never seen) | 0.447 | 0.534 | 0.431 | 0.341 | 0.553 |
| test (never seen) | 0.423 | 0.597 | 0.372 | 0.338 | 0.508 |

**v0 overfits**: near-perfect on training photos, ~0.42 on new ones. Worst for potholes (only 325 training boxes, 11 M-parameter model). Validation and test agree, so ~0.42 is a reliable estimate of real-world performance. Usable as a first version (beats the placeholder; the backend only trusts detections ≥ 0.5), not as the final model.

### v1 results (2026-10-21)
Trained on Kaggle (T4) with `ml/vision/train_kaggle_v1.py` on **civic-v1** (9,804 train / 1,773 valid / 1,181 test photos, 1,262 duplicate photos removed across sources; Qassim open-manhole set left out — synthetic pasted cut-outs). YOLOv8s, 640 px, `freeze=10`, `mixup=0.1`, `scale=0.5`, early stop: 95 epochs, best epoch 70.

**civic-v1 test (1,181 unseen photos), mAP@0.5 = 0.491** (P 0.629, R 0.461):
water_leak 0.807 · fallen_tree 0.728 · overflowing_bin 0.664 · construction_debris 0.645 · garbage_pile 0.565 · pothole 0.541 · road_crack 0.501 · waterlogging 0.332 · open_manhole 0.111 (1 test box) · drain_overflow 0.019 (1 test box). No data for broken_streetlight.

**Like-for-like with v0 — same civic-v0 photos (CPU, `ultralytics val`):**

| Model | test mAP@0.5 | pothole | road_crack | train mAP@0.5 | train − test gap |
|---|---|---|---|---|---|
| v0 | 0.423 | 0.338 | 0.508 | 0.961 | 0.54 |
| **v1** | **0.467** | **0.432** | 0.503 | 0.773 | **0.31** |

v1 is better on unseen photos and overfits much less. Weak: waterlogging; open_manhole and drain_overflow have too few test boxes to judge — need Kolhapur photos.

### RF-DETR-Small v1 vs YOLOv8s v1 (2026-11-26)
Kaggle T4, `ml/vision/kaggle-rfdetr/train_kaggle_rfdetr.py`: RF-DETR-Small (Apache 2.0), same civic-v1 data, 30 epochs (3.8 h).
Both models scored with **one** pycocotools evaluation on the same 1,181 civic-v1 test photos
(numbers differ slightly from Ultralytics' own `val`, e.g. YOLO v1 0.475 here vs 0.491 there).
Weights: Kaggle output of `agenticaismartcity/mycityai-rf-detr-small-v1` (`mycityai-rfdetr-small-v1.pth`, sha256 `0d31e802…166a7d`) — not in git.

| Model | mAP@0.5 | mAP@0.5:0.95 | ms/image (T4) | Licence |
|---|---|---|---|---|
| **RF-DETR-Small** | **0.530** | **0.286** | 40.6 | Apache 2.0 |
| YOLOv8s v1 (in production) | 0.475 | 0.218 | 23.6 | AGPL-3.0 |

Per class (AP@0.5, RF-DETR / YOLO): pothole **0.699** / 0.541 · road_crack 0.526 / 0.486 · garbage_pile 0.625 / 0.564 ·
overflowing_bin 0.718 / 0.665 · construction_debris 0.694 / 0.641 · fallen_tree **0.894** / 0.607 · water_leak 0.895 / 0.821 ·
waterlogging 0.246 / 0.241 · drain_overflow 0.001 / 0.016 · open_manhole 0.006 / 0.167 (both last two: 1 test box each — not meaningful).
Not yet in the backend; CPU speed on the VM still to measure before switching.

**Next (v1, planned in Phases.md):**
1. More data — above all 1,000–2,000+ pothole boxes from Indian roads (Roboflow + our Kolhapur photos) — and the 9 missing classes. Biggest fix.
2. Small-data training settings: `freeze=10` (keep COCO features), stronger augmentation (`mixup`, `copy_paste`, `scale`), try `yolov8n`.
3. Clean RDD India crack labels (its "pothole" boxes are already dropped).
4. Test on our own Kolhapur photos for a fair comparison.
