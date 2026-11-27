CREATE OR REPLACE VIEW v_camera_traffic_summary AS
SELECT
    c.camera_id,
    c.camera_name,
    c.location_name,
    COUNT(DISTINCT s.session_id) AS total_sessions,
    COALESCE(SUM(vc.vehicle_count), 0) AS total_vehicles_counted
FROM cameras c
LEFT JOIN video_sources v ON c.camera_id = v.camera_id
LEFT JOIN analysis_sessions s ON v.video_id = s.video_id
LEFT JOIN vehicle_counts vc ON s.session_id = vc.session_id
GROUP BY c.camera_id, c.camera_name, c.location_name
ORDER BY c.camera_id;

CREATE OR REPLACE VIEW v_session_analytics AS
SELECT
    s.session_id,
    c.camera_id,
    c.camera_name,
    c.location_name,
    v.file_name,
    v.duration_seconds,
    v.fps,
    v.resolution,
    s.model_version,
    s.tracker_algorithm,
    s.completed_at,
    COUNT(vd.detection_id) AS detected_crossings,
    ROUND(COALESCE(AVG(vd.confidence), 0)::numeric, 3) AS avg_confidence
FROM analysis_sessions s
JOIN video_sources v ON s.video_id = v.video_id
JOIN cameras c ON v.camera_id = c.camera_id
LEFT JOIN vehicle_detections vd ON s.session_id = vd.session_id
GROUP BY s.session_id, c.camera_id, c.camera_name, c.location_name,
         v.file_name, v.duration_seconds, v.fps, v.resolution,
         s.model_version, s.tracker_algorithm, s.completed_at
ORDER BY s.session_id DESC;
