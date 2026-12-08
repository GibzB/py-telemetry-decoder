import unittest
from decoder import decode_frame, load_profile


class TestTelemetryDecoder(unittest.TestCase):
    def setUp(self):
        self.demo_profile = load_profile("demo_profile.json")
        self.alt_profile = load_profile("alternate_profile.json")

    def test_decode_demo_frame(self):
        result = decode_frame("2D96", self.demo_profile)
        self.assertEqual(result["speed_kph"]["value"], 45)
        self.assertEqual(result["tank_pct"]["value"], 75.0)

    def test_decode_reversed_frame_with_alternate_profile(self):
        result = decode_frame("962D", self.alt_profile)
        self.assertEqual(result["tank_pct"]["value"], 75.0)
        self.assertEqual(result["speed_kph"]["value"], 45)

    def test_invalid_hex_raises_value_error(self):
        with self.assertRaises(ValueError):
            decode_frame("ZZZZ", self.demo_profile)

    def test_wrong_frame_length_raises_value_error(self):
        with self.assertRaises(ValueError):
            decode_frame("2D", self.demo_profile)


if __name__ == "__main__":
    unittest.main()
