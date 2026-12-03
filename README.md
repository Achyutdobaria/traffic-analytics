# Traffic Monitoring & Analytics DBMS

End-to-end, privacy-preserving traffic monitoring pipeline running on **NVIDIA Jetson Orin Nano** (YOLOv8 + ByteTrack), backed by a **PostgreSQL 16** analytics database, a **FastAPI** REST server, and a **React + Vite** dashboard. Raw video stays on the edge device—only structured vehicle counts and congestion events are sent to the database.

## System Architecture

![System Architecture](docs/architecture.png)

## Project Structure

```text
traffic-analytics-dbms/
├── .github/workflows/ci.yml      # Automated backend & frontend CI checks
├── backend/                      # FastAPI API server, SQLAlchemy session & Pydantic schemas
│   ├── database.py
│   ├── main.py
│   └── schemas.py
├── database/                     # PostgreSQL schema, views, seed data & settings migration
│   ├── schema.sql
│   ├── views.sql
│   ├── seed.sql
│   └── upgrade_settings.sql
├── docs/                         # Architecture diagram, Jetson benchmarks & literature review
│   ├── architecture.png
│   ├── EVALUATION.md
│   └── LITERATURE_REVIEW.md
├── edge_ai/                      # Edge inference, line-crossing counter & evaluation tools
│   ├── evaluate.py
│   ├── ground_truth.json
│   └── process_video.py
├── frontend/                     # React + Vite dashboard UI
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── public/
│   └── src/
├── tests/                        # Unit tests for backend schemas/routes & edge AI helpers
│   ├── test_backend.py
│   └── test_edge_ai.py
├── .env.example                  # Environment variable template
├── .gitignore
├── docker-compose.yml            # PostgreSQL container auto-initialized from database/*.sql
├── LICENSE
├── README.md
└── requirements.txt
```

Local runtime directories (`samples/`, `models/`, `uploads/`, `outputs/`, `.venv/`, `frontend/node_modules/`) are excluded from Git via `.gitignore`.

## Jetson Orin Nano Evaluation & Threshold Rationale

Full experimental tables, error analysis, and methodology are in [docs/EVALUATION.md](docs/EVALUATION.md).

### 1. Throughput on Jetson Orin Nano (`YOLOv8n` vs. `YOLOv8s`)
Measured on `Device: Orin` (PyTorch `2.8.0` CUDA, 20-frame GPU warmup + 150 steady-state frames):

| Model | Params | `sample_traffic.mp4` (`768×432`) | `video_2.mp4` (`1280×720`, mod.) | `video_1.mp4` (`1280×720`, dense) |
| :--- | :---: | :---: | :---: | :---: |
| **`YOLOv8n`** (`yolov8n.pt`) | 3.2M | **44.15** det / **41.66** track FPS | **41.64** det / **35.25** track FPS | **41.93** det / **33.24** track FPS |
| **`YOLOv8s`** (`yolov8s.pt`) | 11.2M | **46.94** det / **44.10** track FPS | **42.62** det / **36.12** track FPS | **43.90** det / **24.00** track FPS |

### 2. Counting Accuracy vs. Manual Hand Counts
- **`video_2.mp4` (Oblique Bridge CCTV, `line_ratio=0.75`, 24 manual vehicles):** `YOLOv8n` counted **21** (**87.5%** accuracy, 0 FP), `YOLOv8s` counted **22** (**91.7%** accuracy, 0 FP).
- **`sample_traffic.mp4` (90° Top-Down Nadir View, `line_ratio=0.55`, 4 manual vehicles):** Both counted **0** at `conf=0.35` (**0.0%** accuracy) due to COCO angle domain gap (`conf ≈ 0.29–0.33`).
- **`video_1.mp4` (Dense Urban Overpass):** Visual inspection confirmed ByteTrack ID switches during bus occlusion caused overcounting on `YOLOv8s` (`155` vs. `78`).

### 3. Congestion Threshold Rationale
Thresholds map 1-minute camera flow rates (`veh/min`) to **Highway Capacity Manual (HCM)** Level-of-Service (LOS) ranges (single-lane capacity `~1,800–2,200 veh/h` ≈ `30–37 veh/min`):
- **`LOW` (`< 10 veh/min`, `< 600 veh/h`):** Free flow (LOS A–B)
- **`MODERATE` (`10–24 veh/min`, `600–1,440 veh/h`):** Stable arterial flow / platooning (LOS C–D)
- **`HIGH` (`25–39 veh/min`, `1,500–2,340 veh/h`):** Approaching/at single-lane saturation (LOS E)
- **`SEVERE` (`>= 40 veh/min`, `>= 2,400 veh/h`):** Oversaturated breakdown / multi-lane surge (LOS F)

All thresholds are configurable per road via PostgreSQL `system_settings` and the Dashboard UI.

## Literature Review & Comparison

Detailed review and citations are in [docs/LITERATURE_REVIEW.md](docs/LITERATURE_REVIEW.md), covering **Zhang et al. (ECCV 2022)**, **Elmanaa et al. (Applied Sciences 2023)**, **Barbuto et al. (IEEE SMC 2023)**, **You et al. (Electronics 2024)**, and **Wang & Mariano (IEEE Access 2024)**. Unlike vision-only benchmarks, this system pairs edge `YOLOv8 + ByteTrack` inference with a normalized **PostgreSQL 16 DBMS**, SQL analytical views, live rule feedback (`system_settings`), and a **React** monitoring dashboard without uploading video to the cloud.

## Setup & Running

### 1. Environment Variables
```bash
cp .env.example .env
```

### 2. Database (PostgreSQL)
**Option A — Docker Compose (recommended):**
```bash
docker compose up -d
```
Starts PostgreSQL 16 and automatically executes `schema.sql`, `views.sql`, `seed.sql`, and `upgrade_settings.sql` on first boot.

**Option B — Existing PostgreSQL instance:**
```bash
psql "$DATABASE_URL" -f database/schema.sql
psql "$DATABASE_URL" -f database/views.sql
psql "$DATABASE_URL" -f database/seed.sql
psql "$DATABASE_URL" -f database/upgrade_settings.sql
```

### 3. Backend (FastAPI)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --app-dir backend --host 0.0.0.0 --port 8000
```

### 4. Edge AI Video Processor & Benchmark
```bash
# Process a video and ingest results into PostgreSQL
python edge_ai/process_video.py samples/video_2.mp4 1 yolov8n.pt

# Run Jetson FPS + manual accuracy evaluation
python edge_ai/evaluate.py --ground-truth edge_ai/ground_truth.json
```

### 5. Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Health check & database connectivity |
| `GET` | `/api/cameras` | List cameras with traffic summaries |
| `POST` | `/api/cameras` | Register a new camera |
| `GET` | `/api/settings` | Read inference and congestion thresholds |
| `PUT` | `/api/settings` | Update system settings |
| `POST` | `/api/videos/upload` | Upload `.mp4` and run edge AI processing |
| `POST` | `/api/sessions/ingest` | Ingest detections, counts, and congestion events |
| `GET` | `/api/dashboard/summary` | Dashboard aggregates, sessions, and comparisons |
| `DELETE` | `/api/sessions/reset` | Truncate recorded sessions and counts |

## Tests & Checks

```bash
.venv/bin/python -m unittest discover -s tests -v
npm --prefix frontend run lint
npm --prefix frontend run build
```

## License

MIT — see [LICENSE](LICENSE).
