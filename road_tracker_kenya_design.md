# BarabaraWatch — Kenya Road & Pothole Telemetry App (Design Document)

**Version:** 1.0 (MVP / v1 Specification)  
**Target Stack:** Python 3.11+ (with Rust-backed libraries), FastAPI, Polars, SQLite, Lightweight Mobile Web App (PWA) + Leaflet/OpenStreetMap  
**License / Philosophy:** 100% Open-Source First (zero paid APIs, zero proprietary cloud lock-in)

---

## 1. Vision & Scope

**BarabaraWatch** is a lightweight, open-source road-condition and pothole tracker for Kenya. Users mount or carry their phone while driving or riding, and the app uses mobile motion sensors (accelerometer + gyroscope + GPS) alongside manual reporting to map road bumps and potholes.

### Phased Evolution
- **v1 (This Design Doc — MVP):** Lightweight mobile web app (PWA) that captures accelerometer, gyroscope, and GPS telemetry, detects road bumps on a Python + Rust-backed server, stores events in SQLite, and displays them on an interactive OpenStreetMap.
- **v2 (Road & Authority Detection):** Automatic reverse-geocoding via OpenStreetMap (Nominatim / Overpass API) to identify the road name, road class, and responsible Kenyan authority (**KeNHA**, **KURA**, **KeRRA**, or County Government).
- **v3 (Contractor Attribution):** Match roads/corridors to awarded maintenance and construction contractors using curated datasets and open scrapers for KeNHA / Kenya Public Procurement Information Portal (PPIP).
- **v4 (Social Accountability):** Generate pre-filled X (Twitter) posts—and later automated bot updates—tagging the relevant road authority (e.g., `@KeNHAKenya`) and contractor with GPS pins and severity summaries.

---

## 2. Open-Source Tech Stack

| Layer | Technology | Why (Open-Source & Rust Advantage) |
| :--- | :--- | :--- |
| **Package & Env Manager** | `uv` | Written in Rust; ultra-fast dependency resolution and virtual environments. |
| **Web Framework** | `FastAPI` | Clean, async Python API with automatic OpenAPI docs (`/docs`). |
| **ASGI Server** | `Granian` | Written in Rust; high-throughput HTTP/ASGI server for Python. |
| **Validation** | `Pydantic v2` | Core engine (`pydantic-core`) written in Rust; fast validation of high-frequency sensor batches. |
| **Signal Processing** | `Polars` | Written in Rust; vectorized time-series windowing, smoothing, and peak detection on sensor streams. |
| **Database** | `SQLite` (via `sqlite3` / `aiosqlite`) | Zero-setup, single-file relational DB for v1; easy migration path to PostgreSQL + PostGIS later. |
| **Mobile Frontend** | Vanilla HTML5 / CSS3 / ES6 JS (PWA) | Zero build step, tiny footprint, runs in any mobile browser, installable to Home Screen. |
| **Maps** | `Leaflet.js` + `OpenStreetMap` | 100% free, open-source tiles and interactive markers—no API keys or billing. |
| **Linter / Formatter** | `Ruff` | Written in Rust; fast linting and formatting. |
| **Testing** | `pytest` + `httpx` | Standard Python unit and API integration testing. |

---

## 3. System Architecture

```text
+-------------------------------------------------------+
|             Mobile Browser / PWA (Client)             |
|  - Geolocation API (lat, lng, speed, accuracy)        |
|  - DeviceMotionEvent (accel x/y/z, gyro alpha/beta/g) |
|  - Screen Wake Lock API (keeps sensors active)        |
|  - Leaflet.js Map + Manual Pothole Report Form        |
+---------------------------+---------------------------+
                            | HTTPS (JSON Batches every 2s)
                            v
+-------------------------------------------------------+
|         Python + Rust Backend (Granian + FastAPI)     |
|  - Pydantic v2: Validates incoming sensor payloads    |
|  - Polars Pipeline: Computes accel magnitude, applies |
|    speed & gyro gates, detects & deduplicates bumps   |
|  - SQLite: Persists bump_events & sensor_sessions     |
+-------------------------------------------------------+
```

---

## 4. Repository & Folder Structure

Create a clean repository (or dedicated branch) with the following layout:

