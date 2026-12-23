# ARKBOT 2027

**v3.0.0-rc.1** brings the 2027 joystick simulator and the ESP32-C6 walking controller into one repository. Both use the same measured leg geometry, foot order and 20 ms motion step. The new drive mode defaults to preview. The existing Commander and calibration routes can still actuate hardware.

![Joystick comparison](ARKBOT_SIM_2027/Joystick%20preview.png)

## Run the simulator

On macOS, open [Joystick Drive.command](ARKBOT_SIM_2027/Joystick%20Drive.command). The launcher uses Python 3.13 when available. The CAD renderer requires a C++17 compiler. With a Python environment already active, run the following from the project root.

```sh
cd ARKBOT_SIM_2027
python -m pip install -r requirements.txt -r requirements-gamepad.txt
python review/drive.py
```

- Drag the stick or use W/S for forward and reverse, A/D for steering and Q/E for sideways motion. Space pauses the simulation.
- [Joystick controls](ARKBOT_SIM_2027/Joystick.md) cover gamepad input and the flat-ground model.
- [Kinematics and switches](ARKBOT_SIM_2027/README.md) covers the 12 joint controls, XYZ targets and CSV export.
- [Gait comparison](ARKBOT_SIM_2027/review/README.md) compares the previous controller with the new planner. The legacy joystick gait is adapted for steering. Use `python review/movement.py` to replay the original forward sequence.

## Build and preview on the XIAO ESP32-C6

Run `pio run` from the repository root. The firmware starts with PWM outputs released. The standard build allows joystick preview without a connected servo board. Preview never writes servo pulses. The Python GUI runs independently of the board.

