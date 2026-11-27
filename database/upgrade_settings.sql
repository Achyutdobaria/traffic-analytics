CREATE TABLE IF NOT EXISTS system_settings (
    setting_key VARCHAR(50) PRIMARY KEY,
    setting_value VARCHAR(100) NOT NULL,
    description TEXT
);

INSERT INTO system_settings (setting_key, setting_value, description) VALUES
    ('confidence_threshold', '0.35', 'Minimum YOLO detection confidence score (0.10 - 0.90)'),
    ('line_position_ratio', '0.55', 'Vertical virtual counting line position (0.20 - 0.85)'),
    ('moderate_threshold', '10', 'Minimum vehicles/min for MODERATE congestion'),
    ('high_threshold', '25', 'Minimum vehicles/min for HIGH congestion'),
    ('severe_threshold', '40', 'Minimum vehicles/min for SEVERE congestion')
ON CONFLICT (setting_key) DO NOTHING;

INSERT INTO cameras (camera_name, location_name, latitude, longitude)
SELECT 'CAM-03', 'Brampton Queen St & Kennedy Rd', 43.6869, -79.7599
WHERE NOT EXISTS (SELECT 1 FROM cameras WHERE camera_name = 'CAM-03');

INSERT INTO cameras (camera_name, location_name, latitude, longitude)
SELECT 'CAM-04', 'Hwy 401 Express Westbound', 43.6532, -79.6805
WHERE NOT EXISTS (SELECT 1 FROM cameras WHERE camera_name = 'CAM-04');
