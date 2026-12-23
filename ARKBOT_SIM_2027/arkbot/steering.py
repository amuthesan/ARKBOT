"""Flat-ground joystick locomotion. Body-frame forward, left, CCW. Millimetres."""
from collections import deque
from math import cos, sin, hypot, radians, degrees, pi
import numpy as np
from .model import Robot, LEGS, fk, ik, planted, support

PERIOD = 2.72
DT = .02
LINEAR = 21.0
TURN = radians(4.8)


def rotation(yaw):
    c,s = cos(yaw),sin(yaw)
    return np.array([[c,-s],[s,c]])


def advance(origin,heading,velocity,seconds):
    """Exact planar rigid-body displacement for constant body-frame velocity."""
    angle = velocity[2]*seconds
    scale = 1 if abs(angle)<1.e-8 else sin(angle/2)/(angle/2)
    return origin + rotation(heading+angle/2)@velocity[:2]*(seconds*scale), heading+angle


def normalized(command):
    v = np.array(command,dtype=float)
    if v.shape!=(3,) or not np.isfinite(v).all():
        return np.zeros(3)
    # Bound combined translation and rotational displacement of a stance foot.
    return v/max(1.,hypot(*v[:2])+abs(v[2]))


class Walker(Robot):
    """A shared world-space foot planner with separate swing styles and cadence."""
    def __init__(self,legacy_angles=None):
        super().__init__()
        self.legacy=legacy_angles is not None
        if self.legacy:
            self.angles[:]=legacy_angles
            low,axis=support(legacy_angles)
            self.height=-low-.5*axis
        self.nominal=np.array([fk(i,a)[:2] for i,a in enumerate(self.angles)])
        self.schedule=({0:0,44:3,68:1,112:2} if self.legacy else {0:3,34:0,68:2,102:1})
        self.duration=24 if self.legacy else 34
        self.lift=40. if self.legacy else 23.
        self.reset()

    def reset(self):
        self.xy=np.zeros(2)
        self.heading=0.
        self.feet=self.nominal.copy()
        self.tick=0
        self.age=0
        self.active=None
        self.stage="Ready"
        self.path=deque([self.xy.copy()],maxlen=180)
        self.distance=0.
        self.velocity=np.zeros(3)
        self.fault=''
        self.solve(0.)

    def solve(self,lift):
        local=(self.feet-self.xy)@rotation(self.heading)
        angles=[]
        for i,(x,y) in enumerate(local):
            down=planted(i,[x,y,0],self.height)
            if i==self.active and lift>1.e-7:
                # Reduce clearance at a workspace boundary, never force joint limits.
                while lift>0.01:
                    try:
                        down=ik(i,fk(i,down)+[0,0,lift])
                        break
                    except ValueError:
                        lift*=.9
            angles.append(down)
        self.angles=np.array(angles)
        self.update()

    def step_drive(self,command):
        if self.fault:
            return
        target=normalized(command)*[LINEAR,LINEAR,TURN]
        self.velocity += .24*(target-self.velocity)
        if not np.any(target) and np.linalg.norm(self.velocity*[1,1,240]) < .18:
            self.velocity[:]=0
        moving=np.any(self.velocity)
        if not moving and self.active is None:
            self.stage='Ready'
            return
        if self.tick in self.schedule and self.active is None and np.any(target):
            if any(c.state!='Closed' for c in self.contacts):
                self.fault='Check support · reset'
                return
            self.active=self.schedule[self.tick]
            self.age=0
            self.start=self.feet[self.active].copy()
            # Aim for the middle of the upcoming stance, in world coordinates.
            lookahead=(PERIOD+self.duration*DT)/2
            pos,ang=advance(self.xy,self.heading,target,lookahead)
            self.goal=pos+rotation(ang)@self.nominal[self.active]
        old_xy,old_yaw=self.xy,self.heading
        old_feet=self.feet.copy()
        self.xy,self.heading=advance(self.xy,self.heading,self.velocity,DT)
        lift=0.
        self.stage='Body transfer'
        if self.active is not None:
            self.age+=1
            t=self.age/self.duration
            if self.legacy:
                blend=min(1.,max(0.,(t-1/6)*1.5))
                lift=self.lift*min(1.,t*6,(1-t)*6)
            else:
                blend=t**3*(10-15*t+6*t*t)
                lift=self.lift*sin(pi*t)**2
            self.feet[self.active]=self.start+(self.goal-self.start)*blend
            self.stage=LEGS[self.active]+('  ·  lift' if t<.5 else '  ·  lower')
        try:
            self.solve(lift)
        except ValueError:
            self.xy,self.heading,self.feet=old_xy,old_yaw,old_feet
            self.velocity[:]=0
            self.fault='Reach limit · reset'
            return
        self.distance+=float(np.linalg.norm(self.xy-old_xy))
        if np.linalg.norm(self.xy-self.path[-1])>=2:
            self.path.append(self.xy.copy())
        if self.active is not None and self.age>=self.duration:
            if self.contacts[self.active].state!='Closed':
                self.fault='Missed contact · reset'
                return
            self.active=None
        if self.active is None and self.tick in self.schedule and not np.any(target):
            return
        self.tick=(self.tick+1)%136
        if not np.any(target) and self.active is None:
            # Resume at the next swing instead of skipping it on a short stop.
            self.tick=min(self.schedule,key=lambda t:(t-self.tick)%136)

    @property
    def bearing(self):
        return (degrees(self.heading)+180)%360-180
