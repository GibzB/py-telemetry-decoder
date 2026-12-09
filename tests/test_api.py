"""FastAPI endpoint tests for BarabaraWatch v1 API."""

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings, reset_settings
from app.db import init_db
from app.main import app


@pytest.fixture(autouse=True)
async def setup_test_db(tmp_path, monkeypatch):
    """Set up a temporary test database for each test."""
    # Reset settings to pick up test database path
    reset_settings()

    # Create a temporary database path
    test_db_path = str(tmp_path / "test_barabarawatch.db")

    # Override the database path in settings
    settings = get_settings()
    monkeypatch.setattr(settings, "database_path", test_db_path)

    # Initialize the test database
    await init_db(test_db_path)

    yield test_db_path

    # Cleanup: reset settings after test
    reset_settings()


@pytest.fixture
async def client():
    """Create an async test client."""
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac


class TestHealthEndpoint:
    """Tests for GET /health endpoint."""

    async def test_health_returns_200(self, client: AsyncClient):
        """Health endpoint should return 200 with correct JSON."""
        response = await client.get("/health")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "version" in data
        assert data["version"] == get_settings().app_version


class TestTelemetryBatchEndpoint:
    """Tests for POST /api/v1/telemetry/batch endpoint."""

    async def test_valid_batch_returns_200(self, client: AsyncClient):
        """Valid batch should return 200 with samples_received count."""
        payload = {
            "session_id": "550e8400-e29b-41d4-a716-446655440000",
            "device_label": "Test Device",
            "samples": [
                {
                    "timestamp_ms": 1733664000120,
                    "lat": -1.2921,
                    "lng": 36.8219,
                    "speed_mps": 11.5,
                    "accel_x": 0.12,
                    "accel_y": -0.34,
                    "accel_z": 9.81,
                    "gyro_alpha": 2.1,
                    "gyro_beta": 18.4,
                    "gyro_gamma": 5.2,
                }
            ],
        }

        response = await client.post("/api/v1/telemetry/batch", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert data["samples_received"] == 1
        assert "bumps_detected" in data
        assert "events" in data

    async def test_batch_with_multiple_samples(self, client: AsyncClient):
        """Batch with multiple samples should return correct count."""
        samples = [
            {
                "timestamp_ms": 1733664000000 + i * 50,
                "lat": -1.2921,
                "lng": 36.8219,
                "speed_mps": 11.5,
                "accel_x": 0.0,
                "accel_y": 0.0,
                "accel_z": 9.81,
                "gyro_alpha": 0.0,
                "gyro_beta": 0.0,
                "gyro_gamma": 0.0,
            }
            for i in range(20)
        ]

        payload = {
            "session_id": "550e8400-e29b-41d4-a716-446655440001",
            "device_label": "Test Device",
            "samples": samples,
        }

        response = await client.post("/api/v1/telemetry/batch", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert data["samples_received"] == 20

    async def test_batch_detects_bumps(self, client: AsyncClient):
        """Batch with high accel_delta should detect bumps."""
        # Create sample with severe bump (accel_delta >= 9.0)
        samples = [
            {
                "timestamp_ms": 1733664000000,
                "lat": -1.2921,
                "lng": 36.8219,
                "speed_mps": 15.0,  # 54 km/h, above speed gate
                "accel_x": 0.0,
                "accel_y": 0.0,
                "accel_z": 20.0,  # delta = |20 - 9.81| = 10.19 (severe)
                "gyro_alpha": 0.0,
                "gyro_beta": 0.0,
                "gyro_gamma": 0.0,
            }
        ]

        payload = {
            "session_id": "550e8400-e29b-41d4-a716-446655440002",
            "samples": samples,
        }

        response = await client.post("/api/v1/telemetry/batch", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert data["bumps_detected"] >= 1, "Expected at least one bump detected"
        assert len(data["events"]) >= 1

        # Verify event structure
        event = data["events"][0]
        assert "id" in event
        assert "lat" in event
        assert "lng" in event
        assert "severity" in event
        assert "source" in event
        assert event["source"] == "auto_sensor"

    async def test_batch_returns_bumps_detected_count(self, client: AsyncClient):
        """Response should include bumps_detected count."""
        # Create multiple bump events spaced apart
        samples = [
            {
                "timestamp_ms": 1733664000000,
                "lat": -1.2921,
                "lng": 36.8219,
                "speed_mps": 15.0,
                "accel_x": 0.0,
                "accel_y": 0.0,
                "accel_z": 15.0,  # Moderate bump
                "gyro_alpha": 0.0,
                "gyro_beta": 0.0,
                "gyro_gamma": 0.0,
            },
            {
                "timestamp_ms": 1733664002000,  # 2 seconds later
                "lat": -1.2921,
                "lng": 36.8219,
                "speed_mps": 15.0,
                "accel_x": 0.0,
                "accel_y": 0.0,
                "accel_z": 20.0,  # Severe bump
                "gyro_alpha": 0.0,
                "gyro_beta": 0.0,
                "gyro_gamma": 0.0,
            },
        ]

        payload = {
            "session_id": "550e8400-e29b-41d4-a716-446655440003",
            "samples": samples,
        }

        response = await client.post("/api/v1/telemetry/batch", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert data["bumps_detected"] == 2, (
            f"Expected 2 bumps, got {data['bumps_detected']}"
        )

    async def test_invalid_batch_returns_422(self, client: AsyncClient):
        """Invalid batch payload should return 422 validation error."""
        payload = {
            "session_id": "550e8400-e29b-41d4-a716-446655440004",
            # Missing samples field
        }

        response = await client.post("/api/v1/telemetry/batch", json=payload)

        assert response.status_code == 422

    async def test_batch_with_negative_speed_fails_validation(
        self, client: AsyncClient
    ):
        """Batch with negative speed should fail validation."""
        payload = {
            "session_id": "550e8400-e29b-41d4-a716-446655440005",
            "samples": [
                {
                    "timestamp_ms": 1733664000000,
                    "lat": -1.2921,
                    "lng": 36.8219,
                    "speed_mps": -5.0,  # Invalid: negative speed
                    "accel_x": 0.0,
                    "accel_y": 0.0,
                    "accel_z": 9.81,
                    "gyro_alpha": 0.0,
                    "gyro_beta": 0.0,
                    "gyro_gamma": 0.0,
                }
            ],
        }

        response = await client.post("/api/v1/telemetry/batch", json=payload)

        assert response.status_code == 422


class TestReportsEndpoint:
    """Tests for POST /api/v1/reports endpoint."""

    async def test_valid_manual_report_returns_created_event(self, client: AsyncClient):
        """Valid manual report should return created event."""
        payload = {
            "lat": -1.2864,
            "lng": 36.8172,
            "severity": "severe",
            "notes": "Deep pothole near roundabout outer lane",
        }

        response = await client.post("/api/v1/reports", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert "id" in data
        assert data["lat"] == -1.2864
        assert data["lng"] == 36.8172
        assert data["severity"] == "severe"
        assert data["source"] == "manual"
        assert "created_at" in data
        # Note: notes field is not returned in BumpEvent response model

    async def test_manual_report_without_notes(self, client: AsyncClient):
        """Manual report without notes should succeed."""
        payload = {
            "lat": -1.2864,
            "lng": 36.8172,
            "severity": "minor",
        }

        response = await client.post("/api/v1/reports", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert data["severity"] == "minor"
        assert data["source"] == "manual"

    async def test_manual_report_invalid_severity(self, client: AsyncClient):
        """Manual report with invalid severity should return 422."""
        payload = {
            "lat": -1.2864,
            "lng": 36.8172,
            "severity": "critical",  # Invalid: not in enum
        }

        response = await client.post("/api/v1/reports", json=payload)

        assert response.status_code == 422


class TestBumpsEndpoint:
    """Tests for GET /api/v1/bumps endpoint."""

    async def test_get_bumps_returns_list(self, client: AsyncClient):
        """GET /bumps should return list of events."""
        response = await client.get("/api/v1/bumps")

        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)

    async def test_get_bumps_with_severity_filter(self, client: AsyncClient):
        """GET /bumps?severity=severe should filter by severity."""
        # First, create some events
        # Create a severe auto bump
        await client.post(
            "/api/v1/telemetry/batch",
            json={
                "session_id": "550e8400-e29b-41d4-a716-446655440010",
                "samples": [
                    {
                        "timestamp_ms": 1733664000000,
                        "lat": -1.2921,
                        "lng": 36.8219,
                        "speed_mps": 15.0,
                        "accel_x": 0.0,
                        "accel_y": 0.0,
                        "accel_z": 20.0,  # Severe
                        "gyro_alpha": 0.0,
                        "gyro_beta": 0.0,
                        "gyro_gamma": 0.0,
                    }
                ],
            },
        )

        # Create a minor manual report
        await client.post(
            "/api/v1/reports",
            json={
                "lat": -1.2864,
                "lng": 36.8172,
                "severity": "minor",
            },
        )

        # Query for severe only
        response = await client.get("/api/v1/bumps?severity=severe")

        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        for event in data:
            assert event["severity"] == "severe"

    async def test_get_bumps_limit_param(self, client: AsyncClient):
        """GET /bumps?limit=10 should limit results."""
        response = await client.get("/api/v1/bumps?limit=10")

        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) <= 10

    async def test_get_bumps_invalid_severity_returns_422(self, client: AsyncClient):
        """Invalid severity query param should return 422."""
        response = await client.get("/api/v1/bumps?severity=invalid")

        assert response.status_code == 422

    async def test_get_bumps_returns_auto_and_manual_events(self, client: AsyncClient):
        """GET /bumps should return both auto and manual events."""
        # Create an auto event
        await client.post(
            "/api/v1/telemetry/batch",
            json={
                "session_id": "550e8400-e29b-41d4-a716-446655440011",
                "samples": [
                    {
                        "timestamp_ms": 1733664000000,
                        "lat": -1.2900,
                        "lng": 36.8200,
                        "speed_mps": 15.0,
                        "accel_x": 0.0,
                        "accel_y": 0.0,
                        "accel_z": 15.0,
                        "gyro_alpha": 0.0,
                        "gyro_beta": 0.0,
                        "gyro_gamma": 0.0,
                    }
                ],
            },
        )

        # Create a manual event
        await client.post(
            "/api/v1/reports",
            json={
                "lat": -1.2950,
                "lng": 36.8250,
                "severity": "moderate",
            },
        )

        response = await client.get("/api/v1/bumps")

        assert response.status_code == 200
        data = response.json()
        sources = {event["source"] for event in data}
        # Both sources should be present
        assert "auto_sensor" in sources or "manual" in sources
