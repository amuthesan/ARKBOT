#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include <Update.h>
#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <Preferences.h>
#include <ESPmDNS.h>
#include <esp_random.h>

#include "config.h"
#include "web_page.h"

// ==========================================
// Hardware & Subsystem Instances
// ==========================================
Adafruit_PWMServoDriver pwm = Adafruit_PWMServoDriver(PCA9685_I2C_ADDRESS);
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);
WebServer server(80);
Preferences preferences;

// Global FreeRTOS Mutex for Thread-Safe I2C Hardware Bus Access
SemaphoreHandle_t i2cMutex = NULL;

// ==========================================
// ARK-BOT Kinematics Geometry Dimensions
// ==========================================
const float length_a = 84.0f;    // Femur
const float length_b = 145.0f;   // Tibia
const float length_c = 72.5f;    // Coxa
const float length_side = 145.4f;// Base size
const float z_absolute = -56.0f;

const float z_default = -100.0f;
const float z_high = -130.0f;
const float z_up = -60.0f;
const float z_boot = z_absolute;
const float x_default = 124.0f;
const float x_offset = 0.0f;
const float y_start = 0.0f;
const float y_step = 80.0f;

const float spot_turn_speed = 5.0f;
const float leg_move_speed = 10.0f;
const float body_move_speed = 4.0f;
const float stand_seat_speed = 2.0f;

const float KEEP = 255.0f;
const float pi = 3.14159265358979323846f;

// Precalculated turn constants
const float temp_a = sqrt(pow(2 * x_default + length_side, 2) + pow(y_step, 2));
const float temp_b = 2 * (y_start + y_step) + length_side;
const float temp_c = sqrt(pow(2 * x_default + length_side, 2) + pow(2 * y_start + y_step + length_side, 2));
const float temp_alpha = acos((pow(temp_a, 2) + pow(temp_b, 2) - pow(temp_c, 2)) / 2 / temp_a / temp_b);

const float turn_x1 = (temp_a - length_side) / 2;
const float turn_y1 = y_start + y_step / 2;
const float turn_x0 = turn_x1 - temp_b * cos(temp_alpha);
const float turn_y0 = temp_b * sin(temp_alpha) - turn_y1 - length_side;

// Real-time coordinates & speed
volatile float site_now[4][3];
volatile float site_expect[4][3];
float temp_speed[4][3];
float move_speed = stand_seat_speed;
float speed_multiple = 1.0f;
int rest_counter = 0;

// State Tracking
int currentAngles[NUM_LEGS][SERVOS_PER_LEG];
bool servoEnabled[NUM_LEGS][SERVOS_PER_LEG];
bool oledReady = false;
bool pcaReady = false;
bool wifiStaConnected = false;
bool useExternalAntenna = false;
String activeIp = "192.168.4.1";
String currentMode = "ALL @ 90deg";

// Battery Voltage Sensing & Dynamic Calibration Multiplier
float batteryMultiplier = DEFAULT_BATTERY_MULTIPLIER;
float batteryVoltage = 0.0f;
float rawDividerVoltage = 0.0f;

// MPU6050 6-Axis IMU State & Attitude
bool imuReady = false;
uint8_t imuAddress = MPU6050_I2C_ADDRESS;
float imuPitch = 0.0f;
float imuRoll = 0.0f;
float imuAx = 0.0f, imuAy = 0.0f, imuAz = 1.0f;
float imuGx = 0.0f, imuGy = 0.0f, imuGz = 0.0f;
float imuPitchOffset = 0.0f;
float imuRollOffset = 0.0f;
float imuGxOffset = 0.0f, imuGyOffset = 0.0f, imuGzOffset = 0.0f;
unsigned long lastImuSampleMicros = 0;

// Active Dynamic Horizon Stabilization (Closed-Loop IMU Leveling)
bool stabilizationEnabled = DEFAULT_STABILIZATION_ENABLED;
float stabKpPitch = STABILIZATION_KP_PITCH;
float stabKpRoll = STABILIZATION_KP_ROLL;
float stabKdPitch = STABILIZATION_KD_PITCH;
float stabKdRoll = STABILIZATION_KD_ROLL;
float stabMaxDz = STABILIZATION_MAX_DZ;
float stabDeadband = STABILIZATION_DEADBAND_DEG;
float stabSmoothAlpha = STABILIZATION_SMOOTH_ALPHA;
float currentStabDz[4] = {0.0f, 0.0f, 0.0f, 0.0f};

// Kinematics active flag: ONLY true when running an action (Stand, Sit, Walk, etc.)
// When in Calibration mode, this is false so calibration 90° and sliders are NEVER overwritten!
volatile bool kinematicsActive = false;
volatile bool isActionRunning = false;
volatile bool stopRequested = false;

// Persistent Wi-Fi Credentials
String staSsid = WIFI_STA_SSID;
String staPass = WIFI_STA_PASS;
String runtimeApKey;

// Task Handles
TaskHandle_t kinematicsTaskHandle = NULL;
TaskHandle_t actionTaskHandle = NULL;

QueueHandle_t actionQueue = NULL;
#include "drive_runtime.h"

// Forward Declarations
bool probeI2C(uint8_t address);
void initMPU6050();
void sampleMPU6050();
void calibrateMPU6050();
void initStabilization();
void handleCommander();
void handleCalib();
void handleGyro();
void handleSetup();
void handleStabilize();
void sampleBatteryVoltage();
void playStepChime();
void playReadyChime();
void playBootChime();
void playErrorChime();
void setAntenna(bool external, bool persist);
void setServoAngle(int channel, int angle);
void cartesian_to_polar(float &alpha, float &beta, float &gamma, float x, float y, float z);
void polar_to_servo(int leg, float alpha, float beta, float gamma);
void set_site(int leg, float x, float y, float z);
void wait_reach(int leg);
void wait_all_reach();
bool is_stand();
void stand();
void stand_at_ease();
void stand_high(float target_z);
void stand_max();
void sit();
void step_forward(unsigned int step);
void step_back(unsigned int step);
void turn_left(unsigned int step);
void turn_right(unsigned int step);
void body_left(int i);
void body_right(int i);
void hand_wave(int i);
void hand_shake(int i);
void dance_hula(int cycles);
void dance_twist(int cycles);
void dance_moonwalk(int cycles);
void dance_body_wave(int cycles);
void dance_twerk(int cycles);
void executeAction(const String& act, int steps, float spd);
void parseSerialCommand(const String& cmd);
void calibrateAllServos(bool sequential);
void drawMainDashboard(bool heartbeat, int cycleIndex);
void drawSplashScreen();

// ==========================================
// Seeed Studio XIAO ESP32-C6 Antenna Control
// ==========================================
void initAntenna() {
    preferences.begin("ark_rf", false);
    useExternalAntenna = preferences.getBool("ext_ant", DEFAULT_EXT_ANT);
    preferences.end();
    setAntenna(useExternalAntenna, false);
}

void setAntenna(bool external, bool persist = true) {
    pinMode(ANT_PWR_PIN, OUTPUT);
    digitalWrite(ANT_PWR_PIN, LOW);
    delay(10);

    pinMode(ANT_SEL_PIN, OUTPUT);
    digitalWrite(ANT_SEL_PIN, external ? HIGH : LOW);
    useExternalAntenna = external;

    if (persist) {
        preferences.begin("ark_rf", false);
        preferences.putBool("ext_ant", external);
        preferences.end();
    }

    Serial.printf("[RF] Antenna: %s\n", external ? "EXTERNAL (IPEX)" : "INTERNAL (Ceramic)");
}

// ==========================================
// Battery Voltage Sense & Calibration
// ==========================================
void sampleBatteryVoltage() {
    static bool firstSample = true;
    uint32_t rawMv = analogReadMilliVolts(BATTERY_ADC_PIN);
    float v_div = (float)rawMv / 1000.0f;
    float v_bat = v_div * batteryMultiplier;

    if (firstSample) {
        rawDividerVoltage = v_div;
        batteryVoltage = v_bat;
        firstSample = false;
    } else {
        // Smooth out servo switching load noise using Exponential Moving Average (EMA)
        rawDividerVoltage = (rawDividerVoltage * 0.85f) + (v_div * 0.15f);
        batteryVoltage = (batteryVoltage * 0.85f) + (v_bat * 0.15f);
    }
}

void initBatterySensor() {
    analogReadResolution(12);
#if defined(ADC_11db)
    analogSetAttenuation(ADC_11db);
#endif
    pinMode(BATTERY_ADC_PIN, INPUT);

    preferences.begin("ark_cfg", false);
    batteryMultiplier = preferences.getFloat(NVS_KEY_BAT_MULT, DEFAULT_BATTERY_MULTIPLIER);
    preferences.end();
    if (batteryMultiplier <= 0.01f || isnan(batteryMultiplier)) {
        batteryMultiplier = DEFAULT_BATTERY_MULTIPLIER;
    }
    Serial.printf("[BAT] ADC Pin: %d | Multiplier: %.5f\n", BATTERY_ADC_PIN, batteryMultiplier);
    sampleBatteryVoltage();
}

// ==========================================
// MPU6050 6-Axis IMU & Attitude Estimator
// ==========================================
void sampleMPU6050();

void initMPU6050() {
    if (probeI2C(MPU6050_I2C_ADDRESS)) {
        imuAddress = MPU6050_I2C_ADDRESS;
    } else if (probeI2C(MPU6050_I2C_ALT_ADDRESS)) {
        imuAddress = MPU6050_I2C_ALT_ADDRESS;
    } else {
        imuReady = false;
        Serial.println(F("[WARN] MPU6050 IMU not found (0x68/0x69)."));
        return;
    }

    // Wake up MPU6050 (PWR_MGMT_1 = 0x00)
    Wire.beginTransmission(imuAddress);
    Wire.write(0x6B);
    Wire.write(0x00);
    if (Wire.endTransmission() != 0) {
        imuReady = false;
        return;
    }
    delay(10);

    // DLPF Config: ~44Hz low pass filter (CONFIG = 0x03)
    Wire.beginTransmission(imuAddress);
    Wire.write(0x1A);
    Wire.write(0x03);
    Wire.endTransmission();

    // Gyro Config: +/- 500 deg/s (GYRO_CONFIG = 0x08) -> 65.5 LSB/(deg/s)
    Wire.beginTransmission(imuAddress);
    Wire.write(0x1B);
    Wire.write(0x08);
    Wire.endTransmission();

    // Accel Config: +/- 4g (ACCEL_CONFIG = 0x08) -> 8192 LSB/g
    Wire.beginTransmission(imuAddress);
    Wire.write(0x1C);
    Wire.write(0x08);
    Wire.endTransmission();

    // Load Calibration Offsets from Preferences
    preferences.begin("ark_cfg", false);
    imuPitchOffset = preferences.getFloat("imu_p_off", 0.0f);
    imuRollOffset  = preferences.getFloat("imu_r_off", 0.0f);
    imuGxOffset    = preferences.getFloat("imu_gx_off", 0.0f);
    imuGyOffset    = preferences.getFloat("imu_gy_off", 0.0f);
    imuGzOffset    = preferences.getFloat("imu_gz_off", 0.0f);
    preferences.end();

    imuReady = true;
    lastImuSampleMicros = micros();
    Serial.printf("[OK] MPU6050 IMU initialized at 0x%02X\n", imuAddress);
    sampleMPU6050();
}

void sampleMPU6050() {
    if (!imuReady) {
        static unsigned long lastImuRetry = 0;
        if (millis() - lastImuRetry >= 3000) {
            lastImuRetry = millis();
            if (probeI2C(MPU6050_I2C_ADDRESS) || probeI2C(MPU6050_I2C_ALT_ADDRESS)) {
                initMPU6050();
            }
        }
        return;
    }

    if (i2cMutex && xSemaphoreTake(i2cMutex, pdMS_TO_TICKS(15)) != pdTRUE) {
        return; // Bus busy, skip this tick to prevent collision
    }

    // Burst read 14 bytes starting at 0x3B (ACCEL_XOUT_H)
    Wire.beginTransmission(imuAddress);
    Wire.write(0x3B);
    uint8_t txErr = Wire.endTransmission(false);
    if (txErr != 0) {
        if (i2cMutex) xSemaphoreGive(i2cMutex);
        static int imuTxFails = 0;
        if (++imuTxFails > 20) {
            imuReady = false;
            imuTxFails = 0;
        }
        return;
    }

    size_t bytesRead = Wire.requestFrom((uint8_t)imuAddress, (size_t)14);
    if (bytesRead != 14) {
        if (i2cMutex) xSemaphoreGive(i2cMutex);
        return;
    }

    int16_t rawAx = (Wire.read() << 8) | Wire.read();
    int16_t rawAy = (Wire.read() << 8) | Wire.read();
    int16_t rawAz = (Wire.read() << 8) | Wire.read();
    Wire.read(); Wire.read(); // Skip temperature
    int16_t rawGx = (Wire.read() << 8) | Wire.read();
    int16_t rawGy = (Wire.read() << 8) | Wire.read();
    int16_t rawGz = (Wire.read() << 8) | Wire.read();

    if (i2cMutex) xSemaphoreGive(i2cMutex);

    #if defined(IMU_MOUNT_YAW_180) && IMU_MOUNT_YAW_180
    rawAx = -rawAx;
    rawAy = -rawAy;
    rawGx = -rawGx;
    rawGy = -rawGy;
    #endif

    // Convert raw to engineering units (+/- 4g -> 8192 LSB/g, +/- 500 deg/s -> 65.5 LSB/deg/s)
    imuAx = (float)rawAx / 8192.0f;
    imuAy = (float)rawAy / 8192.0f;
    imuAz = (float)rawAz / 8192.0f;

    imuGx = ((float)rawGx / 65.5f) - imuGxOffset;
    imuGy = ((float)rawGy / 65.5f) - imuGyOffset;
    imuGz = ((float)rawGz / 65.5f) - imuGzOffset;

    // Calculate Accelerometer Pitch & Roll in degrees
    float accelRoll  = atan2(imuAy, imuAz) * 57.2957795f;
    float accelPitch = atan2(-imuAx, sqrt(imuAy * imuAy + imuAz * imuAz)) * 57.2957795f;

    unsigned long nowMicros = micros();
    float dt = (float)(nowMicros - lastImuSampleMicros) / 1000000.0f;
    lastImuSampleMicros = nowMicros;
    if (dt <= 0.0f || dt > 0.2f) dt = 0.02f; // Clamp if paused

    static bool firstImu = true;
    if (firstImu) {
        imuRoll = accelRoll - imuRollOffset;
        imuPitch = accelPitch - imuPitchOffset;
        firstImu = false;
    } else {
        // Complementary Filter: 98% Gyro rate integration + 2% Accel gravity reference
        imuRoll  = IMU_FILTER_ALPHA * (imuRoll  + imuGx * dt) + (1.0f - IMU_FILTER_ALPHA) * (accelRoll  - imuRollOffset);
        imuPitch = IMU_FILTER_ALPHA * (imuPitch + imuGy * dt) + (1.0f - IMU_FILTER_ALPHA) * (accelPitch - imuPitchOffset);
    }
}

