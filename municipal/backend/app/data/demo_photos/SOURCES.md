# Demo complaint photos

Sample photos for the demo complaints (`python -m app.seed --demo` / `--demo-photos`). They come from the
**civic-v1** training data (`ml/vision/data/civic-v1`, see `ml/README.md`), resized to at most 1280 px,
metadata removed; `garbage-1.jpg` is cropped to remove the camera's date stamp. They are not photos from Kagal
or Gadhinglaj. File name = `<category>-<n>.jpg` (used in turn for that category) or `<category>-<name>.jpg` (only when a demo report asks for it, e.g. the open manhole); category keys from `shared/constants.json`.

| File | Original file in civic-v1 | Source | Licence |
|---|---|---|---|
| `pothole-1.jpg` | `roboflow-pothole-gatech__243_jpg.rf.d616b2d986dc3b304589f5fb47fd0840.jpg` | Roboflow Universe, Pothole Detection — https://universe.roboflow.com (exported as agenticais-workspace/pothole-detection-mev9q-4j30n v1) | CC BY 4.0 |
| `pothole-2.jpg` | `roboflow-pothole-gatech__553_jpg.rf.38d489c9f62facde612baf6a6d3212c0.jpg` | Roboflow Universe, Pothole Detection — https://universe.roboflow.com (exported as agenticais-workspace/pothole-detection-mev9q-4j30n v1) | CC BY 4.0 |
| `road_damage-1.jpg` | `rdd2022-india__India_008597.jpg` | RDD2022, India images (Arya et al., 2022) — https://huggingface.co/datasets/dronefreak/RDD2022 | CC BY-SA 4.0 |
| `garbage-1.jpg` | `roboflow-bins-overflow__14faf7e935f17fb4d7d8e219e9e9d5a8.jpg` | Roboflow Universe, Bin overflow — https://universe.roboflow.com (exported as agenticais-workspace/bin-b4qnf-mudbe v1) | CC BY 4.0 |
| `illegal_dumping-1.jpg` | `roboflow-debris__e43a08e4f9d6ef4f2f263a455c8701d5.jpg` | Roboflow Universe, Debris detector — https://universe.roboflow.com (exported as agenticais-workspace/debris-detector-ynhka-j7shm v1) | CC BY 4.0 |
| `fallen_tree-1.jpg` | `roboflow-road-obstacles__437aa346de01482838a87a76ae1c574d.jpg` | Roboflow Universe, Road obstacle detection — https://universe.roboflow.com (exported as agenticais-workspace/road-obstacle-detection-6zwj5-vwfy4 v1) | CC BY 4.0 |
| `waterlogging-1.jpg` | `roboflow-drain-overflow__overflow-65-_jpg.rf.083427b7c09ce00d3b7bef74de067387.jpg` | Roboflow Universe, Drain overflow — https://universe.roboflow.com (exported as agenticais-workspace/drain-overflow-fz7b5 v1) | MIT |
| `drainage_overflow-1.jpg` | `roboflow-drain-overflow__IMG_6498_jpg.rf.85e2452ea78136a028e4ab1208d64ecc.jpg` | Roboflow Universe, Drain overflow — https://universe.roboflow.com (exported as agenticais-workspace/drain-overflow-fz7b5 v1) | MIT |
| `water_leakage-1.jpg` | `roboflow-pipe-burst__0197f516c94197e18f27a27a9b363d10.jpg` | Roboflow Universe, Pipe burst — https://universe.roboflow.com (exported as agenticais-workspace/pipe-burst-hste4 v1) | CC BY 4.0 |
| `pipeline_burst-1.jpg` | `roboflow-pipe-burst__0992e857dc94fbf56178a61801478696.jpg` | Roboflow Universe, Pipe burst — https://universe.roboflow.com (exported as agenticais-workspace/pipe-burst-hste4 v1) | CC BY 4.0 |
| `drainage_overflow-manhole.jpg` | `roboflow-drain-overflow__10_jpg.rf.3cc070950d79c85e1d5ba42a15cfe717.jpg` | Roboflow Universe, Drain overflow — https://universe.roboflow.com (exported as agenticais-workspace/drain-overflow-fz7b5 v1) | MIT |

CC BY / CC BY-SA: credit the source as above when showing these photos outside the project.
