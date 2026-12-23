# Changelog

All notable changes to the **ARK-BOT** project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Unreleased

- Added 45 playable movement studies, speed control, timeline scrubbing and a foot support overlay. The library lists three unsupported poses as disabled.
- Added a detachable monitor for 12 servo targets, joint angles, PWM counts and the selected leg’s inverse kinematics.
- Linked joystick and keyboard driving to the movement library. The simulator now uses the ARKBOT wordmark, graphite panels, cyan contact indicators and orange selections.
- Updated the simulator screenshot gallery and added tests for the library, servo conversion and keyboard focus.

## v3.0.0-rc.1 — 2026-12-23

- Added the Python CAD simulator, virtual joystick, optional gamepad, side-by-side replay and foot switch diagnostics.
- Added the 50 Hz 2027 joystick planner for XIAO ESP32-C6 with a browser controller at `/drive`, serial commands, a 300 ms input timeout and debounced foot feedback for configured hardware.
- Started PWM outputs released. Classic Commander actions now require explicit servo initialization. The new joystick mode defaults to preview and needs a separate calibrated build for live movement.
- Applied the power flags at the final legacy IK write. Retained platform brownout protection. Reduced serial reporting to 100 ms in classic mode and 150 ms during drive sessions.
- Removed tracked station credentials and the fixed AP password from the active configuration. Old credentials in history need rotation.
- Archived the previous main on `archive/v2.0.1` and kept its original version tag and build history.

## [v2.0.1] - 2026-09-05

### Changed
- **Cyber Twerk 100mm Pelvic Elevation (`dance_twerk`)**:
  - Deepened front limb crouch down to $Z = -58\text{mm}$ and arched rear limbs to $Z = -158\text{mm} \dots -160\text{mm}$, creating a dramatic **$\ge 100\text{mm}$ height difference** between the front and rear of the chassis.
  - Enhanced vertical pelvic jounce amplitude ($55\text{mm}$ stroke), asymmetric lateral hip pops ($\pm 22\text{mm}$ horizontal sway, $55\text{mm}$ vertical tilt), and fast Figure-8 rotational orbit.
- **Increased Active Horizon Max Compensation Limit to 80mm**:
  - Expanded `STABILIZATION_MAX_DZ` from $35\text{mm}$ to $80\text{mm}$ ($\pm 80\text{mm}$ vertical leg stroke authority) for aggressive slope and uneven terrain leveling.
  - Updated WebUI Artificial Horizon & IMU Telemetry (`/gyro`) and Python Companion GUI sliders with $5\text{mm} - 100\text{mm}$ range and $80\text{mm}$ default preset.

## [v2.0.0] - 2026-09-05

### Added
- **Direct WebUI USB / Bluetooth Gamepad Support**:
  - Integrated browser HTML5 Gamepad API for direct controller teleoperation without needing Python or external desktop companion apps.
  - Interactive **Gamepad Button Remapping Suite** (`⚙️ Map Buttons & Deadband`) allowing custom assignments for Buttons 0–15 and D-Pad directions to all robot actions and height levels, persistently saved to `localStorage`.
  - Configurable thumbstick deadband ($5\% - 40\%$) and live hardware input diagnostics visualizer.
  - Multi-level dynamic locomotion height selectors (Low: `-80mm`, Normal: `-100mm`, High: `-125mm`, and Max: `-155mm`) with dedicated UI pills, stand preset buttons, and gamepad triggers.
