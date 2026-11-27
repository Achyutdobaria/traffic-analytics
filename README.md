# Traffic Monitoring & Analytics DBMS

End-to-end traffic monitoring pipeline combining edge AI vehicle detection/tracking (YOLOv8 + ByteTrack), a PostgreSQL analytics database, a FastAPI backend, and a React + Vite dashboard.

## Project Structure

```text
traffic-analytics-dbms/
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
├── .gitignore
├── requirements.txt
└── README.md
```

Local runtime directories (`samples/`, `models/`, `uploads/`, `outputs/`, `.venv/`, `frontend/node_modules/`) are excluded from Git via `.gitignore`.

## Setup & Running

### 1. Database (PostgreSQL)
Apply the SQL scripts in order against your PostgreSQL database (default `DATABASE_URL`: `postgresql://traffic_admin:traffic_pass@localhost:5432/traffic_db`):
```bash
psql "$DATABASE_URL" -f database/schema.sql
psql "$DATABASE_URL" -f database/views.sql
psql "$DATABASE_URL" -f database/seed.sql
psql "$DATABASE_URL" -f database/upgrade_settings.sql
```

### 2. Backend (FastAPI)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --app-dir backend --host 0.0.0.0 --port 8000
```

### 3. Edge AI Video Processor
```bash
python edge_ai/process_video.py samples/sample_traffic.mp4 1
```
Annotated videos are saved to `outputs/` and analytics are ingested into `POST /api/sessions/ingest`.

### 4. Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
