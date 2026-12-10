"""SQLite database connection and schema management for Road-E."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import aiosqlite

from app.config import get_settings

# Schema definition
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sensor_sessions (
    id TEXT PRIMARY KEY,
    device_label TEXT,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    sample_count INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS bump_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    speed_kmh REAL,
    peak_accel_delta REAL,
    gyro_magnitude REAL,
    severity TEXT NOT NULL CHECK (severity IN ('minor', 'moderate', 'severe')),
    bump_type TEXT NOT NULL DEFAULT 'unknown' CHECK (bump_type IN ('rubber_bump', 'pothole', 'speed_bump', 'road_crack', 'other', 'unknown')),
    source TEXT NOT NULL CHECK (source IN ('auto_sensor', 'manual')),
    road_name TEXT,
    authority TEXT,
    notes TEXT,
    validated INTEGER DEFAULT 0,
    validated_type TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sensor_sessions(id)
);

CREATE TABLE IF NOT EXISTS raw_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    timestamp_ms INTEGER NOT NULL,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    speed_mps REAL,
    accel_x REAL,
    accel_y REAL,
    accel_z REAL,
    gyro_alpha REAL,
    gyro_beta REAL,
    gyro_gamma REAL,
    accel_mag REAL,
    accel_delta REAL,
    FOREIGN KEY (session_id) REFERENCES sensor_sessions(id)
);

CREATE INDEX IF NOT EXISTS idx_bump_events_created_at ON bump_events(created_at);
CREATE INDEX IF NOT EXISTS idx_bump_events_severity ON bump_events(severity);
CREATE INDEX IF NOT EXISTS idx_bump_events_bump_type ON bump_events(bump_type);
CREATE INDEX IF NOT EXISTS idx_raw_samples_session ON raw_samples(session_id);
CREATE INDEX IF NOT EXISTS idx_raw_samples_timestamp ON raw_samples(timestamp_ms);
"""


async def init_db(db_path: str | None = None) -> None:
    """Initialize the database schema.

    Creates all required tables and indexes if they don't exist.

    Args:
        db_path: Optional database path override (uses settings default if not provided)
    """
    if db_path is None:
        db_path = get_settings().database_path

    async with aiosqlite.connect(db_path) as db:
        await db.executescript(SCHEMA_SQL)
        await db.commit()


@asynccontextmanager
async def get_db_connection(
    db_path: str | None = None,
) -> AsyncGenerator[aiosqlite.Connection, None]:
    """Get an async database connection as a context manager.

    Args:
        db_path: Optional database path override (uses settings default if not provided)

    Yields:
        aiosqlite.Connection instance
    """
    if db_path is None:
        db_path = get_settings().database_path

    db = await aiosqlite.connect(db_path)
    # Enable foreign key constraints
    await db.execute("PRAGMA foreign_keys = ON")
    try:
        yield db
    finally:
        await db.close()


async def get_session(db_path: str | None = None) -> aiosqlite.Connection:
    """Get a database connection for manual lifecycle management.

    Caller is responsible for closing the connection.

    Args:
        db_path: Optional database path override (uses settings default if not provided)

    Returns:
        aiosqlite.Connection instance (caller must close)
    """
    if db_path is None:
        db_path = get_settings().database_path

    db = await aiosqlite.connect(db_path)
    await db.execute("PRAGMA foreign_keys = ON")
    return db