void calibrateMPU6050() {
    if (!imuReady) return;
    Serial.println(F("[IMU] Calibrating level zero offsets (Yaw 180° Frame)... Keep robot still."));

    float sumAx = 0, sumAy = 0, sumAz = 0;
    float sumGx = 0, sumGy = 0, sumGz = 0;
    const int SAMPLES = 80;

    for (int i = 0; i < SAMPLES; i++) {
        if (i2cMutex && xSemaphoreTake(i2cMutex, pdMS_TO_TICKS(50)) == pdTRUE) {
            Wire.beginTransmission(imuAddress);
            Wire.write(0x3B);
            Wire.endTransmission(false);
            if (Wire.requestFrom((uint8_t)imuAddress, (size_t)14) == 14) {
                int16_t ax = (Wire.read() << 8) | Wire.read();
                int16_t ay = (Wire.read() << 8) | Wire.read();
                int16_t az = (Wire.read() << 8) | Wire.read();
                Wire.read(); Wire.read();
                int16_t gx = (Wire.read() << 8) | Wire.read();
                int16_t gy = (Wire.read() << 8) | Wire.read();
                int16_t gz = (Wire.read() << 8) | Wire.read();

                #if defined(IMU_MOUNT_YAW_180) && IMU_MOUNT_YAW_180
                ax = -ax;
                ay = -ay;
                gx = -gx;
                gy = -gy;
                #endif

                sumAx += (float)ax / 8192.0f;
                sumAy += (float)ay / 8192.0f;
                sumAz += (float)az / 8192.0f;
                sumGx += (float)gx / 65.5f;
                sumGy += (float)gy / 65.5f;
                sumGz += (float)gz / 65.5f;
            }
            if (i2cMutex) xSemaphoreGive(i2cMutex);
        }
        delay(10);
    }

    float avgAx = sumAx / SAMPLES;
    float avgAy = sumAy / SAMPLES;
    float avgAz = sumAz / SAMPLES;

    imuGxOffset = sumGx / SAMPLES;
    imuGyOffset = sumGy / SAMPLES;
    imuGzOffset = sumGz / SAMPLES;

    imuRollOffset  = atan2(avgAy, avgAz) * 57.2957795f;
    imuPitchOffset = atan2(-avgAx, sqrt(avgAy * avgAy + avgAz * avgAz)) * 57.2957795f;

    imuRoll = 0.0f;
    imuPitch = 0.0f;

    // Start stabilization on Zero IMU tare
    stabilizationEnabled = true;

    preferences.begin("ark_cfg", false);
    preferences.putFloat("imu_p_off", imuPitchOffset);
    preferences.putFloat("imu_r_off", imuRollOffset);
    preferences.putFloat("imu_gx_off", imuGxOffset);
    preferences.putFloat("imu_gy_off", imuGyOffset);
    preferences.putFloat("imu_gz_off", imuGzOffset);
    preferences.putBool("stab_en", true);
    preferences.end();

    Serial.printf("[IMU] Calibrated! Pitch Offset: %.2f deg | Roll Offset: %.2f deg\n", imuPitchOffset, imuRollOffset);
    Serial.println(F("[STAB] Active Horizon Stabilization AUTO-ENGAGED via Zero IMU."));
}



// ==========================================
// Buzzer Audio Feedback (LEDC PWM)
// ==========================================
void initBuzzer() {
    ledcAttach(BUZZER_PIN, 2000, 8);
    ledcWriteTone(BUZZER_PIN, 0);
}

void playTone(int freq, int durationMs) {
    if (freq <= 0) {
        ledcWriteTone(BUZZER_PIN, 0);
        delay(durationMs);
        return;
    }
    ledcWriteTone(BUZZER_PIN, freq);
    delay(durationMs);
    ledcWriteTone(BUZZER_PIN, 0);
}

void playBootChime() {
    playTone(1047, 70); delay(30);
    playTone(1319, 70); delay(30);
    playTone(1568, 70); delay(30);
    playTone(2093, 120);
}

void playStepChime() { playTone(1760, 25); }
void playReadyChime() { playTone(1319, 80); delay(40); playTone(1760, 160); }
void playErrorChime() { playTone(440, 150); delay(60); playTone(349, 250); }

void playJumpChime(int level) {
    if (level == 1) {
        playTone(1319, 40); delay(20); playTone(1760, 60);
    } else if (level == 2) {
        playTone(1319, 40); delay(20); playTone(1760, 50); delay(20); playTone(2093, 90);
    } else {
        playTone(1047, 40); delay(20); playTone(1568, 50); delay(20); playTone(2637, 120);
    }
}

// ==========================================
// I2C Helper & PCA9685 Control
// ==========================================
bool probeI2C(uint8_t address) {
    if (i2cMutex && xSemaphoreTake(i2cMutex, pdMS_TO_TICKS(50)) != pdTRUE) return false;
    Wire.beginTransmission(address);
    bool ok = (Wire.endTransmission() == 0);
    if (i2cMutex) xSemaphoreGive(i2cMutex);
    return ok;
}

int angleToPulse(int angle) {
    angle = constrain(angle, 0, 180);
    return map(angle, 0, 180, SERVOMIN_COUNT, SERVOMAX_COUNT);
}

void setServoAngle(int channel, int angle) {
    if (!pcaReady || channel < 0 || channel > 15) return;
    int pulse = angleToPulse(angle);
    if (i2cMutex && xSemaphoreTake(i2cMutex, pdMS_TO_TICKS(20)) == pdTRUE) {
        // Recheck under the bus lock so a later IK frame cannot undo a release.
        for (int l=0; l<4; ++l) for (int j=0; j<3; ++j)
            if (SERVO_CHANNELS[l][j]==channel && servoEnabled[l][j])
                pwm.setPWM(channel, 0, pulse);
        if (i2cMutex) xSemaphoreGive(i2cMutex);
    }
}

// ==========================================
// Calibration & Manual Power Controls
// ==========================================
void calibrateAllServos(bool sequential) {
    kinematicsActive = false; // Disable kinematics solver from overwriting calibration!
    isActionRunning = false;
    currentMode = "ALL @ 90deg";

    for (int l = 0; l < NUM_LEGS; l++) {
        for (int j = 0; j < SERVOS_PER_LEG; j++) {
            currentAngles[l][j] = DEFAULT_CALIBRATION_ANGLE;
            servoEnabled[l][j] = true;
            int ch = SERVO_CHANNELS[l][j];
            setServoAngle(ch, DEFAULT_CALIBRATION_ANGLE);
            if (sequential) {
                playStepChime();
                delay(70);
            }
        }
    }
    playReadyChime();
    drawMainDashboard(true, 0);
    Serial.println(F("[CALIB] All 12 servos centered to 90 degrees."));
}

void setMasterPower(bool enable) {
    if (!enable) {
        if (isActionRunning) stopRequested = true;
        if (actionQueue) xQueueReset(actionQueue);
    }
    kinematicsActive = false;
    for (int l = 0; l < NUM_LEGS; l++) {
        for (int j = 0; j < SERVOS_PER_LEG; j++) {
            servoEnabled[l][j] = enable;
            int ch = SERVO_CHANNELS[l][j];
            if (enable) {
                setServoAngle(ch, currentAngles[l][j]);
            } else if (pcaReady) {
                if (i2cMutex && xSemaphoreTake(i2cMutex, pdMS_TO_TICKS(20)) == pdTRUE) {
                    pwm.setPWM(ch, 0, 4096);
                    if (i2cMutex) xSemaphoreGive(i2cMutex);
                }
            }
        }
    }
    currentMode = enable ? "ALL ENERGIZED" : "ALL RELEASED";
    playStepChime();
}

void setServoPower(int leg, int joint, bool enable) {
    if (leg < 0 || leg >= NUM_LEGS || joint < 0 || joint >= SERVOS_PER_LEG) return;
    servoEnabled[leg][joint] = enable;
    int ch = SERVO_CHANNELS[leg][joint];
    if (enable) {
        setServoAngle(ch, currentAngles[leg][joint]);
    } else if (pcaReady) {
        if (i2cMutex && xSemaphoreTake(i2cMutex,pdMS_TO_TICKS(100))==pdTRUE){
            pwm.setPWM(ch, 0, 4096);
            xSemaphoreGive(i2cMutex);
        }
    }
}

void setLegPower(int leg, bool enable) {
    if (leg < 0 || leg >= NUM_LEGS) return;
    for (int j = 0; j < SERVOS_PER_LEG; j++) setServoPower(leg, j, enable);
    playStepChime();
}

// ==========================================
// Quadruped Kinematics Implementation
// ==========================================
void initKinematicsSites() {
    set_site(0, x_default - x_offset, y_start + y_step, z_boot);
    set_site(1, x_default - x_offset, y_start + y_step, z_boot);
    set_site(2, x_default + x_offset, y_start, z_boot);
    set_site(3, x_default + x_offset, y_start, z_boot);

    for (int i = 0; i < 4; i++) {
        for (int j = 0; j < 3; j++) {
            site_now[i][j] = site_expect[i][j];
            temp_speed[i][j] = 0;
            currentAngles[i][j] = 90;
            servoEnabled[i][j] = false;
        }
    }
}

// Mathematical model 2/2: Cartesian to Polar (with geometric safety constraints)
void cartesian_to_polar(float &alpha, float &beta, float &gamma, float x, float y, float z) {
    float v, w;
    w = (x >= 0 ? 1 : -1) * (sqrt(pow(x, 2) + pow(y, 2)));
    v = w - length_c;
    float L_sq = pow(v, 2) + pow(z, 2);
    float L = sqrt(L_sq);

    float cos_beta = (pow(length_a, 2) + pow(length_b, 2) - L_sq) / (2.0f * length_a * length_b);
    cos_beta = constrain(cos_beta, -1.0f, 1.0f);
    beta = acos(cos_beta);

    float denom_alpha = 2.0f * length_a * (L > 0.001f ? L : 0.001f);
    float cos_alpha_sub = (pow(length_a, 2) - pow(length_b, 2) + L_sq) / denom_alpha;
    cos_alpha_sub = constrain(cos_alpha_sub, -1.0f, 1.0f);
    alpha = atan2(z, v) + acos(cos_alpha_sub);

    gamma = (w >= 0) ? atan2(y, x) : atan2(-y, -x);

    alpha = alpha / pi * 180.0f;
    beta = beta / pi * 180.0f;
    gamma = gamma / pi * 180.0f;
}

// Map polar angles to servos
void polar_to_servo(int leg, float alpha, float beta, float gamma) {
    if (leg == 0) {
        alpha = 90.0f - alpha;
        beta = beta;
        gamma += 90.0f;
    } else if (leg == 1) {
        alpha += 90.0f;
        beta = 180.0f - beta;
        gamma = 90.0f - gamma;
    } else if (leg == 2) {
        alpha += 90.0f;
        beta = 180.0f - beta;
        gamma = 90.0f - gamma;
    } else if (leg == 3) {
        alpha = 90.0f - alpha;
        beta = beta;
        gamma += 90.0f;
    }

    int a = constrain((int)round(alpha), 0, 180);
    int b = constrain((int)round(beta), 0, 180);
    int g = constrain((int)round(gamma), 0, 180);

    // Joint 0: Coxa (g), Joint 1: Femur (a), Joint 2: Tibia (b)
    currentAngles[leg][0] = g;
    currentAngles[leg][1] = a;
    currentAngles[leg][2] = b;

    if (pcaReady) {
        setServoAngle(SERVO_CHANNELS[leg][0], g); // Coxa
        setServoAngle(SERVO_CHANNELS[leg][1], a); // Femur
        setServoAngle(SERVO_CHANNELS[leg][2], b); // Tibia
    }
}

void set_site(int leg, float x, float y, float z) {
    float length_x = 0, length_y = 0, length_z = 0;

    if (x != KEEP) length_x = x - site_now[leg][0];
    if (y != KEEP) length_y = y - site_now[leg][1];
    if (z != KEEP) length_z = z - site_now[leg][2];

    float length = sqrt(pow(length_x, 2) + pow(length_y, 2) + pow(length_z, 2));

    if (length > 0.001f) {
        temp_speed[leg][0] = length_x / length * move_speed;
        temp_speed[leg][1] = length_y / length * move_speed;
        temp_speed[leg][2] = length_z / length * move_speed;
    } else {
        temp_speed[leg][0] = 0;
        temp_speed[leg][1] = 0;
        temp_speed[leg][2] = 0;
    }

    if (x != KEEP) site_expect[leg][0] = x;
    if (y != KEEP) site_expect[leg][1] = y;
    if (z != KEEP) site_expect[leg][2] = z;
}

