"""ARKBOT body-frame kinematics. Lengths in mm, joint commands in degrees."""
from dataclasses import dataclass
from math import sin, cos, radians, atan2, acos, hypot, sqrt, pi
from pathlib import Path
import numpy as np

ASSETS = Path(__file__).resolve().parents[1] / "assets"
with np.load(ASSETS / "arkbot.npz") as archive:
    MESH = {k: archive[k] for k in archive.files}

LEGS = ("FL", "FR", "RL", "RR")
NAMES = ("Front left", "Front right", "Rear left", "Rear right")
SIGNS = np.array([(1,1,1), (1,-1,1), (-1,1,1), (-1,-1,1)])
LIMITS = ((-10,80), (-65,70), (0,150))
PRESETS = {"Stand": (33,33,122), "Fold": (33,54,144), "Extend": (33,-53,0)}
HIP = np.array([72.5,70,0])
PITCH = np.array([-10,72.5,35.5])
L1, L2, OFFSET = 84., 144.5, 4.
STROKE, HYST = .60, .12
# Contact support comes from the actual tip profile, not a fixed point.
PROFILE = np.unique(MESH["pad"].reshape(-1,3)[:,:2],axis=0).astype(float) + (83,17.5)


def fk(i, angles):
    """Uncompressed pad arc centre relative to chassis bottom centre."""
    q,p,k = np.radians(angles)
    r = PITCH[1] + L1*cos(p) + L2*cos(p-k)
    z = PITCH[2] + L1*sin(p) + L2*sin(p-k)
    return SIGNS[i]*(HIP + [r*sin(q)+OFFSET*cos(q), r*cos(q)-OFFSET*sin(q), z])


def ik(i, xyz, *, trace=None):
    """Positive radial, knee-flexed solution, rejecting invalid requests."""
    x,y,z = SIGNS[i]*np.array(xyz,dtype=float) - HIP
    if not np.isfinite([x,y,z]).all() or hypot(x,y) < OFFSET:
        raise ValueError("Target is outside the hip workspace.")
    r = sqrt(x*x + y*y - OFFSET**2)
    q = atan2(x,y) - atan2(OFFSET,r)
    u,v = r-PITCH[1], z-PITCH[2]
    ck = (u*u + v*v - L1**2 - L2**2)/(2*L1*L2)
    if abs(ck) > 1+1e-10:
        raise ValueError("Target is beyond the leg’s reach.")
    k = acos(max(-1,min(1,ck)))
    p = atan2(v,u) + atan2(L2*sin(k), L1+L2*cos(k))
    result = np.degrees([q,p,k])
    for label,a,(lo,hi) in zip(("Yaw","Pitch","Knee"),result,LIMITS):
        if a < lo-1e-7 or a > hi+1e-7:
            raise ValueError(f"{label} requires {a:.1f}° · range {lo} to {hi}°")
    if trace is not None:
        trace.update(x=x, y=y, z=z, r=r, u=u, v=v, D=ck)
    return result


def support(angles):
    _,p,k = angles
    s = radians(p+90-k)
    bottom = PITCH[2] + L1*sin(radians(p)) + np.min(-sin(s)*PROFILE[:,0]+cos(s)*PROFILE[:,1])
    return bottom, cos(s)


@dataclass(frozen=True)
class Contact:
    gap: float
    travel: float
    closed: bool
    excess: float

    @property
    def state(self):
        if self.excess > .001: return "Overtravel"
        if self.closed: return "Closed"
        if self.gap < .0001: return "Touch"
        return "Open"


def sense(angles, height, previous, trigger):
    bottom, axis = support(angles)
    gap = height+bottom
    stroke = min(STROKE, max(0., -gap/axis)) if axis > .05 else 0.
    closed = stroke >= trigger-1e-9 or (previous and stroke > trigger-HYST+1e-9)
    return Contact(max(0.,gap),stroke,bool(closed),max(0.,-gap-axis*stroke))


def planted(i,xyz,height,travel=.50):
    """Solve Z for a specified preload while preserving requested X and Y."""
    point = np.array(xyz,dtype=float)
    point[2] = 5-height-travel
    for _ in range(10):
        angles = ik(i,point)
        bottom,axis = support(angles)
        if axis < .3: raise ValueError("Foot is angled too far to press the switch.")
        err = height+bottom+travel*axis
        if abs(err)<1e-6: return angles
        point[2] -= err
    raise ValueError("Cannot plant this foot at the current height.")


class Robot:
    def __init__(self):
        self.trigger = .35
        self.contacts = [Contact(0,0,False,0)]*4
        self.preset("Stand")

    def preset(self, name):
        self.angles = np.tile(np.array(PRESETS[name],float),(4,1))
        bottom,axis = support(self.angles[0])
        self.height = -bottom - .50*axis
        self.update()

    def update(self):
        self.contacts = [sense(a,self.height,c.closed,self.trigger)
                         for a,c in zip(self.angles,self.contacts)]

    def target(self,i,xyz):
        self.angles[i] = ik(i,xyz)
        self.update()

    def step(self,phase):
        """Slow crawl preview. One swing at a time, in the chassis frame."""
        nominal = PRESETS["Stand"]
        bottom,axis = support(nominal)
        h = -bottom - .50*axis
        angles = []
        for i,offset in enumerate((.25,.75,.5,0.)):
            t = (phase-offset)%1.
            swing = t<.25
            a = t/.25 if swing else (t-.25)/.75
            x = -22*cos(pi*a)*(1 if swing else -1)
            point = fk(i,nominal)+[x,0,0]
            planted_pose = planted(i,point,h)
            lift = 23*sin(pi*a)**2 if swing else 0
            angles.append(ik(i,fk(i,planted_pose)+[0,0,lift]))
        self.angles = np.array(angles)
        self.height = h
        self.update()
