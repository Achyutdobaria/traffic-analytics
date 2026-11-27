import os
import sys
import unittest
from unittest.mock import MagicMock, patch

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from edge_ai.process_video import classify_congestion, fetch_runtime_settings  # noqa: E402


class TestEdgeAIHelpers(unittest.TestCase):
    def test_classify_congestion_boundaries(self):
        self.assertEqual(classify_congestion(0), ("LOW", "vehicles_per_min < 10"))
        self.assertEqual(classify_congestion(10), ("MODERATE", "vehicles_per_min >= 10"))
        self.assertEqual(classify_congestion(25), ("HIGH", "vehicles_per_min >= 25"))
        self.assertEqual(classify_congestion(40), ("SEVERE", "vehicles_per_min >= 40"))

    def test_classify_congestion_custom_thresholds(self):
        self.assertEqual(
            classify_congestion(15, mod_t=5, high_t=15, sev_t=30),
            ("HIGH", "vehicles_per_min >= 15"),
        )

    def test_fetch_runtime_settings_fallback_on_error(self):
        with patch("edge_ai.process_video.requests.get", side_effect=OSError("offline")):
            cfg = fetch_runtime_settings("http://localhost:8000")
        self.assertEqual(cfg["confidence_threshold"], 0.35)
        self.assertEqual(cfg["line_position_ratio"], 0.60)

    def test_fetch_runtime_settings_parses_api_response(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = [
            {"setting_key": "confidence_threshold", "setting_value": "0.45"},
            {"setting_key": "line_position_ratio", "setting_value": "0.55"},
            {"setting_key": "severe_threshold", "setting_value": "50"},
        ]
        with patch("edge_ai.process_video.requests.get", return_value=mock_resp):
            cfg = fetch_runtime_settings("http://localhost:8000")
        self.assertEqual(cfg["confidence_threshold"], 0.45)
        self.assertEqual(cfg["line_position_ratio"], 0.55)
        self.assertEqual(cfg["severe_threshold"], 50.0)


if __name__ == "__main__":
    unittest.main()
