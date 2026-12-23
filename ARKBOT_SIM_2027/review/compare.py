"""Offline ARKBOT gait comparison. No motor, serial or network access.

Run python review/compare.py from the project with NumPy installed.
The optional --preview flag opens the existing GUI with the trial gait.
"""
from pathlib import Path
import csv
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from arkbot.model import Robot, LEGS, PRESETS, SIGNS, fk, ik, planted, sense, support

# amuthesan/ARKBOT 50c6ee4, include/config.h lines 151-164.
OLD_ORDER = ("FR", "RR", "FL", "RL")
CHANNELS = dict(zip(OLD_ORDER, ((4,2,3),(7,5,6),(10,8,9),(13,11,12))))
FRAMES = 4 * 50
OFFSETS = np.array([.25, .75, .5, 0.])
ORDER = np.argsort(OFFSETS)
WEIGHT_TRANSFER = .075  # fraction of full cycle, 300 ms at 1x
SWING = .25 - WEIGHT_TRANSFER
SHIFT = 18.0  # mm along each body axis, illustrative


def old_angles(name, geometric):
    """Hypothetical v2 mapping assuming aligned horn zeroes. Never send to hardware."""
    yaw, pitch, knee = geometric
    if name in ('FR','RL'):
        return np.array([90+yaw, 90-pitch, 180-knee])
    return np.array([90-yaw, 90+pitch, knee])


def rounded_pose(a, mode='degree'):
    # Isolate different quantization stages at the nominal linear scale.
    out = []
    for name, angles in zip(LEGS,a):
        servo = old_angles(name,angles)
        if np.any(servo < 0) or np.any(servo > 180):
            raise ValueError(f'Out of nominal range for {name}')
        if mode == 'degree':
            g, p, k = np.floor(servo+.5)
        elif mode == 'v2_counts':
            # map() floors a positive integer product. Count range is 102 to 512.
            counts = 102 + (np.floor(servo+.5)*410)//180
            g, p, k = (counts-102)*180/410
        elif mode == 'nearest_count':
            counts = 102 + np.floor(servo*410/180+.5)
            g, p, k = (counts-102)*180/410
        else:
            raise ValueError(mode)
        if name in ('FR','RL'):
            out.append([g-90,90-p,180-k])
        else:
            out.append([90-g,p-90,k])
    return np.array(out)


def smooth(t):
    return t*t*t*(10+t*(-15+6*t))


class TransferRobot(Robot):
    """Body translation shared by all stance feet. Same swing order as Robot."""
    def step(self,phase):
        phase %= 1.
        slot = int(phase*4)
        u = smooth(min(1., (phase-slot/4)/WEIGHT_TRANSFER))
        # Shift the body away from the corner about to lift.
        shift = -SHIFT*((1-u)*SIGNS[ORDER[slot-1]] + u*SIGNS[ORDER[slot]])
        shift[2] = 0
        bottom,axis = support(PRESETS["Stand"])
        height = -bottom-.5*axis
        advance = 44/(1-SWING)
        commands = []
        for i,start in enumerate(OFFSETS):
            t = (phase-start-WEIGHT_TRANSFER)%1
            q = min(1.,t/SWING)
            x = -22 + advance*(smooth(q)-t)
            lift = 23*np.sin(np.pi*q)**2
            xy = fk(i,PRESETS["Stand"])+[x,0,0]-shift
            stance = planted(i,xy,height)
            commands.append(ik(i,fk(i,stance)+[0,0,lift]))
        self.angles = np.array(commands)
        self.height = height
        self.update()


def margin(xy):
    """Signed edge clearance of the chassis origin. Negative is outside."""
    p = xy[np.argsort(np.arctan2(xy[:,1],xy[:,0]))]
    q = np.roll(p,-1,axis=0)
    return float(np.min((p[:,0]*q[:,1]-p[:,1]*q[:,0])/np.linalg.norm(q-p,axis=1)))


def analyse(robot_type, mode="ideal", trigger=.35):
    bot = robot_type()
    previous = [False]*4
    rows = []
    for n in range(2*FRAMES):
        phase = (n%FRAMES)/FRAMES
        bot.step(phase)
        pose = rounded_pose(bot.angles,mode) if mode!="ideal" else bot.angles
        contacts = [sense(a,bot.height,previous[i],trigger) for i,a in enumerate(pose)]
        previous = [c.closed for c in contacts]
        if n < FRAMES:  # warm up the switch hysteresis for one cycle
            continue
        xy = np.array([fk(i,a)[:2] for i,a in enumerate(pose)])
        closed = [i for i,c in enumerate(contacts) if c.closed]
        # Point support proxy at each nominal pad centre, excluding overtravel.
        clean = [i for i,c in enumerate(contacts) if c.state=='Closed']
        row = dict(gait=robot_type.__name__,model=mode,trigger_mm=trigger,
                   time_s=round(4*phase,4),closed=len(closed),usable=len(clean),
                   overtravel=sum(c.state=='Overtravel' for c in contacts),
                   margin_mm=round(margin(xy[clean]),5) if len(clean)>=3 else '')
        for leg,c,(x,y) in zip(LEGS,contacts,xy):
            row[leg+'_x_mm']=round(x,5)
            row[leg+'_y_mm']=round(y,5)
            row[leg]=c.state
            row[leg+'_travel_mm']=round(c.travel,5)
        rows.append(row)
    return rows


def compare():
    assert [OLD_ORDER.index(k) for k in LEGS]==[2,0,3,1]
    assert sorted(c for group in CHANNELS.values() for c in group)==list(range(2,14))
    for a in PRESETS.values():
        np.testing.assert_allclose(rounded_pose([a]*4),[a]*4)
    rows = []
    cases = [(r,mode,.35) for r in (Robot,TransferRobot)
             for mode in ('ideal','degree','v2_counts','nearest_count')]
    for robot_type, mode, trigger in cases + [(Robot,'ideal',.56)]:
        run = analyse(robot_type,mode,trigger)
        margins = [r['margin_mm'] for r in run if r['usable']==3]
        print(robot_type.__name__, mode, 'trigger', trigger,
              'under 3 closed',sum(r['closed']<3 for r in run),
              'overtravel frames',sum(r['overtravel']>0 for r in run),
              'under 3 usable',sum(r['usable']<3 for r in run),
              'three-foot frames',len(margins),'outside',sum(m<0 for m in margins),
              'min margin',min(margins,default=None))
        if mode=='ideal' and trigger==.35:
            assert margins and all(r['usable']>=3 for r in run)
            if robot_type is TransferRobot:
                assert min(margins)>0
        rows.extend(run)
    with (HERE/'cycle.csv').open('w',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    if '--preview' in sys.argv:
        from PySide6.QtWidgets import QApplication
        from arkbot.gui import Window
        app = QApplication([])
        app.setStyle('Fusion')
        window = Window()
        window.bot = window.view.robot = TransferRobot()
        window.setWindowTitle('ARKBOT  |  Experimental weight transfer  |  Ideal angles')
        window.scrub(0)
        window.show()
        sys.exit(app.exec())
    else:
        compare()
