#!/usr/bin/env python3
"""
ARK-BOT Companion GUI - Telemetry Panel & Diagnostics
Displays real-time Cartesian kinematics coordinates, joint matrices,
hardware diagnostics, packet rate, and serial/network log console.
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QGroupBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QTextEdit, QPushButton, QScrollArea, QFrame
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

LEG_LABELS = ["Leg 0: FR", "Leg 1: RR", "Leg 2: FL", "Leg 3: RL"]
LEG_COLORS = ["#00f0ff", "#a855f7", "#10b981", "#f59e0b"]


class TelemetryPanel(QWidget):
    """
    Real-time telemetry and diagnostics view.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.packet_count = 0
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

        # 1. System Health & Status Metrics
        diag_group = QGroupBox("HARDWARE STATUS & TELEMETRY METRICS")
        diag_layout = QGridLayout(diag_group)
        diag_layout.setSpacing(8)

        card_style = "background-color: #0b1120; border: 1px solid #1e293b; border-radius: 6px; padding: 6px;"

        def create_metric_card(title, initial_val):
            card = QFrame()
            card.setStyleSheet(card_style)
            clayout = QVBoxLayout(card)
            clayout.setContentsMargins(6, 4, 6, 4)
            clayout.setSpacing(2)
            ltitle = QLabel(title)
            ltitle.setStyleSheet("color: #64748b; font-size: 10px; font-weight: bold; text-transform: uppercase;")
            lval = QLabel(initial_val)
            lval.setStyleSheet("color: #f8fafc; font-size: 12px; font-weight: bold;")
            clayout.addWidget(ltitle)
            clayout.addWidget(lval)
            return card, lval

        card_rob, self.lbl_robot = create_metric_card("Robot Identity", "ARK-BOT Quadruped")
        card_ver, self.lbl_ver = create_metric_card("Firmware Version", "--")
        card_pca, self.lbl_pca = create_metric_card("PCA9685 I2C Bus", "Checking...")
        card_mode, self.lbl_mode = create_metric_card("Kinematics Mode", "STAND")
        card_pkts, self.lbl_packets = create_metric_card("Telemetry Packets", "0")
        card_vbat, self.lbl_vbat = create_metric_card("Battery Bus (2S)", "-- V")
        card_imu, self.lbl_imu = create_metric_card("IMU (MPU-6050)", "Checking...")
        card_att, self.lbl_imu_att = create_metric_card("Attitude Readout", "P: 0.0° | R: 0.0°")

        diag_layout.addWidget(card_rob, 0, 0)
        diag_layout.addWidget(card_ver, 0, 1)
        diag_layout.addWidget(card_pca, 0, 2)
        diag_layout.addWidget(card_mode, 0, 3)

        diag_layout.addWidget(card_pkts, 1, 0)
        diag_layout.addWidget(card_vbat, 1, 1)
        diag_layout.addWidget(card_imu, 1, 2)
        diag_layout.addWidget(card_att, 1, 3)

        main_layout.addWidget(diag_group)

        # 2. Kinematics Coordinate & Angle Table
        table_group = QGroupBox("REAL-TIME KINEMATICS SITES & JOINT ANGLES")
        table_layout = QVBoxLayout(table_group)
        table_layout.setContentsMargins(8, 12, 8, 8)

        self.table = QTableWidget(4, 7)
        self.table.setHorizontalHeaderLabels([
            "Limb", "X (mm)", "Y (mm)", "Z (mm)",
            "Coxa (°)", "Femur (°)", "Tibia (°)"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setStyleSheet("""
            QTableWidget {
                background-color: #070a0f;
                border: 1px solid #1e293b;
                gridline-color: #1e293b;
                border-radius: 6px;
                color: #f8fafc;
                font-family: Menlo, 'Courier New', monospace;
                font-size: 11px;
            }
            QHeaderView::section {
                background-color: #0f172a;
                color: #38bdf8;
                padding: 5px;
                border: 1px solid #1e293b;
                font-weight: bold;
                font-size: 11px;
            }
        """)

        for row in range(4):
            item_limb = QTableWidgetItem(LEG_LABELS[row])
            item_limb.setForeground(QColor(LEG_COLORS[row]))
            self.table.setItem(row, 0, item_limb)
            for col in range(1, 7):
                item = QTableWidgetItem("0.0")
                item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, col, item)

        self.table.setFixedHeight(125)
        table_layout.addWidget(self.table)
        main_layout.addWidget(table_group)

        # 3. Communication Log Console
        log_group = QGroupBox("REAL-TIME LOG CONSOLE")
        log_layout = QVBoxLayout(log_group)
        log_layout.setContentsMargins(8, 12, 8, 8)

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.document().setMaximumBlockCount(150)
        self.log_text.setStyleSheet(
            "background-color: #070a0f; color: #38bdf8; font-family: 'SF Mono', Consolas, monospace; font-size: 11px; border: 1px solid #1e293b; border-radius: 6px; padding: 4px;"
        )
        self.log_text.setMinimumHeight(100)

        btn_row = QHBoxLayout()
        lbl_hint = QLabel("💡 Log captures real-time serial telemetry and RPC frames.")
        lbl_hint.setStyleSheet("color: #64748b; font-size: 11px;")
        btn_clear = QPushButton("🗑️ Clear Log")
        btn_clear.setFixedWidth(100)
        btn_clear.setStyleSheet("padding: 4px 8px; font-size: 11px;")
        btn_clear.clicked.connect(self.log_text.clear)

        btn_row.addWidget(lbl_hint)
        btn_row.addStretch()
        btn_row.addWidget(btn_clear)

        log_layout.addWidget(self.log_text)
        log_layout.addLayout(btn_row)
        main_layout.addWidget(log_group)
        main_layout.addStretch()

        scroll.setWidget(container)
        root_layout.addWidget(scroll)

    def append_log(self, level, message):
        color = "#94a3b8"
        if level == "ERROR":
            color = "#ef4444"
        elif level == "WARN":
            color = "#f59e0b"
        elif level == "TX":
            color = "#a855f7"
        elif level == "RX_MSG":
            color = "#10b981"
        elif level == "INFO":
            color = "#00f0ff"

        self.log_text.append(f'<span style="color:{color}">[{level}] {message}</span>')
        sb = self.log_text.verticalScrollBar()
        sb.setValue(sb.maximum())

    def update_telemetry(self, telem):
        if not telem:
            return

        self.packet_count += 1
        self.lbl_packets.setText(f"{self.packet_count} frames")

        if "version" in telem:
            self.lbl_ver.setText(f"v{telem['version']}")

        if "mode" in telem:
            self.lbl_mode.setText(f"{telem['mode']}")

        if "pca" in telem:
            ready = bool(telem["pca"])
            self.lbl_pca.setText("ONLINE" if ready else "OFFLINE")
            self.lbl_pca.setStyleSheet("color: #10b981; font-weight: bold;" if ready else "color: #ef4444; font-weight: bold;")

        if "vbat" in telem:
            try:
                vbat = float(telem["vbat"])
                self.lbl_vbat.setText(f"{vbat:.2f} V")
                if vbat < 6.8:
                    self.lbl_vbat.setStyleSheet("color: #ef4444; font-weight: bold;")
                elif vbat < 7.4:
                    self.lbl_vbat.setStyleSheet("color: #f59e0b; font-weight: bold;")
                else:
                    self.lbl_vbat.setStyleSheet("color: #10b981; font-weight: bold;")
            except (ValueError, TypeError):
                pass

        if "imu" in telem and isinstance(telem["imu"], dict):
            imu = telem["imu"]
            ready = bool(imu.get("ready", False))
            self.lbl_imu.setText("ONLINE" if ready else "OFFLINE")
            self.lbl_imu.setStyleSheet("color: #10b981; font-weight: bold;" if ready else "color: #ef4444; font-weight: bold;")
            pitch = float(imu.get("pitch", 0.0))
            roll = float(imu.get("roll", 0.0))
            self.lbl_imu_att.setText(f"P: {pitch:+.1f}° | R: {roll:+.1f}°")

        # Update Table Sites (cols 1, 2, 3)
        if "sites" in telem and isinstance(telem["sites"], list):
            for r in range(min(4, len(telem["sites"]))):
                site = telem["sites"][r]
                if isinstance(site, list) and len(site) == 3:
                    item_x = self.table.item(r, 1)
                    item_y = self.table.item(r, 2)
                    item_z = self.table.item(r, 3)
                    if item_x: item_x.setText(f"{site[0]:.1f}")
                    if item_y: item_y.setText(f"{site[1]:.1f}")
                    if item_z: item_z.setText(f"{site[2]:.1f}")

        # Update Table Angles (cols 4, 5, 6)
        if "angles" in telem and isinstance(telem["angles"], list):
            for r in range(min(4, len(telem["angles"]))):
                angles = telem["angles"][r]
                if isinstance(angles, list) and len(angles) == 3:
                    item_c = self.table.item(r, 4)
                    item_f = self.table.item(r, 5)
                    item_t = self.table.item(r, 6)
                    if item_c: item_c.setText(f"{int(angles[0])}°")
                    if item_f: item_f.setText(f"{int(angles[1])}°")
                    if item_t: item_t.setText(f"{int(angles[2])}°")

