# Traffic Monitoring & Analytics DBMS

End-to-end traffic monitoring pipeline combining edge AI vehicle detection/tracking (YOLOv8 + ByteTrack), a PostgreSQL analytics database, a FastAPI backend, and a React + Vite dashboard.

## Architecture

```mermaid
flowchart LR
    V["Traffic Video (.mp4)"] --> AI["Edge AI (edge_ai/process_video.py)<br/>YOLOv8 + ByteTrack"]
    AI -->|GET /api/settings| API["FastAPI Backend (backend/main.py)"]
    AI -->|POST /api/sessions/ingest| API
    AI --> OUT["outputs/annotated_*.mp4"]
    API <--> DB[("PostgreSQL (database/)<br/>Tables & Views")]
    UI["React Dashboard (frontend/)"] <-->|REST API| API
```

## Project Structure

```text
traffic-analytics-dbms/
├── .github/workflows/ci.yml  # Automated backend & frontend CI checks
├── backend/                  # FastAPI API server, SQLAlchemy session & Pydantic schemas
│   ├── database.py
│   ├── main.py
│   └── schemas.py
├── database/                 # PostgreSQL schema, views, seed data & settings migration
│   ├── schema.sql
│   ├── views.sql
│   ├── seed.sql
│   └── upgrade_settings.sql
├── edge_ai/                  # Video inference & line-crossing vehicle counter
│   └── process_video.py
├── frontend/                 # React + Vite dashboard UI
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── public/
│   └── src/
├── tests/                    # Unit tests for backend schemas/routes & edge AI helpers
│   ├── test_backend.py
│   └── test_edge_ai.py
├── .env.example              # Environment variable template
├── .gitignore
├── docker-compose.yml        # PostgreSQL container auto-initialized from database/*.sql
├── LICENSE
├── README.md
└── requirements.txt
```

Local runtime directories (`samples/`, `models/`, `uploads/`, `outputs/`, `.venv/`, `frontend/node_modules/`) are excluded from Git via `.gitignore`.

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
This starts PostgreSQL 16 and automatically executes `schema.sql`, `views.sql`, `seed.sql`, and `upgrade_settings.sql` on first initialization.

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

### 4. Edge AI Video Processor
```bash
python edge_ai/process_video.py samples/sample_traffic.mp4 1
```
`process_video.py` loads `confidence_threshold`, `line_position_ratio`, and congestion thresholds from `GET /api/settings` (falling back to defaults if the API is offline), writes the annotated video to `outputs/`, and posts analytics to `POST /api/sessions/ingest`.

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
