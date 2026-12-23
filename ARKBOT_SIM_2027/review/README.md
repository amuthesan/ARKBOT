# ARKBOT v2.0.1 and the 2027 simulator

**Keep the CAD solver. Bring over the named servo channels, controller timing and telemetry format. Make the next step depend on confirmed foot contact.** The priority is to keep three supported feet while the fourth swings, including after the controller converts the angles to pulse counts.

This review compares [firmware commit 50c6ee4](https://github.com/amuthesan/ARKBOT/tree/50c6ee49b17a64b3568c57aedacdf1778ca679b2) with [the current Python model](../arkbot/model.py). The experiments run offline. They leave the original GUI, CAD, firmware and GitHub repository unchanged.

## Try the comparison

Open **Compare Gaits.command** on this Mac. Drag the timeline or press Play. The same time is shown for both gaits. Start with ideal angles, then select whole degrees or the v2.0.1 PWM estimate. **Preview Trial in 3D.command** runs the trial in the existing CAD viewer with ideal angles. Press Play walk to animate.

![Support on the flat floor at 0.64 seconds](comparison.png)

The cyan polygon connects the centres of feet whose switches are closed within the allowed travel. A negative margin places the orange dot outside that polygon. The dot is the projected chassis centre. The true centre of mass depends on the battery, electronics, leg positions and payload. Feet are treated as points and the body stays level at a fixed height. There is no force, compliance, slip or inertia model. A closed switch alone cannot establish weight bearing.

## What the test showed

Both curves use the 2027 robot and the same RR → FL → RL → FR lift order, 44 mm nominal stance stroke and 23 mm lift. The existing gait moves feet on independent cosine paths. The trial reserves 0.30 s before each 0.70 s swing to shift the body away from the lifting corner. It uses an illustrative 18 mm shift on each axis and a common translation for all planted feet. That common motion preserves their relative spacing during stance.

At 50 Hz, each four-second cycle gives 200 samples. The first cycle initializes the switch history. The second is scored. The trigger is 0.35 mm, release 0.23 mm and travel cap 0.60 mm.

| Ideal-angle test | Current walk | Trial |
|---|---:|---:|
| Frames with exactly three valid feet | 188 | 132 |
| Chassis centre outside that triangle | 188 | 0 |
| Worst signed three-foot margin | −12.27 mm | +16.95 mm |
| Frames with overtravel | 0 | 0 |

This improvement comes with a shorter swing time. Check joint speed, acceleration and actual mass distribution before adopting it. The 18 mm value is a starting point.

**The output resolution matters more than the small link-length change.** With 0.50 mm preload, only 0.10 mm remains before the travel cap. These are sensitivity experiments applying the older output mapping to the new trajectories. They do not replay the old walking routine or measure hardware.

| Output model | Current, fewer than 3 closed | Trial, fewer than 3 closed | Current, any overtravel | Trial, any overtravel |
|---|---:|---:|---:|---:|
| Ideal angles | 0 | 0 | 0 | 0 |
| Whole degrees only | 108 | 30 | 114 | 176 |
| Whole degrees then v2 PWM mapping | 194 | 122 | 114 | 182 |
| Floating point to nearest PWM count | 40 | 22 | 128 | 184 |

All values are frame counts out of 200. Overtravel can leave a switch electrically closed. The replay excludes such a foot from valid support. Counts assume an ideal linear servo, aligned horn zeroes and nominal endpoints of 102 and 512. Neither the true offsets nor the actual pulse-to-angle curves are known. **The trial improves the ideal support geometry but worsens estimated overtravel.** Keep it experimental until measured actuator and switch behaviour are available.

A separate run raised the trigger to 0.56 mm. After one full cycle, no foot re-closed because the walk always commands 0.50 mm preload. The GUI permits triggers up to 0.60 mm. Validate the requested preload against the selected threshold and a measured reserve before starting a walk. If no reserve remains, reject the setting.

## Review findings in priority order

1. **Make release persistent.** [Per-joint power](https://github.com/amuthesan/ARKBOT/blob/50c6ee49b17a64b3568c57aedacdf1778ca679b2/src/main.cpp#L571-L585) disables a channel, but [the IK writer](https://github.com/amuthesan/ARKBOT/blob/50c6ee49b17a64b3568c57aedacdf1778ca679b2/src/main.cpp#L651-L664) sends all three angles without checking the enabled flags. During motion the next update can reactivate a released servo. Use a single output owner, block disabled channels at the final write and require explicit rearming. Test disabling one joint during an active walk with a mock PWM driver.
2. **Separate contact from reaching a target.** [The firmware wait loop](https://github.com/amuthesan/ARKBOT/blob/50c6ee49b17a64b3568c57aedacdf1778ca679b2/src/main.cpp#L691-L717) compares software coordinates. The new simulator computes contact but advances on time alone. A practical sequence is to confirm support, shift, lift, verify release, swing, lower, debounce closure and settle. Hold further lifts on early contact, failure to release, missing ground, travel limit or timeout. Verify recovery on a raised tile, a low tile and a stuck switch. Test each fault by leg.
3. **Use names at every interface.** [The legacy channel table](https://github.com/amuthesan/ARKBOT/blob/50c6ee49b17a64b3568c57aedacdf1778ca679b2/include/config.h#L149-L172) and Python use different orders. For each joint store channel, direction, zero, usable travel, pulse endpoints and measured speed. Check all 12 independently before enabling outputs.
4. **Keep the 2027 geometry and reach checks.** The old [leg solver](https://github.com/amuthesan/ARKBOT/blob/50c6ee49b17a64b3568c57aedacdf1778ca679b2/src/main.cpp#L608-L649) uses local sites, 84 and 145 mm links, and a 72.5 mm hip. The new tibia reference is 144.5 mm, with a 4 mm tangential offset and a 35.5 mm pitch-axis elevation. The old knee angle is supplementary to the new bend angle. The old solver clamps unreachable targets. Preserve explicit rejection and report the leg and failed constraint. The old [forward gait](https://github.com/amuthesan/ARKBOT/blob/50c6ee49b17a64b3568c57aedacdf1778ca679b2/src/main.cpp#L880-L933) spans 0 to 160 mm in local Y, despite the 80 mm step constant. Recompute the waypoints in the body frame.
5. **Reuse the timing and telemetry.** Run IK and switch history on a fixed 20 ms clock independent of the GUI refresh. Reuse [serial JSON](https://github.com/amuthesan/ARKBOT/blob/50c6ee49b17a64b3568c57aedacdf1778ca679b2/src/main.cpp#L1663-L1724) for offline replay. Keep the nominal sites, commanded angles, power flags, IMU and corrections distinct. Add named raw and debounced contacts, phase and fault reason. Current angles are commands, not encoder feedback. The old [levelling gate](https://github.com/amuthesan/ARKBOT/blob/50c6ee49b17a64b3568c57aedacdf1778ca679b2/src/main.cpp#L719-L779) infers standing from FR height alone. Use the actual support set, preserve swing clearance and bound corrections by reach and travel.
6. **Keep credentials private.** The public configuration includes Wi-Fi credentials. Rotate any active credentials and move replacements out of tracked code. Audit published firmware before redistributing it.

| Leg | Python index | v2 index | Yaw channel | Pitch channel | Knee channel |
|---|---:|---:|---:|---:|---:|
| FL | 0 | 2 | 10 | 8 | 9 |
| FR | 1 | 0 | 4 | 2 | 3 |
| RL | 2 | 3 | 13 | 11 | 12 |
| RR | 3 | 1 | 7 | 5 | 6 |

## Reproduce the comparison

From the simulator folder, run the following commands in its Python environment. The first regenerates [cycle.csv](cycle.csv) with nine cases and 1,800 rows. The second opens the replay. The third runs the 3D trial.

```sh
python review/compare.py
python review/footprints.py
python review/compare.py --preview
```
