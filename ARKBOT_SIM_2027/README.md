<img src="../logo/ARKBOT-2027.png" alt="ARKBOT" width="260">

# Quadruped simulator

On macOS, double-click **Start ARKBOT.command** for pose controls or **Joystick Drive.command** for side-by-side steering. See the [joystick guide](Joystick.md) and the [gait comparison](review/README.md). The launcher uses a local Python environment under `~/Library/Caches/ARKBOT_SIM_2027/py313` so that iCloud only needs to fetch project files. If that environment is missing it creates one and installs the dependencies in `requirements.txt`. Launching Joystick Drive directly also tries to install `requirements-gamepad.txt` for physical controllers. Keep the project downloaded locally for offline use.

![Kinematics and switch settings](ARKBOT%20preview.png)

## Movement library

Double-click **Movement Library.command** or choose **Movements** in any simulator window. The library uses the same CAD meshes and geometric joint limits. Choose **Joystick drive** to pause the clip and steer the walking comparison with the on-screen stick, keyboard or a connected gamepad. Choose **Movements** to return to the library. See the [driving controls](Joystick.md).

The catalogue retains the original numbering with 45 playable motions. Begging (39), self-righting (46) and two-legged balancing (47) are disabled. Their original animations imposed a chassis rotation without calculating the forces needed to support or drive it. Select **Why are 39, 46 and 47 off?** for details.

![Stair climbing in the library](Movement%20library.png)

- Choose **Play all** in the **Repeat** menu to tour the visible movements. Choose **Clear filters** to return to the full list. Search by name or number, or choose Walking (01–10), Body (11–20), Terrain (21–30), Gestures (31–40) or Dynamics (41–48).
- Press Space to pause or resume. Drag across the four switch rows to seek. The left and right arrows step by 1/60 second. Speed ranges from 0.1× to 2×.
- Click a foot label or switch row to inspect that leg. Orange marks the selected trajectory. The small orange chevron points forward. Enable **Support** for a dashed outline joining the closed switches. In **Top** view, the orange dot marks the chassis centre.
- Try 02 and 03 to compare diagonal and same-side timing, 23 and 24 for stair direction, and 43 and 44 at 0.25× for takeoff and landing.

These are scripted kinematic studies. The terrain, slip and recovery events follow planned trajectories. The library samples the pad geometry at each frame using a 0.35 mm switch threshold with 0.50 mm nominal preload. Seeking is independent of switch history. The timeline summarizes 161 samples per clip. It does not predict load, grip, impact, balance, collision clearance or servo capability. No motor commands are sent.

## Servo monitor and kinematics

Choose **Servos & IK** during playback or while paused. In the library, **Pop out** creates a movable, resizable window. Use **Dock** to return to the side panel when the screen is wide enough. The joystick and comparison windows show the current model on the right. Manual joint edits in Kinematics update the same monitor.

![Inspecting the stance and front left leg](Servo%20monitor.png)

- **Servo °** shows nominal 2027 targets for all 12 channels with zero trim. The front left and rear right legs share one servo mapping. The other diagonal uses the opposite mapping. Physical offsets and motor feedback are unavailable.
- **Joint °** shows geometric yaw, pitch and knee angles. Each bar spans the configured range for that joint.
- **PWM ticks** shows the PCA9685 counts from the 2027 preview conversion, rounded to the nearest count from 102 to 512. This panel does not communicate with a controller.
- Click a leg row to trace its inverse kinematics. The library transforms the planned uncompressed tip centre into the body frame. The other windows recover the tip target from the displayed joint pose. The equations use millimetres and display results in degrees. The forward check measures the distance from the target to the point reconstructed from the solved angles. **Python** reveals the actual solver and servo conversion functions.
- The support readout measures the chassis origin against the footprint in plan view. It uses the closed switches and omits contact patch width, mass distribution, friction and momentum. A positive inside distance alone cannot establish stability.

## Try the switches

1. Choose **Stand**, select **FL**, then choose **Switch**. The close-up hides the shin and guard to show the pad and lever.
2. **Lift 15 mm** opens the selected switch. **Plant foot** solves for a pad position at the floor with preload.
3. **Touch floor** adjusts the height of the whole chassis until the selected tip just touches. **Press switch** moves the chassis farther until the switch closes. Adjust **Height** in 0.01 mm increments with the arrow keys in the number field.
4. **Orbit**, **Side** and **Top** return to the assembly. Drag to rotate and scroll to zoom. The grid has 25 mm spacing. Click the foot labels to select a leg.

