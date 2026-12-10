/**
 * Road-E - Mobile PWA Application
 * 
 * Handles:
 * - DeviceMotionEvent with iOS permission handling
 * - Geolocation tracking
 * - Sensor batching and transmission
 * - Screen Wake Lock
 * - Leaflet map integration with live tracking
 * - Manual report submission
 * 
 * HTTPS Requirement:
 * Mobile browsers (iOS Safari, Android Chrome) block DeviceMotionEvent
 * and Geolocation over plain HTTP on non-localhost addresses.
 * 
 * Local Testing Options:
 * 1. Run on http://localhost:8000 (sensors work on same device)
 * 2. Use cloudflared tunnel: `cloudflared tunnel --url http://localhost:8000`
 * 3. Use mkcert for local Wi-Fi HTTPS
 */

(function() {
    'use strict';
    
    // ============================================
    // Configuration
    // ============================================
    const CONFIG = {
        API_BASE: '/api/v1',
        BATCH_INTERVAL_MS: 2000,
        MAX_BATCH_SIZE: 60,
        DEFAULT_MAP_CENTER: [-1.2921, 36.8219], // Nairobi
        DEFAULT_ZOOM: 15,
        SEVERITY_COLORS: {
            minor: '#f1c40f',
            moderate: '#e67e22',
            severe: '#e74c3c'
        },
        BUMP_TYPE_STYLES: {
            'speed_bump': {
                color: '#000000',
                fillColor: '#ffffff',
                pattern: 'striped',
                weight: 3
            },
            'rubber_bump': {
                color: '#f1c40f',
                fillColor: '#f1c40f',
                weight: 2
            },
            'pothole': {
                emoji: '🕳️',
                color: '#795548'
            }
        }
    };
    
    // ============================================
    // Application State
    // ============================================
    const state = {
        isTracking: false,
        sessionId: null,
        wakeLock: null,
        watchPositionId: null,
        
        // Current GPS fix
        gps: {
            lat: null,
            lng: null,
            speed: null,    // m/s
            accuracy: null
        },
        
        // Sensor sample buffer
        sampleBuffer: [],
        
        // Bump count
        bumpCount: 0,
        
        // Motion permission state (iOS)
        motionPermission: 'unknown', // 'unknown', 'granted', 'denied'
        
        // Map and markers
        map: null,
        markers: [],
        userMarker: null,
        
        // Map picker mode
        isPickerMode: false,
        pickerMarker: null,
        pickerLat: null,
        pickerLng: null
    };
    
    // ============================================
    // DOM Elements
    // ============================================
    const elements = {
        trackingBtn: document.getElementById('trackingBtn'),
        gpsStatus: document.getElementById('gpsStatus'),
        speedValue: document.getElementById('speedValue'),
        bumpCount: document.getElementById('bumpCount'),
        reportDrawer: document.getElementById('reportDrawer'),
        drawerToggle: document.getElementById('drawerToggle'),
        reportForm: document.getElementById('reportForm'),
        reportNotes: document.getElementById('reportNotes'),
        permissionModal: document.getElementById('permissionModal'),
        grantPermissionBtn: document.getElementById('grantPermissionBtn'),
        cancelPermissionBtn: document.getElementById('cancelPermissionBtn'),
        pickerModeBtn: document.getElementById('pickerModeBtn'),
        pickerCancelBtn: document.getElementById('pickerCancelBtn')
    };
    
    // ============================================
    // Initialization
    // ============================================
    async function init() {
        initMap();
        setupEventListeners();
        await loadExistingBumps();
        startLiveUpdates(); // Start polling for new bumps
        
        // Check if motion sensors require permission (iOS 13+)
        if (typeof DeviceMotionEvent.requestPermission === 'function') {
            // Check if we already have permission stored
            const storedPermission = localStorage.getItem('motionPermission');
            if (storedPermission === 'granted') {
                state.motionPermission = 'granted';
            } else {
                state.motionPermission = 'pending';
            }
        } else {
            state.motionPermission = 'granted';
        }
    }
    
    // ============================================
    // Leaflet Map Setup
    // ============================================
    function initMap() {
        state.map = L.map('map', {
            center: CONFIG.DEFAULT_MAP_CENTER,
            zoom: CONFIG.DEFAULT_ZOOM,
            zoomControl: true
        });
        
        // Use CyclOSM tiles - free, no API key, reliable
        L.tileLayer('https://{s}.tile-cyclosm.openstreetmap.fr/cyclosm/{z}/{x}/{y}.png', {
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
            subdomains: 'abc',
            maxZoom: 19
        }).addTo(state.map);
        
        // Create user location marker
        const userIcon = L.divIcon({
            className: 'user-marker',
            html: '<div class="user-dot"></div>',
            iconSize: [20, 20],
            iconAnchor: [10, 10]
        });
        
        state.userMarker = L.marker(CONFIG.DEFAULT_MAP_CENTER, {
            icon: userIcon,
            opacity: 0
        }).addTo(state.map);
    }
    
    // ============================================
    // Load Existing Bumps from API
    // ============================================
    async function loadExistingBumps() {
        try {
            const response = await fetch(`${CONFIG.API_BASE}/bumps?limit=500`);
            if (!response.ok) {
                console.warn('Failed to load existing bumps:', response.status);
                return;
            }
            
            const bumps = await response.json();
            
            bumps.forEach(bump => {
                addBumpMarker(bump);
            });
            
            console.log(`Loaded ${bumps.length} existing bumps`);
        } catch (error) {
            console.error('Error loading bumps:', error);
        }
    }
    
    // ============================================
    // Live Updates - Poll for new bumps
    // ============================================
    let lastBumpId = 0;
    let liveUpdateInterval = null;
    
    async function startLiveUpdates() {
        // Get the latest bump ID
        try {
            const response = await fetch(`${CONFIG.API_BASE}/bumps?limit=1`);
            const bumps = await response.json();
            if (bumps.length > 0) {
                lastBumpId = bumps[0].id;
            }
        } catch (error) {
            console.warn('Could not get latest bump ID:', error);
        }
        
        // Poll every 3 seconds for new bumps
        liveUpdateInterval = setInterval(async () => {
            try {
                const response = await fetch(`${CONFIG.API_BASE}/bumps?limit=50`);
                const bumps = await response.json();
                
                // Find new bumps
                const newBumps = bumps.filter(b => b.id > lastBumpId);
                
                if (newBumps.length > 0) {
                    console.log(`Found ${newBumps.length} new bumps`);
                    
                    newBumps.forEach(bump => {
                        addBumpMarker(bump);
                        if (bump.id > lastBumpId) {
                            lastBumpId = bump.id;
                        }
                    });
                    
                    // Update bump count if tracking
                    if (state.isTracking) {
                        const autoNew = newBumps.filter(b => b.source === 'auto_sensor').length;
                        state.bumpCount += autoNew;
                        elements.bumpCount.textContent = state.bumpCount;
                    }
                }
            } catch (error) {
                console.warn('Live update error:', error);
            }
        }, 3000);
        
        console.log('Live updates started');
    }
    
    function stopLiveUpdates() {
        if (liveUpdateInterval) {
            clearInterval(liveUpdateInterval);
            liveUpdateInterval = null;
            console.log('Live updates stopped');
        }
    }
    
    // ============================================
    // Add Bump Marker to Map
    // ============================================
    function addBumpMarker(bump) {
        let marker;
        const bumpType = bump.bump_type;
        const style = CONFIG.BUMP_TYPE_STYLES[bumpType];
        
        // Handle pothole with emoji marker
        if (bumpType === 'pothole' && style) {
            const potholeIcon = L.divIcon({
                html: `<div class="pothole-marker">${style.emoji}</div>`,
                className: 'pothole-icon',
                iconSize: [32, 32],
                iconAnchor: [16, 16]
            });
            marker = L.marker([bump.lat, bump.lng], { icon: potholeIcon });
        }
        // Handle speed bump with striped pattern
        else if (bumpType === 'speed_bump' && style) {
            marker = L.circleMarker([bump.lat, bump.lng], {
                radius: 10,
                fillColor: style.fillColor,
                color: style.color,
                weight: style.weight,
                opacity: 1,
                fillOpacity: 0.9,
                dashArray: '4, 2'  // Creates striped effect
            });
        }
        // Handle rubber bump (yellow)
        else if (bumpType === 'rubber_bump' && style) {
            marker = L.circleMarker([bump.lat, bump.lng], {
                radius: 8,
                fillColor: style.fillColor,
                color: style.color,
                weight: style.weight,
                opacity: 1,
                fillOpacity: 0.8
            });
        }
        // Default: use severity color
        else {
            const color = CONFIG.SEVERITY_COLORS[bump.severity] || CONFIG.SEVERITY_COLORS.minor;
            marker = L.circleMarker([bump.lat, bump.lng], {
                radius: 8,
                fillColor: color,
                color: 'rgba(255, 255, 255, 0.8)',
                weight: 2,
                opacity: 1,
                fillOpacity: 0.8
            });
        }
        
        // Format date
        const date = bump.created_at ? bump.created_at.split('T')[0] : '';
        const time = bump.created_at ? bump.created_at.split('T')[1]?.substring(0, 8) : '';
        
        // Determine header color based on type or severity
        let headerColor = CONFIG.SEVERITY_COLORS[bump.severity] || CONFIG.SEVERITY_COLORS.minor;
        if (bumpType === 'rubber_bump') headerColor = '#f1c40f';
        else if (bumpType === 'speed_bump') headerColor = '#000000';
        else if (bumpType === 'pothole') headerColor = '#795548';
        
        // Add popup with details and validation buttons
        const popupId = `popup-${bump.id}`;
        const popupContent = `
            <div class="bump-popup" id="${popupId}">
                <div class="popup-header">
                    <strong style="color: ${headerColor}">${bump.severity.toUpperCase()}</strong>
                    <span class="popup-id">#${bump.id}</span>
                </div>
                <div class="popup-details">
                    <div>📅 ${date} ${time}</div>
                    <div>⚡ ${bump.speed_kmh ? bump.speed_kmh.toFixed(1) : 'N/A'} km/h</div>
                    <div>📊 ${bump.peak_accel_delta ? bump.peak_accel_delta.toFixed(2) : 'N/A'} m/s²</div>
                    <div>📍 ${bump.lat.toFixed(4)}, ${bump.lng.toFixed(4)}</div>
                    <div class="popup-source">Source: ${bump.source}</div>
                </div>
                <div class="popup-validation">
                    <div class="validation-row">
                        <span>Was this real?</span>
                        <div class="validation-btns">
                            <button class="val-btn val-yes" onclick="validateBump(${bump.id}, true)" title="Yes, real bump">👍</button>
                            <button class="val-btn val-no" onclick="validateBump(${bump.id}, false)" title="No, false positive">👎</button>
                        </div>
                    </div>
                    <div class="type-row">
                        <span>Type:</span>
                        <div class="type-btns">
                            <button class="type-btn" onclick="setBumpType(${bump.id}, 'rubber_bump')" title="Rubber Bump">🛑 Rubber</button>
                            <button class="type-btn" onclick="setBumpType(${bump.id}, 'pothole')" title="Pothole">🕳️ Pothole</button>
                            <button class="type-btn" onclick="setBumpType(${bump.id}, 'speed_bump')" title="Speed Bump">⚠️ Speed</button>
                        </div>
                    </div>
                </div>
                <div class="popup-status" id="status-${bump.id}"></div>
            </div>
        `;
        marker.bindPopup(popupContent, { maxWidth: 280 });
        
        marker.addTo(state.map);
        state.markers.push(marker);
    }
    
    // ============================================
    // Validate Bump (thumbs up/down)
    // ============================================
    window.validateBump = async function(bumpId, isReal) {
        const statusEl = document.getElementById(`status-${bumpId}`);
        
        // Find marker index
        const markerIndex = state.markers.findIndex((m) => {
            const popup = m.getPopup();
            return popup && popup.getContent().includes(`popup-${bumpId}`);
        });
        const marker = markerIndex !== -1 ? state.markers[markerIndex] : null;
        
        // Close popup before potential removal
        if (marker) {
            marker.closePopup();
        }
        
        // If false positive, remove marker immediately
        if (!isReal && marker) {
            marker.remove();
            state.markers.splice(markerIndex, 1);
            console.log(`Bump ${bumpId} removed as false positive`);
            return;
        }
        
        // If confirmed real, update style
        if (isReal && marker) {
            marker.setStyle({ color: '#2ecc71', weight: 3 });
        }
        
        if (statusEl) {
            statusEl.innerHTML = isReal 
                ? '<span class="status-confirmed">✓ Confirmed as real</span>'
                : '<span class="status-rejected">✗ Marked as false positive</span>';
        }
        
        // Disable validation buttons
        const popupEl = document.getElementById(`popup-${bumpId}`);
        if (popupEl) {
            popupEl.querySelectorAll('.val-btn').forEach(btn => btn.disabled = true);
        }
        
        console.log(`Bump ${bumpId} validated as ${isReal ? 'real' : 'false positive'}`);
    };
    
    // ============================================
    // Update Marker Style by Type
    // ============================================
    function updateMarkerStyle(marker, bumpType) {
        if (!marker) return;
        
        const style = CONFIG.BUMP_TYPE_STYLES[bumpType];
        if (!style) return;
        
        if (bumpType === 'rubber_bump') {
            marker.setStyle({
                fillColor: style.fillColor,
                color: style.color,
                weight: style.weight,
                fillOpacity: 0.8,
                dashArray: null
            });
        } else if (bumpType === 'speed_bump') {
            marker.setStyle({
                fillColor: style.fillColor,
                color: style.color,
                weight: style.weight,
                fillOpacity: 0.9,
                dashArray: '4, 2'
            });
        }
        // For pothole, we'd need to replace the marker entirely with an icon
        // That's more complex, so we skip it for runtime updates
    }
    
    // ============================================
    // Set Bump Type
    // ============================================
    window.setBumpType = async function(bumpId, bumpType) {
        const statusEl = document.getElementById(`status-${bumpId}`);
        const typeLabels = {
            'rubber_bump': '🛑 Rubber Bump',
            'pothole': '🕳️ Pothole',
            'speed_bump': '⚠️ Speed Bump',
            'road_crack': ' cracks',
            'other': '📍 Other'
        };
        
        if (statusEl) {
            statusEl.innerHTML = '<span class="status-loading">Saving...</span>';
        }
        
        try {
            const response = await fetch(`${CONFIG.API_BASE}/bumps/${bumpId}/validate?is_real=true&bump_type=${bumpType}`, {
                method: 'PATCH',
                headers: { 'Content-Type': 'application/json' }
            });
            
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }
            
            if (statusEl) {
                statusEl.innerHTML = `<span class="status-typed">Type set: ${typeLabels[bumpType] || bumpType}</span>`;
            }
            
            // Update marker style
            const marker = state.markers.find((m, i) => {
                const popup = m.getPopup();
                return popup && popup.getContent().includes(`popup-${bumpId}`);
            });
            
            updateMarkerStyle(marker, bumpType);
            
            // Disable type buttons
            const popupEl = document.getElementById(`popup-${bumpId}`);
            if (popupEl) {
                popupEl.querySelectorAll('.type-btn').forEach(btn => btn.disabled = true);
            }
            
            console.log(`Bump ${bumpId} type set to ${bumpType}`);
        } catch (error) {
            console.error('Type update failed:', error);
            if (statusEl) {
                statusEl.innerHTML = '<span class="status-error">Failed to save</span>';
            }
        }
    };
    
    // ============================================
    // Event Listeners
    // ============================================
    function setupEventListeners() {
        // Tracking button
        elements.trackingBtn.addEventListener('click', handleTrackingToggle);
        
        // Report drawer toggle
        elements.drawerToggle.addEventListener('click', toggleReportDrawer);
        
        // Report form submission
        elements.reportForm.addEventListener('submit', handleReportSubmit);
        
        // Permission modal buttons
        elements.grantPermissionBtn.addEventListener('click', requestMotionPermission);
        elements.cancelPermissionBtn.addEventListener('click', () => {
            elements.permissionModal.hidden = true;
        });
        
        // Map picker mode button
        if (elements.pickerModeBtn) {
            elements.pickerModeBtn.addEventListener('click', togglePickerMode);
        }
        
        // Picker cancel button
        if (elements.pickerCancelBtn) {
            elements.pickerCancelBtn.addEventListener('click', cancelPickerMode);
        }
    }
    
    // ============================================
    // Tracking Toggle
    // ============================================
    async function handleTrackingToggle() {
        if (state.isTracking) {
            stopTracking();
        } else {
            await startTracking();
        }
    }
    
    // ============================================
    // Start Tracking
    // ============================================
    async function startTracking() {
        // Check iOS motion permission first
        if (state.motionPermission === 'pending') {
            elements.permissionModal.hidden = false;
            return;
        }
        
        if (state.motionPermission === 'denied') {
            alert('Motion sensor permission was denied. Please enable it in your browser settings.');
            return;
        }
        
        state.isTracking = true;
        state.sessionId = crypto.randomUUID();
        state.sampleBuffer = [];
        state.bumpCount = 0;
        elements.bumpCount.textContent = '0';
        
        // Update UI
        updateTrackingButton(true);
        
        // Request screen wake lock
        await requestWakeLock();
        
        // Start GPS tracking
        startGeolocation();
        
        // Start motion sensor listening
        startMotionSensors();
        
        // Start batch interval
        state.batchInterval = setInterval(flushBuffer, CONFIG.BATCH_INTERVAL_MS);
        
        // Register session with server
        try {
            await fetch(`${CONFIG.API_BASE}/telemetry/batch`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    session_id: state.sessionId,
                    device_label: navigator.userAgent.match(/\(([^)]+)\)/)?.[1] || 'Unknown Device',
                    samples: []
                })
            });
        } catch (error) {
            console.error('Failed to register session:', error);
        }
        
        console.log('Tracking started, session:', state.sessionId);
    }
    
    // ============================================
    // Stop Tracking
    // ============================================
    function stopTracking() {
        state.isTracking = false;
        
        // Update UI
        updateTrackingButton(false);
        
        // Release wake lock
        releaseWakeLock();
        
        // Stop GPS
        if (state.watchPositionId !== null) {
            navigator.geolocation.clearWatch(state.watchPositionId);
            state.watchPositionId = null;
        }
        
        // Stop motion sensors
        stopMotionSensors();
        
        // Clear batch interval
        if (state.batchInterval) {
            clearInterval(state.batchInterval);
            state.batchInterval = null;
        }
        
        // Flush remaining samples
        if (state.sampleBuffer.length > 0) {
            flushBuffer();
        }
        
        // Reset GPS status
        updateGpsStatus('inactive');
        
        console.log('Tracking stopped');
    }
    
    // ============================================
    // Update Tracking Button UI
    // ============================================
    function updateTrackingButton(isActive) {
        const btn = elements.trackingBtn;
        
        if (isActive) {
            btn.classList.add('active');
            btn.querySelector('.btn-icon').textContent = '⏹';
            btn.querySelector('.btn-text').textContent = 'Stop';
        } else {
            btn.classList.remove('active');
            btn.querySelector('.btn-icon').textContent = '▶';
            btn.querySelector('.btn-text').textContent = 'Start';
        }
    }
    
    // ============================================
    // iOS Motion Permission Request
    // ============================================
    async function requestMotionPermission() {
        elements.permissionModal.hidden = true;
        
        try {
            const permission = await DeviceMotionEvent.requestPermission();
            
            if (permission === 'granted') {
                state.motionPermission = 'granted';
                // Remember permission for future visits
                localStorage.setItem('motionPermission', 'granted');
                // Now start tracking
                await startTracking();
            } else {
                state.motionPermission = 'denied';
                localStorage.setItem('motionPermission', 'denied');
                alert('Motion sensor permission denied. Bump detection will not work.');
            }
        } catch (error) {
            console.error('Error requesting motion permission:', error);
            state.motionPermission = 'denied';
            alert('Failed to request motion permission: ' + error.message);
        }
    }
    
    // ============================================
    // Screen Wake Lock
    // ============================================
    async function requestWakeLock() {
        if ('wakeLock' in navigator) {
            try {
                state.wakeLock = await navigator.wakeLock.request('screen');
                console.log('Wake lock acquired');
                
                // Re-acquire on visibility change
                document.addEventListener('visibilitychange', handleVisibilityChange);
            } catch (error) {
                console.warn('Wake lock failed:', error);
            }
        }
    }
    
    function releaseWakeLock() {
        if (state.wakeLock) {
            state.wakeLock.release();
            state.wakeLock = null;
            document.removeEventListener('visibilitychange', handleVisibilityChange);
            console.log('Wake lock released');
        }
    }
    
    async function handleVisibilityChange() {
        if (document.visibilityState === 'visible' && state.isTracking) {
            try {
                state.wakeLock = await navigator.wakeLock.request('screen');
            } catch (error) {
                console.warn('Failed to re-acquire wake lock:', error);
            }
        }
    }
    
    // ============================================
    // Geolocation
    // ============================================
    function startGeolocation() {
        if (!navigator.geolocation) {
            console.warn('Geolocation not supported');
            updateGpsStatus('error');
            return;
        }
        
        updateGpsStatus('pending');
        
        state.watchPositionId = navigator.geolocation.watchPosition(
            handleGeolocationSuccess,
            handleGeolocationError,
            {
                enableHighAccuracy: true,
                maximumAge: 1000,
                timeout: 10000
            }
        );
    }
    
    function handleGeolocationSuccess(position) {
        const { latitude, longitude, speed, accuracy } = position.coords;
        
        state.gps.lat = latitude;
        state.gps.lng = longitude;
        state.gps.speed = speed; // m/s
        state.gps.accuracy = accuracy;
        
        // Update UI
        updateGpsStatus('active');
        
        // Update speed display (convert m/s to km/h)
        const speedKmh = speed !== null ? speed * 3.6 : 0;
        elements.speedValue.textContent = Math.round(speedKmh);
        
        // Update user marker
        state.userMarker.setLatLng([latitude, longitude]);
        state.userMarker.setOpacity(1);
        
        // Center map on first GPS fix
        if (!state.map.initialCentered) {
            state.map.setView([latitude, longitude], CONFIG.DEFAULT_ZOOM);
            state.map.initialCentered = true;
        }
    }
    
    function handleGeolocationError(error) {
        console.error('Geolocation error:', error);
        updateGpsStatus('error');
    }
    
    function updateGpsStatus(status) {
        const statusDot = elements.gpsStatus.querySelector('.status-dot');
        
        statusDot.classList.remove('gps-inactive', 'gps-active', 'gps-error');
        
        switch (status) {
            case 'active':
                statusDot.classList.add('gps-active');
                break;
            case 'error':
                statusDot.classList.add('gps-error');
                break;
            default:
                statusDot.classList.add('gps-inactive');
        }
    }
    
    // ============================================
    // Motion Sensors
    // ============================================
    let motionHandler = null;
    
    function startMotionSensors() {
        motionHandler = handleDeviceMotion;
        window.addEventListener('devicemotion', motionHandler);
    }
    
    function stopMotionSensors() {
        if (motionHandler) {
            window.removeEventListener('devicemotion', motionHandler);
            motionHandler = null;
        }
    }
    
    function handleDeviceMotion(event) {
        if (!state.isTracking) return;
        
        const { accelerationIncludingGravity, rotationRate } = event;
        
        if (!accelerationIncludingGravity) return;
        
        const sample = {
            timestamp_ms: Date.now(),
            lat: state.gps.lat,
            lng: state.gps.lng,
            speed_mps: state.gps.speed,
            accel_x: accelerationIncludingGravity.x,
            accel_y: accelerationIncludingGravity.y,
            accel_z: accelerationIncludingGravity.z,
            gyro_alpha: rotationRate?.alpha || 0,
            gyro_beta: rotationRate?.beta || 0,
            gyro_gamma: rotationRate?.gamma || 0
        };
        
        state.sampleBuffer.push(sample);
        
        // Flush if buffer is full
        if (state.sampleBuffer.length >= CONFIG.MAX_BATCH_SIZE) {
            flushBuffer();
        }
    }
    
    // ============================================
    // Buffer Flush & API Transmission
    // ============================================
    async function flushBuffer() {
        if (state.sampleBuffer.length === 0) return;
        
        const samples = [...state.sampleBuffer];
        state.sampleBuffer = [];
        
        try {
            const response = await fetch(`${CONFIG.API_BASE}/telemetry/batch`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    session_id: state.sessionId,
                    device_label: null,
                    samples: samples
                })
            });
            
            if (!response.ok) {
                console.error('Batch upload failed:', response.status);
                // Re-queue samples on failure
                state.sampleBuffer.unshift(...samples);
                return;
            }
            
            const result = await response.json();
            
            // Update bump count and add new markers
            if (result.bumps_detected > 0) {
                state.bumpCount += result.bumps_detected;
                elements.bumpCount.textContent = state.bumpCount;
                
                result.events.forEach(bump => {
                    addBumpMarker(bump);
                });
            }
            
            console.log(`Uploaded ${samples.length} samples, ${result.bumps_detected} bumps detected`);
            
        } catch (error) {
            console.error('Error flushing buffer:', error);
            // Re-queue samples on error
            state.sampleBuffer.unshift(...samples);
        }
    }
    
    // ============================================
    // Report Drawer
    // ============================================
    function toggleReportDrawer() {
        const isOpen = elements.reportDrawer.classList.toggle('open');
        elements.drawerToggle.setAttribute('aria-expanded', isOpen);
        elements.reportForm.setAttribute('aria-hidden', !isOpen);
    }
    
    // ============================================
    // Map Picker Mode
    // ============================================
    function togglePickerMode() {
        if (state.isPickerMode) {
            cancelPickerMode();
        } else {
            enterPickerMode();
        }
    }
    
    function enterPickerMode() {
        state.isPickerMode = true;
        
        // Update UI
        if (elements.pickerModeBtn) {
            elements.pickerModeBtn.classList.add('active');
            elements.pickerModeBtn.querySelector('.btn-text').textContent = 'Cancel';
        }
        
        // Change cursor
        document.getElementById('map').style.cursor = 'crosshair';
        
        // Add map click listener
        state.map.on('click', handleMapClick);
        
        // Show instruction
        showToast('Tap on the map to place a marker');
    }
    
    function cancelPickerMode() {
        state.isPickerMode = false;
        state.pickerLat = null;
        state.pickerLng = null;
        
        // Remove picker marker
        if (state.pickerMarker) {
            state.map.removeLayer(state.pickerMarker);
            state.pickerMarker = null;
        }
        
        // Update UI
        if (elements.pickerModeBtn) {
            elements.pickerModeBtn.classList.remove('active');
            elements.pickerModeBtn.querySelector('.btn-text').textContent = 'Drop Pin';
        }
        
        // Reset cursor
        document.getElementById('map').style.cursor = '';
        
        // Remove map click listener
        state.map.off('click', handleMapClick);
    }
    
    function handleMapClick(event) {
        const { lat, lng } = event.latlng;
        
        state.pickerLat = lat;
        state.pickerLng = lng;
        
        // Remove existing picker marker
        if (state.pickerMarker) {
            state.map.removeLayer(state.pickerMarker);
        }
        
        // Create picker marker
        const pickerIcon = L.divIcon({
            className: 'picker-marker',
            html: '<div class="picker-pin"></div>',
            iconSize: [30, 42],
            iconAnchor: [15, 42]
        });
        
        state.pickerMarker = L.marker([lat, lng], {
            icon: pickerIcon,
            draggable: true
        }).addTo(state.map);
        
        // Update position on drag
        state.pickerMarker.on('dragend', function(e) {
            const pos = e.target.getLatLng();
            state.pickerLat = pos.lat;
            state.pickerLng = pos.lng;
        });
        
        // Update location info
        document.getElementById('reportLocationInfo').textContent = '📌 Pinned location (drag to adjust)';
        
        // Open report drawer
        elements.reportDrawer.classList.add('open');
        elements.drawerToggle.setAttribute('aria-expanded', 'true');
        elements.reportForm.setAttribute('aria-hidden', 'false');
        
        // Exit picker mode but keep marker
        state.isPickerMode = false;
        if (elements.pickerModeBtn) {
            elements.pickerModeBtn.classList.remove('active');
            elements.pickerModeBtn.querySelector('.btn-text').textContent = 'Drop Pin';
        }
        document.getElementById('map').style.cursor = '';
        state.map.off('click', handleMapClick);
        
        showToast('Marker placed! Select severity and submit.');
    }
    
    function showToast(message) {
        // Remove existing toast
        const existing = document.querySelector('.toast');
        if (existing) existing.remove();
        
        const toast = document.createElement('div');
        toast.className = 'toast';
        toast.textContent = message;
        document.body.appendChild(toast);
        
        setTimeout(() => {
            toast.classList.add('fade-out');
            setTimeout(() => toast.remove(), 300);
        }, 2500);
    }
    
    // ============================================
    // Manual Report Submission (updated for picker)
    // ============================================
    async function handleReportSubmit(event) {
        event.preventDefault();
        
        const formData = new FormData(event.target);
        const severity = formData.get('severity');
        const notes = formData.get('notes')?.trim() || null;
        
        // Use picker location if available, otherwise use GPS
        let lat, lng;
        
        if (state.pickerLat !== null && state.pickerLng !== null) {
            lat = state.pickerLat;
            lng = state.pickerLng;
        } else if (state.gps.lat !== null && state.gps.lng !== null) {
            lat = state.gps.lat;
            lng = state.gps.lng;
        } else {
            alert('GPS position not available. Please wait for GPS lock or use "Drop Pin" to select a location on the map.');
            return;
        }
        
        const report = {
            lat: lat,
            lng: lng,
            severity: severity,
            notes: notes
        };
        
        try {
            const response = await fetch(`${CONFIG.API_BASE}/reports`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(report)
            });
            
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }
            
            const result = await response.json();
            
            // Add marker to map
            addBumpMarker({
                lat: report.lat,
                lng: report.lng,
                severity: report.severity,
                notes: report.notes,
                speed_kmh: null
            });
            
            // Remove picker marker if exists
            if (state.pickerMarker) {
                state.map.removeLayer(state.pickerMarker);
                state.pickerMarker = null;
            }
            state.pickerLat = null;
            state.pickerLng = null;
            
            // Reset location info
            document.getElementById('reportLocationInfo').textContent = '📍 Current GPS location';
            
            // Clear form
            elements.reportNotes.value = '';
            
            // Close drawer
            elements.reportDrawer.classList.remove('open');
            elements.drawerToggle.setAttribute('aria-expanded', 'false');
            elements.reportForm.setAttribute('aria-hidden', 'true');
            
            console.log('Manual report submitted:', result);
            showToast('Report submitted!');
            
        } catch (error) {
            console.error('Report submission failed:', error);
            alert('Failed to submit report. Please try again.');
        }
    }
    
    // ============================================
    // Initialize on DOM Ready
    // ============================================
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
    
})();