```text
barabarawatch/
├── pyproject.toml
├── README.md
├── app/
│   ├── __init__.py
│   ├── main.py                  # FastAPI app setup, static files, lifespan
│   ├── config.py                # Thresholds & environment settings
│   ├── db.py                    # SQLite connection & schema initialization
│   ├── models.py                # Pydantic v2 request/response schemas
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── telemetry.py         # POST /api/v1/telemetry/batch, GET /api/v1/bumps
│   │   └── reports.py           # POST /api/v1/reports (manual reports)
│   └── services/
│       ├── __init__.py
│       └── bump_detector.py     # Polars-based bump detection & deduplication
├── static/
│   ├── index.html               # Mobile-first UI (Tracker + Map + Report form)
│   ├── styles.css               # Lightweight responsive styling
│   ├── app.js                   # Sensor capture, batching, Leaflet map logic
│   └── manifest.json            # PWA manifest for "Add to Home Screen"
└── tests/
    ├── test_bump_detector.py    # Unit tests for Polars bump detection
    └── test_api.py              # FastAPI endpoint tests
```

---

## 5. Database Schema (SQLite)

Initialize on startup in `app/db.py`:

```sql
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
    peak_accel_delta REAL,       -- m/s^2 deviation from baseline gravity (9.81)
    gyro_magnitude REAL,         -- deg/s rotation rate magnitude
    severity TEXT NOT NULL CHECK (severity IN ('minor', 'moderate', 'severe')),
    source TEXT NOT NULL CHECK (source IN ('auto_sensor', 'manual')),
    road_name TEXT,              -- Reserved for v2 OSM lookup
    authority TEXT,              -- Reserved for v2 (KeNHA / KURA / KeRRA / County)
    notes TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sensor_sessions(id)
);

CREATE INDEX IF NOT EXISTS idx_bump_events_created_at ON bump_events(created_at);
CREATE INDEX IF NOT EXISTS idx_bump_events_severity ON bump_events(severity);
```

---

## 6. API Specification (v1)

### 6.1 `GET /health`
Returns server status and database connectivity.
```json
{"status": "ok", "version": "0.1.0"}
```

### 6.2 `POST /api/v1/telemetry/batch`
Receives a 1–3 second batch of motion + GPS samples from the mobile client.

**Request Body (Pydantic v2):**
```json
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "device_label": "Android Chrome - Dashboard",
  "samples": [
    {
      "timestamp_ms": 1733664000120,
      "lat": -1.2921,
      "lng": 36.8219,
      "speed_mps": 11.5,
      "accel_x": 0.12,
      "accel_y": -0.34,
      "accel_z": 14.85,
      "gyro_alpha": 2.1,
      "gyro_beta": 18.4,
      "gyro_gamma": 5.2
    }
  ]
}
```

**Response (`200 OK`):**
```json
{
  "samples_received": 40,
  "bumps_detected": 1,
  "events": [
    {
      "id": 12,
      "lat": -1.2921,
      "lng": 36.8219,
      "speed_kmh": 41.4,
      "peak_accel_delta": 5.04,
      "severity": "moderate",
      "source": "auto_sensor",
      "created_at": "2026-12-08T13:20:00Z"
    }
  ]
}
```

### 6.3 `POST /api/v1/reports`
Allows manual logging of a pothole or road state when standing still or riding as a passenger.

**Request Body:**
```json
{
  "lat": -1.2864,
  "lng": 36.8172,
  "severity": "severe",
  "notes": "Deep pothole near roundabout outer lane"
}
```

### 6.4 `GET /api/v1/bumps`
Returns stored bump events and manual reports for rendering on the Leaflet map.
- Optional query params: `?severity=severe&limit=500`

---

## 7. Bump Detection Algorithm (Polars Pipeline)

Implemented in `app/services/bump_detector.py` using **Polars**:

