import os
import sys
import unittest
from datetime import datetime, timezone
from pydantic import ValidationError

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import main as backend_main  # noqa: E402
from schemas import (  # noqa: E402
    CongestionEventIn,
    DetectionRecordIn,
    IntervalCountIn,
    SessionIngestPayload,
)


class FakeScalarResult:
    def __init__(self, scalar_value=None, all_rows=None):
        self._scalar = scalar_value
        self._all = all_rows or []

    def scalar_one(self):
        return self._scalar

    def all(self):
        return self._all


class FakeSession:
    """Minimal SQLAlchemy Session stub for testing FastAPI route logic."""

    def __init__(self):
        self.executed = []
        self.committed = False
        self.rolled_back = False

    def execute(self, statement, params=None):
        sql = str(statement)
        self.executed.append((sql, params))
        if "FROM system_settings" in sql:
            return FakeScalarResult(
                all_rows=[
                    ("moderate_threshold", "10"),
                    ("high_threshold", "25"),
                    ("severe_threshold", "40"),
                    ("confidence_threshold", "0.35"),
                ]
            )
        if "INSERT INTO video_sources" in sql:
            return FakeScalarResult(scalar_value=42)
        if "INSERT INTO analysis_sessions" in sql:
            return FakeScalarResult(scalar_value=99)
        return FakeScalarResult()

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True


class TestSchemasAndBackend(unittest.TestCase):
    def test_valid_session_ingest_payload(self):
        now = datetime.now(timezone.utc)
        payload = SessionIngestPayload(
            camera_id=1,
            file_name="sample.mp4",
            file_path="/tmp/sample.mp4",
            duration_seconds=12.5,
            fps=30.0,
            resolution="1920x1080",
            recorded_at=now,
            detections=[
                DetectionRecordIn(
                    track_id=1,
                    vehicle_class="car",
                    confidence=0.91,
                    frame_number=15,
                    crossed_line=True,
                    detected_at=now,
                )
            ],
            counts=[
                IntervalCountIn(
                    interval_start=now,
                    interval_end=now,
                    vehicle_class="car",
                    vehicle_count=1,
                )
            ],
            congestion_events=[
                CongestionEventIn(
                    interval_start=now,
                    interval_end=now,
                    total_vehicles=1,
                    congestion_level="LOW",
                    threshold_rule_applied="vehicles_per_min < 10",
                )
            ],
        )
        self.assertEqual(payload.camera_id, 1)
        self.assertEqual(payload.detections[0].vehicle_class, "car")

    def test_invalid_vehicle_class_rejected(self):
        with self.assertRaises(ValidationError):
            DetectionRecordIn(
                track_id=1,
                vehicle_class="scooter",
                confidence=0.8,
                frame_number=1,
                detected_at=datetime.now(timezone.utc),
            )

    def test_invalid_confidence_rejected(self):
        with self.assertRaises(ValidationError):
            DetectionRecordIn(
                track_id=1,
                vehicle_class="truck",
                confidence=1.5,
                frame_number=1,
                detected_at=datetime.now(timezone.utc),
            )

    def test_health_check(self):
        db = FakeSession()
        res = backend_main.health_check(db=db)
        self.assertEqual(res, {"status": "ok", "database": "connected"})

    def test_ingest_session_applies_threshold_rules(self):
        now = datetime.now(timezone.utc)
        db = FakeSession()
        payload = SessionIngestPayload(
            camera_id=1,
            file_name="traffic.mp4",
            file_path="/tmp/traffic.mp4",
            duration_seconds=60.0,
            fps=30.0,
            resolution="1280x720",
            recorded_at=now,
            detections=[],
            counts=[],
            congestion_events=[
                CongestionEventIn(
                    interval_start=now,
                    interval_end=now,
                    total_vehicles=28,
                    congestion_level="LOW",
                    threshold_rule_applied="placeholder",
                )
            ],
        )
        res = backend_main.ingest_session(payload, db=db)
        self.assertEqual(res, {"session_id": 99, "status": "COMPLETED"})
        self.assertTrue(db.committed)

        congestion_inserts = [
            params for sql, params in db.executed if "INSERT INTO congestion_events" in sql
        ]
        self.assertEqual(len(congestion_inserts), 1)
        self.assertEqual(congestion_inserts[0]["congestion_level"], "HIGH")
        self.assertEqual(congestion_inserts[0]["threshold_rule_applied"], "vehicles_per_min >= 25")


if __name__ == "__main__":
    unittest.main()
