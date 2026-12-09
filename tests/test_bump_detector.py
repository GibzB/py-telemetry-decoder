"""Unit tests for the Polars-based bump detection pipeline."""

import pytest

from app.config import reset_settings
from app.models import SensorSample
from app.services.bump_detector import GRAVITY_BASELINE, detect_bumps


@pytest.fixture(autouse=True)
def reset_settings_fixture():
    """Reset settings before and after each test."""
    reset_settings()
    yield
    reset_settings()


def create_sample(
    timestamp_ms: int,
    lat: float = -1.2921,
    lng: float = 36.8219,
    speed_mps: float = 11.0,  # ~40 km/h, above speed gate
    accel_x: float = 0.0,
    accel_y: float = 0.0,
    accel_z: float = GRAVITY_BASELINE,  # Normal gravity
    gyro_alpha: float = 0.0,
    gyro_beta: float = 0.0,
    gyro_gamma: float = 0.0,
) -> SensorSample:
    """Helper to create a SensorSample with sensible defaults."""
    return SensorSample(
        timestamp_ms=timestamp_ms,
        lat=lat,
        lng=lng,
        speed_mps=speed_mps,
        accel_x=accel_x,
        accel_y=accel_y,
        accel_z=accel_z,
        gyro_alpha=gyro_alpha,
        gyro_beta=gyro_beta,
        gyro_gamma=gyro_gamma,
    )


class TestNormalDrivingData:
    """Tests for synthetic normal-driving data (no bumps detected)."""

    def test_no_bumps_with_low_accel_delta(self):
        """Samples with accel_delta below threshold should not detect bumps."""
        # Create samples with acceleration close to gravity (normal driving)
        # accel_delta will be near 0, well below the minor threshold of 3.0
        samples = [
            create_sample(timestamp_ms=1733664000000 + i * 50, accel_z=GRAVITY_BASELINE)
            for i in range(20)
        ]

        events = detect_bumps(samples, session_id="test-session-1")

        assert events == [], f"Expected no bumps, got {len(events)} events"

    def test_no_bumps_with_slight_vibration(self):
        """Minor road vibrations below threshold should not trigger detection."""
        # Slight vibrations: accel_delta around 1.0-2.0 m/s² (below 3.0 threshold)
        samples = [
            create_sample(
                timestamp_ms=1733664000000 + i * 50,
                accel_z=GRAVITY_BASELINE + 1.5,  # delta = 1.5
            )
            for i in range(20)
        ]

        events = detect_bumps(samples, session_id="test-session-2")

        assert events == [], (
            f"Expected no bumps for slight vibrations, got {len(events)} events"
        )

    def test_empty_samples_returns_empty_list(self):
        """Empty input should return empty list."""
        events = detect_bumps([], session_id="test-session-3")
        assert events == []


class TestStationaryPhoneShake:
    """Tests for stationary phone-shake data (filtered by speed gate)."""

    def test_high_accel_filtered_by_low_speed(self):
        """High accel_delta with speed < 5 km/h should be filtered out."""
        # Simulate shaking phone while stationary (speed = 0)
        # accel_delta is high (severe bump range) but speed gate filters it out
        samples = [
            create_sample(
                timestamp_ms=1733664000000 + i * 50,
                speed_mps=0.0,  # Stationary
                accel_z=GRAVITY_BASELINE + 15.0,  # delta = 15.0 (severe range)
            )
            for i in range(10)
        ]

        events = detect_bumps(samples, session_id="test-session-4")

        assert events == [], (
            f"Expected no bumps for stationary phone, got {len(events)} events"
        )

    def test_high_accel_below_speed_threshold(self):
        """High accel_delta with speed just below 5 km/h should be filtered."""
        # Speed = 1.0 m/s = 3.6 km/h (< 5.0 km/h threshold)
        samples = [
            create_sample(
                timestamp_ms=1733664000000 + i * 50,
                speed_mps=1.0,  # 3.6 km/h, below threshold
                accel_z=GRAVITY_BASELINE + 12.0,  # delta = 12.0 (severe range)
            )
            for i in range(10)
        ]

        events = detect_bumps(samples, session_id="test-session-5")

        assert events == [], (
            f"Expected no bumps below speed threshold, got {len(events)} events"
        )

    def test_high_accel_at_exact_speed_threshold(self):
        """High accel_delta at exactly 5 km/h should be filtered (>= threshold passes)."""
        # Speed = 5.0 km/h = 1.389 m/s (at threshold, should pass)
        samples = [
            create_sample(
                timestamp_ms=1733664000000 + i * 50,
                speed_mps=5.0 / 3.6,  # Exactly 5 km/h
                accel_z=GRAVITY_BASELINE + 4.0,  # delta = 4.0 (minor range)
            )
            for i in range(10)
        ]

        events = detect_bumps(samples, session_id="test-session-6")

        # At threshold (>= 5 km/h), should detect bumps
        assert len(events) >= 1, (
            f"Expected bumps at speed threshold, got {len(events)} events"
        )


