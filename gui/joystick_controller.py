#!/usr/bin/env python3
"""
ARK-BOT Companion GUI - USB Joystick & Gamepad Controller
Reads real-time input from USB Gamepads / Joysticks via pygame.joystick.
Maps:
- Right Thumbstick: Forward/Backward locomotion and lateral steering with dynamic speed scaling (0.6x - 2.5x).
- Left Thumbstick: In-place Yaw rotation (turning left/right, 180° rotation) with dynamic rotation speed.
- Buttons: Quick triggers for Stand, Sit, Stand at Ease, and Emergency Brake.
"""

import time
from PySide6.QtCore import QObject, QTimer, Signal

try:
    import pygame
    PYGAME_AVAILABLE = True
except ImportError:
    PYGAME_AVAILABLE = False


class JoystickController(QObject):
    """
    USB Gamepad Teleoperation Controller with hot-plugging, deadband filtering,
    dynamic speed mapping, and Qt signal dispatch.
    """
    device_connected = Signal(str)          # (device_name)
    device_disconnected = Signal()
    motion_command = Signal(str, int, float) # (action, steps, speed)
    axes_changed = Signal(float, float, float, float) # (right_x, right_y, left_x, left_y)
    status_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._enabled = True
        self._joystick = None
        self._joystick_name = ""
        self._last_cmd_time = 0.0
        self._last_active_action = None
        self._deadzone = 0.18

        # 40Hz Poll Timer (25ms)
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll_joystick)

        if PYGAME_AVAILABLE:
            pygame.init()
            pygame.joystick.init()
            self._check_devices()
            self._poll_timer.start(25)
        else:
            self.status_changed.emit("Pygame not installed (pip install pygame)")

    def _check_devices(self):
        """Scan for connected USB joysticks/gamepads."""
        if not PYGAME_AVAILABLE:
            return

        count = pygame.joystick.get_count()
        if count > 0 and self._joystick is None:
            try:
                self._joystick = pygame.joystick.Joystick(0)
                self._joystick.init()
                self._joystick_name = self._joystick.get_name()
                self.device_connected.emit(self._joystick_name)
                self.status_changed.emit(f"🎮 Connected: {self._joystick_name}")
            except Exception as e:
                self._joystick = None
                self.status_changed.emit(f"Joystick init error: {e}")
        elif count == 0 and self._joystick is not None:
            self._joystick = None
            self._joystick_name = ""
            self.device_disconnected.emit()
            self.status_changed.emit("🎮 No USB Joystick Detected")

    def _poll_joystick(self):
        """Poll events and axes at 40Hz."""
        if not PYGAME_AVAILABLE:
            return

        # Pump pygame event queue to update joystick states
        pygame.event.pump()
        self._check_devices()

        if not self._joystick or not self._enabled:
            return

        now = time.time()
        num_axes = self._joystick.get_numaxes()

        # Left Thumbstick (Axes 0 & 1): Yaw / In-place Spot Rotation
        lx = self._joystick.get_axis(0) if num_axes > 0 else 0.0
        ly = self._joystick.get_axis(1) if num_axes > 1 else 0.0

        # Right Thumbstick (Axes 2 & 3 or 3 & 4 depending on driver/OS)
        # On macOS SDL2: Axis 2 or 3 is Right Stick X, Axis 3 or 4 is Right Stick Y
        if num_axes >= 4:
            rx = self._joystick.get_axis(2)
            ry = self._joystick.get_axis(3)
        elif num_axes >= 2:
            rx = 0.0
            ry = 0.0
        else:
            rx, ry = 0.0, 0.0

        # Apply deadzone filtering
        if abs(lx) < self._deadzone: lx = 0.0
        if abs(ly) < self._deadzone: ly = 0.0
        if abs(rx) < self._deadzone: rx = 0.0
        if abs(ry) < self._deadzone: ry = 0.0

        self.axes_changed.emit(rx, ry, lx, ly)

        # 1. Right Thumbstick: Forward / Backward / Lateral Locomotion
        action = None
        speed = 1.0

        if abs(ry) >= self._deadzone:
            # ry: -1.0 is Push Forward (Up), +1.0 is Pull Backward (Down)
            mag = (abs(ry) - self._deadzone) / (1.0 - self._deadzone)
            speed = 0.6 + (mag * 1.9) # Dynamic speed scaling 0.6x to 2.5x
            if ry < 0:
                action = "forward"
            else:
                action = "backward"
        elif abs(rx) >= self._deadzone:
            # rx: -1.0 is Left, +1.0 is Right
            mag = (abs(rx) - self._deadzone) / (1.0 - self._deadzone)
            speed = 0.6 + (mag * 1.6)
            if rx < 0:
                action = "turn_left"
            else:
                action = "turn_right"

        # 2. Left Thumbstick: Yaw Rotation (Spot Turning Left/Right)
        if abs(lx) >= self._deadzone and action is None:
            mag = (abs(lx) - self._deadzone) / (1.0 - self._deadzone)
            speed = 0.8 + (mag * 1.8) # Dynamic yaw rate 0.8x to 2.6x
            if lx < 0:
                action = "turn_left"
            else:
                action = "turn_right"

        # Rate-limited command dispatch (repeat while held)
        if action is not None:
            # Interval adapts dynamically to speed: faster speed = faster cadence
            cmd_interval = max(0.12, 0.28 / speed)
            if now - self._last_cmd_time >= cmd_interval or self._last_active_action != action:
                self._last_cmd_time = now
                self._last_active_action = action
                self.motion_command.emit(action, 1, round(speed, 2))
        else:
            if self._last_active_action is not None:
                self._last_active_action = None

        # 3. Gamepad Button Triggers
        num_buttons = self._joystick.get_numbuttons()
        for b in range(min(num_buttons, 12)):
            if self._joystick.get_button(b):
                # Button debounce / one-shot
                btn_attr = f"_btn_{b}_held"
                if not getattr(self, btn_attr, False):
                    setattr(self, btn_attr, True)
                    self._handle_button(b)
            else:
                setattr(self, f"_btn_{b}_held", False)

    def _handle_button(self, btn_idx):
        """Dispatch gamepad button mappings."""
        # Standard Cross/A = Stand, Circle/B = Sit, Square/X = Ease, Triangle/Y = Stop
        if btn_idx == 0:    # A / Cross
            self.motion_command.emit("stand", 1, 1.0)
        elif btn_idx == 1:  # B / Circle
            self.motion_command.emit("sit", 1, 1.0)
        elif btn_idx == 2:  # X / Square
            self.motion_command.emit("stand_ease", 1, 1.0)
        elif btn_idx == 3:  # Y / Triangle
            self.motion_command.emit("stop", 1, 1.0)
        elif btn_idx == 4:  # Left Bumper (L1)
            self.motion_command.emit("turn_180_left", 8, 1.0)
        elif btn_idx == 5:  # Right Bumper (R1)
            self.motion_command.emit("turn_180_right", 8, 1.0)

    def get_connected_device_name(self):
        return self._joystick_name if self._joystick else "No Controller"

    def is_connected(self):
        return self._joystick is not None
