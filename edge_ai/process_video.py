import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import cv2
import requests
from ultralytics import YOLO

COCO_TO_CLASS = {
    2: "car",
    3: "bike",
    5: "bus",
    7: "truck",
}

CLASS_COLORS = {
    "car": (59, 130, 246),     # Blue
    "bike": (16, 185, 129),   # Green
    "bus": (245, 158, 11),    # Amber
    "truck": (239, 68, 68),   # Red
}

def classify_congestion(
    vehicles_per_min: int,
    mod_t: int = 10,
    high_t: int = 25,
    sev_t: int = 40,
) -> tuple[str, str]:
    """Map per-minute vehicle counts to congestion levels using threshold rules."""
    if vehicles_per_min >= sev_t:
        return "SEVERE", f"vehicles_per_min >= {sev_t}"
    if vehicles_per_min >= high_t:
        return "HIGH", f"vehicles_per_min >= {high_t}"
    if vehicles_per_min >= mod_t:
        return "MODERATE", f"vehicles_per_min >= {mod_t}"
    return "LOW", f"vehicles_per_min < {mod_t}"


def fetch_runtime_settings(api_url: str) -> dict[str, float]:
    """Fetch inference and congestion settings from the backend with safe defaults."""
    defaults: dict[str, float] = {
        "confidence_threshold": 0.35,
        "line_position_ratio": 0.60,
        "moderate_threshold": 10,
        "high_threshold": 25,
        "severe_threshold": 40,
    }
    try:
        resp = requests.get(f"{api_url}/api/settings", timeout=5)
        resp.raise_for_status()
        for row in resp.json():
            key = row.get("setting_key")
            if key in defaults:
                defaults[key] = float(row["setting_value"])
    except Exception as exc:
        print(f"Using default inference settings ({exc})")
    return defaults


