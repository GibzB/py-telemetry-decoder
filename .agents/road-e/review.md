# BarabaraWatch v1 Implementation Review

Implementation of Kenya Road & Pothole Telemetry App against the v1 design specification.

## Summary

The implementation delivers a complete BarabaraWatch v1 system: FastAPI backend with Polars-based bump detection, SQLite persistence, and a mobile-first PWA frontend with Leaflet/OpenStreetMap integration. All required files are present, API endpoints match the spec, and the bump detection pipeline correctly implements magnitude calculation, speed gate filtering, severity classification, and deduplication. The test suite covers the core detection logic and API contracts with 33 passing tests.

**Watch for:** gyro_magnitude field is computed but not persisted to database; multi-axis acceleration may produce unexpected classifications when phone is shaken horizontally at speed.

**Verdict:** APPROVED

## High-level view

The bump detection pipeline in `bump_detector.py` implements the exact thresholds from the spec (minor: 3.0-5.5, moderate: 5.5-9.0, severe: >=9.0 m/s²) with correct speed gate filtering at 5.0 km/h and 1.5-second deduplication window keeping peak samples. The Polars-based vectorized approach processes acceleration magnitude from all three axes, computing delta as deviation from the 9.81 m/s² gravity baseline.

The API layer exposes all four required endpoints under `/api/v1`: telemetry batch ingestion, bump queries with severity filtering, manual reports, and a health check. The telemetry endpoint upserts session records and stores detected bumps with proper foreign key relationships. Manual reports are stored with `source='manual'` and null sensor fields as expected.

The PWA frontend implements DeviceMotionEvent with iOS 13+ permission handling via modal dialog, Geolocation API with watchPosition for continuous tracking, batch flushing every 2000ms or at 60 samples, and Wake Lock API with visibility change re-acquisition. Leaflet map renders color-coded severity markers using OpenStreetMap tiles.

<details>
<summary>Issues (2)</summary>

1. **Gyro magnitude not persisted** — The bump detector computes `gyro_mag` but the telemetry router passes `None` for `gyro_magnitude` when inserting bump_events. Either persist the computed value or remove the field from the schema if intentionally unused.
2. **Multi-axis magnitude semantics** — Tests demonstrate that horizontal acceleration (x/y axes) contributes to bump detection even when z-axis shows no deviation from gravity. This may produce unexpected classifications when a phone is shaken horizontally while driving, though the speed gate mitigates stationary false positives.

</details>

<details>
<summary>Details</summary>

### Bump Detection Thresholds and Classification

The config module defines thresholds matching the spec exactly: `bump_threshold_minor=3.0`, `bump_threshold_moderate=5.5`, `bump_threshold_severe=9.0`. The `classify_severity` function uses `>=` comparisons, meaning a delta of exactly 9.0 classifies as severe, and exactly 5.5 as moderate.

The speed gate defaults to 5.0 km/h and uses `>=` comparison, so samples at exactly 5.0 km/h pass through. The deduplication window uses `> window_ms` to detect group boundaries, meaning samples exactly 1500ms apart stay in the same group.

### Speed Gate Implementation

The speed gate filter `df.filter(pl.col("speed_kmh") >= settings.speed_gate_kmh)` removes all samples below threshold before classification. The SensorSample model requires `speed_mps: float` with `ge=0.0`, so null speeds cannot be submitted via API.

### Deduplication Logic

The deduplication algorithm sorts by timestamp, then marks a new group whenever `timestamp_ms.diff() > window_ms`. Each group is reduced to its peak sample by sorting descending by `accel_delta` and taking `first()` per group. This correctly handles the case where the peak is not the first or last sample in a cluster.

### API Endpoint Verification

All four required endpoints exist:
- `GET /health` returns `{"status": "ok", "version": "0.1.0"}`
- `POST /api/v1/telemetry/batch` accepts session_id, device_label, samples array; returns samples_received, bumps_detected, events list
- `POST /api/v1/reports` accepts lat, lng, severity, notes; stores as manual event
- `GET /api/v1/bumps` accepts optional `severity` query param with regex validation and `limit` with bounds 1-1000

The telemetry batch endpoint upserts sessions using `ON CONFLICT DO UPDATE`, accumulating sample_count across batches.

### Frontend Sensor Handling

The app.js implements the iOS permission pattern: checking `typeof DeviceMotionEvent.requestPermission === 'function'` and showing a modal with "Grant Permission" button. Batch flushing uses `setInterval(flushBuffer, 2000)` and an early flush when `sampleBuffer.length >= 60`. The wake lock is requested via `navigator.wakeLock.request('screen')` with re-acquisition on `visibilitychange`.

### PWA Manifest

The manifest.json declares standalone display with Nairobi-appropriate theme colors. Icons reference `/icons/icon-*.png` paths which are not present in the repository but would be needed for full PWA installation.

</details>

<details>
<summary>Files Changed</summary>

| File | Change |
|------|--------|
| `app/__init__.py` | Package marker |
| `app/config.py` | Pydantic Settings with tunable thresholds |
| `app/db.py` | SQLite connection and schema initialization |
| `app/main.py` | FastAPI app with lifespan, routers, static files |
| `app/models.py` | Pydantic v2 request/response schemas |
| `app/routers/__init__.py` | Router package marker |
| `app/routers/telemetry.py` | POST /telemetry/batch, GET /bumps endpoints |
| `app/routers/reports.py` | POST /reports endpoint |
| `app/services/__init__.py` | Services package marker |
| `app/services/bump_detector.py` | Polars bump detection pipeline |
| `static/index.html` | Mobile-first PWA UI |
| `static/styles.css` | Responsive styling with severity colors |
| `static/app.js` | Sensor capture, batching, Leaflet map |
| `static/manifest.json` | PWA manifest |
| `tests/test_bump_detector.py` | 18 unit tests for detection |
| `tests/test_api.py` | 15 API endpoint tests |

</details>
