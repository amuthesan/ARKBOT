# ARK-BOT Developer API Specification

Comprehensive API reference and integration guide for external developers building mobile applications, desktop software, web interfaces, gamepad bridges, ROS / ROS2 nodes, and automation scripts to control the **ARK-BOT Quadruped Robot**.

---

## Joystick drive

The 2027 motion service runs at 50 Hz. Its explicit leg order is **FL, FR, RL, RR**. The older `sites`, `angles`, `pwr` and legacy control endpoints retain **FR, RR, FL, RL**. Use the nested `drive` object for the new planner.

### Quick start

From a released controller, open `/drive` and select Preview, or send these newline-terminated USB serial commands. The last command exits the session. For continuous motion, refresh the axes at approximately 10–15 Hz.

```text
drive preview
drive stick 0.5 0 0.2
drive stick 0 0 0
drive status
drive exit
```

| Request | Behaviour |
|---|---|
| GET `/api/drive` | Current session, joint targets, contacts and faults |
| POST `/api/drive` with `mode=preview` | Enter a software-only drive session from released idle |
| POST with `mode=stick&forward=0.5&left=0&turn=0.2` | Set all three normalized axes together |
| POST with `mode=stop` | Clear velocity demand, finish the current landing and require a neutral command before moving again |
| POST with `mode=exit` | Leave the session and release live outputs |
| USB `drive arm` | Start a locally configured live session only. No web arming |

POST bodies use form encoding. Each axis must be finite and within −1 to +1. The body frame uses positive X forward, positive Y left and positive turn counterclockwise. The nominal limits are 21 mm/s and 4.8°/s with a shared motion budget. Stop also takes effect after 300 ms without renewed nonzero input. Send all zeroes before resuming. These are software controls, not an emergency power disconnect.

The response exposes `mode`, `order`, `wired`, `raw`, `closed`, `expired`, `fault`, `swing`, `tick`, `x_mm`, `y_mm`, `heading_deg` and `joints`. Contact bit 0 is FL, bit 1 FR, bit 2 RL and bit 3 RR. With no pins configured both masks are null. The swing index is −1 between steps. Each joint row contains yaw, pitch and knee bend in geometric degrees. Reported body pose is integrated motion, not measured odometry. Invalid axes return HTTP 400. Invalid mode transitions or commands when another owner controls motion return 409.

### Hardware configuration

The standard build disables **live joystick output**. To prepare a separate hardware build, copy `include/arkbot_local.h.example` to `include/arkbot_local.h`, which Git ignores. Supply verified GPIO assignments, contact polarity and measured trim values. The first row is FL. The default assumes active-low contacts and pull-ups. Four distinct GPIOs are required. Verify the complete wiring and read the masks with outputs released. The code rejects several reserved board signals but cannot detect all expansion-board conflicts.

With `ARKBOT_LIVE_DRIVE` enabled, `drive arm` requires a detected PCA9685, a released legacy controller and four debounced contacts. It immediately commands the initial stance. Check the supported chassis, servo direction, zeroes, pulse range, travel and a physical means of disconnecting actuator power before arming. The nominal 102–512 PWM counts and mirrored angles come from the older board mapping. Physical accuracy, travel and loaded stability are unverified.

Switch state changes require three equal 20 ms samples. The controller checks supporting contacts and verifies that the lifted switch opens. Unexpected early contact, failed release, missed touchdown, reach errors or PWM write failures latch a fault and stop motion updates. It allows up to 300 ms for touchdown and holds the last output on fault. Inspect the mechanism before exiting and rearming. The legacy IMU levelling corrections are not applied to the new planner.

The classic endpoints below describe v2 compatibility. Release all outputs before starting preview. The firmware keeps saved Wi-Fi settings in NVS. With no local AP key, the controller creates one on boot and displays it only via the USB `ap-key` command. Restrict access to the device network.

## 📑 Table of Contents

