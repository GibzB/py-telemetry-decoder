"""Manual reports API router for BarabaraWatch v1.

Endpoints:
- POST /api/v1/reports: Create a manual bump/road condition report
"""

from datetime import UTC, datetime

from fastapi import APIRouter

from app.db import get_db_connection
from app.models import BumpEvent, ManualReportRequest

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post("", response_model=BumpEvent)
async def post_manual_report(request: ManualReportRequest) -> BumpEvent:
    """Create a manual road condition report.

    Args:
        request: ManualReportRequest containing location, severity, and optional notes

    Returns:
        BumpEvent object for the created report
    """
    created_at = datetime.now(UTC).isoformat()

    async with get_db_connection() as db:
        cursor = await db.execute(
            """
            INSERT INTO bump_events (
                session_id, lat, lng, speed_kmh, peak_accel_delta,
                gyro_magnitude, severity, source, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                None,  # No session for manual reports
                request.lat,
                request.lng,
                None,  # No speed for manual reports
                None,  # No accel delta for manual reports
                None,  # No gyro magnitude for manual reports
                request.severity,
                "manual",
                request.notes,
                created_at,
            ),
        )
        await db.commit()

        event_id = cursor.lastrowid

    return BumpEvent(
        id=event_id,
        lat=request.lat,
        lng=request.lng,
        speed_kmh=None,
        peak_accel_delta=None,
        severity=request.severity,
        source="manual",
        created_at=created_at,
    )
