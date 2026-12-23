# ARKBOT joystick drive

Open **Joystick Drive.command** on this Mac. You can also click **Joystick drive** in the movement library or **Joystick** in the kinematics and comparison windows. Click **Movements** to return to the library. Both robots respond to the same command. The older walk is adapted for steering. Use **Original vs Current.command** for the original scripted forward sequence.

![Driving both gaits](Joystick%20preview.png)

| Action | On-screen control | Keyboard |
|---|---|---|
| Forward or reverse | Drag up or down | W or S |
| Turn left or right | Drag left or right | A or D |
| Walk a curve | Drag diagonally | W or S together with A or D |
| Move sideways | Enable Strafe mode, then drag sideways | Q or E |
| Settle | Release stick | Release keys |
| Pause or resume | Pause or Resume | Space |

The stick is proportional. The closer it is to centre, the smaller the commanded steps. Small inputs inside the centre dead zone are ignored. In Strafe mode A and D also strafe. The arrow keys mirror WASD. Release to slow down and complete the active step. Reset returns both robots to the origin. Chase follows the heading. Top and Side keep a fixed world orientation.

## Physical controller

Connect a USB or Bluetooth controller to macOS, press **Gamepad**, then centre the stick. The first joystick's axes 0 and 1 are used. Some controllers expose different axes. The controller must be centred before the window accepts its input. The mouse stick takes priority. If detection fails, deselect Gamepad if necessary and try again after connecting. The optional pygame-ce dependency is installed in the Mac launcher environment. For a fresh Python environment run the following from the project directory.

```sh
python -m pip install -r requirements.txt -r requirements-gamepad.txt
python review/drive.py
```

## Motion model

Both profiles use a fixed 20 ms time step and a 2.72 s gait cycle. The legacy adaptation uses the original foot order, 40 mm nominal lift and segmented swing. The 2027 profile uses a smooth 23 mm swing. Both use the CAD-based inverse kinematics and a shared flat-ground foot planner. The commanded translation and yaw share a motion budget with individual maxima of 21 mm/s and 4.8°/s in simulated time. The speed menu scales simulation time for both. The readouts are in simulated units.

The planner keeps planted foot targets fixed in world coordinates, predicts a landing point during each swing and verifies switch closure before lifting another foot. It reduces lift at the joint limits and pauses on a missed landing or unreachable stance. The path and position are calculated from the commanded body movement. They do not measure slip, contact forces or dynamic balance. No commands are sent to the physical robot.