class TestPotholeSpikes:
    """Tests for simulated pothole spikes with correct severity classification."""

    def test_minor_bump_classification(self):
        """Accel_delta in minor range (3.0-5.5) should classify as minor."""
        # delta = 4.0 m/s² (minor: 3.0 <= delta < 5.5)
        samples = [
            create_sample(
                timestamp_ms=1733664000000 + i * 50,
                accel_z=GRAVITY_BASELINE + 4.0,
            )
            for i in range(5)
        ]

        events = detect_bumps(samples, session_id="test-session-7")

        assert len(events) >= 1, "Expected at least one bump event"
        for event in events:
            assert event.severity == "minor", (
                f"Expected minor severity, got {event.severity}"
            )
            assert event.peak_accel_delta >= 3.0
            assert event.peak_accel_delta < 5.5

    def test_moderate_bump_classification(self):
        """Accel_delta in moderate range (5.5-9.0) should classify as moderate."""
        # delta = 7.0 m/s² (moderate: 5.5 <= delta < 9.0)
        samples = [
            create_sample(
                timestamp_ms=1733664000000 + i * 50,
                accel_z=GRAVITY_BASELINE + 7.0,
            )
            for i in range(5)
        ]

        events = detect_bumps(samples, session_id="test-session-8")

        assert len(events) >= 1, "Expected at least one bump event"
        for event in events:
            assert event.severity == "moderate", (
                f"Expected moderate severity, got {event.severity}"
            )
            assert event.peak_accel_delta >= 5.5
            assert event.peak_accel_delta < 9.0

    def test_severe_bump_classification(self):
        """Accel_delta in severe range (>= 9.0) should classify as severe."""
        # delta = 12.0 m/s² (severe: delta >= 9.0)
        samples = [
            create_sample(
                timestamp_ms=1733664000000 + i * 50,
                accel_z=GRAVITY_BASELINE + 12.0,
            )
            for i in range(5)
        ]

        events = detect_bumps(samples, session_id="test-session-9")

        assert len(events) >= 1, "Expected at least one bump event"
        for event in events:
            assert event.severity == "severe", (
                f"Expected severe severity, got {event.severity}"
            )
            assert event.peak_accel_delta >= 9.0

    def test_mixed_severity_samples(self):
        """Multiple samples with different severities should classify correctly."""
        # Create samples with increasing severity, spaced > 1.5s apart
        samples = [
            # Normal driving
            create_sample(timestamp_ms=1733664000000, accel_z=GRAVITY_BASELINE),
            create_sample(timestamp_ms=1733664000050, accel_z=GRAVITY_BASELINE),
            # Minor bump (delta = 4.0) - 2 seconds after normal samples
            create_sample(timestamp_ms=1733664002000, accel_z=GRAVITY_BASELINE + 4.0),
            # Moderate bump (delta = 6.5) - 2 seconds after minor
            create_sample(timestamp_ms=1733664004000, accel_z=GRAVITY_BASELINE + 6.5),
            # Severe bump (delta = 10.0) - 2 seconds after moderate
            create_sample(timestamp_ms=1733664006000, accel_z=GRAVITY_BASELINE + 10.0),
        ]

        events = detect_bumps(samples, session_id="test-session-10")

        # Should have 3 events (one for each qualifying sample, spaced > 1.5s apart)
        assert len(events) == 3, f"Expected 3 bumps, got {len(events)}"

        severities = [e.severity for e in events]
        assert "minor" in severities
        assert "moderate" in severities
        assert "severe" in severities

    def test_event_fields_populated_correctly(self):
        """Detected events should have all fields populated correctly."""
        samples = [
            create_sample(
                timestamp_ms=1733664000000,
                lat=-1.2921,
                lng=36.8219,
                speed_mps=11.0,
                accel_z=GRAVITY_BASELINE + 5.0,
            )
        ]

        events = detect_bumps(samples, session_id="test-session-11")

        assert len(events) == 1
        event = events[0]

        assert event.lat == -1.2921
        assert event.lng == 36.8219
        assert event.speed_kmh == pytest.approx(11.0 * 3.6, rel=0.01)
        assert event.peak_accel_delta == pytest.approx(5.0, rel=0.01)
        assert event.severity == "minor"
        assert event.source == "auto_sensor"
        assert event.created_at is not None