void wait_reach(int leg) {
    while (!stopRequested) {
        if (fabs(site_now[leg][0] - site_expect[leg][0]) < 0.01f &&
            fabs(site_now[leg][1] - site_expect[leg][1]) < 0.01f &&
            fabs(site_now[leg][2] - site_expect[leg][2]) < 0.01f) {
            break;
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    if (stopRequested) {
        for (int l = 0; l < NUM_LEGS; l++) {
            temp_speed[l][0] = 0;
            temp_speed[l][1] = 0;
            temp_speed[l][2] = 0;
            site_expect[l][0] = site_now[l][0];
            site_expect[l][1] = site_now[l][1];
            site_expect[l][2] = site_now[l][2];
        }
    }
}

void wait_all_reach() {
    for (int i = 0; i < 4; i++) {
        wait_reach(i);
        if (stopRequested) break;
    }
}

bool is_stand() {
    return (site_now[0][2] <= -70.0f);
}

// 50Hz FreeRTOS Kinematics Task with Closed-Loop Horizon Stabilization
void kinematicsTask(void* parameter) {
    const TickType_t xFrequency = pdMS_TO_TICKS(20); // 20ms = 50Hz
    TickType_t xLastWakeTime = xTaskGetTickCount();

    float alpha, beta, gamma;

    for (;;) {
        if (!joystick::update() && kinematicsActive) {
            // Compute active stabilization target vertical offsets if standing
            float targetDz[4] = {0.0f, 0.0f, 0.0f, 0.0f};

            if (stabilizationEnabled && imuReady && is_stand()) {
                float effPitch = imuPitch;
                float effRoll  = imuRoll;

                // Deadband filter to prevent micro servo oscillations
                if (fabs(effPitch) < stabDeadband) effPitch = 0.0f;
                if (fabs(effRoll)  < stabDeadband) effRoll  = 0.0f;

                float pitchCorr = (stabKpPitch * effPitch) + (stabKdPitch * imuGy);
                float rollCorr  = (stabKpRoll  * effRoll)  + (stabKdRoll  * imuGx);

                // Quadruped Leg Stabilization Mapping:
                // Leg 0: FR (-Pitch, -Roll)
                // Leg 1: RR (+Pitch, -Roll)
                // Leg 2: FL (-Pitch, +Roll)
                // Leg 3: RL (+Pitch, +Roll)
                targetDz[0] = constrain((-pitchCorr - rollCorr), -stabMaxDz, stabMaxDz);
                targetDz[1] = constrain( ( pitchCorr - rollCorr), -stabMaxDz, stabMaxDz);
                targetDz[2] = constrain((-pitchCorr + rollCorr), -stabMaxDz, stabMaxDz);
                targetDz[3] = constrain( ( pitchCorr + rollCorr), -stabMaxDz, stabMaxDz);
            }

            for (int i = 0; i < 4; i++) {
                // Smooth low-pass EMA filter on stabilization offsets
                currentStabDz[i] += (targetDz[i] - currentStabDz[i]) * stabSmoothAlpha;
                if (fabs(currentStabDz[i]) < 0.02f && fabs(targetDz[i]) < 0.01f) {
                    currentStabDz[i] = 0.0f;
                }

                for (int j = 0; j < 3; j++) {
                    if (fabs(site_now[i][j] - site_expect[i][j]) >= fabs(temp_speed[i][j])) {
                        site_now[i][j] += temp_speed[i][j];
                    } else {
                        site_now[i][j] = site_expect[i][j];
                    }
                }

                // Apply dynamic stabilization offset to effective Z coordinate (allow full >150mm extension)
                float effX = site_now[i][0];
                float effY = site_now[i][1];
                float effZ = constrain(site_now[i][2] + currentStabDz[i], -190.0f, -30.0f);

                cartesian_to_polar(alpha, beta, gamma, effX, effY, effZ);
                polar_to_servo(i, alpha, beta, gamma);
            }
            rest_counter = rest_counter + 1;
        }
        vTaskDelayUntil(&xLastWakeTime, xFrequency);
    }
}

// ==========================================
// Exact Original Gait Routines
// ==========================================
// Walking Height State
float z_stance = Z_WALK_NORMAL;
float z_swing_up = Z_UP_NORMAL;
String currentWalkHeight = "normal";

void setWalkingHeight(const String& profile) {
    if (profile.equalsIgnoreCase("low") || profile.equalsIgnoreCase("crouch")) {
        currentWalkHeight = "low";
        z_stance = Z_WALK_LOW;
        z_swing_up = Z_UP_LOW;
        currentMode = "HEIGHT: LOW";
    } else if (profile.equalsIgnoreCase("high") || profile.equalsIgnoreCase("tall")) {
        currentWalkHeight = "high";
        z_stance = Z_WALK_HIGH;
        z_swing_up = Z_UP_HIGH;
        currentMode = "HEIGHT: HIGH";
    } else if (profile.equalsIgnoreCase("max") || profile.equalsIgnoreCase("tallest") || profile.equalsIgnoreCase("155") || profile.equalsIgnoreCase("155mm")) {
        currentWalkHeight = "max";
        z_stance = Z_WALK_MAX;
        z_swing_up = Z_UP_MAX;
        currentMode = "HEIGHT: 155mm";
    } else {
        currentWalkHeight = "normal";
        z_stance = Z_WALK_NORMAL;
        z_swing_up = Z_UP_NORMAL;
        currentMode = "HEIGHT: NORMAL";
    }

    if (is_stand()) {
        move_speed = stand_seat_speed;
        for (int leg = 0; leg < 4; leg++) {
            set_site(leg, KEEP, KEEP, z_stance);
        }
        wait_all_reach();
    }
}

// ==========================================
// Exact Original Gait Routines with Dynamic Stance
// ==========================================
void sit() {
    move_speed = stand_seat_speed;
    currentMode = "SITTING";
    for (int leg = 0; leg < 4; leg++) {
        set_site(leg, KEEP, KEEP, z_boot);
    }
    wait_all_reach();
    currentMode = "REST / SIT";
}

void stand() {
    move_speed = stand_seat_speed;
    currentMode = "STANDING";
    for (int leg = 0; leg < 4; leg++) {
        set_site(leg, KEEP, KEEP, z_stance);
    }
    wait_all_reach();
    currentMode = "STAND";
}

void stand_at_ease() {
    move_speed = stand_seat_speed;
    currentMode = "STANDING AT EASE";
    float ease_y = y_start + (y_step / 2.0f); // 40mm: equal symmetric spread for all 4 legs
    for (int leg = 0; leg < 4; leg++) {
        set_site(leg, x_default, ease_y, z_stance);
    }
    wait_all_reach();
    currentMode = "STAND AT EASE";
}

void stand_high(float target_z = Z_WALK_HIGH) {
    move_speed = stand_seat_speed;
    currentMode = "STAND HIGH";
    for (int leg = 0; leg < 4; leg++) {
        set_site(leg, KEEP, KEEP, target_z);
    }
    wait_all_reach();
    currentMode = "STAND HIGH";
}

void stand_max() {
    move_speed = stand_seat_speed;
    currentMode = "STAND 155MM";
    for (int leg = 0; leg < 4; leg++) {
        set_site(leg, KEEP, KEEP, Z_MAX_TALL);
    }
    wait_all_reach();
    currentMode = "STAND 155MM";
}

void step_forward(unsigned int step) {
    float cur_mult = (speed_multiple > 0.05f) ? speed_multiple : 1.0f;
    move_speed = leg_move_speed * cur_mult;
    currentMode = "FORWARD";
    while (step-- > 0 && !stopRequested) {
        if (site_now[2][1] == y_start) {
            // leg 2&1 move
            set_site(2, x_default + x_offset, y_start, z_swing_up);
            wait_all_reach();
            set_site(2, x_default + x_offset, y_start + 2 * y_step, z_swing_up);
            wait_all_reach();
            set_site(2, x_default + x_offset, y_start + 2 * y_step, z_stance);
            wait_all_reach();

            move_speed = body_move_speed * cur_mult;
            set_site(0, x_default + x_offset, y_start, z_stance);
            set_site(1, x_default + x_offset, y_start + 2 * y_step, z_stance);
            set_site(2, x_default - x_offset, y_start + y_step, z_stance);
            set_site(3, x_default - x_offset, y_start + y_step, z_stance);
            wait_all_reach();

            move_speed = leg_move_speed * cur_mult;
            set_site(1, x_default + x_offset, y_start + 2 * y_step, z_swing_up);
            wait_all_reach();
            set_site(1, x_default + x_offset, y_start, z_swing_up);
            wait_all_reach();
            set_site(1, x_default + x_offset, y_start, z_stance);
            wait_all_reach();
        } else {
            // leg 0&3 move
            set_site(0, x_default + x_offset, y_start, z_swing_up);
            wait_all_reach();
            set_site(0, x_default + x_offset, y_start + 2 * y_step, z_swing_up);
            wait_all_reach();
            set_site(0, x_default + x_offset, y_start + 2 * y_step, z_stance);
            wait_all_reach();

            move_speed = body_move_speed * cur_mult;
            set_site(0, x_default - x_offset, y_start + y_step, z_stance);
            set_site(1, x_default - x_offset, y_start + y_step, z_stance);
            set_site(2, x_default + x_offset, y_start, z_stance);
            set_site(3, x_default + x_offset, y_start + 2 * y_step, z_stance);
            wait_all_reach();

            move_speed = leg_move_speed * cur_mult;
            set_site(3, x_default + x_offset, y_start + 2 * y_step, z_swing_up);
            wait_all_reach();
            set_site(3, x_default + x_offset, y_start, z_swing_up);
            wait_all_reach();
            set_site(3, x_default + x_offset, y_start, z_stance);
            wait_all_reach();
        }
    }
    if (!stopRequested) currentMode = "STAND";
}

void step_back(unsigned int step) {
    float cur_mult = (speed_multiple > 0.05f) ? speed_multiple : 1.0f;
    move_speed = leg_move_speed * cur_mult;
    currentMode = "BACKWARD";
    while (step-- > 0 && !stopRequested) {
        if (site_now[3][1] == y_start) {
            // leg 3&0 move
            set_site(3, x_default + x_offset, y_start, z_swing_up);
            wait_all_reach();
            set_site(3, x_default + x_offset, y_start + 2 * y_step, z_swing_up);
            wait_all_reach();
            set_site(3, x_default + x_offset, y_start + 2 * y_step, z_stance);
            wait_all_reach();

            move_speed = body_move_speed * cur_mult;
            set_site(0, x_default + x_offset, y_start + 2 * y_step, z_stance);
            set_site(1, x_default + x_offset, y_start, z_stance);
            set_site(2, x_default - x_offset, y_start + y_step, z_stance);
            set_site(3, x_default - x_offset, y_start + y_step, z_stance);
            wait_all_reach();

            move_speed = leg_move_speed * cur_mult;
            set_site(0, x_default + x_offset, y_start + 2 * y_step, z_swing_up);
            wait_all_reach();
            set_site(0, x_default + x_offset, y_start, z_swing_up);
            wait_all_reach();
            set_site(0, x_default + x_offset, y_start, z_stance);
            wait_all_reach();
        } else {
            // leg 1&2 move
            set_site(1, x_default + x_offset, y_start, z_swing_up);
            wait_all_reach();
            set_site(1, x_default + x_offset, y_start + 2 * y_step, z_swing_up);
            wait_all_reach();
            set_site(1, x_default + x_offset, y_start + 2 * y_step, z_stance);
            wait_all_reach();

            move_speed = body_move_speed * cur_mult;
            set_site(0, x_default - x_offset, y_start + y_step, z_stance);
            set_site(1, x_default - x_offset, y_start + y_step, z_stance);
            set_site(2, x_default + x_offset, y_start + 2 * y_step, z_stance);
            set_site(3, x_default + x_offset, y_start, z_stance);
            wait_all_reach();

            move_speed = leg_move_speed * cur_mult;
            set_site(2, x_default + x_offset, y_start + 2 * y_step, z_swing_up);
            wait_all_reach();
            set_site(2, x_default + x_offset, y_start, z_swing_up);
            wait_all_reach();
            set_site(2, x_default + x_offset, y_start, z_stance);
            wait_all_reach();
        }
    }
    if (!stopRequested) currentMode = "STAND";
}

void turn_left(unsigned int step) {
    float cur_mult = (speed_multiple > 0.05f) ? speed_multiple : 1.0f;
    move_speed = spot_turn_speed * cur_mult;
    currentMode = "TURN LEFT";
    while (step-- > 0 && !stopRequested) {
        if (site_now[3][1] == y_start) {
            // leg 3&1 move
            set_site(3, x_default + x_offset, y_start, z_swing_up);
            wait_all_reach();

            set_site(0, turn_x1 - x_offset, turn_y1, z_stance);
            set_site(1, turn_x0 - x_offset, turn_y0, z_stance);
            set_site(2, turn_x1 + x_offset, turn_y1, z_stance);
            set_site(3, turn_x0 + x_offset, turn_y0, z_swing_up);
            wait_all_reach();

            set_site(3, turn_x0 + x_offset, turn_y0, z_stance);
            wait_all_reach();

            set_site(0, turn_x1 + x_offset, turn_y1, z_stance);
            set_site(1, turn_x0 + x_offset, turn_y0, z_stance);
            set_site(2, turn_x1 - x_offset, turn_y1, z_stance);
            set_site(3, turn_x0 - x_offset, turn_y0, z_stance);
            wait_all_reach();

            set_site(1, turn_x0 + x_offset, turn_y0, z_swing_up);
            wait_all_reach();

            set_site(0, x_default + x_offset, y_start, z_stance);
            set_site(1, x_default + x_offset, y_start, z_swing_up);
            set_site(2, x_default - x_offset, y_start + y_step, z_stance);
            set_site(3, x_default - x_offset, y_start + y_step, z_stance);
            wait_all_reach();

            set_site(1, x_default + x_offset, y_start, z_stance);
            wait_all_reach();
        } else {
            // leg 0&2 move
            set_site(0, x_default + x_offset, y_start, z_swing_up);
            wait_all_reach();

            set_site(0, turn_x0 + x_offset, turn_y0, z_swing_up);
            set_site(1, turn_x1 + x_offset, turn_y1, z_stance);
            set_site(2, turn_x0 - x_offset, turn_y0, z_stance);
            set_site(3, turn_x1 - x_offset, turn_y1, z_stance);
            wait_all_reach();

            set_site(0, turn_x0 + x_offset, turn_y0, z_stance);
            wait_all_reach();

            set_site(0, turn_x0 - x_offset, turn_y0, z_stance);
            set_site(1, turn_x1 - x_offset, turn_y1, z_stance);
            set_site(2, turn_x0 + x_offset, turn_y0, z_stance);
            set_site(3, turn_x1 + x_offset, turn_y1, z_stance);
            wait_all_reach();

            set_site(2, turn_x0 + x_offset, turn_y0, z_swing_up);
            wait_all_reach();

            set_site(0, x_default - x_offset, y_start + y_step, z_stance);
            set_site(1, x_default - x_offset, y_start + y_step, z_stance);
            set_site(2, x_default + x_offset, y_start, z_swing_up);
            set_site(3, x_default + x_offset, y_start, z_stance);
            wait_all_reach();

            set_site(2, x_default + x_offset, y_start, z_stance);
            wait_all_reach();
        }
    }
    if (!stopRequested) currentMode = "STAND";
}

void turn_right(unsigned int step) {
    float cur_mult = (speed_multiple > 0.05f) ? speed_multiple : 1.0f;
    move_speed = spot_turn_speed * cur_mult;
    currentMode = "TURN RIGHT";
    while (step-- > 0 && !stopRequested) {
        if (site_now[2][1] == y_start) {
            // leg 2&0 move
            set_site(2, x_default + x_offset, y_start, z_swing_up);
            wait_all_reach();

            set_site(0, turn_x0 - x_offset, turn_y0, z_stance);
            set_site(1, turn_x1 - x_offset, turn_y1, z_stance);
            set_site(2, turn_x0 + x_offset, turn_y0, z_swing_up);
            set_site(3, turn_x1 + x_offset, turn_y1, z_stance);
            wait_all_reach();

            set_site(2, turn_x0 + x_offset, turn_y0, z_stance);
            wait_all_reach();

            set_site(0, turn_x0 + x_offset, turn_y0, z_stance);
            set_site(1, turn_x1 + x_offset, turn_y1, z_stance);
            set_site(2, turn_x0 - x_offset, turn_y0, z_stance);
            set_site(3, turn_x1 - x_offset, turn_y1, z_stance);
            wait_all_reach();

            set_site(0, turn_x0 + x_offset, turn_y0, z_swing_up);
            wait_all_reach();

            set_site(0, x_default + x_offset, y_start, z_swing_up);
            set_site(1, x_default + x_offset, y_start, z_stance);
            set_site(2, x_default - x_offset, y_start + y_step, z_stance);
            set_site(3, x_default - x_offset, y_start + y_step, z_stance);
            wait_all_reach();

            set_site(0, x_default + x_offset, y_start, z_stance);
            wait_all_reach();
        } else {
            // leg 1&3 move
            set_site(1, x_default + x_offset, y_start, z_swing_up);
            wait_all_reach();

            set_site(0, turn_x1 + x_offset, turn_y1, z_stance);
            set_site(1, turn_x0 + x_offset, turn_y0, z_swing_up);
            set_site(2, turn_x1 - x_offset, turn_y1, z_stance);
            set_site(3, turn_x0 - x_offset, turn_y0, z_stance);
            wait_all_reach();

            set_site(1, turn_x0 + x_offset, turn_y0, z_stance);
            wait_all_reach();

            set_site(0, turn_x1 - x_offset, turn_y1, z_stance);
            set_site(1, turn_x0 - x_offset, turn_y0, z_stance);
            set_site(2, turn_x1 + x_offset, turn_y1, z_stance);
            set_site(3, turn_x0 + x_offset, turn_y0, z_stance);
            wait_all_reach();

            set_site(3, turn_x0 + x_offset, turn_y0, z_swing_up);
            wait_all_reach();

            set_site(0, x_default - x_offset, y_start + y_step, z_stance);
            set_site(1, x_default - x_offset, y_start + y_step, z_stance);
            set_site(2, x_default + x_offset, y_start, z_stance);
            set_site(3, x_default + x_offset, y_start, z_swing_up);
            wait_all_reach();

            set_site(3, x_default + x_offset, y_start, z_stance);
            wait_all_reach();
        }
    }
    if (!stopRequested) currentMode = "STAND";
}

void body_right(int i) {
    // move body to right
    set_site(0, site_now[0][0] + i * 20, KEEP, KEEP);
    set_site(1, site_now[1][0] + i * 20, KEEP, KEEP);
    set_site(2, site_now[2][0] - i * 20, KEEP, KEEP);
    set_site(3, site_now[3][0] - i * 20, KEEP, KEEP);
    wait_all_reach();
}

void body_left(int i) {
    set_site(0, site_now[0][0] - i * 20, KEEP, KEEP);
    set_site(1, site_now[1][0] - i * 20, KEEP, KEEP);
    set_site(2, site_now[2][0] + i * 20, KEEP, KEEP);
    set_site(3, site_now[3][0] + i * 20, KEEP, KEEP);
    wait_all_reach();
}

void hand_wave(int i) {
    float x_tmp, y_tmp, z_tmp;
    currentMode = "HAND WAVE";
    move_speed = 1.0f;
    if (is_stand()) {
        body_right(1);
        x_tmp = site_now[2][0];
        y_tmp = site_now[2][1];
        z_tmp = site_now[2][2];
        move_speed = 20.0f;
        for (int j = 0; j < i && !stopRequested; j++) {
            set_site(2, turn_x1, turn_y1, 50);
            wait_all_reach();
            set_site(2, turn_x1, turn_y1, -10);
            wait_all_reach();
        }
        move_speed = 1.0f;
        set_site(2, x_tmp, y_tmp, z_tmp);
        wait_all_reach();
        body_left(1);
    }
    if (!stopRequested) currentMode = "STAND";
}

void hand_shake(int i) {
    float x_tmp, y_tmp, z_tmp;
    currentMode = "HAND SHAKE";
    move_speed = 1.0f;
    if (is_stand()) {
        body_right(1);
        x_tmp = site_now[2][0];
        y_tmp = site_now[2][1];
        z_tmp = site_now[2][2];
        move_speed = 10.0f;
        for (int j = 0; j < i && !stopRequested; j++) {
            set_site(2, x_default - 30, y_start + 2 * y_step, 55);
            wait_all_reach();
            set_site(2, x_default - 30, y_start + 2 * y_step, 10);
            wait_all_reach();
        }
        move_speed = 1.0f;
        set_site(2, x_tmp, y_tmp, z_tmp);
        wait_all_reach();
        body_left(1);
    }
    if (!stopRequested) currentMode = "STAND";
}

void dance_hula(int cycles) {
    if (!is_stand()) stand();
    currentMode = "DANCE HULA";

    // Symmetric neutral base coordinates for all 4 legs
    float base_x = x_default;
    float base_y = y_start + (y_step / 2.0f);
    float base_z = -105.0f; // Center body elevated

    move_speed = stand_seat_speed;
    for (int leg = 0; leg < 4; leg++) {
        set_site(leg, base_x, base_y, base_z);
    }
    wait_all_reach();

    // 32 waypoints per revolution with 2*omega vertical pelvic harmonic bounce
    const int STEPS_PER_REV = 32;
    const float max_amp_x  = 26.0f; // Lateral sway (left/right)
    const float max_amp_y  = 26.0f; // Longitudinal sway (front/back)
    const float max_amp_zp = 18.0f; // Pitch wave (front/rear tilt)
    const float max_amp_zr = 22.0f; // Roll wave (side tilt)
    const float max_amp_zb = 6.0f;  // 2*omega vertical pelvic bounce
    
    float cur_mult = (speed_multiple > 0.05f) ? speed_multiple : 1.0f;
    move_speed = 7.5f * cur_mult;

    int total_steps = cycles * STEPS_PER_REV;

    for (int i = 0; i < total_steps && !stopRequested; i++) {
        // Ramp envelope: smooth sinusoidal lead-in and lead-out
        float env = 1.0f;
        if (i < STEPS_PER_REV) {
            env = 0.5f * (1.0f - cos(pi * (float)i / (float)STEPS_PER_REV));
        } else if (i > total_steps - STEPS_PER_REV) {
            int rem = total_steps - i;
            env = 0.5f * (1.0f - cos(pi * (float)rem / (float)STEPS_PER_REV));
        }

        float angle = (2.0f * pi * (float)(i % STEPS_PER_REV)) / (float)STEPS_PER_REV;
        
        float amp_x  = max_amp_x  * env;
        float amp_y  = max_amp_y  * env;
        float amp_zp = max_amp_zp * env;
        float amp_zr = max_amp_zr * env;
        float amp_zb = max_amp_zb * env;

        float x_sway   = amp_x  * sin(angle);
        float y_sway   = amp_y  * cos(angle);
        float z_pitch  = amp_zp * cos(angle);
        float z_roll   = amp_zr * sin(angle);
        float z_bounce = amp_zb * cos(2.0f * angle); // 2*omega vertical bounce

        // Leg 0 (FR)
        set_site(0, base_x + x_sway, base_y - y_sway, base_z - z_pitch - z_roll + z_bounce);
        // Leg 1 (RR)
        set_site(1, base_x + x_sway, base_y - y_sway, base_z + z_pitch - z_roll + z_bounce);
        // Leg 2 (FL)
        set_site(2, base_x - x_sway, base_y - y_sway, base_z - z_pitch + z_roll + z_bounce);
        // Leg 3 (RL)
        set_site(3, base_x - x_sway, base_y - y_sway, base_z + z_pitch + z_roll + z_bounce);
        
        wait_all_reach();
    }

    if (!stopRequested) {
        move_speed = stand_seat_speed;
        stand();
    }
}

void dance_twist(int cycles) {
    if (!is_stand()) stand();
    currentMode = "DANCE TWIST";

    float base_x = x_default;
    float base_y = y_start + (y_step / 2.0f);
    float base_z = z_stance;

    move_speed = stand_seat_speed;
    for (int leg = 0; leg < 4; leg++) {
        set_site(leg, base_x, base_y, base_z);
    }
    wait_all_reach();

    float cur_mult = (speed_multiple > 0.05f) ? speed_multiple : 1.0f;
    move_speed = 5.0f * cur_mult;

    for (int c = 0; c < cycles && !stopRequested; c++) {
        // Twist Right & Paw Tap Left
        set_site(0, base_x + 18, base_y - 15, base_z);
        set_site(1, base_x - 18, base_y + 15, base_z);
        set_site(2, base_x - 18, base_y + 15, base_z + 25);
        set_site(3, base_x + 18, base_y - 15, base_z);
        wait_all_reach();

        set_site(2, base_x - 18, base_y + 15, base_z);
        wait_all_reach();

        // Twist Left & Paw Tap Right
        set_site(0, base_x - 18, base_y + 15, base_z + 25);
        set_site(1, base_x + 18, base_y - 15, base_z);
        set_site(2, base_x + 18, base_y - 15, base_z);
        set_site(3, base_x - 18, base_y + 15, base_z);
        wait_all_reach();

        set_site(0, base_x - 18, base_y + 15, base_z);
        wait_all_reach();
    }

    if (!stopRequested) {
        move_speed = stand_seat_speed;
        stand();
    }
}

void dance_moonwalk(int cycles) {
    if (!is_stand()) stand();
    currentMode = "DANCE MOONWALK";

    float base_x = x_default;
    float base_y = y_start + (y_step / 2.0f);
    float base_z = z_stance;

    move_speed = stand_seat_speed;
    for (int leg = 0; leg < 4; leg++) {
        set_site(leg, base_x, base_y, base_z);
    }
    wait_all_reach();

    float cur_mult = (speed_multiple > 0.05f) ? speed_multiple : 1.0f;

    for (int c = 0; c < cycles && !stopRequested; c++) {
        // --- Beat 1: Shift weight Right (0, 1), Pop & Glide Left legs (2, 3) backwards ---
        move_speed = 4.0f * cur_mult;
        set_site(0, base_x + 15, base_y, base_z - 5);
        set_site(1, base_x + 15, base_y, base_z - 5);
        set_site(2, base_x - 15, base_y + 25, base_z + 28);
        set_site(3, base_x - 15, base_y + 25, base_z + 28);
        wait_all_reach();

        move_speed = 6.0f * cur_mult;
        set_site(2, base_x - 15, base_y - 25, base_z + 10);
        set_site(3, base_x - 15, base_y - 25, base_z + 10);
        wait_all_reach();

        move_speed = 5.0f * cur_mult;
        set_site(2, base_x - 15, base_y - 25, base_z);
        set_site(3, base_x - 15, base_y - 25, base_z);
        wait_all_reach();

        // --- Beat 2: Shift weight Left (2, 3), Pop & Glide Right legs (0, 1) backwards ---
        move_speed = 4.0f * cur_mult;
        set_site(0, base_x + 15, base_y + 25, base_z + 28);
        set_site(1, base_x + 15, base_y + 25, base_z + 28);
        set_site(2, base_x - 15, base_y, base_z - 5);
        set_site(3, base_x - 15, base_y, base_z - 5);
        wait_all_reach();

        move_speed = 6.0f * cur_mult;
        set_site(0, base_x + 15, base_y - 25, base_z + 10);
        set_site(1, base_x + 15, base_y - 25, base_z + 10);
        wait_all_reach();

        move_speed = 5.0f * cur_mult;
        set_site(0, base_x + 15, base_y - 25, base_z);
        set_site(1, base_x + 15, base_y - 25, base_z);
        wait_all_reach();

        // --- Beat 3: Recenter with a snap ---
        move_speed = 6.0f * cur_mult;
        set_site(0, base_x, base_y, base_z);
        set_site(1, base_x, base_y, base_z);
        set_site(2, base_x, base_y, base_z);
        set_site(3, base_x, base_y, base_z);
        wait_all_reach();
    }

    if (!stopRequested) {
        move_speed = stand_seat_speed;
        stand();
    }
}

void dance_body_wave(int cycles) {
    if (!is_stand()) stand();
    currentMode = "DANCE BODY WAVE";

    float base_x = x_default;
    float base_y = y_start + (y_step / 2.0f);
    float base_z = z_stance;

    move_speed = stand_seat_speed;
    for (int leg = 0; leg < 4; leg++) {
        set_site(leg, base_x, base_y, base_z);
    }
    wait_all_reach();

    float cur_mult = (speed_multiple > 0.05f) ? speed_multiple : 1.0f;

    for (int c = 0; c < cycles && !stopRequested; c++) {
        // --- Phase 1: Longitudinal Spinal Wave (The Worm ripple) ---
        move_speed = 4.5f * cur_mult;
        set_site(0, base_x, base_y + 15, -75.0f);  // Front low
        set_site(2, base_x, base_y + 15, -75.0f);  // Front low
        set_site(1, base_x, base_y - 15, -125.0f); // Rear high
        set_site(3, base_x, base_y - 15, -125.0f); // Rear high
        wait_all_reach();

        move_speed = 5.0f * cur_mult;
        set_site(0, base_x, base_y - 15, -125.0f); // Front high
        set_site(2, base_x, base_y - 15, -125.0f); // Front high
        set_site(1, base_x, base_y + 15, -75.0f);  // Rear low
        set_site(3, base_x, base_y + 15, -75.0f);  // Rear low
        wait_all_reach();

        move_speed = 4.0f * cur_mult;
        set_site(0, base_x, base_y, -120.0f);
        set_site(1, base_x, base_y, -120.0f);
        set_site(2, base_x, base_y, -120.0f);
        set_site(3, base_x, base_y, -120.0f);
        wait_all_reach();

        // --- Phase 2: Double Cyber Pushup Beats ---
        for (int p = 0; p < 2 && !stopRequested; p++) {
            move_speed = 7.0f * cur_mult;
            set_site(0, base_x, base_y, -68.0f);
            set_site(2, base_x, base_y, -68.0f);
            set_site(1, base_x, base_y, -120.0f);
            set_site(3, base_x, base_y, -120.0f);
            wait_all_reach();

            move_speed = 8.0f * cur_mult;
            set_site(0, base_x, base_y, -125.0f);
            set_site(2, base_x, base_y, -125.0f);
            set_site(1, base_x, base_y, -120.0f);
            set_site(3, base_x, base_y, -120.0f);
            wait_all_reach();
        }

        move_speed = 4.0f * cur_mult;
        for (int leg = 0; leg < 4; leg++) {
            set_site(leg, base_x, base_y, base_z);
        }
        wait_all_reach();
    }

    if (!stopRequested) {
        move_speed = stand_seat_speed;
        stand();
    }
}

void dance_twerk(int cycles) {
    if (!is_stand()) stand();
    currentMode = "DANCE TWERK";

    float base_x = x_default;
    float base_y = y_start + (y_step / 2.0f);

    // 1. Enter Deep Low Front Bow / Maximum High Rear Pelvic Pose (100mm Height Difference!)
    // Front limbs crouch near minimum mechanical limit (-58mm), Rear limbs push to -158mm (+100mm delta)
    move_speed = 3.0f;
    set_site(0, base_x + 15, base_y + 20, -58.0f);   // Front right deep bow
    set_site(2, base_x + 15, base_y + 20, -58.0f);   // Front left deep bow
    set_site(1, base_x - 15, base_y - 20, -158.0f);  // Rear right arched 100mm higher
    set_site(3, base_x - 15, base_y - 20, -158.0f);  // Rear left arched 100mm higher
    wait_all_reach();

    float cur_mult = (speed_multiple > 0.05f) ? speed_multiple : 1.0f;

    for (int c = 0; c < cycles && !stopRequested; c++) {
        // --- Beat 1: High-Speed Pelvic Jounces / Vertical Snaps (4 rapid bounces) ---
        for (int b = 0; b < 4 && !stopRequested; b++) {
            // Pelvis dips
            move_speed = 9.5f * cur_mult;
            set_site(1, base_x - 15, base_y - 20, -105.0f);
            set_site(3, base_x - 15, base_y - 20, -105.0f);
            wait_all_reach();

            // Pelvis snaps up to full 100mm+ elevation
            move_speed = 11.0f * cur_mult;
            set_site(1, base_x - 15, base_y - 20, -160.0f);
            set_site(3, base_x - 15, base_y - 20, -160.0f);
            wait_all_reach();
        }

        // --- Beat 2: Alternating High-Amplitude Hip-Pops (Side-to-Side Waggle) ---
        for (int s = 0; s < 3 && !stopRequested; s++) {
            // Pop Right Hip High (Leg 1 up at -160mm, Leg 3 dips to -105mm)
            move_speed = 9.0f * cur_mult;
            set_site(1, base_x + 22, base_y - 20, -160.0f);
            set_site(3, base_x - 22, base_y - 20, -105.0f);
            wait_all_reach();

            // Pop Left Hip High (Leg 3 up at -160mm, Leg 1 dips to -105mm)
            move_speed = 9.0f * cur_mult;
            set_site(1, base_x - 22, base_y - 20, -105.0f);
            set_site(3, base_x + 22, base_y - 20, -160.0f);
            wait_all_reach();
        }

        // --- Beat 3: Fast Rear Rotational Gyration (Figure-8 Orbit) ---
        const int REAR_CIRC_STEPS = 8;
        move_speed = 8.5f * cur_mult;
        for (int step = 0; step < REAR_CIRC_STEPS && !stopRequested; step++) {
            float ang = (2.0f * pi * (float)step) / (float)REAR_CIRC_STEPS;
            float r_sway = 22.0f * sin(ang);
            float r_pitch = 20.0f * cos(ang);

            set_site(1, base_x - 15 + r_sway, base_y - 20, -138.0f + r_pitch);
            set_site(3, base_x - 15 - r_sway, base_y - 20, -138.0f - r_pitch);
            wait_all_reach();
        }

        // Reset to arched high pelvic stance
        move_speed = 6.0f * cur_mult;
        set_site(1, base_x - 15, base_y - 20, -158.0f);
        set_site(3, base_x - 15, base_y - 20, -158.0f);
        wait_all_reach();
    }

    if (!stopRequested) {
        move_speed = stand_seat_speed;
        stand();
    }
}

// Action Dispatcher
struct ActionRequest {
    char action[20];
    int steps;
    float speed;
};



void actionTask(void* parameter) {
    ActionRequest req;
    for (;;) {
        if (xQueueReceive(actionQueue, &req, portMAX_DELAY) == pdTRUE) {
            String act = String(req.action);
            if (act == "stop") {
                stopRequested = true;
                currentMode = "STOPPED";
                continue;
            }

            // Enable kinematics solver during active locomotion / gestures
            {
                if (!joystick::mutex) continue;
                joystick::Lock lock;
                if (joystick::mode!=joystick::Off) continue;
                kinematicsActive = true;
                isActionRunning = true;
            }
            stopRequested = false;
            speed_multiple = req.speed > 0 ? req.speed : 1.0f;

            Serial.printf("[ACTION] '%s' (%d steps, %.1fx)\n", act.c_str(), req.steps, speed_multiple);

            if (act == "forward") {
                if (!is_stand()) stand();
                step_forward(req.steps);
            } else if (act == "backward" || act == "back") {
                if (!is_stand()) stand();
                step_back(req.steps);
            } else if (act == "turn_left" || act == "left") {
                if (!is_stand()) stand();
                turn_left(req.steps);
            } else if (act == "turn_right" || act == "right") {
                if (!is_stand()) stand();
                turn_right(req.steps);
            } else if (act == "turn_180_left" || act == "turn_left_180" || act == "u_turn_left") {
                if (!is_stand()) stand();
                currentMode = "TURN 180° LEFT";
                turn_left(8);
            } else if (act == "turn_180_right" || act == "turn_right_180" || act == "u_turn_right") {
                if (!is_stand()) stand();
                currentMode = "TURN 180° RIGHT";
                turn_right(8);
            } else if (act == "stand_high" || act == "stand_tall" || act == "tall" || act == "high") {
                stand_high(z_high);
            } else if (act == "stand_max" || act == "stand_155" || act == "stand_155mm" || act == "stand_tallest") {
                stand_max();
            } else if (act == "stand_ease" || act == "stand_at_ease" || act == "at_ease" || act == "ease" || act == "posture_ease") {
                stand_at_ease();
            } else if (act == "stand") {
                stand();
            } else if (act == "sit") {
                sit();
            } else if (act == "set_height_low" || act == "height_low" || act == "low" || act == "crouch") {
                setWalkingHeight("low");
            } else if (act == "set_height_normal" || act == "height_normal" || act == "normal") {
                setWalkingHeight("normal");
            } else if (act == "set_height_high" || act == "height_high" || act == "high_walk") {
                setWalkingHeight("high");
            } else if (act == "set_height_max" || act == "set_height_155" || act == "height_max" || act == "height_155" || act == "max") {
                setWalkingHeight("max");
            } else if (act == "hand_shake" || act == "shake") {
                if (!is_stand()) stand();
                hand_shake(req.steps);
            } else if (act == "hand_wave" || act == "wave") {
                if (!is_stand()) stand();
                hand_wave(req.steps);
            } else if (act == "dance_hula" || act == "hula" || act == "hula_hoop" || act == "dance") {
                if (!is_stand()) stand();
                dance_hula(req.steps > 0 ? req.steps : 3);
            } else if (act == "dance_twist" || act == "twist" || act == "shimmy") {
                if (!is_stand()) stand();
                dance_twist(req.steps > 0 ? req.steps : 3);
            } else if (act == "dance_moonwalk" || act == "moonwalk" || act == "glide") {
                if (!is_stand()) stand();
                dance_moonwalk(req.steps > 0 ? req.steps : 3);
            } else if (act == "dance_body_wave" || act == "body_wave" || act == "wave_dance" || act == "pushup") {
                if (!is_stand()) stand();
                dance_body_wave(req.steps > 0 ? req.steps : 3);
            } else if (act == "dance_twerk" || act == "twerk" || act == "booty_shake") {
                if (!is_stand()) stand();
                dance_twerk(req.steps > 0 ? req.steps : 3);
            }

            isActionRunning = false;
        }
    }
}

void executeAction(const String& act, int steps, float spd) {
    if (joystick::busy()) {
        if (act=="stop") joystick::command("stop");
        return;
    }
    if (act == "stop") {
        stopRequested = true;
        isActionRunning = false;
        if (actionQueue) xQueueReset(actionQueue);
        for (int l = 0; l < NUM_LEGS; l++) {
            for (int j = 0; j < 3; j++) {
                temp_speed[l][j] = 0;
                site_expect[l][j] = site_now[l][j];
            }
        }
        currentMode = "STOPPED";
        return;
    }

    ActionRequest req;
    strncpy(req.action, act.c_str(), sizeof(req.action) - 1);
    req.action[sizeof(req.action) - 1] = '\0';
    req.steps = (steps > 0) ? steps : 1;
    req.speed = (spd > 0) ? spd : 1.0f;

    // For real-time continuous locomotion / turning, clear any stale backlog
    if (act == "forward" || act == "backward" || act == "back" || 
        act == "turn_left" || act == "turn_right" || act == "left" || act == "right") {
        if (actionQueue) xQueueReset(actionQueue);
    }

    if (actionQueue) {
        xQueueSend(actionQueue, &req, 0);
    }
}

// ==========================================
// Serial Command Interface & Locomotion Protocol
// ==========================================
// w 0 1: stand | w 0 0: sit | w 1 x: fwd | w 2 x: back | w 3 x: right | w 4 x: left | w 5 x: shake | w 6 x: wave
// ==========================================
// Serial Telemetry & Command Interface
// ==========================================
bool serialTelemetryStream = true;

void sendSerialTelemetryJson() {
    String s = "{\"t\":";
    s += String(millis());
    s += ",\"robot\":\"" ROBOT_NAME "\"";
    s += ",\"version\":\"" ROBOT_VERSION "\"";
    s += ",\"pca\":"; s += (pcaReady ? "true" : "false");
    s += ",\"mode\":\""; s += (pcaReady ? currentMode : "PCA OFFLINE"); s += "\"";
    s += ",\"walk_height\":\""; s += currentWalkHeight; s += "\"";
    s += ",\"moving\":"; s += ((pcaReady && isActionRunning) ? "true" : "false");
    s += ",\"sites\":[";
    for (int l = 0; l < NUM_LEGS; l++) {
        s += "[";
        s += String(site_now[l][0], 1) + ",";
        s += String(site_now[l][1], 1) + ",";
        s += String(site_now[l][2], 1);
        s += "]";
        if (l < NUM_LEGS - 1) s += ",";
    }
    s += "],\"angles\":[";
    for (int l = 0; l < NUM_LEGS; l++) {
        s += "[";
        for (int j = 0; j < SERVOS_PER_LEG; j++) {
            s += String(currentAngles[l][j]);
            if (j < SERVOS_PER_LEG - 1) s += ",";
        }
        s += "]";
        if (l < NUM_LEGS - 1) s += ",";
    }
    s += "],\"pwr\":[";
    for (int l = 0; l < NUM_LEGS; l++) {
        s += "[";
        for (int j = 0; j < SERVOS_PER_LEG; j++) {
            s += (servoEnabled[l][j] ? "true" : "false");
            if (j < SERVOS_PER_LEG - 1) s += ",";
        }
        s += "]";
        if (l < NUM_LEGS - 1) s += ",";
    }
    s += "]";
    s += ",\"vbat\":"; s += String(batteryVoltage, 2);
    s += ",\"vdiv\":"; s += String(rawDividerVoltage, 3);
    s += ",\"vbat_mult\":"; s += String(batteryMultiplier, 5);
    s += ",\"imu\":{";
    s += "\"ready\":"; s += (imuReady ? "true" : "false");
    s += ",\"pitch\":"; s += String(imuPitch, 1);
    s += ",\"roll\":"; s += String(imuRoll, 1);
    s += ",\"ax\":"; s += String(imuAx, 2);
    s += ",\"ay\":"; s += String(imuAy, 2);
    s += ",\"az\":"; s += String(imuAz, 2);
    s += ",\"gx\":"; s += String(imuGx, 1);
    s += ",\"gy\":"; s += String(imuGy, 1);
    s += ",\"gz\":"; s += String(imuGz, 1);
    s += "}";
    s += ",\"stabilize\":{";
    s += "\"enabled\":"; s += (stabilizationEnabled ? "true" : "false");
    s += ",\"active\":"; s += ((stabilizationEnabled && imuReady && is_stand()) ? "true" : "false");
    s += ",\"dz\":[";
    s += String(currentStabDz[0], 1) + "," + String(currentStabDz[1], 1) + "," + String(currentStabDz[2], 1) + "," + String(currentStabDz[3], 1);
    s += "]}";
    s += ",\"drive\":" + joystick::status() + "}";
    Serial.println(s);
}

void parseSerialCommand(const String& cmd) {
    String trimmed = cmd;
    trimmed.trim();
    if (trimmed.length() == 0) return;
    if (trimmed.startsWith("drive ")) {
        joystick::serial(trimmed.substring(6));
        return;
    }
    if (trimmed=="ap-key") {
        Serial.println(WiFi.softAPIP());
        if (!strlen(WIFI_AP_PASS)) Serial.println(runtimeApKey);
        return;
    }
    if (joystick::busy()) {
        if (trimmed=="stop" || trimmed.indexOf("\"stop\"")>=0) joystick::command("stop");
        else if (trimmed.indexOf("\"status\"")>=0 || trimmed.indexOf("\"telemetry\"")>=0) sendSerialTelemetryJson();
        else Serial.println(F("{\"error\":\"exit drive first\"}"));
        return;
    }

    // 1. Structured JSON Command from Companion GUI
    if (trimmed.startsWith("{") && trimmed.endsWith("}")) {
        // IMU Tare / Calibration command: {"calibrate_imu":true} or {"tare_imu":true}
        if (trimmed.indexOf("\"calibrate_imu\"") >= 0 || trimmed.indexOf("\"tare_imu\"") >= 0) {
            calibrateMPU6050();
            return;
        }

        // Stabilization toggle command: {"stabilize": true/false} or {"stabilization": true/false}
        if (trimmed.indexOf("\"stabilize\"") >= 0 || trimmed.indexOf("\"stabilization\"") >= 0) {
            bool en = (trimmed.indexOf("true") >= 0 || trimmed.indexOf("1") >= 0);
            stabilizationEnabled = en;
            preferences.begin("ark_cfg", false);
            preferences.putBool("stab_en", stabilizationEnabled);
            preferences.end();
            Serial.printf("[STAB] Horizon Stabilization %s via serial.\n", stabilizationEnabled ? "ENABLED" : "DISABLED");
            return;
        }

        // Battery Multiplier command: {"set_bat_mult": 5.06586}
        int batIdx = trimmed.indexOf("\"set_bat_mult\"");
        if (batIdx >= 0) {
            int colon = trimmed.indexOf(':', batIdx);
            float mult = trimmed.substring(colon + 1).toFloat();
            if (mult > 0.01f && mult < 50.0f) {
                batteryMultiplier = mult;
                preferences.begin("ark_cfg", false);
                preferences.putFloat(NVS_KEY_BAT_MULT, batteryMultiplier);
                preferences.end();
                sampleBatteryVoltage();
                Serial.printf("[BAT] Multiplier set via serial: %.5f (Vbat: %.2fV)\n", batteryMultiplier, batteryVoltage);
            }
            return;
        }
        // Action command: {"action":"forward","steps":3,"speed":1.0}
        int actIdx = trimmed.indexOf("\"action\"");
        if (actIdx >= 0) {
            int colon = trimmed.indexOf(':', actIdx);
            int q1 = trimmed.indexOf('"', colon);
            int q2 = trimmed.indexOf('"', q1 + 1);
            if (q1 >= 0 && q2 > q1) {
                String act = trimmed.substring(q1 + 1, q2);
                int steps = 1;
                float spd = 1.0f;
                int stIdx = trimmed.indexOf("\"steps\"");
                if (stIdx >= 0) {
                    int c = trimmed.indexOf(':', stIdx);
                    steps = trimmed.substring(c + 1).toInt();
                }
                int spIdx = trimmed.indexOf("\"speed\"");
                if (spIdx >= 0) {
                    int c = trimmed.indexOf(':', spIdx);
                    spd = trimmed.substring(c + 1).toFloat();
                }
                executeAction(act, steps, spd);
                return;
            }
        }

        // Walking Height command: {"height":"low"|"normal"|"high"}
        int hgtIdx = trimmed.indexOf("\"height\"");
        if (hgtIdx >= 0) {
            int colon = trimmed.indexOf(':', hgtIdx);
            int q1 = trimmed.indexOf('"', colon);
            int q2 = trimmed.indexOf('"', q1 + 1);
            if (q1 >= 0 && q2 > q1) {
                String hgt = trimmed.substring(q1 + 1, q2);
                setWalkingHeight(hgt);
                return;
            }
        }

        // Servo set: {"servo":{"leg":0,"joint":1,"angle":90}}
        int srvIdx = trimmed.indexOf("\"servo\"");
        if (srvIdx >= 0) {
            int lIdx = trimmed.indexOf("\"leg\"", srvIdx);
            int jIdx = trimmed.indexOf("\"joint\"", srvIdx);
            int aIdx = trimmed.indexOf("\"angle\"", srvIdx);
            if (lIdx >= 0 && jIdx >= 0 && aIdx >= 0) {
                int leg = trimmed.substring(trimmed.indexOf(':', lIdx) + 1).toInt();
                int joint = trimmed.substring(trimmed.indexOf(':', jIdx) + 1).toInt();
                int angle = trimmed.substring(trimmed.indexOf(':', aIdx) + 1).toInt();
                if (leg >= 0 && leg < NUM_LEGS && joint >= 0 && joint < SERVOS_PER_LEG) {
                    kinematicsActive = false;
                    currentAngles[leg][joint] = constrain(angle, 0, 180);
                    servoEnabled[leg][joint] = true;
                    setServoAngle(SERVO_CHANNELS[leg][joint], currentAngles[leg][joint]);
                }
                return;
            }
        }

        // Power set: {"power":{"target":"all","state":1}}
        int pwrIdx = trimmed.indexOf("\"power\"");
        if (pwrIdx >= 0) {
            int stIdx = trimmed.indexOf("\"state\"", pwrIdx);
            int state = (stIdx >= 0) ? trimmed.substring(trimmed.indexOf(':', stIdx) + 1).toInt() : 1;
            setMasterPower(state == 1);
            return;
        }

        // Center / Init: {"init":"all"}
        if (trimmed.indexOf("\"init\"") >= 0) {
            calibrateAllServos(trimmed.indexOf("\"wave\"") >= 0);
            return;
        }

        // Stream toggle: {"stream":true/false}
        int strIdx = trimmed.indexOf("\"stream\"");
        if (strIdx >= 0) {
            serialTelemetryStream = (trimmed.indexOf("true", strIdx) >= 0 || trimmed.indexOf("1", strIdx) >= 0);
            return;
        }

        // Telemetry request
        if (trimmed.indexOf("\"telemetry\"") >= 0 || trimmed.indexOf("\"status\"") >= 0) {
            sendSerialTelemetryJson();
            return;
        }
    }

    // 2. Legacy Locomotion Action Protocol ("w <mode> <steps>")
    if (trimmed.startsWith("w ") || trimmed.startsWith("W ")) {
        int firstSpace = trimmed.indexOf(' ');
        int secondSpace = trimmed.indexOf(' ', firstSpace + 1);
        if (firstSpace > 0) {
            int mode = trimmed.substring(firstSpace + 1, secondSpace > 0 ? secondSpace : trimmed.length()).toInt();
            int steps = (secondSpace > 0) ? trimmed.substring(secondSpace + 1).toInt() : 1;

            switch (mode) {
                case 0:
                    if (steps) executeAction("stand", 1, 1.0f);
                    else executeAction("sit", 1, 1.0f);
                    break;
                case 1: executeAction("forward", steps, 1.0f); break;
                case 2: executeAction("backward", steps, 1.0f); break;
                case 3: executeAction("turn_right", steps, 1.0f); break;
                case 4: executeAction("turn_left", steps, 1.0f); break;
                case 5: executeAction("hand_shake", steps, 1.0f); break;
                case 6: executeAction("hand_wave", steps, 1.0f); break;
                case 7: executeAction("dance_hula", steps > 0 ? steps : 3, 1.0f); break;
                case 8: executeAction("dance_twist", steps > 0 ? steps : 3, 1.0f); break;
                case 9: executeAction("dance_moonwalk", steps > 0 ? steps : 3, 1.0f); break;
                case 10: executeAction("dance_body_wave", steps > 0 ? steps : 3, 1.0f); break;
                case 11: executeAction("dance_twerk", steps > 0 ? steps : 3, 1.0f); break;
                default: Serial.println(F("[CMD] Unknown action code")); break;
            }
        }
    } else if (trimmed.equalsIgnoreCase("stand")) {
        executeAction("stand", 1, 1.0f);
    } else if (trimmed.equalsIgnoreCase("stand_high") || trimmed.equalsIgnoreCase("tall")) {
        executeAction("stand_high", 1, 1.0f);
    } else if (trimmed.equalsIgnoreCase("stand_max") || trimmed.equalsIgnoreCase("stand_155") || trimmed.equalsIgnoreCase("stand_155mm") || trimmed.equalsIgnoreCase("tallest")) {
        executeAction("stand_max", 1, 1.0f);
    } else if (trimmed.equalsIgnoreCase("sit") || trimmed.equalsIgnoreCase("rest")) {
        executeAction("sit", 1, 1.0f);
    } else if (trimmed.equalsIgnoreCase("hula") || trimmed.equalsIgnoreCase("dance_hula") || trimmed.equalsIgnoreCase("dance")) {
        executeAction("dance_hula", 3, 1.0f);
    } else if (trimmed.equalsIgnoreCase("twist") || trimmed.equalsIgnoreCase("dance_twist")) {
        executeAction("dance_twist", 3, 1.0f);
    } else if (trimmed.equalsIgnoreCase("moonwalk") || trimmed.equalsIgnoreCase("dance_moonwalk") || trimmed.equalsIgnoreCase("glide")) {
        executeAction("dance_moonwalk", 3, 1.0f);
    } else if (trimmed.equalsIgnoreCase("wave_dance") || trimmed.equalsIgnoreCase("body_wave") || trimmed.equalsIgnoreCase("dance_body_wave") || trimmed.equalsIgnoreCase("pushup")) {
        executeAction("dance_body_wave", 3, 1.0f);
    } else if (trimmed.equalsIgnoreCase("twerk") || trimmed.equalsIgnoreCase("dance_twerk") || trimmed.equalsIgnoreCase("booty_shake")) {
        executeAction("dance_twerk", 3, 1.0f);
    } else if (trimmed.equalsIgnoreCase("ease") || trimmed.equalsIgnoreCase("stand_ease") || trimmed.equalsIgnoreCase("at_ease")) {
        executeAction("stand_ease", 1, 1.0f);
    } else if (trimmed.startsWith("forward") || trimmed.startsWith("FORWARD")) {
        int sp1 = trimmed.indexOf(' ');
        int sp2 = (sp1 > 0) ? trimmed.indexOf(' ', sp1 + 1) : -1;
        int steps = (sp1 > 0) ? trimmed.substring(sp1 + 1, sp2 > 0 ? sp2 : trimmed.length()).toInt() : 1;
        float spd = (sp2 > 0) ? trimmed.substring(sp2 + 1).toFloat() : 1.0f;
        executeAction("forward", steps > 0 ? steps : 1, spd > 0.1f ? spd : 1.0f);
    } else if (trimmed.startsWith("backward") || trimmed.startsWith("BACKWARD") || trimmed.startsWith("back") || trimmed.startsWith("BACK")) {
        int sp1 = trimmed.indexOf(' ');
        int sp2 = (sp1 > 0) ? trimmed.indexOf(' ', sp1 + 1) : -1;
        int steps = (sp1 > 0) ? trimmed.substring(sp1 + 1, sp2 > 0 ? sp2 : trimmed.length()).toInt() : 1;
        float spd = (sp2 > 0) ? trimmed.substring(sp2 + 1).toFloat() : 1.0f;
        executeAction("backward", steps > 0 ? steps : 1, spd > 0.1f ? spd : 1.0f);
    } else if (trimmed.startsWith("turn_left") || trimmed.startsWith("TURN_LEFT") || trimmed.startsWith("left ") || trimmed.equalsIgnoreCase("left")) {
        int sp1 = trimmed.indexOf(' ');
        int sp2 = (sp1 > 0) ? trimmed.indexOf(' ', sp1 + 1) : -1;
        int steps = (sp1 > 0) ? trimmed.substring(sp1 + 1, sp2 > 0 ? sp2 : trimmed.length()).toInt() : 1;
        float spd = (sp2 > 0) ? trimmed.substring(sp2 + 1).toFloat() : 1.0f;
        executeAction("turn_left", steps > 0 ? steps : 1, spd > 0.1f ? spd : 1.0f);
    } else if (trimmed.startsWith("turn_right") || trimmed.startsWith("TURN_RIGHT") || trimmed.startsWith("right ") || trimmed.equalsIgnoreCase("right")) {
        int sp1 = trimmed.indexOf(' ');
        int sp2 = (sp1 > 0) ? trimmed.indexOf(' ', sp1 + 1) : -1;
        int steps = (sp1 > 0) ? trimmed.substring(sp1 + 1, sp2 > 0 ? sp2 : trimmed.length()).toInt() : 1;
        float spd = (sp2 > 0) ? trimmed.substring(sp2 + 1).toFloat() : 1.0f;
        executeAction("turn_right", steps > 0 ? steps : 1, spd > 0.1f ? spd : 1.0f);
    } else if (trimmed.equalsIgnoreCase("turn_180_left") || trimmed.equalsIgnoreCase("turn_left_180") || trimmed.equalsIgnoreCase("u_turn_left")) {
        executeAction("turn_180_left", 8, 1.0f);
    } else if (trimmed.equalsIgnoreCase("turn_180_right") || trimmed.equalsIgnoreCase("turn_right_180") || trimmed.equalsIgnoreCase("u_turn_right")) {
        executeAction("turn_180_right", 8, 1.0f);
    } else if (trimmed.equalsIgnoreCase("stop")) {
        executeAction("stop", 1, 1.0f);
    } else if (trimmed.equalsIgnoreCase("status") || trimmed.equalsIgnoreCase("telemetry")) {
        sendSerialTelemetryJson();
    }
}

// ==========================================
// OLED Display Helpers
// ==========================================
void drawSplashScreen() {
    if (!oledReady) return;
    display.clearDisplay();
    display.fillRect(0, 0, SCREEN_WIDTH, 14, SSD1306_WHITE);
    display.setTextColor(SSD1306_BLACK, SSD1306_WHITE);
    display.setTextSize(1);
    display.setCursor(12, 3);
    display.print(F("ARK-BOT ROBOT"));

    display.setTextColor(SSD1306_WHITE);
    display.setCursor(4, 18);
    display.print(F("Action Commander "));
    display.println(ROBOT_VERSION);
    display.setCursor(4, 30);
    display.print(F("Ant: "));
    display.println(useExternalAntenna ? F("External (IPEX)") : F("Internal Ceramic"));
    
    display.drawRect(4, 48, 120, 10, SSD1306_WHITE);
    display.fillRect(6, 50, 60, 6, SSD1306_WHITE);
    
    if (i2cMutex && xSemaphoreTake(i2cMutex, pdMS_TO_TICKS(50)) == pdTRUE) {
        display.display();
        if (i2cMutex) xSemaphoreGive(i2cMutex);
    }
}

void drawMainDashboard(bool heartbeat, int cycleIndex) {
    if (!oledReady) return;
    display.clearDisplay();

    // Top Header
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    display.setCursor(0, 0);
    display.print(F("ARK-BOT "));
    display.print(ROBOT_VERSION);
    if (heartbeat) display.fillCircle(123, 3, 2, SSD1306_WHITE);
    else display.drawCircle(123, 3, 2, SSD1306_WHITE);
    display.drawFastHLine(0, 9, SCREEN_WIDTH, SSD1306_WHITE);

    // Matrix display
    const int colX[2] = {0, 66};
    const int rowY[2] = {12, 32};
    for (int l = 0; l < NUM_LEGS; l++) {
        int x = colX[l % 2];
        int y = rowY[l / 2];
        display.setCursor(x, y);
        display.print(LEG_NAMES[l]); display.print(F(":"));
        display.setCursor(x, y + 9);
        display.print(currentAngles[l][0]); display.print(F("/"));
        display.print(currentAngles[l][1]); display.print(F("/"));
        display.print(currentAngles[l][2]);
    }

    display.drawFastHLine(0, 52, SCREEN_WIDTH, SSD1306_WHITE);
    display.setCursor(0, 55);
    if (!pcaReady) {
        display.print(F("! PCA9685 OFFLINE !"));
    } else if (cycleIndex == 0) {
        display.print(F("IP: ")); display.print(activeIp);
    } else if (cycleIndex == 1) {
        display.print(F("BAT: "));
        display.print(batteryVoltage, 1);
        display.print(F("V ("));
        display.print(rawDividerVoltage, 2);
        display.print(F("V)"));
    } else if (cycleIndex == 2) {
        if (imuReady) {
            display.print(F("IMU: P:"));
            display.print((int)imuPitch);
            display.print(F(" R:"));
            display.print((int)imuRoll);
        } else {
            display.print(F("MD: ")); display.print(currentMode);
        }
    } else if (cycleIndex == 3) {
        display.print(F("MD: ")); display.print(currentMode);
    } else {
        display.print(useExternalAntenna ? F("ANT:EXT ") : F("ANT:INT "));
        if (wifiStaConnected) {
            display.print(WiFi.RSSI()); display.print(F("dBm"));
        } else {
            display.print(F("AP"));
        }
    }
    
    if (i2cMutex && xSemaphoreTake(i2cMutex, pdMS_TO_TICKS(50)) == pdTRUE) {
        display.display();
        if (i2cMutex) xSemaphoreGive(i2cMutex);
    }
}

// ==========================================
// Web Server API Handlers
// ==========================================
void handleCommander() {
    server.send_P(200, "text/html", COMMANDER_HTML);
}

void handleCalib() {
    server.send_P(200, "text/html", CALIB_HTML);
}

void handleGyro() {
    server.send_P(200, "text/html", GYRO_HTML);
}

void handleSetup() {
    server.send_P(200, "text/html", SETUP_HTML);
}

void handleSetBatteryMultiplier() {
    server.sendHeader("Access-Control-Allow-Origin", "*");
    if (server.hasArg("mult")) {
        float mult = server.arg("mult").toFloat();
        if (mult > 0.01f && mult < 50.0f) {
            batteryMultiplier = mult;
            preferences.begin("ark_cfg", false);
            preferences.putFloat(NVS_KEY_BAT_MULT, batteryMultiplier);
            preferences.end();
            sampleBatteryVoltage();
            Serial.printf("[BAT] Multiplier saved to NVS: %.5f (Vbat: %.2fV)\n", batteryMultiplier, batteryVoltage);
            server.send(200, "application/json", "{\"status\":\"ok\",\"mult\":" + String(batteryMultiplier, 5) + ",\"vbat\":" + String(batteryVoltage, 2) + ",\"vdiv\":" + String(rawDividerVoltage, 3) + "}");
            return;
        }
    }
    server.send(400, "application/json", "{\"status\":\"error\",\"message\":\"Invalid multiplier\"}");
}

void handleCalibrateImu() {
    if (joystick::rejectLegacy()) return;
    server.sendHeader("Access-Control-Allow-Origin", "*");
    calibrateMPU6050();
    server.send(200, "application/json", "{\"status\":\"ok\",\"pitch_off\":" + String(imuPitchOffset, 2) + ",\"roll_off\":" + String(imuRollOffset, 2) + "}");
}

void initStabilization() {
    preferences.begin("ark_cfg", false);
    stabilizationEnabled = false; // Standby on boot; starts ONLY when user clicks Zero IMU
    stabKpPitch = preferences.getFloat("stab_kp_p", STABILIZATION_KP_PITCH);
    stabKpRoll  = preferences.getFloat("stab_kp_r", STABILIZATION_KP_ROLL);
    stabKdPitch = preferences.getFloat("stab_kd", STABILIZATION_KD_PITCH);
    stabKdRoll  = stabKdPitch;
    stabMaxDz   = preferences.getFloat("stab_maxdz", STABILIZATION_MAX_DZ);
    stabDeadband = preferences.getFloat("stab_db", STABILIZATION_DEADBAND_DEG);
    stabSmoothAlpha = preferences.getFloat("stab_alpha", STABILIZATION_SMOOTH_ALPHA);
    preferences.end();
    Serial.printf("[STAB] Horizon Stabilization ready in STANDBY (Engages upon clicking Zero IMU | Kp_P: %.2f, Kp_R: %.2f, Kd: %.3f, MaxDZ: %.1f, DB: %.2f, Alpha: %.2f)\n",
                  stabKpPitch, stabKpRoll, stabKdPitch, stabMaxDz, stabDeadband, stabSmoothAlpha);
}

void handleStabilize() {
    server.sendHeader("Access-Control-Allow-Origin", "*");
    bool doSave = false;

    if (server.hasArg("reset") && (server.arg("reset") == "1" || server.arg("reset").equalsIgnoreCase("true"))) {
        stabKpPitch = STABILIZATION_KP_PITCH;
        stabKpRoll  = STABILIZATION_KP_ROLL;
        stabKdPitch = STABILIZATION_KD_PITCH;
        stabKdRoll  = STABILIZATION_KD_ROLL;
        stabMaxDz   = STABILIZATION_MAX_DZ;
        stabDeadband = STABILIZATION_DEADBAND_DEG;
        stabSmoothAlpha = STABILIZATION_SMOOTH_ALPHA;
        doSave = true;
    }

    if (server.hasArg("enable") || server.hasArg("enabled")) {
        String val = server.hasArg("enable") ? server.arg("enable") : server.arg("enabled");
        stabilizationEnabled = (val == "1" || val.equalsIgnoreCase("true"));
    }
    if (server.hasArg("kp_pitch") || server.hasArg("kp_p")) {
        String p = server.hasArg("kp_pitch") ? server.arg("kp_pitch") : server.arg("kp_p");
        float v = p.toFloat();
        if (v >= 0.0f && v <= 10.0f) stabKpPitch = v;
    }
    if (server.hasArg("kp_roll") || server.hasArg("kp_r")) {
        String r = server.hasArg("kp_roll") ? server.arg("kp_roll") : server.arg("kp_r");
        float v = r.toFloat();
        if (v >= 0.0f && v <= 10.0f) stabKpRoll = v;
    }
    if (server.hasArg("kd") || server.hasArg("kd_p") || server.hasArg("kd_r")) {
        String d = server.hasArg("kd") ? server.arg("kd") : (server.hasArg("kd_p") ? server.arg("kd_p") : server.arg("kd_r"));
        float v = d.toFloat();
        if (v >= 0.0f && v <= 0.5f) {
            stabKdPitch = v;
            stabKdRoll = v;
        }
    }
    if (server.hasArg("max_dz") || server.hasArg("maxdz")) {
        String m = server.hasArg("max_dz") ? server.arg("max_dz") : server.arg("maxdz");
        float v = m.toFloat();
        if (v >= 5.0f && v <= 50.0f) stabMaxDz = v;
    }
    if (server.hasArg("deadband") || server.hasArg("db")) {
        String db = server.hasArg("deadband") ? server.arg("deadband") : server.arg("db");
        float v = db.toFloat();
        if (v >= 0.0f && v <= 5.0f) stabDeadband = v;
    }
    if (server.hasArg("alpha") || server.hasArg("smooth")) {
        String a = server.hasArg("alpha") ? server.arg("alpha") : server.arg("smooth");
        float v = a.toFloat();
        if (v >= 0.01f && v <= 1.0f) stabSmoothAlpha = v;
    }
    if (server.hasArg("save") && (server.arg("save") == "1" || server.arg("save").equalsIgnoreCase("true"))) {
        doSave = true;
    }
    if (server.hasArg("plain")) {
        String body = server.arg("plain");
        int enIdx = body.indexOf("\"enabled\"");
        if (enIdx >= 0) {
            stabilizationEnabled = (body.indexOf("true", enIdx) >= 0 || body.indexOf("1", enIdx) >= 0);
        }
    }

    if (doSave) {
        preferences.begin("ark_cfg", false);
        preferences.putBool("stab_en", stabilizationEnabled);
        preferences.putFloat("stab_kp_p", stabKpPitch);
        preferences.putFloat("stab_kp_r", stabKpRoll);
        preferences.putFloat("stab_kd", stabKdPitch);
        preferences.putFloat("stab_maxdz", stabMaxDz);
        preferences.putFloat("stab_db", stabDeadband);
        preferences.putFloat("stab_alpha", stabSmoothAlpha);
        preferences.end();
        Serial.printf("[STAB] PID parameters saved to NVS (Kp_P: %.2f, Kp_R: %.2f, Kd: %.3f, MaxDZ: %.1f, DB: %.2f, Alpha: %.2f)\n",
                      stabKpPitch, stabKpRoll, stabKdPitch, stabMaxDz, stabDeadband, stabSmoothAlpha);
    }

    String json = "{\"status\":\"ok\",";
    json += "\"enabled\":" + String(stabilizationEnabled ? "true" : "false") + ",";
    json += "\"active\":" + String((stabilizationEnabled && imuReady && is_stand()) ? "true" : "false") + ",";
    json += "\"kp_p\":" + String(stabKpPitch, 2) + ",";
    json += "\"kp_r\":" + String(stabKpRoll, 2) + ",";
    json += "\"kd\":" + String(stabKdPitch, 3) + ",";
    json += "\"max_dz\":" + String(stabMaxDz, 1) + ",";
    json += "\"deadband\":" + String(stabDeadband, 2) + ",";
    json += "\"alpha\":" + String(stabSmoothAlpha, 2) + ",";
    json += "\"saved\":" + String(doSave ? "true" : "false") + ",";
    json += "\"dz\":[" + String(currentStabDz[0], 1) + "," + String(currentStabDz[1], 1) + "," + String(currentStabDz[2], 1) + "," + String(currentStabDz[3], 1) + "]";
    json += "}";
    server.send(200, "application/json", json);
}

void handleStatus() {
    static int cachedRssi = -50;
    static unsigned long lastRssiCheck = 0;
    if (millis() - lastRssiCheck >= 2000) {
        lastRssiCheck = millis();
        cachedRssi = (WiFi.status() == WL_CONNECTED) ? WiFi.RSSI() : 0;
    }

    String json = "{";
    json += "\"robot\":\"" + String(ROBOT_NAME) + "\",";
    json += "\"version\":\"" + String(ROBOT_VERSION) + "\",";
    json += "\"pca\":"; json += (pcaReady ? "true" : "false"); json += ",";
    json += "\"pcaReady\":"; json += (pcaReady ? "true" : "false"); json += ",";
    json += "\"mode\":\"" + (pcaReady ? currentMode : "PCA OFFLINE") + "\",";
    json += "\"walk_height\":\"" + currentWalkHeight + "\",";
    json += "\"moving\":" + String((pcaReady && isActionRunning) ? "true" : "false") + ",";
    json += "\"drive\":" + joystick::status() + ",";
    json += "\"uptime\":" + String(millis() / 1000) + ",";
    json += "\"extAntenna\":" + String(useExternalAntenna ? "true" : "false") + ",";
    json += "\"rssi\":" + String(cachedRssi) + ",";
    json += "\"vbat\":" + String(batteryVoltage, 2) + ",";
    json += "\"vdiv\":" + String(rawDividerVoltage, 3) + ",";
    json += "\"vbat_mult\":" + String(batteryMultiplier, 5) + ",";
    json += "\"imu\":{";
    json += "\"ready\":" + String(imuReady ? "true" : "false") + ",";
    json += "\"pitch\":" + String(imuPitch, 1) + ",";
    json += "\"roll\":" + String(imuRoll, 1) + ",";
    json += "\"ax\":" + String(imuAx, 2) + ",";
    json += "\"ay\":" + String(imuAy, 2) + ",";
    json += "\"az\":" + String(imuAz, 2) + ",";
    json += "\"gx\":" + String(imuGx, 1) + ",";
    json += "\"gy\":" + String(imuGy, 1) + ",";
    json += "\"gz\":" + String(imuGz, 1);
    json += "},";
    json += "\"stabilize\":{";
    json += "\"enabled\":" + String(stabilizationEnabled ? "true" : "false") + ",";
    json += "\"active\":" + String((stabilizationEnabled && imuReady && is_stand()) ? "true" : "false") + ",";
    json += "\"kp_p\":" + String(stabKpPitch, 2) + ",";
    json += "\"kp_r\":" + String(stabKpRoll, 2) + ",";
    json += "\"kd\":" + String(stabKdPitch, 3) + ",";
    json += "\"max_dz\":" + String(stabMaxDz, 1) + ",";
    json += "\"deadband\":" + String(stabDeadband, 2) + ",";
    json += "\"alpha\":" + String(stabSmoothAlpha, 2) + ",";
    json += "\"dz\":[" + String(currentStabDz[0], 1) + "," + String(currentStabDz[1], 1) + "," + String(currentStabDz[2], 1) + "," + String(currentStabDz[3], 1) + "]";
    json += "},";
    
    // Angles matrix
    json += "\"angles\":[";
    for (int l = 0; l < NUM_LEGS; l++) {
        json += "[";
        for (int j = 0; j < SERVOS_PER_LEG; j++) {
            json += String(currentAngles[l][j]);
            if (j < SERVOS_PER_LEG - 1) json += ",";
        }
        json += "]";
        if (l < NUM_LEGS - 1) json += ",";
    }
    json += "],";

    // Real-time Cartesian site coordinates
    json += "\"sites\":[";
    for (int l = 0; l < NUM_LEGS; l++) {
        json += "[";
        json += String(site_now[l][0], 1) + ",";
        json += String(site_now[l][1], 1) + ",";
        json += String(site_now[l][2], 1);
        json += "]";
        if (l < NUM_LEGS - 1) json += ",";
    }
    json += "],";

    // Power matrix
    json += "\"pwr\":[";
    for (int l = 0; l < NUM_LEGS; l++) {
        json += "[";
        for (int j = 0; j < SERVOS_PER_LEG; j++) {
            json += String(servoEnabled[l][j] ? "true" : "false");
            if (j < SERVOS_PER_LEG - 1) json += ",";
        }
        json += "]";
        if (l < NUM_LEGS - 1) json += ",";
    }
    json += "],";
    json += "\"enabled\":[";
    for (int l = 0; l < NUM_LEGS; l++) {
        json += "[";
        for (int j = 0; j < SERVOS_PER_LEG; j++) {
            json += String(servoEnabled[l][j] ? "true" : "false");
            if (j < SERVOS_PER_LEG - 1) json += ",";
        }
        json += "]";
        if (l < NUM_LEGS - 1) json += ",";
    }
    json += "]}";

    server.sendHeader("Access-Control-Allow-Origin", "*");
    server.sendHeader("Connection", "close");
    server.send(200, "application/json", json);
}

void handleAction() {
    if (joystick::busy()) {
        if (server.arg("action")=="stop") {
            joystick::command("stop");
            server.send(200,"application/json",joystick::status());
        } else joystick::rejectLegacy();
        return;
    }
    server.sendHeader("Access-Control-Allow-Origin", "*");
    if (server.arg("action")!="stop") {
        bool enabled=false;
        for (const auto &leg: servoEnabled) for(bool on:leg) enabled|=on;
        if (!enabled) {
            server.send(409, "application/json", "{\"error\":\"initialize legacy servos first\"}");
            return;
        }
    }
    if (server.hasArg("height")) {
        setWalkingHeight(server.arg("height"));
    }

    if (!server.hasArg("action")) {
        server.send(200, "application/json", "{\"status\":\"ok\",\"walk_height\":\"" + currentWalkHeight + "\"}");
        return;
    }



    if (!pcaReady) {
        server.send(503, "application/json", "{\"status\":\"error\",\"error\":\"PCA9685 driver offline (0x40)\"}");
        return;
    }

    String act = server.arg("action");
    int steps = server.hasArg("steps") ? server.arg("steps").toInt() : 1;
    float spd = server.hasArg("speed") ? server.arg("speed").toFloat() : 1.0f;

    executeAction(act, steps, spd);
    playStepChime();

    server.send(200, "application/json", "{\"status\":\"accepted\",\"action\":\"" + act + "\"}");
}

void handleSetAntenna() {
    server.sendHeader("Access-Control-Allow-Origin", "*");
    if (!server.hasArg("type")) {
        server.send(400, "application/json", "{\"error\":\"Missing 'type' parameter\"}");
        return;
    }

    String type = server.arg("type");
    bool isExt = (type.equalsIgnoreCase("external") || type == "1" || type.equalsIgnoreCase("ext"));
    setAntenna(isExt, true);
    playStepChime();

    String resp = "{\"success\":true,\"extAntenna\":" + String(isExt ? "true" : "false") + ",\"rssi\":" + String(WiFi.RSSI()) + "}";
    server.send(200, "application/json", resp);
}

void handleSetServo() {
    if (joystick::rejectLegacy()) return;
    server.sendHeader("Access-Control-Allow-Origin", "*");
    if (!server.hasArg("leg") || !server.hasArg("joint") || !server.hasArg("angle")) {
        server.send(400, "application/json", "{\"error\":\"Missing parameters (leg, joint, angle)\"}");
        return;
    }

    int leg = server.arg("leg").toInt();
    int joint = server.arg("joint").toInt();
    int angle = server.arg("angle").toInt();

    if (leg < 0 || leg >= NUM_LEGS || joint < 0 || joint >= SERVOS_PER_LEG) {
        server.send(400, "application/json", "{\"error\":\"Invalid index\"}");
        return;
    }

    // Disable kinematics so manual slider is directly set
    kinematicsActive = false;
    currentAngles[leg][joint] = constrain(angle, 0, 180);
    servoEnabled[leg][joint] = true;
    setServoAngle(SERVO_CHANNELS[leg][joint], currentAngles[leg][joint]);

    server.send(200, "application/json", "{\"status\":\"ok\"}");
}

void handlePower() {
    if (joystick::busy()) {
        if (server.arg("target")=="all" && server.arg("state")=="0") {
            bool ok=joystick::command("exit");
            server.send(ok?200:503,"application/json",joystick::status());
        } else joystick::rejectLegacy();
        return;
    }
    server.sendHeader("Access-Control-Allow-Origin", "*");
    String target = server.hasArg("target") ? server.arg("target") : "all";
    bool state = server.hasArg("state") ? (server.arg("state").toInt() == 1) : true;

    if (target == "all") {
        setMasterPower(state);
    } else if (target == "leg") {
        int leg = server.arg("leg").toInt();
        setLegPower(leg, state);
    } else if (target == "joint") {
        int leg = server.arg("leg").toInt();
        int joint = server.arg("joint").toInt();
        setServoPower(leg, joint, state);
    }
    handleStatus();
}

void handleInit() {
    if (joystick::rejectLegacy()) return;
    server.sendHeader("Access-Control-Allow-Origin", "*");
    String type = server.hasArg("type") ? server.arg("type") : "all";
    calibrateAllServos(type == "wave");
    handleStatus();
}

void handleBeep() {
    server.sendHeader("Access-Control-Allow-Origin", "*");
    playStepChime();
    server.send(200, "application/json", "{\"status\":\"beeped\"}");
}

// Wi-Fi Helper Functions
String escapeJsonStr(const String& s) {
    String res = "";
    for (size_t i = 0; i < s.length(); i++) {
        char c = s[i];
        if (c == '"') res += "\\\"";
        else if (c == '\\') res += "\\\\";
        else if (c == '\b') res += "\\b";
        else if (c == '\f') res += "\\f";
        else if (c == '\n') res += "\\n";
        else if (c == '\r') res += "\\r";
        else if (c == '\t') res += "\\t";
        else res += c;
    }
    return res;
}

String getAuthModeString(wifi_auth_mode_t authMode) {
    switch (authMode) {
        case WIFI_AUTH_OPEN: return "Open";
        case WIFI_AUTH_WEP: return "WEP";
        case WIFI_AUTH_WPA_PSK: return "WPA";
        case WIFI_AUTH_WPA2_PSK: return "WPA2";
        case WIFI_AUTH_WPA_WPA2_PSK: return "WPA/WPA2";
        case WIFI_AUTH_WPA3_PSK: return "WPA3";
        default: return "WPA2";
    }
}

void handleWifiScan() {
    server.sendHeader("Access-Control-Allow-Origin", "*");
    int n = WiFi.scanNetworks(false, false);
    String json = "[";
    for (int i = 0; i < n; ++i) {
        if (i > 0) json += ",";
        json += "{";
        json += "\"ssid\":\"" + escapeJsonStr(WiFi.SSID(i)) + "\",";
        json += "\"rssi\":" + String(WiFi.RSSI(i)) + ",";
        json += "\"channel\":" + String(WiFi.channel(i)) + ",";
        json += "\"auth\":\"" + getAuthModeString(WiFi.encryptionType(i)) + "\",";
        json += "\"connected\":" + String(WiFi.status() == WL_CONNECTED && WiFi.SSID(i) == WiFi.SSID() ? "true" : "false");
        json += "}";
    }
    json += "]";
    WiFi.scanDelete();
    server.send(200, "application/json", json);
}

void handleWifiStatus() {
    server.sendHeader("Access-Control-Allow-Origin", "*");
    bool isConnected = (WiFi.status() == WL_CONNECTED);
    String json = "{";
    json += "\"connected\":" + String(isConnected ? "true" : "false") + ",";
    json += "\"staSsid\":\"" + escapeJsonStr(isConnected ? WiFi.SSID() : staSsid) + "\",";
    json += "\"staIp\":\"" + (isConnected ? WiFi.localIP().toString() : "") + "\",";
    json += "\"apSsid\":\"" + String(WIFI_AP_SSID) + "\",";
    json += "\"apIp\":\"" + WiFi.softAPIP().toString() + "\",";
    json += "\"mac\":\"" + WiFi.macAddress() + "\",";
    json += "\"hostname\":\"" + String(MDNS_HOSTNAME) + ".local\",";
    json += "\"rssi\":" + String(isConnected ? WiFi.RSSI() : 0) + ",";
    json += "\"extAntenna\":" + String(useExternalAntenna ? "true" : "false") + ",";
    json += "\"uptime\":" + String(millis() / 1000);
    json += "}";
    server.send(200, "application/json", json);
}

void handleWifiSave() {
    server.sendHeader("Access-Control-Allow-Origin", "*");
    if (!server.hasArg("ssid")) {
        server.send(400, "application/json", "{\"error\":\"Missing 'ssid' parameter\"}");
        return;
    }
    staSsid = server.arg("ssid");
    staPass = server.hasArg("pass") ? server.arg("pass") : "";
    
    preferences.begin("ark_wifi", false);
    preferences.putString("ssid", staSsid);
    preferences.putString("pass", staPass);
    preferences.end();

    server.send(200, "application/json", "{\"success\":true,\"message\":\"Credentials saved. Connecting...\"}");
    WiFi.disconnect();
    WiFi.begin(staSsid.c_str(), staPass.c_str());
}

void handleWifiReconnect() {
    server.sendHeader("Access-Control-Allow-Origin", "*");
    server.send(200, "application/json", "{\"success\":true,\"message\":\"Reconnecting...\"}");
    WiFi.disconnect();
    WiFi.begin(staSsid.c_str(), staPass.c_str());
}

void handleWifiReset() {
    server.sendHeader("Access-Control-Allow-Origin", "*");
    preferences.begin("ark_wifi", false);
    preferences.clear();
    preferences.end();
    staSsid = WIFI_STA_SSID;
    staPass = WIFI_STA_PASS;
    server.send(200, "application/json", "{\"success\":true,\"message\":\"Reset to defaults\"}");
}

void handleReboot() {
    if (joystick::rejectLegacy()) return;
    server.sendHeader("Access-Control-Allow-Origin", "*");
    server.send(200, "application/json", "{\"success\":true,\"message\":\"Rebooting...\"}");
    delay(400);
    ESP.restart();
}

// ==========================================
// OTA (Over-The-Air) Firmware Update Handlers
// ==========================================
void handleUpdatePage() {
    server.send_P(200, "text/html", UPDATE_HTML);
}

void handleUpdateDone() {
    if (joystick::rejectLegacy()) return;
    server.sendHeader("Connection", "close");
    server.sendHeader("Access-Control-Allow-Origin", "*");
    if (Update.hasError()) {
        server.send(500, "application/json", "{\"status\":\"error\",\"error\":\"OTA Update Failed\"}");
    } else {
        server.send(200, "application/json", "{\"status\":\"success\",\"message\":\"Update completed. Rebooting...\"}");
        delay(800);
        ESP.restart();
    }
}

void handleUpdateUpload() {
    if (joystick::busy()) return;
    HTTPUpload& upload = server.upload();
    if (upload.status == UPLOAD_FILE_START) {
        Serial.printf("[OTA] Update started: %s\n", upload.filename.c_str());
        kinematicsActive = false; // Suspend kinematics calculations during flash
        if (oledReady) {
            display.clearDisplay();
            display.setTextSize(1);
            display.setTextColor(SSD1306_WHITE);
            display.setCursor(0, 0);
            display.println(F("ARK-BOT OTA UPDATE"));
            display.drawFastHLine(0, 10, SCREEN_WIDTH, SSD1306_WHITE);
            display.setCursor(0, 24);
            display.println(F("Receiving firmware..."));
            display.display();
        }
        if (!Update.begin(UPDATE_SIZE_UNKNOWN, U_FLASH)) {
            Update.printError(Serial);
        }
    } else if (upload.status == UPLOAD_FILE_WRITE) {
        if (Update.write(upload.buf, upload.currentSize) != upload.currentSize) {
            Update.printError(Serial);
        }
    } else if (upload.status == UPLOAD_FILE_END) {
        if (Update.end(true)) {
            Serial.printf("[OTA] Success: %u bytes\n", upload.totalSize);
            if (oledReady) {
                display.clearDisplay();
                display.setTextSize(1);
                display.setTextColor(SSD1306_WHITE);
                display.setCursor(0, 10);
                display.println(F("OTA SUCCESS!"));
                display.setCursor(0, 30);
                display.println(F("Rebooting ARK-BOT..."));
                display.display();
            }
        } else {
            Update.printError(Serial);
        }
    }
}

// ==========================================
// Setup & Loop
// ==========================================
void setup() {
    // Retain the platform brownout protection.

    Serial.begin(115200);
    Serial.setTimeout(5);

    // 1. Create FreeRTOS Mutex for Thread-Safe I2C Hardware Bus Access
    i2cMutex = xSemaphoreCreateMutex();
    joystick::init();

    // 2. I2C Bus & OLED Display Initialization
    Wire.begin();
    Wire.setClock(100000); // Standard 100kHz for reliable boot initialization
    Wire.setTimeOut(100);

    if (display.begin(SSD1306_SWITCHCAPVCC, OLED_I2C_ADDRESS)) {
        oledReady = true;
        drawSplashScreen();
    } else {
        oledReady = false;
        Serial.println(F("[WARN] SSD1306 OLED not found at 0x3C"));
    }

    // 3. Hardware Subsystems
    initBuzzer();
    initAntenna();
    initBatterySensor();
    initKinematicsSites();
    initMPU6050();
    initStabilization();

    // 4. PCA9685 16-Channel PWM Servo Driver
    if (probeI2C(PCA9685_I2C_ADDRESS) && i2cMutex &&
        xSemaphoreTake(i2cMutex, pdMS_TO_TICKS(100)) == pdTRUE) {
        pcaReady=pwm.begin();
        if (pcaReady) {
            pwm.setOscillatorFrequency(27000000);
            pwm.setPWMFreq(SERVO_FREQ);
        }
        xSemaphoreGive(i2cMutex);
    }
    if (pcaReady) {
        currentMode = "RELEASED";
        Serial.println(F("[OK] PCA9685 Driver initialized (0x40)"));
        delay(150);
        setMasterPower(false);
        stopRequested = false;
    } else {
        pcaReady = false;
        currentMode = "PCA OFFLINE";
        Serial.println(F("[FAIL] PCA9685 NOT found (0x40)!"));
        playErrorChime();
    }

    // Switch I2C Bus to 400kHz Fast Mode for high-speed operation
    Wire.setClock(400000);

    playBootChime();

    // Preferences: Wi-Fi Credentials
    preferences.begin("ark_wifi", false);
    staSsid = preferences.getString("ssid", WIFI_STA_SSID);
    staPass = preferences.getString("pass", WIFI_STA_PASS);
    preferences.end();

    delay(100);
    Serial.println(F("\n=========================================="));
    Serial.println(F("      ARK-BOT CYBER MOTION COMMANDER      "));
    Serial.printf ("             Version %s (ESP32-C6)        \n", ROBOT_VERSION);
    Serial.println(F("=========================================="));

    // Wi-Fi Setup
    WiFi.mode(WIFI_AP_STA);
    runtimeApKey = WIFI_AP_PASS;
    if (!runtimeApKey.length()) {
        char key[25];
        snprintf(key,sizeof(key),"%08lx%08lx%08lx",(unsigned long)esp_random(),
                 (unsigned long)esp_random(),(unsigned long)esp_random());
        runtimeApKey=key;
        Serial.println(F("Use ap-key on USB serial to display the temporary AP key."));
    }
    if (runtimeApKey.length()>=8 && runtimeApKey.length()<=63)
        WiFi.softAP(WIFI_AP_SSID, runtimeApKey.c_str(), WIFI_AP_CHANNEL, 0, WIFI_MAX_CONN);
    else WiFi.mode(WIFI_STA);
    if (staSsid.length()) WiFi.begin(staSsid.c_str(), staPass.c_str());

    unsigned long startAttempt = millis();
    while (staSsid.length() && WiFi.status() != WL_CONNECTED && millis() - startAttempt < 4000) {
        delay(250);
        Serial.print(F("."));
    }
    Serial.println();

    if (WiFi.status() == WL_CONNECTED) {
        wifiStaConnected = true;
        activeIp = WiFi.localIP().toString();
        Serial.printf("[OK] Connected to %s! IP: %s\n", staSsid.c_str(), activeIp.c_str());
    } else {
        wifiStaConnected = false;
        activeIp = WiFi.softAPIP().toString();
        Serial.println(F("[WARN] Home Wi-Fi offline. Using SoftAP mode."));
    }

    if (MDNS.begin(MDNS_HOSTNAME)) {
        MDNS.addService("http", "tcp", 80);
        Serial.printf("[OK] mDNS: http://%s.local\n", MDNS_HOSTNAME);
    }

    // Web Routes
    server.on("/", HTTP_GET, handleCommander);
    server.on("/drive",HTTP_GET,[]{server.send_P(200,"text/html",DRIVE_PAGE);});
    server.on("/api/drive",HTTP_GET,[]{server.send(200,"application/json",joystick::status());});
    server.on("/api/drive",HTTP_POST,joystick::http);
    server.on("/calib", HTTP_GET, handleCalib);
    server.on("/gyro", HTTP_GET, handleGyro);
    server.on("/setup", HTTP_GET, handleSetup);
    server.on("/api/status", HTTP_GET, handleStatus);
    server.on("/api/action", HTTP_POST, handleAction);
    server.on("/update", HTTP_GET, handleUpdatePage);
    server.on("/update", HTTP_POST, handleUpdateDone, handleUpdateUpload);
    server.on("/api/wifi/scan", HTTP_GET, handleWifiScan);
    server.on("/api/wifi/status", HTTP_GET, handleWifiStatus);
    server.on("/api/wifi/save", HTTP_POST, handleWifiSave);
    server.on("/api/wifi/reconnect", HTTP_POST, handleWifiReconnect);
    server.on("/api/wifi/reset", HTTP_POST, handleWifiReset);
    server.on("/api/reboot", HTTP_POST, handleReboot);
    server.on("/api/antenna", HTTP_POST, handleSetAntenna);
    server.on("/api/battery/multiplier", HTTP_POST, handleSetBatteryMultiplier);
    server.on("/api/set_bat_mult", HTTP_POST, handleSetBatteryMultiplier);
    server.on("/api/imu/calibrate", HTTP_POST, handleCalibrateImu);
    server.on("/api/calibrate_imu", HTTP_POST, handleCalibrateImu);
    server.on("/api/imu/stabilize", HTTP_POST, handleStabilize);
    server.on("/api/stabilize", HTTP_POST, handleStabilize);
    server.on("/api/servo", HTTP_POST, handleSetServo);
    server.on("/api/power", HTTP_POST, handlePower);
    server.on("/api/init", HTTP_POST, handleInit);
    server.on("/api/beep", HTTP_POST, handleBeep);
    server.begin();
    Serial.println(F("[OK] Web Server started on port 80"));

    // Create FreeRTOS Tasks
    actionQueue = xQueueCreate(8, sizeof(ActionRequest));
    
    xTaskCreatePinnedToCore(
        kinematicsTask,
        "KinematicsTask",
        8192,
        NULL,
        2, // High priority
        &kinematicsTaskHandle,
        0
    );

    xTaskCreatePinnedToCore(
        actionTask,
        "ActionTask",
        4096,
        NULL,
        1, // Normal priority
        &actionTaskHandle,
        0
    );

    Serial.println(F("[OK] ARK-BOT System ready. Outputs released. Visit /drive for preview."));
}

void loop() {
    server.handleClient();

    // Non-blocking High-Speed Serial Command Parsing
    static String serialCmdBuf = "";
    while (Serial.available()) {
        char c = (char)Serial.read();
        if (c == '\n' || c == '\r') {
            if (serialCmdBuf.length() > 0) {
                parseSerialCommand(serialCmdBuf);
                serialCmdBuf = "";
            }
        } else {
            if (serialCmdBuf.length() < 256) {
                serialCmdBuf += c;
            }
        }
    }

    // High-Speed IMU Complementary Filter Sampling (50Hz / 20ms)
    static unsigned long lastImuSample = 0;
    if (millis() - lastImuSample >= 20) {
        lastImuSample = millis();
        sampleMPU6050();
    }

    // Wi-Fi State monitor (throttled to 1s to prevent TCP/IP driver stalls)
    static unsigned long lastWifiCheck = 0;
    if (millis() - lastWifiCheck >= 1000) {
        lastWifiCheck = millis();
        bool isConnected = (WiFi.status() == WL_CONNECTED);
        if (isConnected != wifiStaConnected) {
            wifiStaConnected = isConnected;
            activeIp = isConnected ? WiFi.localIP().toString() : WiFi.softAPIP().toString();
        }
    }

    // Periodic Battery ADC Sample (5Hz / 200ms)
    static unsigned long lastBatSample = 0;
    if (millis() - lastBatSample >= 200) {
        lastBatSample = millis();
        sampleBatteryVoltage();
    }

    // Bound serial telemetry to fit the larger JSON frames at 115200 baud
    static unsigned long lastSerialTelem = 0;
    if (serialTelemetryStream && (millis() - lastSerialTelem >= (joystick::busy()?150:100))) {
        lastSerialTelem = millis();
        sendSerialTelemetryJson();
    }

    static unsigned long lastOled = 0;
    static bool blink = false;
    static int cycle = 0;

    if (millis() - lastOled >= 500) {
        lastOled = millis();
        blink = !blink;
        cycle = (cycle + 1) % 12;
        drawMainDashboard(blink, cycle / 3);
    }
}
