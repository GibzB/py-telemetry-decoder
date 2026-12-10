"""Pydantic v2 schemas for Road-E API."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class SensorSample(BaseModel):
    """A single motion + GPS sensor reading from the mobile client.

    Attributes:
        timestamp_ms: Unix timestamp in milliseconds
        lat: Latitude in decimal degrees
        lng: Longitude in decimal degrees
        speed_mps: Speed in meters per second (from GPS)
        accel_x: Acceleration on X-axis (m/s²)
        accel_y: Acceleration on Y-axis (m/s²)
        accel_z: Acceleration on Z-axis (m/s²)
        gyro_alpha: Rotation rate around Z-axis (deg/s) - alpha
        gyro_beta: Rotation rate around X-axis (deg/s) - beta
        gyro_gamma: Rotation rate around Y-axis (deg/s) - gamma
    """

    timestamp_ms: int = Field(..., description="Unix timestamp in milliseconds")
    lat: float = Field(..., description="Latitude in decimal degrees")
    lng: float = Field(..., description="Longitude in decimal degrees")
    speed_mps: float = Field(..., ge=0.0, description="Speed in meters per second")
    accel_x: float = Field(..., description="Acceleration X-axis (m/s²)")
    accel_y: float = Field(..., description="Acceleration Y-axis (m/s²)")
    accel_z: float = Field(..., description="Acceleration Z-axis (m/s²)")
    gyro_alpha: float = Field(
        ..., description="Gyroscope alpha - rotation around Z (deg/s)"
    )
    gyro_beta: float = Field(
        ..., description="Gyroscope beta - rotation around X (deg/s)"
    )
    gyro_gamma: float = Field(
        ..., description="Gyroscope gamma - rotation around Y (deg/s)"
    )


class TelemetryBatchRequest(BaseModel):
    """Request body for POST /api/v1/telemetry/batch.

    Attributes:
        session_id: Unique identifier for this tracking session (UUID)
        device_label: Optional human-readable device label (e.g., "Android Chrome - Dashboard")
        samples: List of sensor samples (typically 20-60 samples per 2-second batch)
    """

    session_id: str = Field(..., description="Unique session identifier (UUID)")
    device_label: str | None = Field(default=None, description="Optional device label")
    samples: list[SensorSample] = Field(
        ..., min_length=1, description="List of sensor samples"
    )


class BumpEvent(BaseModel):
    """A detected bump or manual road condition report.

    Attributes:
        id: Database ID of the bump event
        lat: Latitude of the bump location
        lng: Longitude of the bump location
        speed_kmh: Vehicle speed at time of detection (km/h), None for manual reports
        peak_accel_delta: Peak acceleration deviation from gravity (m/s²), None for manual reports
        gyro_magnitude: Peak gyroscope magnitude during bump (deg/s), None for manual reports
        severity: Classification level (minor, moderate, severe)
        bump_type: Type of road feature (rubber_bump, pothole, speed_bump, other, unknown)
        source: Detection source (auto_sensor or manual)
        created_at: ISO 8601 timestamp of when the event was recorded
    """

    id: int = Field(..., description="Database ID of the bump event")
    lat: float = Field(..., description="Latitude of the bump")
    lng: float = Field(..., description="Longitude of the bump")
    speed_kmh: float | None = Field(
        default=None, description="Speed at detection time (km/h)"
    )
    peak_accel_delta: float | None = Field(
        default=None, description="Peak acceleration delta (m/s²)"
    )
    gyro_magnitude: float | None = Field(
        default=None, description="Peak gyroscope magnitude (deg/s)"
    )
    severity: Literal["minor", "moderate", "severe"] = Field(
        ..., description="Severity classification"
    )
    bump_type: Literal["rubber_bump", "pothole", "speed_bump", "road_crack", "other", "unknown"] = Field(
        default="unknown", description="Type of road feature"
    )
    source: Literal["auto_sensor", "manual"] = Field(
        ..., description="Detection source"
    )
    created_at: str = Field(..., description="ISO 8601 timestamp of event creation")


class TelemetryBatchResponse(BaseModel):
    """Response body for POST /api/v1/telemetry/batch.

    Attributes:
        samples_received: Number of samples received in the batch
        bumps_detected: Number of bumps detected from this batch
        events: List of BumpEvent objects for any detected bumps
    """

    samples_received: int = Field(..., ge=0, description="Number of samples received")
    bumps_detected: int = Field(..., ge=0, description="Number of bumps detected")
    events: list[BumpEvent] = Field(
        default_factory=list, description="List of detected bump events"
    )


class ManualReportRequest(BaseModel):
    """Request body for POST /api/v1/reports (manual pothole/road condition reports).

    Attributes:
        lat: Latitude of the reported issue
        lng: Longitude of the reported issue
        severity: User-selected severity level
        bump_type: Type of road feature being reported
        notes: Optional free-text notes about the issue
    """

    lat: float = Field(..., description="Latitude of the reported issue")
    lng: float = Field(..., description="Longitude of the reported issue")
    severity: Literal["minor", "moderate", "severe"] = Field(
        ..., description="Severity classification"
    )
    bump_type: Literal["rubber_bump", "pothole", "speed_bump", "road_crack", "other"] = Field(
        default="other", description="Type of road feature"
    )
    notes: str | None = Field(
        default=None, description="Optional notes about the issue"
    )


class BumpListResponse(BaseModel):
    """Response for GET /api/v1/bumps with bump type classification."""

    bumps: list[BumpEvent] = Field(default_factory=list)
    total: int = Field(..., description="Total number of bumps")


class BumpValidation(BaseModel):
    """Validation feedback for a detected bump.

    Used to mark if a bump detection was correct and what type it actually was.
    """

    bump_id: int = Field(..., description="ID of the bump to validate")
    is_real: bool = Field(..., description="Was this a real bump/road feature?")
    actual_type: Literal["rubber_bump", "pothole", "speed_bump", "road_crack", "other", "false_positive"] = Field(
        ..., description="Actual type of the road feature"
    )
    notes: str | None = Field(default=None, description="Optional notes")

