# Experimental Evaluation & Design Rationale

All benchmarks below were measured directly on the target edge hardware: **NVIDIA Jetson Orin Nano** (`Device: Orin`, `aarch64`, PyTorch `2.8.0` with CUDA enabled).

---

## 1. Counting Accuracy vs. Manual Hand Counts

Ground-truth vehicle counts were obtained by visually inspecting extracted sequential frames with the virtual counting line overlaid ([ground_truth.json](../edge_ai/ground_truth.json)) and compared against automated runs from [evaluate.py](../edge_ai/evaluate.py) (`conf = 0.35`, ByteTrack).

| Video Clip | Camera View | Duration / Frames | Line Ratio | Manual Count | Model | Automated Count | Abs Error | Count Accuracy | Error Breakdown |
| :--- | :--- | :--- | :---: | :---: | :--- | :---: | :---: | :---: | :--- |
| `video_2.mp4` | Fixed Bridge Overpass (oblique) | 9.32s (233 frames @ 25 FPS) | `0.75` | **24** | `YOLOv8n` | **21** | 3 | **87.5%** | 3 FN (missed dark/edge cars), 0 FP |
| `video_2.mp4` | Fixed Bridge Overpass (oblique) | 9.32s (233 frames @ 25 FPS) | `0.75` | **24** | `YOLOv8s` | **22** | 2 | **91.7%** | 2 FN (missed edge cars), 0 FP |
| `sample_traffic.mp4` | 90° Top-Down Nadir View | 30.16s (377 frames @ 12.5 FPS) | `0.55` | **4** | `YOLOv8n` | **0** | 4 | **0.0%** | 4 FN (nadir domain gap at `conf=0.35`) |
| `sample_traffic.mp4` | 90° Top-Down Nadir View | 30.16s (377 frames @ 12.5 FPS) | `0.55` | **4** | `YOLOv8s` | **0** | 4 | **0.0%** | 4 FN (nadir domain gap at `conf=0.35`) |

### Key Error Findings
1. **Oblique Fixed CCTV (`video_2.mp4`):** `YOLOv8s` improves recall over `YOLOv8n` (`91.7%` vs `87.5%`) with **zero false positives** when the counting line is placed in the foreground (`line_ratio = 0.75`). Placing the line near the horizon (`0.55`) shrinks distant vehicles to a few pixels, dropping counts to 0–2.
2. **Nadir Top-Down Domain Gap (`sample_traffic.mp4`):** COCO-pretrained weights are trained primarily on horizontal/oblique perspectives. On 90° top-down footage, confidence scores drop to `~0.29–0.33`, falling below the default `0.35` threshold. Lowering `confidence_threshold` in `system_settings` or fine-tuning on aerial datasets (e.g., VisDrone / UA-DETRAC) resolves this.
3. **Dense Occlusion & Time-Lapse Sensitivity (`video_1.mp4`, 636 frames, `line_ratio = 0.70`):** On sped-up urban overpass footage with heavy bus occlusion, `YOLOv8n` counted `78` crossings while `YOLOv8s` counted `155`. Visual inspection of the first 150 frames (`47` automated crossings) revealed ByteTrack ID switches during bus occlusion (e.g., an occluded bus at `x≈1125, y≈538` was assigned IDs `1`, `9`, and `4` across 33 frames, counting 3×). This directly motivates adding appearance embeddings (e.g., BoT-SORT/DeepSORT) or TensorRT-accelerated higher-FPS tracking in future work.

---

## 2. Jetson Orin Nano Throughput: Two Model Sizes (`YOLOv8n` vs. `YOLOv8s`)

To eliminate cold-start GPU clock ramp-up bias, each run warmed up the CUDA device for 20 frames before timing 150 steady-state frames:

