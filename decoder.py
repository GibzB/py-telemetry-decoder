import json
from pathlib import Path


def load_profile(profile_path):
    path = Path(profile_path)
    with path.open("r", encoding="utf-8") as handle:
        profile = json.load(handle)

    if "signals" not in profile or not isinstance(profile["signals"], list):
        raise ValueError("Profile must contain a 'signals' list.")

    return profile


def decode_frame(hex_string, profile):
    if not isinstance(hex_string, str) or not hex_string.strip():
        raise ValueError("Hex input must be a non-empty string.")

    cleaned = hex_string.strip().removeprefix("0x").removeprefix("0X")
    if len(cleaned) % 2 != 0:
        raise ValueError("Hex string must have an even number of characters.")

    try:
        payload = bytes.fromhex(cleaned)
    except ValueError as exc:
        raise ValueError("Invalid hexadecimal characters in frame.") from exc

    expected_bytes = profile.get("expected_bytes")
    if expected_bytes is not None and len(payload) != expected_bytes:
        raise ValueError(f"Expected {expected_bytes} bytes, got {len(payload)} bytes.")

    readings = {}
    for signal in profile["signals"]:
        name = signal["name"]
        byte_index = signal["byte_index"]
        scale = signal.get("scale", 1)
        offset = signal.get("offset", 0)
        unit = signal.get("unit", "")

        if (
            not isinstance(byte_index, int)
            or byte_index < 0
            or byte_index >= len(payload)
        ):
            raise ValueError(f"Byte index {byte_index} out of range for '{name}'.")

        raw_value = payload[byte_index]
        value = raw_value * scale + offset
        readings[name] = {
            "raw": raw_value,
            "value": value,
            "unit": unit,
        }

    return readings


if __name__ == "__main__":
    demo = load_profile("demo_profile.json")
    print("Demo frame 2D96:", decode_frame("2D96", demo))