- **Robot Dance Routines & 3D Harmonic Kinematics**:
  - **Enhanced Hula Hoop Dance (`dance_hula`)**: Center body lifts into elevated posture ($Z = -105\text{mm}$) and executes a silky-smooth 32-step harmonic 3D circular gyration featuring $2\omega$ vertical pelvic bounce ($Z_{\text{bounce}} = 6\text{mm} \cdot \cos(2\theta)$) and smooth sinusoidal lead-in/out velocity tapering.
  - **Cyber Moonwalk Glide (`dance_moonwalk`)**: Multi-axis diagonal weight shifting with high-arch backward foot glide and synchronized chest pulse creating the illusion of gliding backwards across the floor.
  - **Cyber Body Wave & Pushups (`dance_body_wave`)**: Longitudinal traveling spinal wave rippling along the chassis, followed by energetic double-pulse front pushups.
  - **Cyber Twerk Dance (`dance_twerk`)**: Low front bow stance with high-frequency vertical pelvic snaps, alternating lateral hip pops/shimmy, and rear rotational Figure-8 gyration.
  - **Twist & Shimmy Dance (`dance_twist`)**: Rhythmic diagonal hip twist and alternating front paw tap sequence.
  - Added dedicated Commander deck gesture buttons and selectable triggers in the Gamepad Button Mapper.
- **Active Dynamic Horizon Stabilization (Closed-Loop IMU Leveling)**:
  - Added PD closed-loop leveling logic on ESP32-C6 computing real-time leg $\Delta Z$ height adjustments from MPU6050 pitch/roll tilt and gyro rates.
  - EMA filter smoothing to ensure smooth attitude compensation without jitter.
  - Added `/api/stabilize` endpoint and dedicated Gyro & Stabilization control deck.
- **Modern Modular Cyber Web App Interface (`include/web_page.h`)**:
  - Completely redesigned responsive cyberpunk web interface with multi-page navigation:
    - `/` / `/commander`: Dynamic joystick drive, height selector, and action buttons.
    - `/calib`: 12-Servo interactive joint visualizer, test poses, and persistent offset calibration.
    - `/gyro`: Artificial Horizon & 3D IMU Telemetry dashboard.
    - `/setup`: WiFi AP/STA network management and Web OTA Firmware flasher.

### Changed
- **Zero-Backlog Real-Time Kinematics & Instant Emergency Brake**:
  - Refactored `executeAction()` to automatically flush stale commands in FreeRTOS `actionQueue` (`xQueueReset`) on continuous movement requests.
  - Instant freeze on `stop`: immediately clears action queue, zeroes leg velocities, aborts `wait_reach()`, and synchronizes target sites (`site_expect = site_now`) to eliminate trailing lag on stick release.
  - Simplified locomotion drive to a single responsive thumbstick with dynamic speed scaling ($0.6\times - 2.5\times$).
- **Thread-Safe I2C Hardware Bus Access**:
  - Protected all PCA9685 servo driver and MPU6050 IMU bus transactions with FreeRTOS `i2cMutex` to prevent race conditions between web polling and kinematics loops.

## [v1.0.6] - 2026-09-05

### Added
- **MPU6050 6-Axis IMU & Attitude Estimator on ESP32-C6 I2C Bus**:
  - Direct low-overhead I2C register burst sampling (`Wire`) on primary address `0x68` (fallback `0x69`).
  - Configured digital low-pass filter (`DLPF ~44Hz`), gyroscope sensitivity ($\pm 500^\circ/\text{s}$), and accelerometer sensitivity ($\pm 4\text{g}$).
  - 50Hz Complementary Filter sensor fusion combining $98\%$ high-rate gyro integration with $2\%$ accelerometer gravity reference to deliver smooth, drift-free **Pitch** and **Roll** angles.
  - Zero Level Tare Calibration routine (`calibrateMPU6050()`) averaging 80 samples and saving persistent pitch/roll offsets and gyro biases to NVS (`ark_cfg`).
- **Web UI Cyber Artificial Horizon Instrument (`/` & `/calib`)**:
  - Built high-contrast circular Attitude Director Indicator (ADI) vector canvas widget with sky/ground division, white pitch ladder markings ($\pm 10^\circ, \pm 20^\circ, \pm 30^\circ$), yellow aircraft reference reticle, and top roll bank index markers.
  - Dynamic 3D Kinematics visualizer integration: physical robot pitch and roll angles tilt the 3D projected quadruped chassis in real time.
  - Added one-click **🎯 Zero IMU** calibration button calling `/api/imu/calibrate`.