1. [System Architecture & Connectivity](#1-system-architecture--connectivity)
2. [Robot Kinematics & Coordinate System](#2-robot-kinematics--coordinate-system)
3. [PCA9685 Servo Hardware Channel Mapping](#3-pca9685-servo-hardware-channel-mapping)
4. [HTTP REST API Reference](#4-http-rest-api-reference)
   - [Telemetry & Status (`GET /api/status`)](#get-apistatus)
   - [Locomotion & Action Dispatcher (`POST /api/action`)](#post-apiaction)
   - [Dynamic Horizon Stabilization (`POST /api/stabilize`)](#post-apistabilize)
   - [IMU Level Tare Calibration (`POST /api/imu/calibrate`)](#post-apiimucalibrate)
   - [Direct Servo Joint Control (`POST /api/servo`)](#post-apiservo)
   - [Master & Joint Power Control (`POST /api/power`)](#post-apipower)
   - [Servo Centering / Calibration Wave (`POST /api/init`)](#post-apiinit)
   - [Buzzer Chime (`POST /api/beep`)](#post-apibeep)
   - [RF Antenna Selector (`POST /api/antenna`)](#post-apiantenna)
   - [Battery Voltage Divider Calibration (`POST /api/battery/multiplier`)](#post-apibatterymultiplier)
   - [Wi-Fi Network Management (`/api/wifi/*`)](#wi-fi-network-management-apiwifi)
   - [System Reboot (`POST /api/reboot`)](#post-apireboot)
   - [Over-The-Air (OTA) Firmware Flash (`POST /update`)](#post-update)
5. [USB Serial Protocol Reference (115200 Baud)](#5-usb-serial-protocol-reference-115200-baud)
   - [Structured JSON Serial Commands](#structured-json-serial-commands)
   - [High-Speed Serial Telemetry Stream](#high-speed-serial-telemetry-stream)
   - [ASCII Plaintext & Legacy Commands](#ascii-plaintext--legacy-commands)
6. [Code Examples for External Developers](#6-code-examples-for-external-developers)
   - [Python Client Example](#python-rest--serial-client)
   - [JavaScript / TypeScript / Node.js Client Example](#javascript--nodejs-fetch-example)
   - [cURL Command Reference](#curl-quick-reference)
7. [Developer Best Practices & Gotchas](#7-developer-best-practices--gotchas)

---

## 1. System Architecture & Connectivity

ARK-BOT exposes two primary control interfaces:

| Interface | Transport | Default Address / Port | Format | Typical Latency |
| :--- | :--- | :--- | :--- | :--- |
| **HTTP REST API** | Wi-Fi 6 (Station or SoftAP) | `http://arkbot.local/` or `http://192.168.4.1` (Port 80) | JSON / Form-Data (CORS `*`) | $10 - 30\text{ ms}$ |
| **USB Serial CLI / JSON** | USB-C CDC (ESP32-C6) | `115200` Baud, 8N1 | Newline-delimited JSON / ASCII | $< 2\text{ ms}$ |

### Network Connectivity
- **mDNS Hostname**: `http://arkbot.local`
- **SoftAP Mode (Fallback/Direct)**:
  - **SSID**: `ARK-BOT-AP`
  - **Password** from the USB serial command `ap-key`, or the locally configured value.
  - **IP Address**: `http://192.168.4.1`
- **CORS Support**: Legacy HTTP endpoints send `Access-Control-Allow-Origin: *` headers, allowing direct cross-origin browser requests (e.g. from local web apps or companion dashboards).

---

## 2. Robot Kinematics & Coordinate System

### Quadruped Link Lengths & Physical Dimensions
- **Femur (Thigh) Length ($L_a$)**: `84.0 mm`
- **Tibia (Calf) Length ($L_b$)**: `145.0 mm`
- **Coxa (Hip) Length ($L_c$)**: `72.5 mm`
- **Chassis Base Dimensions ($L_{side}$)**: `145.4 mm` (Square base)

```
        FRONT
  FL (Leg 2)   FR (Leg 0)
     \            /
      +----------+
      |  CHASSIS |
      +----------+
     /            \
  RL (Leg 3)   RR (Leg 1)
         REAR
```

### Leg & Joint Indexing
- **Leg 0**: Front-Right (**FR**)
- **Leg 1**: Rear-Right (**RR**)
- **Leg 2**: Front-Left (**FL**)
- **Leg 3**: Rear-Left (**RL**)

- **Joint 0**: Coxa / Hip (Yaw axis)
- **Joint 1**: Femur / Thigh (Pitch axis)
- **Joint 2**: Tibia / Calf (Pitch axis)

### Cartesian Coordinate Frame per Leg $(X, Y, Z)$
- **$X$ (Lateral / Outward)**: Distance outward from the hip pivot ($+X$ = away from body center, default neutral $X = 124.0\text{ mm}$).
- **$Y$ (Longitudinal / Forward-Back)**: Forward / backward displacement from the hip center ($+Y$ = forward stride, $-Y$ = backward stride).
- **$Z$ (Vertical Height)**: Vertical extension downwards from hip pivot (measured in **negative millimeters**):
  - **Mechanical Rest / Sit**: $Z = -56.0\text{ mm}$
  - **Low / Crouch Height**: $Z = -80.0\text{ mm}$ (Swing lift $Z_{up} = -50.0\text{ mm}$)
  - **Normal Stance Height**: $Z = -100.0\text{ mm}$ (Swing lift $Z_{up} = -60.0\text{ mm}$)
  - **High / Tall Stance Height**: $Z = -125.0\text{ mm}$ (Swing lift $Z_{up} = -85.0\text{ mm}$)
  - **Max / Extra-Tall Height**: $Z = -155.0\text{ mm}$ (Swing lift $Z_{up} = -110.0\text{ mm}$)

---

## 3. PCA9685 Servo Hardware Channel Mapping

Servos are driven via an I2C PCA9685 16-channel 12-bit PWM driver at `0x40` running at $50\text{ Hz}$ ($20\text{ ms}$ period, $500\text{ µs} - 2500\text{ µs}$ pulse width).

| PCA9685 Channel | Leg Index | Leg Name | Joint Index | Joint Name | Neutral Angle |
| :---: | :---: | :--- | :---: | :--- | :---: |
| **CH 4** | `0` | Front-Right (FR) | `0` | Coxa (Hip) | $90^\circ$ |
| **CH 2** | `0` | Front-Right (FR) | `1` | Femur (Thigh) | $90^\circ$ |
| **CH 3** | `0` | Front-Right (FR) | `2` | Tibia (Calf) | $90^\circ$ |
| **CH 7** | `1` | Rear-Right (RR) | `0` | Coxa (Hip) | $90^\circ$ |
| **CH 5** | `1` | Rear-Right (RR) | `1` | Femur (Thigh) | $90^\circ$ |
| **CH 6** | `1` | Rear-Right (RR) | `2` | Tibia (Calf) | $90^\circ$ |
| **CH 10** | `2` | Front-Left (FL) | `0` | Coxa (Hip) | $90^\circ$ |
| **CH 8** | `2` | Front-Left (FL) | `1` | Femur (Thigh) | $90^\circ$ |
| **CH 9** | `2` | Front-Left (FL) | `2` | Tibia (Calf) | $90^\circ$ |
| **CH 13** | `3` | Rear-Left (RL) | `0` | Coxa (Hip) | $90^\circ$ |
| **CH 11** | `3` | Rear-Left (RL) | `1` | Femur (Thigh) | $90^\circ$ |
| **CH 12** | `3` | Rear-Left (RL) | `2` | Tibia (Calf) | $90^\circ$ |

---

## 4. HTTP REST API Reference

All requests accept parameters via **URL query parameters**, **`application/x-www-form-urlencoded`**, or **`multipart/form-data`**. Responses are returned as JSON (`application/json`).

---

### `GET /api/status`
Returns real-time telemetry, battery measurements, MPU6050 IMU attitude, active stabilization status, Cartesian limb coordinates, and servo angles.

#### Response Example
```json
{
  "robot": "ARK-BOT",
  "version": "v3.0.0-rc.1",
  "pca": true,
  "pcaReady": true,
  "mode": "STAND (Normal: -100mm)",
  "walk_height": "normal",
  "moving": false,
  "uptime": 142,
  "extAntenna": false,
  "rssi": -48,
  "vbat": 8.12,
  "vdiv": 1.603,
  "vbat_mult": 5.06586,
  "imu": {
    "ready": true,
    "pitch": 0.4,
    "roll": -0.8,
    "ax": 0.02,
    "ay": -0.01,
    "az": 0.99,
    "gx": 0.0,
    "gy": 0.1,
    "gz": 0.0
  },
  "stabilize": {
    "enabled": true,
    "active": true,
    "kp_p": 1.30,
    "kp_r": 1.60,
    "kd": 0.035,
    "max_dz": 80.0,
    "deadband": 0.25,
    "alpha": 0.28,
    "dz": [0.6, -0.6, 0.6, -0.6]
  },
  "angles": [
    [90, 95, 85],
    [90, 95, 85],
    [90, 95, 85],
    [90, 95, 85]
  ],
  "sites": [
    [124.0, 40.0, -100.0],
    [124.0, 40.0, -100.0],
    [124.0, 40.0, -100.0],
    [124.0, 40.0, -100.0]
  ],
  "pwr": [
    [true, true, true],
    [true, true, true],
    [true, true, true],
    [true, true, true]
  ],
  "enabled": [
    [true, true, true],
    [true, true, true],
    [true, true, true],
    [true, true, true]
  ]
}
```

---

### `POST /api/action`
Executes locomotion movements, gaits, height changes, social gestures, dance routines, or emergency brake.

#### Parameters
| Parameter | Type | Required | Default | Description |
| :--- | :---: | :---: | :---: | :--- |
| `action` | `string` | **Yes** | — | Action identifier (see Action Table below). |
| `steps` | `int` | No | `1` | Number of gait cycles or gesture repetitions ($1 - 20$). |
| `speed` | `float` | No | `1.0` | Movement speed multiplier ($0.5\times - 3.0\times$). |
| `height` | `string` | No | — | Optional inline height preset: `"low"`, `"normal"`, `"high"`, or `"max"`. |

#### Supported Actions

| Action Category | `action` String | Aliases | Description |
| :--- | :--- | :--- | :--- |
| **Locomotion** | `forward` | — | Step forward using dynamic diagonal trot gait. |
| | `backward` | `back` | Step backward using diagonal trot gait. |
| | `turn_left` | `left` | Rotate counter-clockwise in place. |
| | `turn_right` | `right` | Rotate clockwise in place. |
| | `turn_180_left`| `turn_left_180`, `u_turn_left` | Fast $180^\circ$ reverse turn to the left (8 steps). |
| | `turn_180_right`| `turn_right_180`, `u_turn_right` | Fast $180^\circ$ reverse turn to the right (8 steps). |
| | `stop` | — | **Instant Emergency Brake**: flushes action queue, zeroes leg velocities, and halts motion immediately. |
| **Stance & Posture** | `stand` | — | Normal standing posture ($Z = -100\text{ mm}$). |
| | `stand_high` | `stand_tall`, `tall`, `high` | High standing posture ($Z = -130\text{ mm}$). |
| | `stand_max` | `stand_155`, `stand_tallest` | Maximum standing posture ($Z = -155\text{ mm}$). |
| | `stand_ease` | `at_ease`, `ease` | Relaxed wide stance posture. |
| | `sit` | — | Rest / sit down posture ($Z = -56\text{ mm}$). |
| **Locomotion Height** | `set_height_low` | `low`, `crouch` | Set walking height to **Low** ($Z = -80\text{ mm}$, swing $Z_{up} = -50\text{ mm}$). |
| | `set_height_normal`| `normal` | Set walking height to **Normal** ($Z = -100\text{ mm}$, swing $Z_{up} = -60\text{ mm}$). |
| | `set_height_high` | `high_walk` | Set walking height to **High** ($Z = -125\text{ mm}$, swing $Z_{up} = -85\text{ mm}$). |
| | `set_height_max` | `max`, `height_155` | Set walking height to **Max** ($Z = -155\text{ mm}$, swing $Z_{up} = -110\text{ mm}$). |
| **Social Gestures** | `hand_shake` | `shake` | Raise front-right limb and shake paw. |
| | `hand_wave` | `wave` | Raise front-right limb and wave paw. |
| **Dance Moves** | `dance_hula` | `hula`, `dance` | 32-step harmonic 3D circular gyration with $2\omega$ vertical pelvic bounce. |
| | `dance_twist` | `twist`, `shimmy` | Diagonal hip twist with alternating front paw taps. |
| | `dance_moonwalk` | `moonwalk`, `glide` | Lateral weight shifting with high-arch backward foot glide. |
| | `dance_body_wave` | `body_wave`, `pushup` | Longitudinal spinal traveling wave with double front pushups. |
| | `dance_twerk` | `twerk`, `booty_shake` | Low front bow ($Z = -58\text{mm}$) with $100\text{mm}$ elevated pelvis ($Z = -158\text{mm}$) and vertical snaps. |

#### Example Request
```http
POST /api/action HTTP/1.1
Host: arkbot.local
Content-Type: application/x-www-form-urlencoded

action=forward&steps=2&speed=1.5
```

#### Example Response
```json
{
  "status": "accepted",
  "action": "forward"
}
```

---

### `POST /api/stabilize` (or `/api/imu/stabilize`)
Configures the closed-loop PD Active Dynamic Horizon Stabilization algorithm that adjusts leg $\Delta Z$ heights based on MPU6050 pitch/roll tilt.

#### Parameters
| Parameter | Type | Default | Description |
| :--- | :---: | :---: | :--- |
| `enable` / `enabled` | `bool` | — | `1`/`true` to enable stabilization; `0`/`false` to disable. |
| `kp_pitch` / `kp_p` | `float` | `1.30` | Proportional gain for pitch compensation ($\text{mm}/^\circ$, range $0.0 - 10.0$). |
| `kp_roll` / `kp_r` | `float` | `1.60` | Proportional gain for roll compensation ($\text{mm}/^\circ$, range $0.0 - 10.0$). |
| `kd` | `float` | `0.035` | Derivative damping gain against gyro rate (range $0.0 - 0.5$). |
| `max_dz` | `float` | `80.0` | Maximum vertical stroke compensation per leg ($\text{mm}$, range $5.0 - 80.0$). |
| `deadband` | `float` | `0.25` | Attitude deadband in degrees to reject micro-vibrations ($0.0 - 5.0^\circ$). |
| `alpha` | `float` | `0.28` | Low-pass EMA smoothing coefficient ($0.01 - 1.0$). |
| `save` | `bool` | `false` | `1`/`true` to persist PID tuning parameters to NVS flash storage. |

#### Example Request
```http
POST /api/stabilize HTTP/1.1
Host: arkbot.local
Content-Type: application/x-www-form-urlencoded

enable=true&kp_pitch=1.5&kp_roll=1.8&max_dz=80.0&save=true
```

---

### `POST /api/imu/calibrate` (or `/api/calibrate_imu`)
Performs Zero Level Tare Calibration on the MPU6050 IMU. Takes 80 high-rate sensor samples while resting on a level surface, computes pitch/roll zero-offsets and gyro biases, and saves them to NVS flash.

#### Example Response
```json
{
  "status": "ok",
  "pitch_offset": -1.24,
  "roll_offset": 0.82
}
```

---

### `POST /api/servo`
Direct manual override of an individual servo angle ($0^\circ - 180^\circ$). Automatically pauses kinematics calculations so manual tuning does not get overridden.

#### Parameters
| Parameter | Type | Required | Description |
| :--- | :---: | :---: | :--- |
| `leg` | `int` | **Yes** | Leg index (`0`: FR, `1`: RR, `2`: FL, `3`: RL). |
| `joint` | `int` | **Yes** | Joint index (`0`: Coxa, `1`: Femur, `2`: Tibia). |
| `angle` | `int` | **Yes** | Target angle in degrees ($0 - 180$). |

#### Example Request
```http
POST /api/servo HTTP/1.1
Host: arkbot.local
Content-Type: application/x-www-form-urlencoded

leg=0&joint=1&angle=95
```

---

### `POST /api/power`
Controls PWM signal generation and holding torque across servos.

#### Parameters
| Parameter | Type | Default | Description |
| :--- | :---: | :---: | :--- |
| `target` | `string` | `"all"` | Target scope: `"all"`, `"leg"`, or `"joint"`. |
| `state` | `int` / `bool` | `1` | `1` / `true` to enable PWM torque, `0` / `false` to disable. |
| `leg` | `int` | — | Required when `target="leg"` or `target="joint"` ($0 - 3$). |
| `joint` | `int` | — | Required when `target="joint"` ($0 - 2$). |

---

### `POST /api/init`
Centers all 12 servos to neutral $90^\circ$ calibration angle or executes a diagnostic wave.

#### Parameters
| Parameter | Type | Default | Description |
| :--- | :---: | :---: | :--- |
| `type` | `string` | `"all"` | `"all"`: all servos snap to $90^\circ$; `"wave"`: performs sequential limb wave. |

---

### `POST /api/beep`
Plays an auditory chime tone on the passive piezo buzzer (connected to ESP32-C6 `GPIO 21`).

---

### `POST /api/antenna`
Switches the Seeed Studio XIAO ESP32-C6 RF antenna between the onboard ceramic antenna and the external U.FL / IPEX connector.

#### Parameters
| Parameter | Type | Required | Description |
| :--- | :---: | :---: | :--- |
| `type` | `string` | **Yes** | `"internal"` (onboard ceramic) or `"external"` (U.FL IPEX connector). |

---

### `POST /api/battery/multiplier`
Updates the calibration multiplier used to calculate battery pack voltage from the `A0` (`GPIO 0`) ADC voltage divider reading.

#### Parameters
| Parameter | Type | Required | Description |
| :--- | :---: | :---: | :--- |
| `multiplier` | `float` | **Yes** | Calibration multiplier (default `5.06586`). Saves to NVS. |

---

### Wi-Fi Network Management (`/api/wifi/*`)

- **`GET /api/wifi/scan`**: Returns an array of available 2.4GHz Wi-Fi access points with `ssid`, `rssi`, `channel`, `auth` mode, and `connected` status.
- **`GET /api/wifi/status`**: Returns Station IP, SoftAP IP, MAC address, mDNS hostname, active RSSI, and uptime.
- **`POST /api/wifi/save`**: Saves new Station credentials (`ssid`, `pass`) to NVS and attempts connection.
- **`POST /api/wifi/reconnect`**: Forces Wi-Fi reconnect with saved credentials.
- **`POST /api/wifi/reset`**: Resets Wi-Fi configuration back to firmware defaults (empty unless set locally).

---

### `POST /api/reboot`
Safely restarts the ESP32-C6 microcontroller.

---

### `POST /update`
Flashing new firmware Over-The-Air via HTTP multipart upload. Send compiled `firmware.bin` in a standard multipart/form-data POST request. The robot will flash the new image and reboot automatically.

---

## 5. USB Serial Protocol Reference (115200 Baud)

When connected via USB-C, ARK-BOT supports both structured JSON packets and fast single-line ASCII commands.

### Structured JSON Serial Commands

Send JSON objects terminated by a newline (`\n`):

#### 1. Locomotion & Actions
```json
{"action": "forward", "steps": 2, "speed": 1.2}
{"action": "stop"}
```

#### 2. Change Walking Height
```json
{"height": "high"}
```

#### 3. Direct Servo Control
```json
{"servo": {"leg": 0, "joint": 1, "angle": 90}}
```

#### 4. Active Stabilization Toggle
```json
{"stabilize": true}
```

#### 5. IMU Tare Calibration
```json
{"calibrate_imu": true}
```

#### 6. Battery Multiplier Calibration
```json
{"set_bat_mult": 5.06586}
```

#### 7. Enable / Disable Continuous Telemetry Streaming
```json
{"stream": true}
```

---

### High-Speed Serial Telemetry Stream

When streaming is enabled (`{"stream": true}`) or when requesting a one-time status (`{"telemetry": true}`), ARK-BOT outputs a single-line JSON packet at $20\text{ Hz}$ ($50\text{ ms}$ interval):

```json
{"time":142050,"vbat":8.12,"vdiv":1.603,"moving":false,"mode":"STAND","height":"normal","imu":{"ready":true,"pitch":0.4,"roll":-0.8,"ax":0.02,"ay":-0.01,"az":0.99,"gx":0.0,"gy":0.1,"gz":0.0},"stab":{"en":true,"act":true,"dz":[0.6,-0.6,0.6,-0.6]}}
```

---

### ASCII Plaintext & Legacy Commands

For quick manual terminal interaction via Serial Monitor or PuTTY:

| ASCII Command | Syntax / Example | Description |
| :--- | :--- | :--- |
| `forward` | `forward [steps] [speed]` | Walk forward (e.g. `forward 3 1.5`). |
| `backward` | `backward [steps] [speed]` | Walk backward (e.g. `backward 2 1.0`). |
| `turn_left` | `turn_left [steps] [speed]` | Turn left (e.g. `turn_left 2 1.0`). |
| `turn_right` | `turn_right [steps] [speed]` | Turn right (e.g. `turn_right 2 1.0`). |
| `stop` | `stop` | Immediate emergency brake & position freeze. |
| `stand` | `stand` | Stand at normal height ($100\text{mm}$). |
| `stand_high` | `stand_high` | Stand at high height ($130\text{mm}$). |
| `stand_max` | `stand_max` | Stand at maximum height ($155\text{mm}$). |
| `ease` | `ease` | Stand at relaxed posture. |
| `sit` | `sit` | Sit down / mechanical rest. |
| `hula` | `hula` | Execute Hula Hoop dance. |
| `twist` | `twist` | Execute Twist & Shimmy dance. |
| `moonwalk` | `moonwalk` | Execute Moonwalk Glide dance. |
| `body_wave` | `body_wave` | Execute Body Wave & Pushups dance. |
| `twerk` | `twerk` | Execute Cyber Twerk dance. |
| `w <mode> <steps>` | `w 1 3` | Legacy action protocol ($0$: Stand/Sit, $1$: Fwd, $2$: Back, $3$: Right, $4$: Left, $5$: Shake, $6$: Wave, $7$: Hula, $8$: Twist, $9$: Moonwalk, $10$: Body Wave, $11$: Twerk). |

---

## 6. Code Examples for External Developers

### Python REST & Serial Client

```python
import requests
import time
import serial
import json

ROBOT_IP = "http://arkbot.local"  # or http://192.168.4.1

# ==========================================
# 1. HTTP REST API Example
# ==========================================
def get_telemetry():
    resp = requests.get(f"{ROBOT_IP}/api/status", timeout=2.0)
    data = resp.json()
    print(f"Battery: {data['vbat']}V | Pitch: {data['imu']['pitch']}° | Roll: {data['imu']['roll']}°")
    return data

def send_action(action_name, steps=1, speed=1.0, height=None):
    payload = {"action": action_name, "steps": steps, "speed": speed}
    if height:
        payload["height"] = height
    resp = requests.post(f"{ROBOT_IP}/api/action", data=payload, timeout=2.0)
    return resp.json()

def set_stabilization(enable=True, max_dz=80.0):
    payload = {"enable": "true" if enable else "false", "max_dz": max_dz, "save": "true"}
    resp = requests.post(f"{ROBOT_IP}/api/stabilize", data=payload, timeout=2.0)
    return resp.json()

# Example Usage:
if __name__ == "__main__":
    print("Connecting to ARK-BOT...")
    get_telemetry()
    
    print("Setting height to High (-125mm) and stepping forward...")
    send_action("set_height_high")
    time.sleep(0.5)
    send_action("forward", steps=2, speed=1.2)
    
    time.sleep(2.0)
    print("Stopping robot...")
    send_action("stop")
```

---

### JavaScript / Node.js `fetch` Example

```javascript
const ROBOT_HOST = "http://arkbot.local"; // or "http://192.168.4.1"

// Fetch live telemetry & IMU attitude
async function fetchTelemetry() {
  try {
    const res = await fetch(`${ROBOT_HOST}/api/status`);
    const data = await res.json();
    console.log(`Battery: ${data.vbat}V, Mode: ${data.mode}, Pitch: ${data.imu.pitch}°`);
    return data;
  } catch (err) {
    console.error("Failed to connect to ARK-BOT:", err);
  }
}

// Dispatch motion command
async function dispatchAction(action, steps = 1, speed = 1.0) {
  const params = new URLSearchParams();
  params.append("action", action);
  params.append("steps", steps.toString());
  params.append("speed", speed.toString());

  const res = await fetch(`${ROBOT_HOST}/api/action`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: params
  });
  return await res.json();
}

// Example: Trigger Cyber Twerk Dance
dispatchAction("dance_twerk", 3, 1.0).then(res => console.log("Action status:", res));
```

---

### cURL Quick Reference

```bash
# 1. Get Telemetry & IMU Status
curl -s http://arkbot.local/api/status | jq

# 2. Walk Forward 2 steps at 1.5x speed
curl -X POST http://arkbot.local/api/action -d "action=forward&steps=2&speed=1.5"

# 3. Emergency Brake
curl -X POST http://arkbot.local/api/action -d "action=stop"

# 4. Change Walking Height to Max (155mm)
curl -X POST http://arkbot.local/api/action -d "action=set_height_max"

# 5. Execute 32-step Hula Hoop Dance
curl -X POST http://arkbot.local/api/action -d "action=dance_hula&steps=3"

# 6. Enable Active Dynamic Horizon Leveling with 80mm authority
curl -X POST http://arkbot.local/api/stabilize -d "enable=true&max_dz=80.0&save=true"

# 7. Zero Level Tare MPU6050 IMU
curl -X POST http://arkbot.local/api/imu/calibrate
```

---

## 7. Developer Best Practices & Gotchas

### 1. In-Flight Request Guarding (Avoid HTTP Piling)
When streaming thumbstick / joystick inputs from an external gamepad loop, **do not fire HTTP requests unconditionally on every tick** (e.g. at 60Hz). Wait for the previous HTTP request promise/response to resolve before issuing the next movement command, or throttle dispatches to $10 - 20\text{ Hz}$.

### 2. Immediate Stick Release (`stop`)
When the user releases a joystick back to center, immediately issue `action=stop`. ARK-BOT's firmware is designed to flush any queued actions and instantly halt servo motion.

### 3. Kinematics Reach Limits
The quadruped legs operate safely within $Z \in [-56.0\text{ mm}, -158.0\text{ mm}]$ and $X \in [80.0\text{ mm}, 180.0\text{ mm}]$. When sending direct Cartesian coordinates or extreme manual joint angles, ensure they do not exceed physical mechanical stops to prevent servo stalling and current draw spikes.

### 4. Low Voltage Protection
The ESP32-C6 continuously monitors battery voltage via the 10k/2.2k divider on `A0` (`GPIO 0`). For a 2S LiPo battery, when `vbat < 6.6V`, cease high-torque maneuvers and prompt the user to recharge.