1. **Vectorized Magnitude Calculation:**
   Compute total acceleration magnitude (orientation-independent, so phone mounting angle matters less) and gyroscope magnitude:
   - `accel_mag = sqrt(accel_x^2 + accel_y^2 + accel_z^2)`
   - `accel_delta = abs(accel_mag - 9.81)` (deviation from Earth's gravity)
   - `gyro_mag = sqrt(gyro_alpha^2 + gyro_beta^2 + gyro_gamma^2)`

2. **Noise & Speed Gates:**
   - Convert `speed_mps` to `speed_kmh = speed_mps * 3.6`.
   - **Speed Gate:** Ignore samples where `speed_kmh < 5.0` (if GPS speed is available) to prevent false triggers when walking, stopping at traffic lights, or picking up the phone.
   - **Baseline Smoothing (optional rolling check):** Compare each sample against the batch median `accel_mag` to handle slight calibration offsets across different phone hardware.

3. **Threshold & Severity Classification:**
   - `minor`: `accel_delta >= 3.0` and `< 5.5` m/s²
   - `moderate`: `accel_delta >= 5.5` and `< 9.0` m/s²
   - `severe`: `accel_delta >= 9.0` m/s²
   *(These defaults in `config.py` should be tunable via environment variables for real-world calibration on Nairobi roads.)*

4. **Deduplication:**
   A single pothole generates multiple consecutive high-G samples over ~200–500ms. Group consecutive qualifying samples within a **1.5-second window** and keep only the **peak sample** (`max(accel_delta)`).

---

## 8. Mobile Browser (PWA) Implementation Details

### 8.1 Sensor Access & Permissions
- **HTTPS Requirement:** Mobile browsers (especially iOS Safari and Android Chrome) block `DeviceMotionEvent` and `Geolocation` over plain `http://` on non-localhost IP addresses.
  - **Local Testing:** Run `granian` locally on `http://localhost:8000` and expose it over HTTPS using an open-source tunnel like `cloudflared tunnel --url http://localhost:8000` (or `mkcert` for local Wi-Fi HTTPS).
- **iOS Safari Explicit Permission:** iOS 13+ requires a user gesture (button tap) to request motion sensor access:
  ```javascript
  if (typeof DeviceMotionEvent.requestPermission === "function") {
    const state = await DeviceMotionEvent.requestPermission();
    if (state !== "granted") throw new Error("Motion permission denied");
  }
  ```

### 8.2 Client-Side Batching & Wake Lock
- Buffer `devicemotion` events in an array in `app.js` alongside the latest `navigator.geolocation.watchPosition` fix.
- Flush the buffer to `POST /api/v1/telemetry/batch` every **2,000 ms** (or when buffer reaches 60 samples).
- Call `navigator.wakeLock.request("screen")` while tracking is active so the phone screen stays on and sensors keep firing.

### 8.3 Minimal Mobile UI (`static/index.html`)
Keep the v1 interface to three clean, thumb-friendly sections:
1. **Live Telemetry Bar:** Start/Stop Tracking button, current GPS status, live speed (km/h), and detected bump counter.
2. **Interactive Map:** Full-width Leaflet map centered on Nairobi (`[-1.2921, 36.8219]`) or the user's live GPS, showing color-coded circle markers (`yellow` = minor, `orange` = moderate, `red` = severe).
3. **Quick Manual Report Drawer:** One-tap severity selector + optional note + "Drop Pin Here" button.

---

## 9. Kiro Build Checklist (Step-by-Step for v1)

Use these sequential tasks in Kiro to build and verify v1:

1. **Project Setup:** Initialize `pyproject.toml` with `uv` (`fastapi`, `granian`, `pydantic`, `polars`, `aiosqlite`, `pytest`, `httpx`, `ruff`).
2. **Core Config & Database:** Implement `app/config.py` and `app/db.py` with SQLite table creation on startup.
3. **Schemas & Bump Detector:** Implement `app/models.py` (Pydantic v2) and `app/services/bump_detector.py` (Polars pipeline).
4. **Unit Tests First:** Write `tests/test_bump_detector.py` with synthetic normal-driving data, stationary phone-shake data (filtered by speed gate), and simulated pothole spikes (correctly classified and deduplicated).
5. **API Routers:** Implement `app/routers/telemetry.py`, `app/routers/reports.py`, and wire them in `app/main.py` alongside `StaticFiles`. Write `tests/test_api.py`.
6. **Frontend & Map:** Build `static/index.html`, `static/styles.css`, `static/app.js`, and `static/manifest.json` with Leaflet + OpenStreetMap + `DeviceMotionEvent` + `Geolocation`.
7. **Live Phone Test:** Start the server with `granian --interface asgi app.main:app --host 0.0.0.0 --port 8000`, expose via HTTPS tunnel, open on your phone, tap **Start Tracking**, and test by walking/driving or shaking the phone (with speed simulation toggle for desk testing).

---

## 10. Future Hooks (v2–v4 Readiness)
- **v2 (OSM Enrichment):** Add a background task in `telemetry.py` that queries Nominatim / Overpass API for `road_name` and `highway` tag, mapping `trunk`/`primary` -> `KeNHA`, `residential`/`tertiary` -> `KURA` / County, `unclassified`/`track` -> `KeRRA`.
- **v3 (Contractors):** Add a `road_contractors` SQLite table seeded from a local JSON/CSV of active Kenya road tenders.
- **v4 (X / Twitter):** Add a `GET /api/v1/bumps/{id}/tweet-intent` endpoint returning a pre-formatted `https://twitter.com/intent/tweet?text=...` URL before adding `tweepy` automation.
