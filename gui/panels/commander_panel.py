#!/usr/bin/env python3
"""
ARK-BOT Companion GUI - Locomotion Commander Panel
Provides ergonomic quadruped action triggers (gait locomotion, 180° turns, postures, ballistic jumps, gestures).
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QSlider, QSpinBox, QGroupBox, QFrame, QScrollArea
)
from PySide6.QtCore import Qt, Signal


class CommanderPanel(QWidget):
    """
    Control panel for high-level robot locomotion, stance, gestures, and maneuvers.
    """
    action_requested = Signal(str, int, float)  # (action_name, steps, speed)
    height_requested = Signal(str)              # (height_profile: "low" | "normal" | "high")

    def __init__(self, telemetry_client=None, parent=None):
        super().__init__(parent)
        self.telemetry_client = telemetry_client
        self.current_walk_height = "normal"
        self.init_ui()

    def init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(6, 6, 6, 6)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        container = QWidget()
        main_layout = QVBoxLayout(container)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(12)

        # ============================================================
        # 1. LOCOMOTION & GAIT COMMANDER CARD
        # ============================================================
        loco_group = QGroupBox("🎮 LOCOMOTION & GAIT DYNAMICS")
        loco_layout = QVBoxLayout(loco_group)
        loco_layout.setSpacing(10)

        # Walking Height Segmented Selector
        height_row = QHBoxLayout()
        height_row.setSpacing(6)
        lbl_hgt = QLabel("STANCE:")
        lbl_hgt.setStyleSheet("color: #38bdf8; font-size: 11px; font-weight: 800; letter-spacing: 0.5px;")
        height_row.addWidget(lbl_hgt)

        self.btn_hgt_low = QPushButton("🔻 Low (-80mm)")
        self.btn_hgt_normal = QPushButton("🚶 Normal (-100mm)")
        self.btn_hgt_high = QPushButton("🔺 High (-125mm)")
        self.btn_hgt_max = QPushButton("🚀 155mm (Max)")

        for btn in [self.btn_hgt_low, self.btn_hgt_normal, self.btn_hgt_high, self.btn_hgt_max]:
            btn.setFixedHeight(28)
            btn.setCursor(Qt.PointingHandCursor)

        self.btn_hgt_low.clicked.connect(lambda: self._set_walk_height("low"))
        self.btn_hgt_normal.clicked.connect(lambda: self._set_walk_height("normal"))
        self.btn_hgt_high.clicked.connect(lambda: self._set_walk_height("high"))
        self.btn_hgt_max.clicked.connect(lambda: self._set_walk_height("max"))

        height_row.addWidget(self.btn_hgt_low)
        height_row.addWidget(self.btn_hgt_normal)
        height_row.addWidget(self.btn_hgt_high)
        height_row.addWidget(self.btn_hgt_max)
        loco_layout.addLayout(height_row)

        # Directional D-Pad Layout
        dpad_grid = QGridLayout()
        dpad_grid.setSpacing(6)

        self.btn_fwd = QPushButton("▲ FORWARD")
        self.btn_fwd.setObjectName("btn_fwd")
        self.btn_fwd.setFixedHeight(34)
        self.btn_fwd.clicked.connect(lambda: self._trigger_action("forward"))

        self.btn_left = QPushButton("◄ TURN LEFT")
        self.btn_left.setObjectName("btn_left")
        self.btn_left.setFixedHeight(34)
        self.btn_left.clicked.connect(lambda: self._trigger_action("turn_left"))

        self.btn_center = QPushButton("■ BRAKE")
        self.btn_center.setObjectName("btn_brake")
        self.btn_center.setFixedHeight(34)
        self.btn_center.setStyleSheet("background-color: #450a0a; border: 1px solid #ef4444; color: #fca5a5; font-weight: bold;")
        self.btn_center.clicked.connect(lambda: self._trigger_action("stop"))

        self.btn_right = QPushButton("TURN RIGHT ►")
        self.btn_right.setObjectName("btn_right")
        self.btn_right.setFixedHeight(34)
        self.btn_right.clicked.connect(lambda: self._trigger_action("turn_right"))

        self.btn_back = QPushButton("▼ BACKWARD")
        self.btn_back.setObjectName("btn_back")
        self.btn_back.setFixedHeight(34)
        self.btn_back.clicked.connect(lambda: self._trigger_action("backward"))

        dpad_grid.addWidget(self.btn_fwd, 0, 1)
        dpad_grid.addWidget(self.btn_left, 1, 0)
        dpad_grid.addWidget(self.btn_center, 1, 1)
        dpad_grid.addWidget(self.btn_right, 1, 2)
        dpad_grid.addWidget(self.btn_back, 2, 1)
        loco_layout.addLayout(dpad_grid)

        # Inline Gait Speed & Step Stepper
        tuning_row = QHBoxLayout()
        tuning_row.setSpacing(10)

        step_lbl = QLabel("Steps:")
        step_lbl.setStyleSheet("font-weight: bold; font-size: 11px; color: #94a3b8;")
        self.step_spin = QSpinBox()
        self.step_spin.setRange(1, 25)
        self.step_spin.setValue(1)
        self.step_spin.setFixedWidth(55)

        speed_lbl = QLabel("Speed:")
        speed_lbl.setStyleSheet("font-weight: bold; font-size: 11px; color: #94a3b8;")
        self.speed_slider = QSlider(Qt.Horizontal)
        self.speed_slider.setRange(5, 20)
        self.speed_slider.setValue(10)
        self.speed_val_lbl = QLabel("1.0x")
        self.speed_val_lbl.setStyleSheet("color: #00f0ff; font-weight: 800; font-size: 11px; min-width: 32px;")

        self.speed_slider.valueChanged.connect(
            lambda v: self.speed_val_lbl.setText(f"{v/10.0:.1f}x")
        )

        tuning_row.addWidget(step_lbl)
        tuning_row.addWidget(self.step_spin)
        tuning_row.addWidget(speed_lbl)
        tuning_row.addWidget(self.speed_slider)
        tuning_row.addWidget(self.speed_val_lbl)
        loco_layout.addLayout(tuning_row)

        main_layout.addWidget(loco_group)

        # ============================================================
        # 2. TACTICAL MANEUVER & ACTION DECK (2-COLUMN BALANCED GRID)
        # ============================================================
        deck_group = QGroupBox("⚡ TACTICAL MANEUVERS & TELEOPERATION")
        deck_layout = QGridLayout(deck_group)
        deck_layout.setSpacing(8)

        # --- Column 1: Core Stance & Reverse Turns ---
        self.btn_stand = QPushButton("🧍 STAND (-100mm)")
        self.btn_stand.setObjectName("btn_stand")
        self.btn_stand.setFixedHeight(32)
        self.btn_stand.clicked.connect(lambda: self._trigger_action("stand"))

        self.btn_stand_ease = QPushButton("🧘 STAND AT EASE")
        self.btn_stand_ease.setObjectName("btn_stand_ease")
        self.btn_stand_ease.setFixedHeight(32)
        self.btn_stand_ease.setStyleSheet("background-color: #3b0764; border: 1px solid #a855f7; color: #f3e8ff; font-weight: bold;")
        self.btn_stand_ease.clicked.connect(lambda: self._trigger_action("stand_ease"))

        self.btn_sit = QPushButton("🪑 SIT / REST (-56mm)")
        self.btn_sit.setObjectName("btn_sit")
        self.btn_sit.setFixedHeight(32)
        self.btn_sit.clicked.connect(lambda: self._trigger_action("sit"))

        self.btn_turn180_left = QPushButton("⟲ 180° TURN LEFT")
        self.btn_turn180_left.setFixedHeight(32)
        self.btn_turn180_left.setStyleSheet("background-color: #1e1b4b; border: 1px solid #818cf8; color: #c7d2fe; font-weight: bold;")
        self.btn_turn180_left.clicked.connect(lambda: self._trigger_action("turn_180_left", custom_steps=8))

        self.btn_turn180_right = QPushButton("⟳ 180° TURN RIGHT")
        self.btn_turn180_right.setFixedHeight(32)
        self.btn_turn180_right.setStyleSheet("background-color: #1e1b4b; border: 1px solid #818cf8; color: #c7d2fe; font-weight: bold;")
        self.btn_turn180_right.clicked.connect(lambda: self._trigger_action("turn_180_right", custom_steps=8))

        # Row placement - Column 0
        deck_layout.addWidget(self.btn_stand, 0, 0)
        deck_layout.addWidget(self.btn_stand_ease, 1, 0)
        deck_layout.addWidget(self.btn_sit, 2, 0)
        deck_layout.addWidget(self.btn_turn180_left, 3, 0)
        deck_layout.addWidget(self.btn_turn180_right, 4, 0)

        # --- Column 1: USB Joystick Teleoperation HUD & Gestures ---
        joy_frame = QFrame()
        joy_frame.setStyleSheet("background-color: #070a0f; border: 1px solid #1e293b; border-radius: 6px; padding: 4px;")
        joy_layout = QVBoxLayout(joy_frame)
        joy_layout.setContentsMargins(6, 4, 6, 4)
        joy_layout.setSpacing(4)

        self.lbl_joy_status = QLabel("🎮 USB Gamepad: Scanning...")
        self.lbl_joy_status.setStyleSheet("color: #00f0ff; font-size: 11px; font-weight: bold;")

        self.lbl_joy_drive = QLabel("Right Stick: ↕ IDLE (0.0x)")
        self.lbl_joy_drive.setStyleSheet("color: #94a3b8; font-size: 10px; font-family: monospace;")

        self.lbl_joy_yaw = QLabel("Left Stick:  ↔ YAW CENTER")
        self.lbl_joy_yaw.setStyleSheet("color: #94a3b8; font-size: 10px; font-family: monospace;")

        joy_layout.addWidget(self.lbl_joy_status)
        joy_layout.addWidget(self.lbl_joy_drive)
        joy_layout.addWidget(self.lbl_joy_yaw)

        gesture_row = QHBoxLayout()
        gesture_row.setSpacing(6)
        self.btn_shake = QPushButton("🤝 SHAKE")
        self.btn_shake.setFixedHeight(30)
        self.btn_shake.clicked.connect(lambda: self._trigger_action("hand_shake"))
        self.btn_wave = QPushButton("👋 WAVE")
        self.btn_wave.setFixedHeight(30)
        self.btn_wave.clicked.connect(lambda: self._trigger_action("hand_wave"))
        gesture_row.addWidget(self.btn_shake)
        gesture_row.addWidget(self.btn_wave)

        self.btn_stop = QPushButton("🛑 EMERGENCY STOP")
        self.btn_stop.setObjectName("btn_stop")
        self.btn_stop.setFixedHeight(32)
        self.btn_stop.clicked.connect(lambda: self._trigger_action("stop"))

        # Row placement - Column 1
        deck_layout.addWidget(joy_frame, 0, 1, 3, 1)
        deck_layout.addLayout(gesture_row, 3, 1)
        deck_layout.addWidget(self.btn_stop, 4, 1)

        main_layout.addWidget(deck_group)
        main_layout.addStretch()

        self._refresh_height_ui()

        scroll.setWidget(container)
        root_layout.addWidget(scroll)

    def update_joystick_hud(self, name: str, connected: bool, rx: float, ry: float, lx: float, ly: float):
        if not connected:
            self.lbl_joy_status.setText("🎮 USB Gamepad: Not Detected")
            self.lbl_joy_status.setStyleSheet("color: #64748b; font-size: 11px; font-weight: bold;")
            self.lbl_joy_drive.setText("Right Stick: ↕ Plug in controller")
            self.lbl_joy_yaw.setText("Left Stick:  ↔ For dual-stick control")
            return

        self.lbl_joy_status.setText(f"🎮 {name[:24]}")
        self.lbl_joy_status.setStyleSheet("color: #10b981; font-size: 11px; font-weight: bold;")

        # Right Stick (Drive & Speed)
        if abs(ry) >= 0.15:
            direction = "FWD" if ry < 0 else "BACK"
            speed = 0.6 + ((abs(ry) - 0.15) / 0.85) * 1.9
            self.lbl_joy_drive.setText(f"Right Stick: ↕ {direction} ({speed:.1f}x)")
            self.lbl_joy_drive.setStyleSheet("color: #00f0ff; font-size: 10px; font-weight: bold; font-family: monospace;")
        elif abs(rx) >= 0.15:
            direction = "LEFT" if rx < 0 else "RIGHT"
            speed = 0.6 + ((abs(rx) - 0.15) / 0.85) * 1.6
            self.lbl_joy_drive.setText(f"Right Stick: ↔ {direction} ({speed:.1f}x)")
            self.lbl_joy_drive.setStyleSheet("color: #00f0ff; font-size: 10px; font-weight: bold; font-family: monospace;")
        else:
            self.lbl_joy_drive.setText("Right Stick: ↕ IDLE (0.0x)")
            self.lbl_joy_drive.setStyleSheet("color: #94a3b8; font-size: 10px; font-family: monospace;")

        # Left Stick (Yaw Rotation)
        if abs(lx) >= 0.15:
            direction = "TURN L" if lx < 0 else "TURN R"
            rate = 0.8 + ((abs(lx) - 0.15) / 0.85) * 1.8
            self.lbl_joy_yaw.setText(f"Left Stick:  ↔ {direction} ({rate:.1f}x)")
            self.lbl_joy_yaw.setStyleSheet("color: #a855f7; font-size: 10px; font-weight: bold; font-family: monospace;")
        else:
            self.lbl_joy_yaw.setText("Left Stick:  ↔ YAW CENTER")
            self.lbl_joy_yaw.setStyleSheet("color: #94a3b8; font-size: 10px; font-family: monospace;")

    def _set_walk_height(self, height_profile):
        self.current_walk_height = height_profile
        self._refresh_height_ui()
        self.height_requested.emit(height_profile)
        self.action_requested.emit(f"set_height_{height_profile}", 1, 1.0)

    def update_walk_height(self, height_profile):
        if height_profile and height_profile != self.current_walk_height:
            self.current_walk_height = height_profile.lower()
            self._refresh_height_ui()

    def _refresh_height_ui(self):
        style_active = "background-color: #0284c7; border: 1px solid #00f0ff; color: #ffffff; font-weight: bold; border-radius: 6px;"
        style_inactive = "background-color: #1e293b; border: 1px solid #334155; color: #94a3b8; font-weight: 600; border-radius: 6px;"

        self.btn_hgt_low.setStyleSheet(style_active if self.current_walk_height == "low" else style_inactive)
        self.btn_hgt_normal.setStyleSheet(style_active if self.current_walk_height == "normal" else style_inactive)
        self.btn_hgt_high.setStyleSheet(style_active if self.current_walk_height == "high" else style_inactive)
        self.btn_hgt_max.setStyleSheet(style_active if (self.current_walk_height in ["max", "155", "155mm"]) else style_inactive)

    def _trigger_action(self, action_name, custom_steps=None):
        steps = custom_steps if custom_steps is not None else self.step_spin.value()
        speed = self.speed_slider.value() / 10.0
        self.action_requested.emit(action_name, steps, speed)

    def update_telemetry(self, data: dict):
        if not data:
            return
        if "walk_height" in data:
            self.update_walk_height(data["walk_height"])

