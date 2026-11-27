from datetime import datetime
from typing import List
from pydantic import BaseModel, Field

class DetectionRecordIn(BaseModel):
    track_id: int
    vehicle_class: str = Field(..., pattern="^(car|bike|bus|truck)$")
    confidence: float = Field(..., ge=0.0, le=1.0)
    frame_number: int
    crossed_line: bool = True
    detected_at: datetime

class IntervalCountIn(BaseModel):
    interval_start: datetime
    interval_end: datetime
    vehicle_class: str = Field(..., pattern="^(car|bike|bus|truck)$")
    vehicle_count: int = Field(..., ge=0)

class CongestionEventIn(BaseModel):
    interval_start: datetime
    interval_end: datetime
    total_vehicles: int = Field(..., ge=0)
    congestion_level: str = Field(..., pattern="^(LOW|MODERATE|HIGH|SEVERE)$")
    threshold_rule_applied: str

class SessionIngestPayload(BaseModel):
    camera_id: int = 1
    file_name: str
    file_path: str
    duration_seconds: float
    fps: float
    resolution: str
    recorded_at: datetime
    model_version: str = "yolov8n.pt"
    detections: List[DetectionRecordIn]
    counts: List[IntervalCountIn]
    congestion_events: List[CongestionEventIn]
