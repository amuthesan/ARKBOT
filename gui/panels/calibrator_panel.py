#!/usr/bin/env python3
"""
ARK-BOT Companion GUI - Servo Calibrator Panel
Provides precise joint angle sliders (0-180°), channel mapping indicators,
power toggles, and neutral calibration triggers.
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QSlider, QGroupBox, QTabWidget, QScrollArea, QFrame
)
from PySide6.QtCore import Qt, Signal

# Channel mappings: SERVO_CHANNELS[4][3]
CH_CONFIG = [
    {"leg": "Front-Right (FR)", "joints": [("Coxa (Hip)", "CH 4"), ("Femur (Thigh)", "CH 2"), ("Tibia (Knee)", "CH 3")]},
    {"leg": "Rear-Right (RR)", "joints": [("Coxa (Hip)", "CH 7"), ("Femur (Thigh)", "CH 5"), ("Tibia (Knee)", "CH 6")]},
    {"leg": "Front-Left (FL)", "joints": [("Coxa (Hip)", "CH 10"), ("Femur (Thigh)", "CH 8"), ("Tibia (Knee)", "CH 9")]},
    {"leg": "Rear-Left (RL)", "joints": [("Coxa (Hip)", "CH 13"), ("Femur (Thigh)", "CH 11"), ("Tibia (Knee)", "CH 12")]},
]

LEG_COLORS = ["#00f0ff", "#a855f7", "#10b981", "#f59e0b"]


class CalibratorPanel(QWidget):
    """
    Control panel for low-level individual servo angle trimming and calibration.
    """
    servo_changed = Signal(int, int, int)  # (leg, joint, angle)
    power_toggled = Signal(bool)          # (state)
    init_requested = Signal(str)          # (target)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._updating_from_telemetry = False
        self.sliders = [[None for _ in range(3)] for _ in range(4)]
        self.labels = [[None for _ in range(3)] for _ in range(4)]
        self.master_power_state = True
        self.init_ui()

    def init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(4, 4, 4, 4)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        container = QWidget()
        main_layout = QVBoxLayout(container)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(10)

        # 1. Calibration Toolbar
        tool_group = QGroupBox("CALIBRATION & SERVO BUS POWER")
        tool_layout = QHBoxLayout(tool_group)
        tool_layout.setSpacing(8)

        self.btn_center_all = QPushButton("🎯 CENTER ALL (90°)")
        self.btn_center_all.setStyleSheet(
            "background-color: #3b0764; border: 1px solid #a855f7; color: #f3e8ff; font-weight: bold; padding: 7px 12px; border-radius: 6px;"
        )
        self.btn_center_all.clicked.connect(lambda: self.init_requested.emit("all"))

        self.btn_wave_test = QPushButton("🌊 WAVE TEST")
        self.btn_wave_test.setStyleSheet(
            "background-color: #0f172a; border: 1px solid #0284c7; color: #38bdf8; font-weight: bold; padding: 7px 12px; border-radius: 6px;"
        )
        self.btn_wave_test.clicked.connect(lambda: self.init_requested.emit("wave"))

        self.btn_pwr = QPushButton("⚡ POWER: ON")
        self.btn_pwr.setObjectName("btn_pwr_on")
        self.btn_pwr.setStyleSheet(
            "background-color: #064e3b; border: 1px solid #10b981; color: #6ee7b7; font-weight: bold; padding: 7px 12px; border-radius: 6px;"
        )
        self.btn_pwr.clicked.connect(self._toggle_master_power)

        tool_layout.addWidget(self.btn_center_all)
        tool_layout.addWidget(self.btn_wave_test)
        tool_layout.addWidget(self.btn_pwr)
        main_layout.addWidget(tool_group)

        # 2. Leg Sub-Tabs
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane {
                border: 1px solid #1e293b;
                background-color: #0b1120;
                border-radius: 8px;
                padding: 4px;
            }
            QTabBar::tab {
                background-color: #080c14;
                color: #94a3b8;
                border: 1px solid #1e293b;
                border-bottom: none;
                padding: 6px 14px;
                margin-right: 3px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                font-weight: 600;
                font-size: 12px;
            }
            QTabBar::tab:selected {
                background-color: #0f172a;
                color: #00f0ff;
                border-top: 2px solid #00f0ff;
            }
        """)

        for leg_idx, leg_data in enumerate(CH_CONFIG):
            leg_widget = QWidget()
            leg_layout = QVBoxLayout(leg_widget)
            leg_layout.setContentsMargins(8, 8, 8, 8)
            leg_layout.setSpacing(8)

            for joint_idx, (joint_name, ch_label) in enumerate(leg_data["joints"]):
                card = QFrame()
                card.setStyleSheet(
                    "background-color: #0f172a; border: 1px solid #1e293b; border-radius: 8px; padding: 4px;"
                )
                card_layout = QVBoxLayout(card)
                card_layout.setContentsMargins(8, 6, 8, 6)
                card_layout.setSpacing(4)

                # Header Row: Joint Name + Channel Badge + Value Readout
                hdr_row = QHBoxLayout()
                lbl_name = QLabel(f"<b>{joint_name}</b>")
                lbl_name.setStyleSheet("color: #f8fafc; font-size: 12px;")

                lbl_ch = QLabel(ch_label)
                lbl_ch.setStyleSheet(
                    f"background-color: #1e293b; color: {LEG_COLORS[leg_idx]}; padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: bold;"
                )

                lbl_val = QLabel("90°")
                lbl_val.setFixedWidth(50)
                lbl_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                lbl_val.setStyleSheet("font-weight: 800; color: #00f0ff; font-size: 14px; font-family: Menlo, 'Courier New', monospace;")

                hdr_row.addWidget(lbl_name)
                hdr_row.addWidget(lbl_ch)
                hdr_row.addStretch()
                hdr_row.addWidget(lbl_val)
                card_layout.addLayout(hdr_row)

                # Slider & Preset Buttons Row
                ctrl_row = QHBoxLayout()
                ctrl_row.setSpacing(6)

                slider = QSlider(Qt.Horizontal)
                slider.setRange(0, 180)
                slider.setValue(90)
                slider.setTickPosition(QSlider.TicksBelow)
                slider.setTickInterval(30)

                def make_handler(l, j, s, lv):
                    def handler(val):
                        lv.setText(f"{val}°")
                        if not self._updating_from_telemetry:
                            self.servo_changed.emit(l, j, val)
                    return handler

                slider.valueChanged.connect(make_handler(leg_idx, joint_idx, slider, lbl_val))

                btn_0 = QPushButton("0°")
                btn_0.setFixedSize(36, 26)
                btn_0.setStyleSheet("padding: 2px; font-size: 11px;")
                btn_0.clicked.connect(lambda checked, s=slider: s.setValue(0))

                btn_90 = QPushButton("90°")
                btn_90.setFixedSize(38, 26)
                btn_90.setStyleSheet("padding: 2px; font-size: 11px; font-weight: bold; border-color: #00f0ff; color: #00f0ff;")
                btn_90.clicked.connect(lambda checked, s=slider: s.setValue(90))

                btn_180 = QPushButton("180°")
                btn_180.setFixedSize(42, 26)
                btn_180.setStyleSheet("padding: 2px; font-size: 11px;")
                btn_180.clicked.connect(lambda checked, s=slider: s.setValue(180))

                ctrl_row.addWidget(slider, 1)
                ctrl_row.addWidget(btn_0)
                ctrl_row.addWidget(btn_90)
                ctrl_row.addWidget(btn_180)
                card_layout.addLayout(ctrl_row)

                leg_layout.addWidget(card)

                self.sliders[leg_idx][joint_idx] = slider
                self.labels[leg_idx][joint_idx] = lbl_val

            leg_layout.addStretch()
            self.tabs.addTab(leg_widget, leg_data["leg"])

        main_layout.addWidget(self.tabs)
        main_layout.addStretch()

        scroll.setWidget(container)
        root_layout.addWidget(scroll)

    def _toggle_master_power(self):
        self.master_power_state = not self.master_power_state
        if self.master_power_state:
            self.btn_pwr.setText("⚡ POWER: ON")
            self.btn_pwr.setStyleSheet(
                "background-color: #064e3b; border: 1px solid #10b981; color: #6ee7b7; font-weight: bold; padding: 7px 12px; border-radius: 6px;"
            )
        else:
            self.btn_pwr.setText("🔌 POWER: OFF")
            self.btn_pwr.setStyleSheet(
                "background-color: #450a0a; border: 1px solid #ef4444; color: #fca5a5; font-weight: bold; padding: 7px 12px; border-radius: 6px;"
            )
        self.power_toggled.emit(self.master_power_state)

    def update_telemetry(self, telem):
        if not telem or "angles" not in telem:
            return

        angles = telem["angles"]
        if isinstance(angles, list) and len(angles) == 4:
            self._updating_from_telemetry = True
            for l in range(4):
                if isinstance(angles[l], list) and len(angles[l]) == 3:
                    for j in range(3):
                        slider = self.sliders[l][j]
                        lbl = self.labels[l][j]
                        if slider and lbl and not slider.isSliderDown():
                            val = int(angles[l][j])
                            if slider.value() != val:
                                slider.blockSignals(True)
                                slider.setValue(val)
                                lbl.setText(f"{val}°")
                                slider.blockSignals(False)
            self._updating_from_telemetry = False

