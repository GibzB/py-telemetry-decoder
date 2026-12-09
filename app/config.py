"""Configuration and thresholds for BarabaraWatch v1."""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-tunable settings for bump detection and app configuration."""

    model_config = SettingsConfigDict(
        env_prefix="BARABARA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Bump severity thresholds (acceleration delta in m/s²)
    # MINOR: 3.0 - 5.5 m/s²
    bump_threshold_minor: float = Field(
        default=3.0,
        ge=0.0,
        description="Minimum acceleration delta (m/s²) for MINOR severity bumps",
    )
    bump_threshold_moderate: float = Field(
        default=5.5,
        ge=0.0,
        description="Minimum acceleration delta (m/s²) for MODERATE severity bumps",
    )
    bump_threshold_severe: float = Field(
        default=9.0,
        ge=0.0,
        description="Minimum acceleration delta (m/s²) for SEVERE severity bumps",
    )

    # Speed gate threshold (km/h) - ignore samples below this speed
    speed_gate_kmh: float = Field(
        default=5.0,
        ge=0.0,
        description="Minimum speed (km/h) to consider samples for bump detection",
    )

    # Deduplication window (seconds) - group consecutive bumps within this window
    deduplication_window_seconds: float = Field(
        default=1.5,
        ge=0.0,
        description="Time window (seconds) for deduplicating consecutive bump samples",
    )

    # Database configuration
    database_path: str = Field(
        default="barabarawatch.db",
        description="Path to SQLite database file",
    )

    # Server configuration
    app_version: str = Field(
        default="0.1.0",
        description="Application version string",
    )


# Severity classification helper
SeverityLevel = Literal["minor", "moderate", "severe"]


def classify_severity(
    accel_delta: float, settings: Settings | None = None
) -> SeverityLevel | None:
    """Classify bump severity based on acceleration delta.

    Args:
        accel_delta: Acceleration deviation from gravity baseline (m/s²)
        settings: Optional Settings instance (uses defaults if not provided)

    Returns:
        Severity level string or None if below minor threshold
    """
    if settings is None:
        settings = get_settings()

    if accel_delta >= settings.bump_threshold_severe:
        return "severe"
    elif accel_delta >= settings.bump_threshold_moderate:
        return "moderate"
    elif accel_delta >= settings.bump_threshold_minor:
        return "minor"
    return None


# Singleton settings instance
_settings: Settings | None = None


def get_settings() -> Settings:
    """Get or create the singleton Settings instance."""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reset_settings() -> None:
    """Reset the singleton Settings instance (useful for testing)."""
    global _settings
    _settings = None