- **Python Desktop Companion GUI Artificial Horizon (`gui/horizon_widget.py`)**:
  - Vector-rendered `QPainter` Artificial Horizon avionics gauge embedded in `CommanderPanel` and `TelemetryPanel`.
  - Real-time attitude synchronization in both USB Serial streaming and Wi-Fi modes.
  - 3D Kinematics Viewport (`Viewport3D`) with dynamic attitude body tilting based on live IMU orientation.
- **Multi-Interface IMU Telemetry**:
  - **OLED Dashboard**: Added IMU orientation cycle (`IMU: P:XX R:XX`).
  - **Telemetry API & Serial Stream**: Extended `/api/status` and 20Hz Serial JSON with complete `"imu"` object (`ready`, `pitch`, `roll`, `ax`, `ay`, `az`, `gx`, `gy`, `gz`).

## [v1.0.5] - 2026-09-05

### Added
- **Battery Voltage Monitoring via Xiao Expansion A0 (GPIO 0)**:
  - Integrated 12-bit ADC battery sensing across a 10kΩ / 2.2kΩ voltage divider.
  - Implemented calibrated millivolt reading with Exponential Moving Average (EMA) filtering to smooth out servo current switching noise.
- **Dynamic Multiplier Calibration with NVS Persistence**:
  - Configured default calibrated ratio (`5.06586` matching $10.0\text{V} / 1.974\text{V}$).
  - Added dedicated **Battery Voltage & Multiplier Card** on `/setup` page with live voltage readout, raw divider voltage, and one-click NVS save.
  - Added interactive "Quick Multiplier Calculator" helper to calculate ratios automatically from a multimeter measurement.
- **Multi-Interface Battery Telemetry & HUD**:
  - **OLED Display**: Added 4-stage rotating HUD cycle displaying `BAT: XX.XV (X.XXV)` on the status line.
  - **Web UI (`/`, `/calib`, `/setup`)**: Added live battery voltage indicator badge with adaptive color coding.
  - **Python Desktop Companion GUI**: Integrated live battery indicator badge in top header and telemetry panel.
  - **Telemetry API**: Extended `/api/status` and 20Hz Serial JSON stream with `"vbat"`, `"vdiv"`, and `"vbat_mult"`.

## [v1.0.4] - 2026-09-04

### Added
- **Dynamic Multi-Level Walking Height Locomotion**:
  - Implemented dynamic stance and swing clearance profiles for walking gaits:
    - **🔻 Low / Crouch**: $Z = -80.0\text{ mm}$ (Swing lift $Z = -50.0\text{ mm}$)
    - **🚶 Normal**: $Z = -100.0\text{ mm}$ (Swing lift $Z = -60.0\text{ mm}$)
    - **🔺 High / Tall**: $Z = -125.0\text{ mm}$ (Swing lift $Z = -85.0\text{ mm}$)
  - Gaits (`step_forward`, `step_back`, `turn_left`, `turn_right`, `turn_180_*`) dynamically adapt to the selected walking height in real time.
  - Added smooth stance transitions between heights while standing.
- **Locomotion D-Pad Walking Height Controls**:
  - **Python Companion GUI**: Integrated a dedicated Walk Height segmented selector directly into the **Locomotion D-Pad** box (`[ 🔻 Low (-80mm) ]`, `[ 🚶 Normal (-100mm) ]`, `[ 🔺 High (-125mm) ]`) with active cyber-glow highlights.
  - **WebUI Commander**: Added `Low`, `Normal`, and `High` pills into the Locomotion & Turning card header.
- **Bi-directional Height Telemetry**:
  - Added `"walk_height"` field to Serial and Web JSON status reports for instantaneous two-way GUI sync.

### Changed
- **Standing Detection Threshold**:
  - Updated `is_stand()` threshold from `<= -85.0mm` to `<= -70.0mm` so that Low/Crouch stance ($Z = -80.0\text{ mm}$) is accurately identified as standing.

## [v1.0.3] - 2026-09-04

