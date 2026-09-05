#!/usr/bin/env python3
"""
ARK-BOT Companion GUI - Gyro & Horizon Stabilization PID Studio
Provides ergonomic 2-column slider tuning for closed-loop horizon stabilization gains,
4-leg bilateral delta-Z response meters, Tare Zero IMU, and presets.
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QSlider, QGroupBox, QProgressBar, QFrame, QScrollArea
)
from PySide6.QtCore import Qt, Signal, QTimer


class GyroPanel(QWidget):
    """
    Dedicated studio for tuning closed-loop Gyro & Horizon PID stabilization.
    """
    pid_changed = Signal(dict)           # Dictionary with gain updates
    calibrate_requested = Signal()       # Zero IMU Tare
    stabilize_toggled = Signal(bool)     # Balance enable/disable

    def __init__(self, parent=None):
        super().__init__(parent)
        self._updating = False
        self._stab_enabled = True
        self.slider_timer = QTimer(self)
        self.slider_timer.setSingleShot(True)
        self.slider_timer.setInterval(70)
        self.slider_timer.timeout.connect(self._emit_pid_change)

        self.init_ui()

    def init_ui(self):
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(6, 6, 6, 6)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(12)

        # ============================================================
        # 1. 4-LEG BILATERAL DYNAMIC RESPONSE METERS
        # ============================================================
        legs_group = QGroupBox("📐 4-LEG REAL-TIME STABILIZATION OFFSETS (ΔZ mm)")
        legs_layout = QGridLayout(legs_group)
        legs_layout.setSpacing(10)

        self.leg_bars = []
        self.leg_labels = []
        leg_configs = [
            ("FL (Front-Left)", 0, 0),
            ("FR (Front-Right)", 0, 1),
            ("RL (Rear-Left)", 1, 0),
            ("RR (Rear-Right)", 1, 1),
        ]
        # Map leg order: [FR=0, RR=1, FL=2, RL=3]
        self.leg_idx_map = [1, 3, 0, 2]

        for i, (name, r, c) in enumerate(leg_configs):
            card = QFrame()
            card.setStyleSheet("background-color: #070a12; border: 1px solid #1e293b; border-radius: 6px; padding: 4px;")
            card_lay = QVBoxLayout(card)
            card_lay.setContentsMargins(6, 4, 6, 4)
            card_lay.setSpacing(4)

            top_row = QHBoxLayout()
            lbl_name = QLabel(name)
            lbl_name.setStyleSheet("font-weight: bold; font-size: 11px; color: #94a3b8;")
            lbl_val = QLabel("0.0 mm")
            lbl_val.setStyleSheet("font-weight: 800; font-size: 12px; color: #00f0ff;")
            lbl_val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            top_row.addWidget(lbl_name)
            top_row.addWidget(lbl_val)
            card_lay.addLayout(top_row)

            bar = QProgressBar()
            bar.setRange(-35, 35)
            bar.setValue(0)
            bar.setTextVisible(False)
            bar.setFixedHeight(8)
            bar.setStyleSheet("""
                QProgressBar {
                    background-color: #1e293b;
                    border: none;
                    border-radius: 4px;
                }
                QProgressBar::chunk {
                    background-color: #00f0ff;
                    border-radius: 4px;
                }
            """)
            card_lay.addWidget(bar)
            legs_layout.addWidget(card, r, c)

            self.leg_labels.append(lbl_val)
            self.leg_bars.append(bar)

        layout.addWidget(legs_group)

        # ============================================================
        # 2. 2-COLUMN PID GAIN & NOISE FILTER CONTROLS
        # ============================================================
        pid_group = QGroupBox("🎛️ DYNAMIC PID GAINS & NOISE FILTERS")
        pid_main_layout = QVBoxLayout(pid_group)
        pid_main_layout.setSpacing(10)

        # Quick Presets Bar
        preset_row = QHBoxLayout()
        lbl_p = QLabel("PRESETS:")
        lbl_p.setStyleSheet("color: #38bdf8; font-size: 11px; font-weight: 800;")
        preset_row.addWidget(lbl_p)

        btn_dyn = QPushButton("⚡ Dynamic")
        btn_dyn.setFixedHeight(26)
        btn_dyn.clicked.connect(lambda: self.apply_preset("dynamic"))

        btn_bal = QPushButton("⚖️ Balanced")
        btn_bal.setFixedHeight(26)
        btn_bal.clicked.connect(lambda: self.apply_preset("balanced"))

        btn_smo = QPushButton("🌿 Smooth")
        btn_smo.setFixedHeight(26)
        btn_smo.clicked.connect(lambda: self.apply_preset("smooth"))

        for b in [btn_dyn, btn_bal, btn_smo]:
            b.setStyleSheet("background-color: #1e293b; border: 1px solid #334155; padding: 2px 10px; border-radius: 4px; font-weight: bold; font-size: 11px;")
            preset_row.addWidget(b)

        preset_row.addStretch()

        self.btn_toggle_stab = QPushButton("⚖️ Balance: ON")
        self.btn_toggle_stab.setFixedHeight(26)
        self.btn_toggle_stab.setStyleSheet("background-color: #0284c7; color: white; font-weight: bold; padding: 2px 10px; border-radius: 4px; font-size: 11px;")
        self.btn_toggle_stab.clicked.connect(self._toggle_balance)

        self.btn_zero = QPushButton("🎯 Zero IMU")
        self.btn_zero.setFixedHeight(26)
        self.btn_zero.setStyleSheet("background-color: #334155; color: #f1f5f9; font-weight: bold; padding: 2px 10px; border-radius: 4px; font-size: 11px;")
        self.btn_zero.clicked.connect(lambda: self.calibrate_requested.emit())

        preset_row.addWidget(self.btn_toggle_stab)
        preset_row.addWidget(self.btn_zero)
        pid_main_layout.addLayout(preset_row)

        # 2-Column Slider Grid
        columns_grid = QGridLayout()
        columns_grid.setSpacing(12)

        # Col 0: Proportional & Rate Gains
        self.slider_kp_p, self.val_kp_p = self._create_slider("Kp Pitch (Front-to-Back)", 0, 400, 130, 100.0, "mm/°")
        self.slider_kp_r, self.val_kp_r = self._create_slider("Kp Roll (Side-to-Side)", 0, 400, 160, 100.0, "mm/°")
        self.slider_kd, self.val_kd = self._create_slider("Kd Gyro Rate Damping", 0, 150, 35, 1000.0, "")

        columns_grid.addWidget(self.slider_kp_p[0], 0, 0)
        columns_grid.addWidget(self.slider_kp_r[0], 1, 0)
        columns_grid.addWidget(self.slider_kd[0], 2, 0)

        # Col 1: Filters & Limits
        self.slider_max_dz, self.val_max_dz = self._create_slider("Max Compensation Limit (ΔZ)", 5, 100, 80, 1.0, "mm")
        self.slider_db, self.val_db = self._create_slider("Deadband Vibration Filter", 0, 150, 25, 100.0, "°")
        self.slider_alpha, self.val_alpha = self._create_slider("EMA Smoothing Alpha (α)", 5, 60, 28, 100.0, "")

        columns_grid.addWidget(self.slider_max_dz[0], 0, 1)
        columns_grid.addWidget(self.slider_db[0], 1, 1)
        columns_grid.addWidget(self.slider_alpha[0], 2, 1)

        pid_main_layout.addLayout(columns_grid)

        # Save & Reset Action Buttons
        act_layout = QHBoxLayout()
        self.btn_save = QPushButton("💾 Save Gains to Flash (NVS)")
        self.btn_save.setFixedHeight(32)
        self.btn_save.setStyleSheet("background-color: #0284c7; color: white; font-weight: bold; border-radius: 6px;")
        self.btn_save.clicked.connect(self._save_to_nvs)

        self.btn_reset = QPushButton("🔄 Reset Defaults")
        self.btn_reset.setFixedHeight(32)
        self.btn_reset.setStyleSheet("background-color: #1e293b; color: #94a3b8; font-weight: bold; border-radius: 6px; border: 1px solid #334155;")
        self.btn_reset.clicked.connect(self._reset_defaults)

        act_layout.addWidget(self.btn_save)
        act_layout.addWidget(self.btn_reset)
        pid_main_layout.addLayout(act_layout)

        layout.addWidget(pid_group)
        layout.addStretch()

        scroll.setWidget(container)
        root_layout.addWidget(scroll)

    def _create_slider(self, label_text, min_val, max_val, default_val, scale, unit):
        wrap = QWidget()
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)

        top = QHBoxLayout()
        lbl = QLabel(label_text)
        lbl.setStyleSheet("font-weight: 600; font-size: 11px; color: #e2e8f0;")
        val_lbl = QLabel(f"{default_val / scale:.2f} {unit}".strip())
        val_lbl.setStyleSheet("font-weight: 800; font-size: 12px; color: #00f0ff; min-width: 50px;")
        val_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        top.addWidget(lbl)
        top.addWidget(val_lbl)

        slider = QSlider(Qt.Horizontal)
        slider.setRange(min_val, max_val)
        slider.setValue(default_val)
        slider.valueChanged.connect(lambda v: self._on_slider_move(v, val_lbl, scale, unit))

        lay.addLayout(top)
        lay.addWidget(slider)

        return (wrap, slider), val_lbl

    def _on_slider_move(self, val, val_lbl, scale, unit):
        real_val = val / scale
        fmt = f"{real_val:.3f}" if scale == 1000.0 else (f"{real_val:.1f}" if scale == 1.0 else f"{real_val:.2f}")
        val_lbl.setText(f"{fmt} {unit}".strip())
        if not self._updating:
            self.slider_timer.start()

    def _emit_pid_change(self, save=False, reset=False):
        kp_p = self.slider_kp_p[1].value() / 100.0
        kp_r = self.slider_kp_r[1].value() / 100.0
        kd = self.slider_kd[1].value() / 1000.0
        max_dz = self.slider_max_dz[1].value() / 1.0
        db = self.slider_db[1].value() / 100.0
        alpha = self.slider_alpha[1].value() / 100.0

        self.pid_changed.emit({
            "kp_p": kp_p,
            "kp_r": kp_r,
            "kd": kd,
            "max_dz": max_dz,
            "deadband": db,
            "alpha": alpha,
            "save": save,
            "reset": reset,
            "enabled": self._stab_enabled
        })

    def _toggle_balance(self):
        self._stab_enabled = not self._stab_enabled
        self.btn_toggle_stab.setText("⚖️ Balance: ON" if self._stab_enabled else "⚖️ Balance: OFF")
        self.btn_toggle_stab.setStyleSheet(
            "background-color: #0284c7; color: white; font-weight: bold; padding: 2px 10px; border-radius: 4px; font-size: 11px;"
            if self._stab_enabled else
            "background-color: #334155; color: #94a3b8; font-weight: bold; padding: 2px 10px; border-radius: 4px; font-size: 11px;"
        )
        self.stabilize_toggled.emit(self._stab_enabled)

    def _save_to_nvs(self):
        self._emit_pid_change(save=True)

    def _reset_defaults(self):
        self.apply_preset("balanced")
        self._emit_pid_change(save=True, reset=True)

    def apply_preset(self, ptype):
        self._updating = True
        if ptype == "dynamic":
            self.slider_kp_p[1].setValue(200)
            self.slider_kp_r[1].setValue(220)
            self.slider_kd[1].setValue(50)
            self.slider_max_dz[1].setValue(80)
            self.slider_db[1].setValue(15)
            self.slider_alpha[1].setValue(40)
        elif ptype == "balanced":
            self.slider_kp_p[1].setValue(130)
            self.slider_kp_r[1].setValue(160)
            self.slider_kd[1].setValue(35)
            self.slider_max_dz[1].setValue(80)
            self.slider_db[1].setValue(25)
            self.slider_alpha[1].setValue(28)
        elif ptype == "smooth":
            self.slider_kp_p[1].setValue(80)
            self.slider_kp_r[1].setValue(100)
            self.slider_kd[1].setValue(20)
            self.slider_max_dz[1].setValue(50)
            self.slider_db[1].setValue(40)
            self.slider_alpha[1].setValue(15)
        self._updating = False
        self._emit_pid_change()

    def update_telemetry(self, tele):
        if not isinstance(tele, dict):
            return

        stab = tele.get("stabilize", {})
        if stab:
            dz = stab.get("dz", [0, 0, 0, 0])
            # Leg order: 0:FR, 1:RR, 2:FL, 3:RL
            # Display order in grid: FL=0, FR=1, RL=2, RR=3
            display_map = [2, 0, 3, 1]
            for grid_idx, raw_idx in enumerate(display_map):
                if raw_idx < len(dz):
                    val = float(dz[raw_idx])
                    self.leg_labels[grid_idx].setText(f"{'+' if val >= 0 else ''}{val:.1f} mm")
                    self.leg_bars[grid_idx].setValue(int(val))

