"""Telemetry API router for BarabaraWatch v1.

Endpoints:
- POST /api/v1/telemetry/batch: Receive sensor batch, detect bumps, store events
- GET /api/v1/bumps: Query stored bump events
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Query

from app.db import get_db_connection
from app.models import BumpEvent, TelemetryBatchRequest, TelemetryBatchResponse
from app.services.bump_detector import detect_bumps

router = APIRouter(tags=["telemetry"])


class BumpListResponse(BumpEvent):
    """Response model for bump list items."""

    pass


@router.post("/telemetry/batch", response_model=TelemetryBatchResponse)
async def post_telemetry_batch(request: TelemetryBatchRequest) -> TelemetryBatchResponse:
    """Process a batch of sensor samples and detect road bumps.

    Args:
        request: TelemetryBatchRequest containing session info and sensor samples

    Returns:
        TelemetryBatchResponse with count of samples received and detected bumps
    """
    samples_received = len(request.samples)

    # Run bump detection on samples
    events = detect_bumps(
        samples=request.samples,
        session_id=request.session_id,
        start_id=1,  # Will be assigned by database
    )

    # Store session and bump events in SQLite
    async with get_db_connection() as db:
        # Upsert session record
        started_at = datetime.now(UTC).isoformat()
        await db.execute(
            """
            INSERT INTO sensor_sessions (id, device_label, started_at, sample_count)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                device_label = excluded.device_label,
                sample_count = sample_count + excluded.sample_count
            """,
            (request.session_id, request.device_label, started_at, samples_received),
        )

        # Insert bump events
        for event in events:
            await db.execute(
                """
                INSERT INTO bump_events (
                    session_id, lat, lng, speed_kmh, peak_accel_delta,
                    gyro_magnitude, severity, source, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    request.session_id,
                    event.lat,
                    event.lng,
                    event.speed_kmh,
                    event.peak_accel_delta,
                    None,  # gyro_magnitude not tracked in BumpEvent currently
                    event.severity,
                    event.source,
                    event.created_at,
                ),
            )

        await db.commit()

        # Fetch inserted events to get their actual IDs
        if events:
            cursor = await db.execute(
                """
                SELECT id, lat, lng, speed_kmh, peak_accel_delta, severity, source, created_at
                FROM bump_events
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (request.session_id, len(events)),
            )
            rows = await cursor.fetchall()

            # Update event IDs with actual database IDs
            events = [
                BumpEvent(
                    id=row[0],
                    lat=row[1],
                    lng=row[2],
                    speed_kmh=row[3],
                    peak_accel_delta=row[4],
                    severity=row[5],
                    source=row[6],
                    created_at=row[7],
                )
                for row in reversed(rows)  # Reverse to maintain original order
            ]

    return TelemetryBatchResponse(
        samples_received=samples_received,
        bumps_detected=len(events),
        events=events,
    )


@router.get("/bumps", response_model=list[BumpEvent])
async def get_bumps(
    severity: str | None = Query(
        default=None,
        description="Filter by severity (minor, moderate, severe)",
        pattern="^(minor|moderate|severe)$",
    ),
    limit: int = Query(
        default=500,
        ge=1,
        le=1000,
        description="Maximum number of events to return",
    ),
) -> list[BumpEvent]:
    """Query stored bump events from the database.

    Args:
        severity: Optional filter by severity level
        limit: Maximum number of events to return (default 500)

    Returns:
        List of BumpEvent objects matching the query
    """
    async with get_db_connection() as db:
        if severity:
            cursor = await db.execute(
                """
                SELECT id, lat, lng, speed_kmh, peak_accel_delta, severity, source, created_at
                FROM bump_events
                WHERE severity = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (severity, limit),
            )
        else:
            cursor = await db.execute(
                """
                SELECT id, lat, lng, speed_kmh, peak_accel_delta, severity, source, created_at
                FROM bump_events
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            )

        rows = await cursor.fetchall()

        events = [
            BumpEvent(
                id=row[0],
                lat=row[1],
                lng=row[2],
                speed_kmh=row[3],
                peak_accel_delta=row[4],
                severity=row[5],
                source=row[6],
                created_at=row[7],
            )
            for row in rows
        ]

    return events
