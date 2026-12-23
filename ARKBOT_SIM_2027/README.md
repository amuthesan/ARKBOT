# Quadruped - ARKBOT

On macOS, double-click **Start ARKBOT.command** for pose controls or **Joystick Drive.command** for side-by-side steering. See the [joystick guide](Joystick.md) and the [gait comparison](review/README.md). The launcher uses a local Python environment under `~/Library/Caches/ARKBOT_SIM_2027/py313` so that iCloud only needs to fetch project files. If that environment is missing it creates one and installs the dependencies in `requirements.txt`. Launching Joystick Drive directly also tries to install `requirements-gamepad.txt` for physical controllers. Keep the project downloaded locally for offline use.

![Walking preview](ARKBOT%20preview.png)

## Try the switches

1. Choose **Stand**, select **FL**, then choose **Switch**. The close-up hides the shin and guard to show the pad and lever.
2. **Lift 15 mm** opens the selected switch. **Plant foot** solves for a pad position at the floor with preload.
3. **Touch floor** adjusts the height of the whole chassis until the selected tip just touches. **Press switch** moves the chassis farther until the switch closes. Adjust **Height** in 0.01 mm increments with the arrow keys in the number field.
4. **Orbit**, **Side** and **Top** return to the assembly. Drag to rotate and scroll to zoom. The grid has 25 mm spacing. Click the foot labels to select a leg.

The four readouts distinguish an air gap, initial contact, a closed switch and overtravel. Green means the modeled switch is actuated. Overtravel reports how far the requested pose would push the pad below the floor after the allowed stroke is exhausted. The simulator keeps that pose visible for diagnosis.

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
