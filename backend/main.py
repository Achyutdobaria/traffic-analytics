import os
import shutil
import subprocess
import sys
from typing import Optional, Dict
from fastapi import FastAPI, Depends, HTTPException, Query, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import text
from database import get_db
from schemas import SessionIngestPayload

app = FastAPI(title="Traffic Monitoring & Analytics DBMS API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
UPLOAD_DIR = os.path.join(ROOT_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

class CameraCreate(BaseModel):
    camera_name: str
    location_name: str
    latitude: Optional[float] = 43.7315
    longitude: Optional[float] = -79.7624

class SettingsUpdate(BaseModel):
    settings: Dict[str, str]

@app.get("/api/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}

@app.get("/api/cameras")
def list_cameras(db: Session = Depends(get_db)):
    rows = db.execute(text("SELECT * FROM v_camera_traffic_summary")).mappings().all()
    return list(rows)

@app.post("/api/cameras")
def create_camera(cam: CameraCreate, db: Session = Depends(get_db)):
    try:
        row = db.execute(
            text("""
                INSERT INTO cameras (camera_name, location_name, latitude, longitude)
                VALUES (:camera_name, :location_name, :latitude, :longitude)
                RETURNING camera_id, camera_name, location_name
            """),
            cam.model_dump(),
        ).mappings().one()
        db.commit()
        return dict(row)
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc))

@app.get("/api/settings")
def get_settings(db: Session = Depends(get_db)):
    rows = db.execute(text("SELECT * FROM system_settings ORDER BY setting_key")).mappings().all()
    return list(rows)

@app.put("/api/settings")
def update_settings(payload: SettingsUpdate, db: Session = Depends(get_db)):
    for key, val in payload.settings.items():
        db.execute(
            text("UPDATE system_settings SET setting_value = :val WHERE setting_key = :key"),
            {"key": key, "val": str(val)},
        )
    db.commit()
    return {"status": "updated"}

@app.post("/api/videos/upload")
async def upload_and_process_video(
    file: UploadFile = File(...),
    camera_id: int = Form(1),
):
    if not file.filename.lower().endswith(".mp4"):
        raise HTTPException(status_code=400, detail="Only .mp4 traffic videos are supported.")

    safe_name = os.path.basename(file.filename).replace(" ", "_")
    saved_path = os.path.join(UPLOAD_DIR, safe_name)

    with open(saved_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    script_path = os.path.join(ROOT_DIR, "edge_ai", "process_video.py")
    result = subprocess.run(
        [sys.executable, script_path, saved_path, str(camera_id)],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        raise HTTPException(
            status_code=500,
            detail=f"AI processing failed: {result.stderr[-400:]}",
        )

    return {
        "status": "COMPLETED",
        "file_name": safe_name,
        "camera_id": camera_id,
        "output": result.stdout.strip().splitlines()[-2:],
    }

@app.post("/api/sessions/ingest")
def ingest_session(payload: SessionIngestPayload, db: Session = Depends(get_db)):
    try:
        settings_rows = db.execute(text("SELECT setting_key, setting_value FROM system_settings")).all()
        cfg = {k: int(float(v)) for k, v in settings_rows if "threshold" in k and k != "confidence_threshold"}
        mod_t = cfg.get("moderate_threshold", 10)
        high_t = cfg.get("high_threshold", 25)
        sev_t = cfg.get("severe_threshold", 40)

        video_res = db.execute(
            text("""
                INSERT INTO video_sources (camera_id, file_name, file_path, duration_seconds, fps, resolution, recorded_at)
                VALUES (:camera_id, :file_name, :file_path, :duration_seconds, :fps, :resolution, :recorded_at)
                RETURNING video_id
            """),
            {
                "camera_id": payload.camera_id,
                "file_name": payload.file_name,
                "file_path": payload.file_path,
                "duration_seconds": payload.duration_seconds,
                "fps": payload.fps,
                "resolution": payload.resolution,
                "recorded_at": payload.recorded_at,
            },
        ).scalar_one()

        session_id = db.execute(
            text("""
                INSERT INTO analysis_sessions (video_id, model_version, tracker_algorithm, status, completed_at)
                VALUES (:video_id, :model_version, 'ByteTrack', 'COMPLETED', CURRENT_TIMESTAMP)
                RETURNING session_id
            """),
            {"video_id": video_res, "model_version": payload.model_version},
        ).scalar_one()

        for d in payload.detections:
            db.execute(
                text("""
                    INSERT INTO vehicle_detections (session_id, track_id, vehicle_class, confidence, frame_number, crossed_line, detected_at)
                    VALUES (:session_id, :track_id, :vehicle_class, :confidence, :frame_number, :crossed_line, :detected_at)
                """),
                {"session_id": session_id, **d.model_dump()},
            )

        for c in payload.counts:
            db.execute(
                text("""
                    INSERT INTO vehicle_counts (session_id, interval_start, interval_end, vehicle_class, vehicle_count)
                    VALUES (:session_id, :interval_start, :interval_end, :vehicle_class, :vehicle_count)
                """),
                {"session_id": session_id, **c.model_dump()},
            )

        for e in payload.congestion_events:
            vpm = e.total_vehicles
            if vpm >= sev_t:
                lvl, rule = "SEVERE", f"vehicles_per_min >= {sev_t}"
            elif vpm >= high_t:
                lvl, rule = "HIGH", f"vehicles_per_min >= {high_t}"
            elif vpm >= mod_t:
                lvl, rule = "MODERATE", f"vehicles_per_min >= {mod_t}"
            else:
                lvl, rule = "LOW", f"vehicles_per_min < {mod_t}"

            db.execute(
                text("""
                    INSERT INTO congestion_events (session_id, interval_start, interval_end, total_vehicles, congestion_level, threshold_rule_applied)
                    VALUES (:session_id, :interval_start, :interval_end, :total_vehicles, :congestion_level, :threshold_rule_applied)
                """),
                {
                    "session_id": session_id,
                    "interval_start": e.interval_start,
                    "interval_end": e.interval_end,
                    "total_vehicles": vpm,
                    "congestion_level": lvl,
                    "threshold_rule_applied": rule,
                },
            )

        db.commit()
        return {"session_id": session_id, "status": "COMPLETED"}
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc))

@app.get("/api/dashboard/summary")
def get_dashboard_summary(
    camera_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    cam_filter = "WHERE v.camera_id = :camera_id" if camera_id is not None else ""
    params = {"camera_id": camera_id} if camera_id is not None else {}

    totals = db.execute(
        text(f"""
            SELECT vc.vehicle_class, COALESCE(SUM(vc.vehicle_count), 0) AS total
            FROM vehicle_counts vc
            JOIN analysis_sessions s ON vc.session_id = s.session_id
            JOIN video_sources v ON s.video_id = v.video_id
            {cam_filter}
            GROUP BY vc.vehicle_class
            ORDER BY total DESC
        """),
        params,
    ).mappings().all()

    congestion = db.execute(
        text(f"""
            SELECT e.event_id, c.camera_name, c.location_name, e.interval_start, e.interval_end,
                   e.total_vehicles, e.congestion_level, e.threshold_rule_applied
            FROM congestion_events e
            JOIN analysis_sessions s ON e.session_id = s.session_id
            JOIN video_sources v ON s.video_id = v.video_id
            JOIN cameras c ON v.camera_id = c.camera_id
            {cam_filter}
            ORDER BY e.event_id DESC
            LIMIT 30
        """),
        params,
    ).mappings().all()

    sessions = db.execute(
        text(f"""
            SELECT * FROM v_session_analytics v
            {cam_filter}
            LIMIT 30
        """),
        params,
    ).mappings().all()

    camera_comparison = db.execute(
        text("SELECT camera_name, location_name, total_sessions, total_vehicles_counted FROM v_camera_traffic_summary")
    ).mappings().all()

    return {
        "counts_by_class": list(totals),
        "recent_congestion_events": list(congestion),
        "sessions": list(sessions),
        "camera_comparison": list(camera_comparison),
    }

@app.delete("/api/sessions/reset")
def reset_sessions(db: Session = Depends(get_db)):
    db.execute(text("TRUNCATE TABLE congestion_events, vehicle_counts, vehicle_detections, analysis_sessions, video_sources RESTART IDENTITY CASCADE"))
    db.commit()
    return {"status": "reset_complete"}