Open **/drive** on the robot and choose **Preview**. The page accepts pointer, touch, keyboard and browser gamepad input. Use a trusted, isolated network. The controller has no user authentication. Enter `ap-key` on USB serial at 115200 baud to see the temporary access point password. Existing station settings are retained in NVS. Use [the API guide](API.md#joystick-drive) for commands, switch configuration and the requirements for a separate live build.

To use the classic Commander, exit joystick drive and explicitly initialize the servos in **/calib** first. Release all outputs before returning to preview. The legacy actions use the previous motion routines and do not use the new foot-contact checks.

## Verification and archives

```sh
python checks/compare_drive.py
node checks/page.cjs
(cd ARKBOT_SIM_2027 && python -m unittest discover -s tests -v)
```

The checks cover simulated motion, controller timing, switch faults and web input. No physical walking test has been performed. Review [the changes](CHANGELOG.md) and [firmware build notes](firmware_builds/README.md) before working with hardware.

The [archive branch](https://github.com/amuthesan/ARKBOT/tree/archive/v2.0.1) preserves the previous main at `50c6ee4`. The original [v2.0.1 tag](https://github.com/amuthesan/ARKBOT/tree/v2.0.1) remains at `91a878b`. Legacy snapshots contain old network settings. Never reuse those credentials.

## PCA9685 16-Channel Servo Wiring Guide

All 12 servos connect directly to the **PCA9685 16-Channel I2C PWM Driver** using standard 3-pin servo headers (Signal, V+, GND):

### Port-by-Port Wiring Table

| PCA9685 Channel | Leg | Joint |
| :---: | :--- | :--- |
| **0** | *(Unused)* | — |
| **1** | *(Unused)* | — |
| **2** | **Front-Right (FR)** | **Femur (Thigh)** |
| **3** | **Front-Right (FR)** | **Tibia (Calf)** |
| **4** | **Front-Right (FR)** | **Coxa (Hip)** |
| **5** | **Rear-Right (RR)** | **Femur (Thigh)** |
| **6** | **Rear-Right (RR)** | **Tibia (Calf)** |
| **7** | **Rear-Right (RR)** | **Coxa (Hip)** |
| **8** | **Front-Left (FL)** | **Femur (Thigh)** |
| **9** | **Front-Left (FL)** | **Tibia (Calf)** |
| **10** | **Front-Left (FL)** | **Coxa (Hip)** |
| **11** | **Rear-Left (RL)** | **Femur (Thigh)** |
| **12** | **Rear-Left (RL)** | **Tibia (Calf)** |
| **13** | **Rear-Left (RL)** | **Coxa (Hip)** |
| **14** | *(Unused)* | — |
| **15** | *(Unused)* | — |

---

### Leg & Joint Mapping Summary

| Leg | Coxa (Hip) | Femur (Thigh) | Tibia (Calf) |
| :--- | :---: | :---: | :---: |
| **Front-Right (FR)** | **Channel 4** | **Channel 2** | **Channel 3** |
| **Rear-Right (RR)** | **Channel 7** | **Channel 5** | **Channel 6** |
| **Front-Left (FL)** | **Channel 10** | **Channel 8** | **Channel 9** |
| **Rear-Left (RL)** | **Channel 13** | **Channel 11** | **Channel 12** |

---

## ESP32-C6 Hardware Pinout

| Function | XIAO Pin | ESP32-C6 GPIO | Connected Device |
| :--- | :---: | :---: | :--- |
| **I2C SDA** | `D4` | `GPIO 22` | PCA9685 (`0x40`), OLED SSD1306 (`0x3C`), MPU6050 IMU (`0x68`) |
| **I2C SCL** | `D5` | `GPIO 23` | PCA9685 (`0x40`), OLED SSD1306 (`0x3C`), MPU6050 IMU (`0x68`) |
| **Buzzer** | `D3` | `GPIO 21` | Passive Buzzer (Expansion Board) |
| **Battery Sense** | `A0` | `GPIO 0` | 10kΩ / 2.2kΩ Voltage Divider Input |
| **RF Switch Power** | — | `GPIO 3` | Onboard RF Switch Power Enable (Active LOW) |
| **Antenna Select** | — | `GPIO 14` | LOW = Onboard Ceramic, HIGH = External U.FL/IPEX |

---

## RF Antenna Selection (Internal Ceramic vs. External IPEX)

The Seeed Studio XIAO ESP32-C6 features an integrated software-controlled RF switch:
* **Internal Antenna (`📡 Int`)**: Uses the onboard ceramic antenna.
* **External Antenna (`🛰️ Ext`)**: Routes RF signals through the U.FL / IPEX antenna connector for extended range.
* **Persistent Storage**: Selected antenna preference is automatically saved to Non-Volatile Storage (NVS) and restored upon reboot.
* **Live Telemetry**: Real-time RSSI signal strength (dBm) is reported on the Web UI and OLED dashboard.

---

## Web UI & Multi-Page Navigation
 
 1. Power on the robot.
 2. Connect to the configured station network or use the temporary AP credentials from USB serial.
 3. Open your browser:
    - **🎮 Action Commander (Homepage)**: [`http://arkbot.local/`](http://arkbot.local/)
    - **🎯 Visual Kinematics Calibrator**: [`http://arkbot.local/calib`](http://arkbot.local/calib)
    - **⚙️ Wi-Fi & System Setup**: [`http://arkbot.local/setup`](http://arkbot.local/setup)
    - **🚀 OTA Firmware Update**: [`http://arkbot.local/update`](http://arkbot.local/update)
    - Or via IP shown on the robot's OLED screen (e.g. `http://192.168.1.xxx`).
 
 ### 🎮 Action Commander (`/`)
 - **🧭 Cyber Artificial Horizon Instrument**: Real-time avionics attitude indicator displaying live **Pitch** and **Roll** angles with pitch ladder markings and roll index markers.
 - **Directional Gait D-Pad**: Click on-screen buttons for **Forward**, **Backward**, **Turn Left**, **Turn Right**, **180° Reverse Turn**, and **Stop/Rest**.
 - **Dynamic Walking Height**: Select between **🔻 Low (-80mm)**, **🚶 Normal (-100mm)**, and **🔺 High (-125mm)** walking height presets.
 - **Postures & Social Gestures**: One-click **Stand Up**, **Stand High**, **Sit Down**, **Hand Shake**, and **Hand Wave**.
 - **Gait Customization**: Select step counts ($1, 2, 3, 5, 10$) and speed multipliers ($1.0\times, 1.5\times, 2.0\times$).
 - **Live 3D Kinematics Visualizer**: Real-time 3D simulation displaying robot movements and limb articulation, tilting dynamically with live IMU pitch and roll.
 
 ### 🎯 Visual Calibrator (`/calib`)
 - **🧭 MPU6050 6-Axis IMU & Attitude Tare**: Circular attitude indicator with live pitch/roll metrics, accelerometer G-forces, and one-click **🎯 Tare Level Zero** button saving persistent offsets to NVS.
 - **Interactive Kinematics Simulator**: `3D Isometric`, `Top-Down`, and `Side Elevation` perspectives with smooth mechanical LERP animation.
 - **Master Power & Neutral Alignment**: Master Start/Stop holding torque buttons, Center All ($90^\circ$), and Wave Calibration.
 - **Individual Joint Sliders**: Independent power toggles and sliders for all 12 leg joints across 4 legs.
 - **RF Antenna Switcher**: Direct toggle between `📡 Int` (Ceramic) and `🛰️ Ext` (External IPEX) with live RSSI reporting.
 
 ### ⚙️ Wi-Fi & System Setup (`/setup`)
 - **Wi-Fi Scanner**: One-click 2.4GHz network scan with live signal strength meters, channel numbers, and security modes.
 - **Credential Configuration**: Quick-select network from scan results, input Wi-Fi password with show/hide toggle, and save to persistent NVS storage across reboots.
 - **🔋 Battery Voltage & Multiplier Calibration**: Real-time battery voltage monitoring via **Xiao Expansion A0 (GPIO 0)**, live raw divider reading, customizable calibration multiplier saved to NVS, and quick automatic multiplier calculator.
 - **Telemetry Dashboard**: Live connection status, Station IP, SoftAP IP, MAC address, mDNS URL, and system uptime.
 - **Device Management**: Safely restart the ESP32-C6 controller or reset Wi-Fi configuration with automatic reconnection timer.

 ### 🚀 OTA Firmware Update (`/update`)
 - **Browser Firmware Flash**: Drag & drop or select `.bin` binary build files to flash the ESP32-C6 over Wi-Fi without USB cables.
 - **Live Upload Progress**: Real-time progress bar with upload speed, byte count, and percentage indicator.
 - **Automated Reboot**: Automatic reboot sequence and web interface reconnect after flashing completes.
