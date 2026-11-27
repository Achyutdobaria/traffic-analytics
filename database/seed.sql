INSERT INTO cameras (camera_name, location_name, latitude, longitude, direction_facing)
VALUES 
    ('CAM-01', 'Main St & 5th Ave Intersection', 43.731548, -79.762418, 'Northbound'),
    ('CAM-02', 'Highway 410 Southbound Overpass', 43.718920, -79.739105, 'Southbound')
ON CONFLICT DO NOTHING;