### Added
- **180° Reverse Turn (U-Turn) Kinematics & Controls**:
  - Implemented `turn_180_left` and `turn_180_right` routines in FreeRTOS `actionTask`.
  - Added dedicated **⟲ 180° TURN LEFT** and **⟳ 180° TURN RIGHT** buttons in the Locomotion Commander panel.
  - Automatically executes an exact 8-step synchronized diagonal-pair gait cycle with ground clearance to rotate the robot a full 180° from front to rear.
- **Python Desktop Companion GUI (`gui/`)**:
  - Built high-performance desktop GUI with **PySide6** and cyber-dark aesthetic.
  - Interactive **3D Vector Kinematics Viewport** with exact forward trigonometric projection ($w, v, \alpha, \beta, \gamma$), 4 articulated legs (Coxa, Femur, Tibia), foot ground shadows, contact points, and mouse orbit/pan/zoom.
  - **Locomotion Commander Panel**: Directional D-Pad, 180° U-turn buttons, posture switches (Stand/Sit/Stop), gestures (Hand Shake/Wave), and step/speed controls.
  - **Joint Calibrator Panel**: Individual $0^\circ-180^\circ$ sliders for 12 servo channels, Center All ($90^\circ$ Neutral), and Master Power toggles.
  - **Diagnostics & Telemetry Panel**: Live Cartesian $(X, Y, Z)$ coordinates, servo angles, packet counter, and communication console.
- **Dual Connectivity & Zero-Latency Engine**:
  - **USB Serial Streaming**: Continuous 20Hz newline-delimited JSON stream over USB Serial with immediate OS buffer flushing (`_ser.flush()`).
  - **Wi-Fi Direct IP Caching**: Resolves `arkbot.local` to direct IP upon connection, dropping network response latency from **5,000ms down to 34ms**.
  - **Zero-Dependency Core**: Uses standard Python libraries (`http.client`, `urllib`, `socket`) + `PySide6` + `pyserial` with no external dependencies.
- **Structured JSON Serial Protocol**:
  - Real-time telemetry: `{"t":..., "robot":"ARK-BOT", "version":"v1.0.3", "pca":true, "mode":"...", "moving":..., "sites":[[x,y,z],...], "angles":[[c,f,t],...], "pwr":[[true,true,true],...]}`
  - Structured bidirectional command execution for actions, individual servos, master power, and calibration.

### Fixed
- **Serial Parsing Latency**:
  - Replaced blocking `Serial.readStringUntil('\n')` in `loop()` with non-blocking character accumulation and `Serial.setTimeout(5)`, making serial command execution sub-millisecond.
- **Wi-Fi Driver Lock Contention & TCP Closing**:
  - Added `Connection: close` headers to `/api/status` responses and throttled `WiFi.RSSI()` and `WiFi.status()` queries to eliminate network stack stalls.
- **Data Key Normalization**:
  - Unified data schemas between Serial (`pca`, `pwr`) and WebUI (`pcaReady`, `enabled`) so all GUI panels update in real time.

---

## [v1.0.1] - 2026-09-04

### Fixed
- **Calibration "Center All (90°)" & Slider Overwrite Issue**:
  - Gated background FreeRTOS kinematics task with `kinematicsActive` flag so entering calibration mode or clicking "Center All (90°)" directly controls PCA9685 PWM registers without interference.
- **Exact Arduino Nano Kinematics Restoration**:
  - Restored exact 1-to-1 hardware channel and leg mapping matching original Arduino Nano layout (0: Front-Right, 1: Rear-Right, 2: Front-Left, 3: Rear-Left) and joint order (Coxa, Femur, Tibia).
  - Ported authentic Nano equations for gaits, spot turns, body shifting, and hand gestures.
- **Live 3D Kinematics Web Visualizer**:
  - Added real-time Cartesian sites telemetry (`"sites": [[x, y, z], ...]`) to `/api/status`.
  - Implemented exact forward kinematics geometry on HTML5 Canvas in `/` Commander to accurately animate all 4 limbs, stance elevation, and foot ground contact pads in real time.
- **Vector Cyber Logo Asset**:
  - Replaced broken raster base64 logo with a high-definition vector SVG cybernetic quadruped emblem across all UI pages.