def process_video(
    video_path: str,
    camera_id: int = 1,
    api_url: str | None = None,
    model_name: str = "yolov8n.pt",
):
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Video not found: {video_path}")

    api_url = api_url or os.getenv("API_URL", "http://localhost:8000")
    cfg = fetch_runtime_settings(api_url)
    conf_threshold = max(0.10, min(0.90, float(cfg["confidence_threshold"])))
    line_ratio = max(0.20, min(0.85, float(cfg["line_position_ratio"])))
    mod_t = int(cfg["moderate_threshold"])
    high_t = int(cfg["high_threshold"])
    sev_t = int(cfg["severe_threshold"])

    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration_seconds = round(total_frames / fps, 2) if total_frames > 0 else 1.0

    # Save annotated visual output video for demo/verification
    root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    outputs_dir = os.path.join(root_dir, "outputs")
    os.makedirs(outputs_dir, exist_ok=True)
    out_path = os.path.join(outputs_dir, f"annotated_{os.path.basename(video_path)}")
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(out_path, fourcc, fps, (width, height))

    # Virtual horizontal counting line using configured ratio
    line_y = int(height * line_ratio)

    model_path = os.path.join(root_dir, "models", model_name)
    model = YOLO(model_path if os.path.exists(model_path) else model_name)
    base_time = datetime.now(timezone.utc)

    track_history = {}
    counted_ids = set()
    class_totals = defaultdict(int)
    detections_payload = []
    interval_counts = defaultdict(lambda: defaultdict(int))

    frame_idx = 0
    print(f"Processing {video_path} ({width}x{height} @ {fps:.1f} FPS, {total_frames} frames)...")

    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break
        frame_idx += 1
        elapsed_sec = frame_idx / fps
        current_ts = base_time + timedelta(seconds=elapsed_sec)
        minute_bucket = int(elapsed_sec // 60)

        results = model.track(
            frame,
            persist=True,
            tracker="bytetrack.yaml",
            conf=conf_threshold,
            classes=list(COCO_TO_CLASS.keys()),
            verbose=False,
        )

        # Draw virtual counting line
        cv2.line(frame, (0, line_y), (width, line_y), (0, 255, 255), 3)

        boxes = results[0].boxes
        if boxes is not None and boxes.id is not None:
            ids = boxes.id.int().cpu().tolist()
            clss = boxes.cls.int().cpu().tolist()
            confs = boxes.conf.float().cpu().tolist()
            xyxy = boxes.xyxy.cpu().tolist()

            for track_id, cls_id, conf, box in zip(ids, clss, confs, xyxy):
                x1, y1, x2, y2 = map(int, box)
                cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
                v_class = COCO_TO_CLASS[cls_id]
                color = CLASS_COLORS[v_class]

                prev_y = track_history.get(track_id)
                track_history[track_id] = cy

                if prev_y is not None and track_id not in counted_ids:
                    crossed = (prev_y < line_y <= cy) or (prev_y > line_y >= cy)
                    if crossed:
                        counted_ids.add(track_id)
                        class_totals[v_class] += 1
                        interval_counts[minute_bucket][v_class] += 1
                        detections_payload.append({
                            "track_id": track_id,
                            "vehicle_class": v_class,
                            "confidence": round(conf, 3),
                            "frame_number": frame_idx,
                            "crossed_line": True,
                            "detected_at": current_ts.isoformat(),
                        })
                        # Flash line green on crossing
                        cv2.line(frame, (0, line_y), (width, line_y), (0, 255, 0), 5)

                # Draw bounding box, Track ID, and center dot
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                cv2.circle(frame, (cx, cy), 4, color, -1)
                label = f"ID:{track_id} {v_class.upper()} {conf:.2f}"
                cv2.putText(frame, label, (x1, max(20, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

        # Draw live HUD overlay in top-left corner
        hud_text = (
            f"Total: {len(counted_ids)} | Cars: {class_totals['car']} | "
            f"Bikes: {class_totals['bike']} | Buses: {class_totals['bus']} | Trucks: {class_totals['truck']}"
        )
        cv2.rectangle(frame, (10, 10), (width - 10, 50), (15, 23, 42), -1)
        cv2.putText(frame, hud_text, (20, 37), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        writer.write(frame)

        if frame_idx % 100 == 0:
            print(f"  Frame {frame_idx}/{total_frames} | Unique vehicles counted: {len(counted_ids)}")

    cap.release()
    writer.release()

    counts_payload = []
    congestion_payload = []
    total_buckets = max(1, int(duration_seconds // 60) + 1)

    for b in range(total_buckets):
        start_ts = base_time + timedelta(minutes=b)
        end_ts = start_ts + timedelta(minutes=1)
        bucket_total = 0

        for v_class in ("car", "bike", "bus", "truck"):
            cnt = interval_counts[b][v_class]
            bucket_total += cnt
            counts_payload.append({
                "interval_start": start_ts.isoformat(),
                "interval_end": end_ts.isoformat(),
                "vehicle_class": v_class,
                "vehicle_count": cnt,
            })

        level, rule = classify_congestion(bucket_total, mod_t=mod_t, high_t=high_t, sev_t=sev_t)
        congestion_payload.append({
            "interval_start": start_ts.isoformat(),
            "interval_end": end_ts.isoformat(),
            "total_vehicles": bucket_total,
            "congestion_level": level,
            "threshold_rule_applied": rule,
        })

    payload = {
        "camera_id": camera_id,
        "file_name": os.path.basename(video_path),
        "file_path": os.path.abspath(video_path),
        "duration_seconds": duration_seconds,
        "fps": round(fps, 2),
        "resolution": f"{width}x{height}",
        "recorded_at": base_time.isoformat(),
        "model_version": model_name,
        "detections": detections_payload,
        "counts": counts_payload,
        "congestion_events": congestion_payload,
    }

    resp = requests.post(f"{api_url}/api/sessions/ingest", json=payload, timeout=30)
    resp.raise_for_status()
    print(f"Done! Saved annotated video to {out_path}")
    print(f"Processed {len(counted_ids)} unique vehicles -> Saved to PostgreSQL:", resp.json())

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python edge_ai/process_video.py <path_to_traffic_video.mp4> [camera_id] [model_name]")
        sys.exit(1)
    cam_id = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    m_name = sys.argv[3] if len(sys.argv) > 3 else "yolov8n.pt"
    process_video(sys.argv[1], camera_id=cam_id, model_name=m_name)