The four readouts distinguish an air gap, initial contact, a closed switch and overtravel. Cyan means the modeled switch is actuated. Overtravel reports how far the requested pose would push the pad below the floor after the allowed stroke is exhausted. The simulator keeps that pose visible for diagnosis.

The 0.35 mm trigger is an assumed value. Release is 0.12 mm below the trigger. Adjust **Trigger** to match a physical switch. The geometric floor model uses the lowest point of the tessellated tip, projects the vertical compression onto its slide axis and clamps the result at 0.60 mm. A nearly horizontal or upward slide axis cannot actuate normally.

![Foot assembly](Switch%20preview.png)

## Explore inverse kinematics

The chassis bottom centre is the body origin. X points forward, Y left and Z up. XYZ is the uncompressed toe arc centre in millimetres, so Z can be negative. The ground is at minus the chassis height in this frame. **Yaw**, **Pitch** and **Knee** are geometric angles in degrees. They are mirrored between corners. Changing XYZ runs the inverse solver. Changing angles updates XYZ. An unreachable request leaves the last valid pose in place.

**Play walk** starts a repeating four-second, in-place crawl preview with a 44 mm fore-aft stroke and a 23 mm swing lift. Each foot swings in turn. The timeline lets you stop at any phase. The speed setting scales playback. **Export CSV** pauses the preview and saves all four legs, including switch states and travel. Manual changes leave the walking preview.

The solver uses the outward radial branch with positive knee bend. Each yaw axis is 72.5 mm fore or aft and 70 mm out from centre. The pitch axis is 72.5 mm out from the yaw pivot and 35.5 mm above the chassis bottom, with a tangential offset of −10 mm. The thigh is 84 mm long and the knee-to-toe reference is 144.5 mm. The toe adds 14 mm tangentially for a net 4 mm offset. A straight knee is 0°. The angle limits in `arkbot/model.py` are exploratory bounds. Servo zeroes, directions and real mechanical limits still need calibration.

Run this example from the project directory with the simulator Python environment active.

```python
from arkbot.model import Robot, fk, ik

bot = Robot()
point = fk(0, bot.angles[0])        # FL, FR, RL, RR in that order
target = point + [0, 0, 15]
print(ik(0, target))
bot.target(0, target)
print(bot.contacts[0])
```

## CAD and scope

The project uses tessellated parts in `assets/arkbot.npz`. The editable assembly and static STEP export are kept separately. The mechanical design builds on [Thingiverse project 4576674](https://www.thingiverse.com/thing:4576674) with changes to the chassis, leg pockets and foot switches. The software licence covers the code. Third-party mechanical designs retain their original terms. It retains the supplied chassis, lid, guards and servo positions. Each corner has a copy of the switch-compatible leg, sliding tip and five-solid Limit Switch A. The modified shins retain the 2.15 mm servo pocket relief. The STEP file has no Fusion motion joints. The Python model uses meshes from the same parts and drives the motion independently. The original Fusion documents remain unchanged.

The sliding tip alone has approximately 1 mm of room. In the rigid lever approximation the lever interferes with the shin at 0.8 mm, so simulation stops at 0.60 mm. This software cap is not a physical stop. Lever rotation and plunger movement are illustrative. The rigid lever slightly overlaps its own housing near the pivot, about 0.036 mm³ at rest. The source assembly also has existing chassis-to-servo and lid-to-base overlaps. Inspect those fits, switch clearance, return action, mounting, wiring and real trip travel before fabrication.

This is a kinematic simulator. It does not compute balance, forces, friction, spring response or general collisions. It sends no servo commands and reads no electrical inputs.

## Development

Tested on macOS with Python 3.13, NumPy and PySide6 Essentials. A small C++17 rasterizer draws the CAD triangles without a GPU context. It builds automatically with the local C++ compiler when absent or out of date. The GUI, kinematics, sensor logic and motion controls are Python.

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
python -m unittest discover -s tests -v
```

The existing Mac launcher environment can also run the tests.

```sh
"$HOME/Library/Caches/ARKBOT_SIM_2027/py313/bin/python" -m unittest discover -s tests -v
```