- **PCA9685 Offline Detection & Safety Guard**:
  - Dynamic I2C connection verification; accurately displays `STATUS: PCA OFFLINE (0x40)` in red when servo driver is disconnected.
  - Added action lockouts and OLED alert (`! PCA9685 OFFLINE !`) when hardware is unpowered.
  - Enabled auto-recovery when PCA9685 power / I2C is reconnected.

---

## [v1.0.0] - 2026-09-04

### Added
- **Full Inverse Kinematics & 3D Trigonometric Engine Ported to ESP32-C6**:
  - Implemented 50Hz (20ms) high-precision FreeRTOS kinematics task executing continuous Cartesian-to-Polar inverse kinematics transformations (`cartesian_to_polar` and `polar_to_servo`).
  - Seamless interpolation and trajectory tracking towards `site_expect` across all 4 legs.
- **Cyber Action Commander Homepage (`/`)**:
  - Homepage served at [`http://arkbot.local/`](http://arkbot.local/) is now the primary **Motion Commander Dashboard**.
  - Directional Motion D-Pad: **FORWARD**, **BACKWARD**, **TURN LEFT**, **TURN RIGHT**, and **STOP / REST**.
  - Posture & Gesture Triggers: **STAND UP** (height -100mm), **SIT DOWN** (rest height -56mm), **HAND SHAKE**, and **HAND WAVE**.
  - Live 3D/2D Kinematics simulator displaying real-time robot pose.
  - Step counter selector ($1, 2, 3, 5, 10$ steps) and Gait speed multiplier ($1.0\times, 1.5\times, 2.0\times$).
- **Asynchronous FreeRTOS Motion Queue**:
  - Dedicated background action worker task executing gaits smoothly without blocking HTTP WebServer requests or UI responsiveness.
  - Instant motion abort / emergency stop support.
- **Unified 3-Page Navigation Header**:
  - Seamless switching across `🎮 Commander` (`/`), `🎯 Calibrator` (`/calib`), and `⚙️ Setup` (`/setup`).
- **REST & Serial Command Protocol**:
  - `POST /api/action`: Execute motion routines via REST API.
  - Legacy Serial command interface (`w <action_mode> <steps>`) supported for HC-06 Bluetooth / Serial UART remote controllers.

### Changed
- Promoted project to **v1.0.0** stable release.
- Homepage `/` now hosts the Action Commander dashboard while calibration is available at `/calib`.

---

## [v0.1.2] - 2026-09-04


### Added
- **Dedicated Setup & Wi-Fi Configuration (`/setup`)**:
  - Available at [`http://arkbot.local/setup`](http://arkbot.local/setup).
  - One-click **2.4GHz Wi-Fi scanning** with visual RSSI signal bars, security status (WPA/WPA2/WPA3/Open), and channel listing.
  - Interactive network selector that auto-fills SSID upon clicking a scanned network.
  - Wi-Fi credentials form with password visibility toggle (show/hide).
  - Persistent **NVS storage** (`ark_wifi` namespace) for saving custom Wi-Fi network credentials across power cycles.
  - Connection & system telemetry dashboard: active mode (STA vs SoftAP), assigned Station IP, SoftAP IP, device MAC address, hostname, RSSI, antenna status, and system uptime.
  - Device management actions: Wi-Fi reconnect, Wi-Fi credentials reset, and controller reboot with automated countdown reconnect overlay.
- **Dedicated Calibration Route (`/calib`)**:
  - Calibration page moved from root `/` to [`http://arkbot.local/calib`](http://arkbot.local/calib).
  - Root route (`/`) automatically redirects (HTTP 302) to `/calib`.
- **Unified Navigation Header**:
  - Cyber-themed navigation tabs (`🎯 Calibrator` and `⚙️ Setup`) integrated across all Web UI pages.
  - Retained RF Antenna toggle widget and live PCA9685/Wi-Fi status badges across pages.
- **REST API Endpoints**:
  - `GET /api/wifi/scan`: Discovers nearby Wi-Fi access points and returns JSON list.
  - `GET /api/wifi/status`: Returns comprehensive network connection status and hardware telemetry.
  - `POST /api/wifi/save`: Saves new Wi-Fi credentials to NVS and triggers connection.
  - `POST /api/wifi/reconnect`: Reconnects to configured Wi-Fi network.
  - `POST /api/wifi/reset`: Clears saved Wi-Fi configuration from NVS.
  - `POST /api/reboot`: Safely reboots the ESP32-C6 controller.

### Changed
- Moved visual kinematics calibrator from root `/` to `/calib`.
- Configured partition table to `min_spiffs.csv` to allocate 1.96MB flash space for multi-page Web UI application.

---

## [v0.1.1] - 2026-09-02


### Added
- **Seeed Studio XIAO ESP32-C6 RF Antenna Switching**:
  - Software-controlled RF switch via GPIO 3 (Power Enable) and GPIO 14 (Antenna Select).
  - Runtime toggle between **Internal Ceramic Antenna** and **External U.FL / IPEX Antenna** directly from Web UI header.
  - Persistent NVS storage for antenna preference across power cycles.
  - Live RSSI (dBm) signal strength reporting in Web UI and OLED cycling display.
- **Hardware Architecture Modernization**:
  - Migrated core controller from Arduino Nano to **Seeed Studio XIAO ESP32-C6** (160MHz RISC-V, Wi-Fi 6, BLE 5).
  - Integrated **PCA9685 16-Channel I2C PWM Servo Driver** for dedicated 5V/6V servo power and jitter-free pulse generation.
  - Direct 1-to-1 port mapping matching original Nano $D_2 \dots D_{13}$ connections to PCA9685 Channels $2 \dots 13$.
- **Web UI & Embedded Server**:
  - Embedded high-performance, dark-mode cyber robotics Web UI stored directly in flash memory (`PROGMEM`).
  - **Wi-Fi Station Mode**: Automated connection to local network (`<local-only>`) with mDNS hostname ([`http://arkbot.local`](http://arkbot.local)).
  - **SoftAP Fallback**: Broadcasts `ARK-BOT-AP` (`192.168.4.1`) when out of home Wi-Fi range.
- **Visual Kinematics Engine**:
  - Multi-perspective visualization: **3D Isometric**, **Top-Down (Footprint)**, and **Side Elevation**.
  - Smooth mechanical LERP interpolation for realistic servo speed dynamics.
  - Symmetrical $90^\circ$ neutral calibration stance matching physical mechanical horn alignment.
  - Ground contact ripple effects and projected limb shadows.
- **Power Management (3-Tier Start / Stop / Release)**:
  - Master Start / Release buttons to toggle holding torque across all 12 servos.
  - Per-leg power switches (`PWR ON / PWR OFF`) for isolating single limbs.
  - Individual joint power switches (`ON / OFF`) to safely adjust horns by hand with zero holding current.
- **Audio & OLED Telemetry**:
  - Native ESP32 LEDC PWM buzzer driver on pin `D3` (`GPIO 21`) with melodic boot, step tick, completion, and warning chimes.
  - 0.96" SSD1306 OLED display dashboard showing live angle matrix, heartbeat indicator, mode, and assigned IP address.
  - Hardware probing for PCA9685 at boot and runtime with dedicated OLED alert screen and auto-reconnect recovery.
- **Brand Assets & Developer Attribution**:
  - Processed and generated high-DPI transparent white and black brand logos ($128\times128$ and $256\times256$).
  - Embedded glowing brand logo in Web UI header navigation and central robot chassis reactor plate.
  - Added engineering credit footer for Amuthesan / Ark Technology.

### Changed
- Rebranded project from **UAZ** to **ARK-BOT**.
- Replaced direct GPIO bit-banging (`Servo.h`) with hardware-timed I2C PWM (`Adafruit_PWMServoDriver`).
- Updated `README.md` with port-by-port wiring tables, hardware schematics, and connection instructions.

### Removed
- Removed placeholder Stand and Sit pose macros in favor of calibrated neutral midpoint alignment ($90^\circ$).

---

## [v0.1.0] - 2026-09-01
- Initial codebase foundation and quadruped kinematics architecture.
