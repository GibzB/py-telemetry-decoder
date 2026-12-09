"""Polars-based bump detection pipeline for BarabaraWatch v1.

This module implements a vectorized signal processing pipeline to detect
road bumps from accelerometer and gyroscope telemetry data.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

import polars as pl

from app.config import get_settings

if TYPE_CHECKING:
    from app.models import BumpEvent, SensorSample


# Earth's gravity baseline in m/s²
GRAVITY_BASELINE = 9.81


def detect_bumps(
    samples: list[SensorSample],
    session_id: str,
    start_id: int = 1,
) -> list[BumpEvent]:
    """Detect road bumps from a batch of sensor samples using Polars.

    Pipeline steps:
    1. Convert samples to Polars DataFrame
    2. Compute acceleration magnitude and delta from gravity
    3. Compute gyroscope magnitude
    4. Convert speed to km/h and apply speed gate (>= 5 km/h)
    5. Classify severity based on accel_delta thresholds
    6. Filter to only qualifying samples (minor or higher)
    7. Deduplicate consecutive bumps within 1.5-second window, keep peak
    8. Return list of BumpEvent objects

    Args:
        samples: List of SensorSample objects from the client
        session_id: Session UUID for this batch
        start_id: Starting ID for bump events (for database assignment)

    Returns:
        List of BumpEvent objects for detected bumps
    """
    if not samples:
        return []

    settings = get_settings()

    # Step 1: Convert to Polars DataFrame
    records = [s.model_dump() for s in samples]
    df = pl.DataFrame(records)

    # Step 2 & 3: Vectorized magnitude calculations
    df = df.with_columns(
        [
            # Acceleration magnitude: sqrt(x² + y² + z²)
            (
                (
                    pl.col("accel_x") ** 2
                    + pl.col("accel_y") ** 2
                    + pl.col("accel_z") ** 2
                )
                ** 0.5
            ).alias("accel_mag"),
            # Gyroscope magnitude: sqrt(alpha² + beta² + gamma²)
            (
                (
                    pl.col("gyro_alpha") ** 2
                    + pl.col("gyro_beta") ** 2
                    + pl.col("gyro_gamma") ** 2
                )
                ** 0.5
            ).alias("gyro_mag"),
            # Speed in km/h
            (pl.col("speed_mps") * 3.6).alias("speed_kmh"),
        ]
    )

    # Compute accel_delta: deviation from gravity baseline
    df = df.with_columns(
        [
            (pl.col("accel_mag") - GRAVITY_BASELINE).abs().alias("accel_delta"),
        ]
    )

    # Step 4: Speed gate - filter out samples where speed < threshold
    df = df.filter(pl.col("speed_kmh") >= settings.speed_gate_kmh)

    if df.is_empty():
        return []

    # Step 5: Classify severity based on accel_delta thresholds
    df = df.with_columns(
        [
            pl.when(pl.col("accel_delta") >= settings.bump_threshold_severe)
            .then(pl.lit("severe"))
            .when(pl.col("accel_delta") >= settings.bump_threshold_moderate)
            .then(pl.lit("moderate"))
            .when(pl.col("accel_delta") >= settings.bump_threshold_minor)
            .then(pl.lit("minor"))
            .otherwise(pl.lit(None))
            .alias("severity"),
        ]
    )

    # Step 6: Filter to only qualifying samples (minor or higher)
    df = df.filter(pl.col("severity").is_not_null())

    if df.is_empty():
        return []

    # Step 7: Deduplication - group consecutive samples within window, keep peak
    df = df.sort("timestamp_ms")

    # Create groups: assign a new group whenever the time gap exceeds the window
    window_ms = settings.deduplication_window_seconds * 1000

    df = df.with_columns(
        [
            (pl.col("timestamp_ms").diff().fill_null(0) > window_ms).alias(
                "is_new_group"
            ),
        ]
    )

    # Cumulative sum of group markers creates group IDs
    df = df.with_columns(
        [
            pl.col("is_new_group").cum_sum().alias("group_id"),
        ]
    )

    # For each group, keep the sample with max accel_delta (the peak)
    df_deduped = df.sort("accel_delta", descending=True).group_by("group_id").first()

    # Sort back by timestamp for consistent ordering
    df_deduped = df_deduped.sort("timestamp_ms")

    # Step 8: Build BumpEvent objects
    events: list[BumpEvent] = []

    # Import here to avoid circular import
    from app.models import BumpEvent

    created_at = datetime.now(UTC).isoformat()

    for idx, row in enumerate(df_deduped.iter_rows(named=True)):
        event = BumpEvent(
            id=start_id + idx,
            lat=row["lat"],
            lng=row["lng"],
            speed_kmh=row["speed_kmh"],
            peak_accel_delta=row["accel_delta"],
            severity=row["severity"],
            source="auto_sensor",
            created_at=created_at,
        )
        events.append(event)

    return events
