import argparse
import json
import os
import sys
import time
from collections import defaultdict
import cv2
from ultralytics import YOLO

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from edge_ai.process_video import COCO_TO_CLASS, classify_congestion  # noqa: E402


def run_benchmark(
    video_path: str,
    model_name: str = "yolov8n.pt",
    conf: float = 0.35,
    line_ratio: float = 0.55,
    save_annotated: bool = False,
) -> dict:
    """Run detection, ByteTrack tracking, and line counting on a video and measure FPS."""
    model_path = os.path.join(ROOT_DIR, "models", model_name)
    model = YOLO(model_path if os.path.exists(model_path) else model_name)

    cap = cv2.VideoCapture(video_path)
    fps_video = cap.get(cv2.CAP_PROP_FPS) or 30.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    line_y = int(height * line_ratio)

    writer = None
    if save_annotated:
        out_dir = os.path.join(ROOT_DIR, "outputs")
        os.makedirs(out_dir, exist_ok=True)
        tag = os.path.splitext(model_name)[0]
        out_path = os.path.join(out_dir, f"eval_{tag}_{os.path.basename(video_path)}")
        writer = cv2.VideoWriter(out_path, cv2.VideoWriter_fourcc(*"mp4v"), fps_video, (width, height))

    track_history = {}
    counted_ids = set()
    class_totals = defaultdict(int)
    frame_idx = 0
    track_time_total = 0.0

    # Warmup single dummy frame on GPU so model compilation/alloc isn't counted in steady FPS
    ret_first, first_frame = cap.read()
    if ret_first:
        _ = model.predict(first_frame, conf=conf, classes=list(COCO_TO_CLASS.keys()), verbose=False)
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

    e2e_start = time.perf_counter()
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break
        frame_idx += 1

        t0 = time.perf_counter()
        results = model.track(
            frame,
            persist=True,
            tracker="bytetrack.yaml",
            conf=conf,
            classes=list(COCO_TO_CLASS.keys()),
            verbose=False,
        )
        track_time_total += time.perf_counter() - t0

        boxes = results[0].boxes
        if boxes is not None and boxes.id is not None:
            ids = boxes.id.int().cpu().tolist()
            clss = boxes.cls.int().cpu().tolist()
            xyxy = boxes.xyxy.cpu().tolist()
            for track_id, cls_id, box in zip(ids, clss, xyxy):
                cy = int((box[1] + box[3]) // 2)
                v_class = COCO_TO_CLASS[cls_id]
                prev_y = track_history.get(track_id)
                track_history[track_id] = cy
                if prev_y is not None and track_id not in counted_ids:
                    if (prev_y < line_y <= cy) or (prev_y > line_y >= cy):
                        counted_ids.add(track_id)
                        class_totals[v_class] += 1

        if writer is not None:
            cv2.line(frame, (0, line_y), (width, line_y), (0, 255, 255), 3)
            writer.write(frame)

    e2e_elapsed = time.perf_counter() - e2e_start
    cap.release()
    if writer is not None:
        writer.release()

    duration_sec = round(frame_idx / fps_video, 2) if frame_idx else 0.0
    total_counted = len(counted_ids)
    # Normalize flow rate to vehicles/min when clip < 60s for congestion comparison
    rate_vpm = round(total_counted * (60.0 / max(duration_sec, 1.0)), 1)
    lvl, _ = classify_congestion(int(round(rate_vpm)))

    return {
        "video": os.path.basename(video_path),
        "resolution": f"{width}x{height}",
        "frames": frame_idx,
        "video_fps": round(fps_video, 2),
        "duration_s": duration_sec,
        "model": model_name,
        "inference_track_fps": round(frame_idx / max(track_time_total, 1e-6), 2),
        "end_to_end_fps": round(frame_idx / max(e2e_elapsed, 1e-6), 2),
        "e2e_seconds": round(e2e_elapsed, 2),
        "total_counted": total_counted,
        "by_class": {k: class_totals[k] for k in ("car", "bike", "bus", "truck")},
        "normalized_vpm": rate_vpm,
        "congestion_level": lvl,
    }


def main():
    parser = argparse.ArgumentParser(description="Benchmark Edge AI models and compare against manual counts.")
    parser.add_argument("--models", nargs="+", default=["yolov8n.pt", "yolov8s.pt"])
    parser.add_argument("--videos", nargs="+", default=[
        os.path.join(ROOT_DIR, "samples", "sample_traffic.mp4"),
        os.path.join(ROOT_DIR, "samples", "video_1.mp4"),
        os.path.join(ROOT_DIR, "samples", "video_2.mp4"),
        os.path.join(ROOT_DIR, "samples", "video_3.mp4"),
    ])
    parser.add_argument("--conf", type=float, default=0.35)
    parser.add_argument("--line-ratio", type=float, default=0.55)
    parser.add_argument("--ground-truth", default=None)
    parser.add_argument("--output-json", default=None)
    args = parser.parse_args()

    gt = {}
    if args.ground_truth and os.path.exists(args.ground_truth):
        with open(args.ground_truth) as f:
            gt = json.load(f)

    all_results = []
    for m in args.models:
        for v in args.videos:
            res = run_benchmark(v, model_name=m, conf=args.conf, line_ratio=args.line_ratio)
            vname = res["video"]
            if vname in gt:
                manual = gt[vname]["total"]
                err = abs(res["total_counted"] - manual)
                acc = max(0.0, (1.0 - err / max(manual, 1)) * 100.0)
                res["manual_count"] = manual
                res["abs_error"] = err
                res["accuracy_pct"] = round(acc, 1)
            all_results.append(res)
            print(json.dumps(res))

    if args.output_json:
        os.makedirs(os.path.dirname(args.output_json), exist_ok=True)
        with open(args.output_json, "w") as f:
            json.dump(all_results, f, indent=2)


if __name__ == "__main__":
    main()
