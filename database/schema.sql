CREATE TABLE IF NOT EXISTS cameras (
    camera_id SERIAL PRIMARY KEY,
    camera_name VARCHAR(100) NOT NULL,
    location_name VARCHAR(255) NOT NULL,
    latitude DECIMAL(9, 6),
    longitude DECIMAL(9, 6),
    direction_facing VARCHAR(50),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS video_sources (
    video_id SERIAL PRIMARY KEY,
    camera_id INT NOT NULL REFERENCES cameras(camera_id) ON DELETE CASCADE,
    file_name VARCHAR(255) NOT NULL,
    file_path TEXT NOT NULL,
    duration_seconds DECIMAL(10, 2) CHECK (duration_seconds > 0),
    fps DECIMAL(5, 2) CHECK (fps > 0),
    resolution VARCHAR(20),
    recorded_at TIMESTAMP WITH TIME ZONE NOT NULL,
    uploaded_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS analysis_sessions (
    session_id SERIAL PRIMARY KEY,
    video_id INT NOT NULL REFERENCES video_sources(video_id) ON DELETE CASCADE,
    model_version VARCHAR(50) NOT NULL,
    tracker_algorithm VARCHAR(50) DEFAULT 'ByteTrack',
    status VARCHAR(20) NOT NULL CHECK (status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')),
    started_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP WITH TIME ZONE
);

CREATE TABLE IF NOT EXISTS vehicle_detections (
    detection_id BIGSERIAL PRIMARY KEY,
    session_id INT NOT NULL REFERENCES analysis_sessions(session_id) ON DELETE CASCADE,
    track_id INT NOT NULL,
    vehicle_class VARCHAR(20) NOT NULL CHECK (vehicle_class IN ('car', 'bike', 'bus', 'truck')),
    confidence DECIMAL(4, 3) CHECK (confidence >= 0 AND confidence <= 1),
    frame_number INT NOT NULL,
    crossed_line BOOLEAN DEFAULT FALSE,
    detected_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE TABLE IF NOT EXISTS vehicle_counts (
    count_id BIGSERIAL PRIMARY KEY,
    session_id INT NOT NULL REFERENCES analysis_sessions(session_id) ON DELETE CASCADE,
    interval_start TIMESTAMP WITH TIME ZONE NOT NULL,
    interval_end TIMESTAMP WITH TIME ZONE NOT NULL,
    vehicle_class VARCHAR(20) NOT NULL CHECK (vehicle_class IN ('car', 'bike', 'bus', 'truck')),
    vehicle_count INT NOT NULL DEFAULT 0 CHECK (vehicle_count >= 0),
    CONSTRAINT chk_interval_order CHECK (interval_end > interval_start),
    CONSTRAINT uq_session_interval_class UNIQUE (session_id, interval_start, vehicle_class)
);

CREATE TABLE IF NOT EXISTS congestion_events (
    event_id SERIAL PRIMARY KEY,
    session_id INT NOT NULL REFERENCES analysis_sessions(session_id) ON DELETE CASCADE,
    interval_start TIMESTAMP WITH TIME ZONE NOT NULL,
    interval_end TIMESTAMP WITH TIME ZONE NOT NULL,
    total_vehicles INT NOT NULL CHECK (total_vehicles >= 0),
    congestion_level VARCHAR(20) NOT NULL CHECK (congestion_level IN ('LOW', 'MODERATE', 'HIGH', 'SEVERE')),
    threshold_rule_applied VARCHAR(100) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_detections_session_track ON vehicle_detections(session_id, track_id);
CREATE INDEX IF NOT EXISTS idx_detections_timestamp ON vehicle_detections(detected_at);
CREATE INDEX IF NOT EXISTS idx_counts_session_time ON vehicle_counts(session_id, interval_start);
CREATE INDEX IF NOT EXISTS idx_congestion_level_time ON congestion_events(congestion_level, interval_start);
