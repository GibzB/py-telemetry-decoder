import unittest

from decoder import decode_frame, load_profile


class TestTelemetryDecoder(unittest.TestCase):
    def setUp(self):
        self.demo_profile = load_profile("demo_profile.json")
        self.alt_profile = load_profile("alternate_profile.json")
        self.temp_profile = load_profile("temperature_profile.json")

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

    def test_decode_temperature_with_negative_offset(self):
        result = decode_frame("6E96", self.temp_profile)
        self.assertEqual(result["coolant_temp_c"]["raw"], 110)
        self.assertEqual(result["coolant_temp_c"]["value"], 70)
        self.assertEqual(result["coolant_temp_c"]["unit"], "C")
        self.assertEqual(result["tank_pct"]["value"], 75.0)

    def test_extended_profile(self):
        extended_profile = load_profile("extended_profile.json")
        readings = decode_frame("2D9664", extended_profile)
        self.assertEqual(readings["demo_temperature"]["value"], 60)


if __name__ == "__main__":
    unittest.main()