class TestDeduplication:
    """Tests for deduplication of consecutive high-G samples within 1.5s window."""

    def test_consecutive_samples_deduplicated(self):
        """Multiple consecutive high-G samples within 1.5s should be deduplicated."""
        # Create 10 samples within 500ms total (all within 1.5s window)
        # All have high accel_delta, but only peak should be kept
        samples = [
            create_sample(
                timestamp_ms=1733664000000 + i * 50,  # 50ms apart
                accel_z=GRAVITY_BASELINE + 5.0 + (i * 0.5),  # Increasing severity
            )
            for i in range(10)
        ]

        events = detect_bumps(samples, session_id="test-session-12")

        # All samples are within 1.5s window, should deduplicate to 1 event
        assert len(events) == 1, f"Expected 1 deduplicated event, got {len(events)}"
        # Should keep the peak (last sample with highest delta)
        assert events[0].peak_accel_delta == pytest.approx(5.0 + 9 * 0.5, rel=0.01)

    def test_separate_bumps_not_deduplicated(self):
        """Bumps separated by > 1.5s should not be deduplicated."""
        # Create two bump events separated by 2 seconds (> 1.5s window)
        samples = [
            # First bump cluster
            create_sample(
                timestamp_ms=1733664000000,
                accel_z=GRAVITY_BASELINE + 6.0,
            ),
            create_sample(
                timestamp_ms=1733664000100,
                accel_z=GRAVITY_BASELINE + 7.0,
            ),
            # Second bump cluster (2 seconds later)
            create_sample(
                timestamp_ms=1733664002000,
                accel_z=GRAVITY_BASELINE + 8.0,
            ),
            create_sample(
                timestamp_ms=1733664002100,
                accel_z=GRAVITY_BASELINE + 9.0,
            ),
        ]

        events = detect_bumps(samples, session_id="test-session-13")

        # Should have 2 events (two separate clusters)
        assert len(events) == 2, f"Expected 2 separate events, got {len(events)}"

    def test_peak_sample_kept_in_deduplication(self):
        """Deduplication should keep the sample with highest accel_delta."""
        # Create samples where the middle one has the highest delta
        samples = [
            create_sample(timestamp_ms=1733664000000, accel_z=GRAVITY_BASELINE + 4.0),
            create_sample(
                timestamp_ms=1733664000100, accel_z=GRAVITY_BASELINE + 10.0
            ),  # Peak
            create_sample(timestamp_ms=1733664000200, accel_z=GRAVITY_BASELINE + 6.0),
        ]

        events = detect_bumps(samples, session_id="test-session-14")

        assert len(events) == 1
        # Peak should be 10.0 (the middle sample)
        assert events[0].peak_accel_delta == pytest.approx(10.0, rel=0.01)

    def test_exactly_at_deduplication_window_boundary(self):
        """Samples exactly at 1.5s boundary should be grouped together."""
        # Samples exactly 1.5s (1500ms) apart - should be in same group
        samples = [
            create_sample(timestamp_ms=1733664000000, accel_z=GRAVITY_BASELINE + 5.0),
            create_sample(timestamp_ms=1733664001500, accel_z=GRAVITY_BASELINE + 6.0),
        ]

        events = detect_bumps(samples, session_id="test-session-15")

        # At exactly 1500ms, diff is not > 1500ms, so same group
        assert len(events) == 1, f"Expected 1 event at boundary, got {len(events)}"

    def test_just_over_deduplication_window_boundary(self):
        """Samples just over 1.5s apart should be separate events."""
        # Samples 1.6s (1600ms) apart - should be separate groups
        samples = [
            create_sample(timestamp_ms=1733664000000, accel_z=GRAVITY_BASELINE + 5.0),
            create_sample(timestamp_ms=1733664001600, accel_z=GRAVITY_BASELINE + 6.0),
        ]

        events = detect_bumps(samples, session_id="test-session-16")

        # 1600ms > 1500ms, so separate groups
        assert len(events) == 2, f"Expected 2 separate events, got {len(events)}"

    def test_multi_axis_acceleration_magnitude(self):
        """Acceleration magnitude should be computed from all three axes."""
        # Test that accel_delta is computed from sqrt(x² + y² + z²) - 9.81
        # Set x and y components to contribute significantly
        # Using higher values to ensure delta >= 3.0 (minor threshold)
        samples = [
            create_sample(
                timestamp_ms=1733664000000,
                accel_x=6.0,  # Contributes to magnitude
                accel_y=6.0,  # Contributes to magnitude
                accel_z=GRAVITY_BASELINE,  # Would give 0 delta alone
            )
        ]

        events = detect_bumps(samples, session_id="test-session-17")

        # Magnitude = sqrt(36 + 36 + 96.2361) = sqrt(168.2361) ≈ 12.97
        # delta = |12.97 - 9.81| = 3.16 (minor range)
        assert len(events) == 1, "Expected bump from multi-axis acceleration"
        assert events[0].severity == "minor"

    def test_multi_axis_high_magnitude_detection(self):
        """High acceleration on multiple axes should trigger detection."""
        # Set x and y to high values to create significant magnitude
        samples = [
            create_sample(
                timestamp_ms=1733664000000,
                accel_x=8.0,
                accel_y=8.0,
                accel_z=GRAVITY_BASELINE,
            )
        ]

        events = detect_bumps(samples, session_id="test-session-18")

        # Magnitude = sqrt(64 + 64 + 96.2361) = sqrt(224.2361) ≈ 14.98
        # delta = |14.98 - 9.81| = 5.17 (moderate range: 5.5 <= ? No, it's minor: 3.0-5.5)
        # Actually 5.17 is in minor range
        assert len(events) >= 1, "Expected bump detection from multi-axis acceleration"
        assert events[0].severity == "minor"