| Model | Weights Size | Parameters | Video & Resolution | Pure Detection FPS | Detection + ByteTrack FPS | Traffic Density |
| :--- | :---: | :---: | :--- | :---: | :---: | :--- |
| **`YOLOv8n`** (`yolov8n.pt`) | 6.3 MB | 3.2M | `sample_traffic.mp4` (`768×432`) | **44.15 FPS** | **41.66 FPS** | Low |
| **`YOLOv8s`** (`yolov8s.pt`) | 21.5 MB | 11.2M | `sample_traffic.mp4` (`768×432`) | **46.94 FPS** | **44.10 FPS** | Low |
| **`YOLOv8n`** (`yolov8n.pt`) | 6.3 MB | 3.2M | `video_2.mp4` (`1280×720`) | **41.64 FPS** | **35.25 FPS** | Moderate |
| **`YOLOv8s`** (`yolov8s.pt`) | 21.5 MB | 11.2M | `video_2.mp4` (`1280×720`) | **42.62 FPS** | **36.12 FPS** | Moderate |
| **`YOLOv8n`** (`yolov8n.pt`) | 6.3 MB | 3.2M | `video_1.mp4` (`1280×720`) | **41.93 FPS** | **33.24 FPS** | Very Dense |
| **`YOLOv8s`** (`yolov8s.pt`) | 21.5 MB | 11.2M | `video_1.mp4` (`1280×720`) | **43.90 FPS** | **24.00 FPS** | Very Dense |

### Full End-to-End Video Processing (Including OpenCV Decode & Counting)
Measured across complete clips without pre-loaded frames:
- `sample_traffic.mp4` (`768×432`): **36.46 FPS** (`YOLOv8n`) vs. **40.00 FPS** (`YOLOv8s`)
- `video_2.mp4` (`1280×720`): **19.49 FPS** (`YOLOv8n`) vs. **20.13 FPS** (`YOLOv8s`)
- `video_1.mp4` (`1280×720`, dense): **20.29 FPS** (`YOLOv8n`) vs. **18.63 FPS** (`YOLOv8s`)

### Why `YOLOv8s` Drops to 24.00 FPS on Dense Scenes
In pure detection (`predict`), both PyTorch models cluster around **41–47 FPS** because ARM CPU letterbox resizing and PyTorch kernel-launch overhead dominate at 640px inference width. Under **dense multi-lane traffic (`video_1.mp4`)**, `YOLOv8s` detects roughly **2× more distant vehicles per frame**, which increases CPU-side ByteTrack Kalman-filter updates and Hungarian assignment cost, reducing tracking throughput from **33.24 FPS (`YOLOv8n`)** to **24.00 FPS (`YOLOv8s`)** (−27.8%). Thus, `YOLOv8n` provides stronger real-time headroom (>30 FPS) for multi-lane urban intersections, while `YOLOv8s` trades ~28% tracking FPS for +4.2 percentage points in oblique counting accuracy (`91.7%` vs `87.5%`).

---

## 3. Justification for Congestion Classification Thresholds

Traffic congestion is evaluated in 1-minute intervals (`vehicles/min`) and mapped to four levels stored in PostgreSQL `system_settings`:

| Level | `vehicles/min` | Equivalent Hourly Flow (`× 60`) | Highway Capacity Manual (HCM) Basis | Operational Meaning |
| :--- | :---: | :---: | :--- | :--- |
| **`LOW`** | `< 10` | `< 600 veh/h` | **LOS A–B** (Free flow) | Vehicles travel unimpeded with large headways. |
| **`MODERATE`** | `10 – 24` | `600 – 1,440 veh/h` | **LOS C–D** (Stable flow) | Increasing vehicle platooning; minor speed interactions. |
| **`HIGH`** | `25 – 39` | `1,500 – 2,340 veh/h` | **LOS E** (Near/at single-lane capacity, ~1,800–2,200 pc/h/ln) | Corridor approaches saturation; queues begin forming. |
| **`SEVERE`** | `>= 40` | `>= 2,400 veh/h` | **LOS F** (Oversaturated breakdown) | Exceeds single-lane capacity or reflects multi-lane heavy surge/bottlenecks. |

Because real-world lane counts and road types differ (e.g., a 2-lane arterial intersection vs. a 4-lane highway overpass), these thresholds are **not hardcoded permanently**: they live in PostgreSQL (`system_settings`) and can be tuned live per deployment through the React dashboard (`System Settings & Rules` tab) or `PUT /api/settings`. For short evaluation clips (`< 60s`), [evaluate.py](../edge_ai/evaluate.py) also computes a duration-normalized flow rate `count × (60 / duration_s)` so short dense clips are rated consistently.
