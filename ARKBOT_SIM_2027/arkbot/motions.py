"""Time-addressable CAD motion studies. World axes in mm, +X forward, +Y left."""
from dataclasses import dataclass
from math import sin, cos, pi, radians, floor, sqrt
import numpy as np
from .model import Contact, MESH, PRESETS, SIGNS, STROKE, fk, ik
from .scene import matrix, parts, rx
from .palette import GUARD, TERRAIN, STAIRS
from .catalog import MOVES, DISABLED

HOME = np.array([fk(i,PRESETS['Stand'])[:2] for i in range(4)])
PAD = np.unique(MESH['pad'].reshape(-1,3),axis=0).astype(float) + (83,162,-14)
TAU = 2*pi
CRAWL = (.25,.75,.5,0.)
DIAGONAL = (0.,.5,.5,0.)
PAIR = (0.,0.,.5,.5)


def smooth(u):
    x = max(0.,min(1.,u))
    return x*x*x*(10+x*(-15+6*x))


def rise(t,a,b):
    return smooth((t-a)/(b-a))


def pulse(t,a,b,c,d):
    return rise(t,a,b)-rise(t,c,d)


def rotation(r,p,y):
    return np.roll(rx(y),(-1,-1),(0,1)) @ np.roll(rx(p),(1,1),(0,1)) @ rx(r)


@dataclass
class Frame:
    transform: np.ndarray
    angles: np.ndarray
    contacts: list
    toes: np.ndarray
    ground: np.ndarray
    blocks: list
    slope: float
    height: float = 0.  # scene.parts is evaluated in the chassis frame

    def geometry(self):
        for key,m,color in parts(self,0,False):
            yield key,self.transform@m,color


class Plan:
    def __init__(self):
        self.xyz = np.array([0.,0.,68.])
        self.rpy = np.zeros(3)
        self.feet = HOME.copy()
        self.lift = np.zeros(4)
        self.ground = np.zeros(4)
        self.blocks = []
        self.slope = 0.

    def block(self,x,y,w,d,top,base=-65,color=TERRAIN):
        self.blocks.append((matrix(np.diag([w,d,top-base]),to=(x,y,(top+base)/2)),color))

    def solve(self):
        R = rotation(*self.rpy)
        normal = np.array([0.,-self.slope,1.])@R
        targets = np.column_stack((self.feet,self.ground+self.lift+4.5))
        joints, contacts = [], []
        for i,target in enumerate(targets):
            # Project the actual CAD tip onto the local support plane. Correct for
            # pad tilt and for switch travel along the shin, not along world Z.
            nx,ny,nz = normal*SIGNS[i]
            for _ in range(9):
                a = ik(i,R.T@(target-self.xyz))
                q,p,k = np.radians(a)
                s = p+pi/2-k
                lat = nx*sin(q)+ny*cos(q)
                axis = nz*cos(s)-lat*sin(s)
                row = [-lat*cos(s)-nz*sin(s),axis,nx*cos(q)-ny*sin(q)]
                gap = target[2]+(PAD@row).min()-self.ground[i]
                delta = self.lift[i]-.5*max(0.,axis)-gap
                if abs(delta)<1e-5: break
                target[2] += delta
            travel = max(0.,min(STROKE,-gap/axis)) if axis>.05 else 0.
            contacts.append(Contact(max(0.,gap),travel,travel>=.35,max(0.,-gap-travel*axis)))
            joints.append(a)
        return Frame(matrix(R,to=self.xyz),np.array(joints),contacts,targets,
                     self.ground,self.blocks,self.slope)


# Footfall offsets, swing fraction, travel X/Y, heading change, lift, body height.
GAITS = {
    1:(CRAWL,.25,57.12,0,0,23,68),
    2:(DIAGONAL,.44,82,0,0,27,81),
    3:((0,.5,0,.5),.44,70,0,0,24,78),
    4:(PAIR,.48,76,0,0,31,89),
    5:(CRAWL,.25,0,58,0,23,79),
    6:(CRAWL,.25,51,37,0,24,77),
    7:(CRAWL,.25,0,0,16,22,73),
    8:(CRAWL,.25,52,0,10,23,77),
    9:(CRAWL,.20,40,0,0,10,53),
    10:(CRAWL,.25,68,0,0,54,103),
    29:((0,0,1/3,2/3),.28,43,0,0,20,87),
    35:(DIAGONAL,.5,-62,0,0,14,73),
    41:(DIAGONAL,.62,142,0,0,45,104),
    42:((.0,.13,.48,.59),.70,161,0,0,48,108)
}


def walk(b,n,t):
    offsets,f,dx,dy,turn,lift,h = GAITS[n]
    def path(u):
        if turn:
            w = radians(turn)
            return np.array([sin(w*u),1-cos(w*u)])*(dx/w)
        return np.array([dx*u,dy*u])

    def step(i,u):
        a = radians(turn*u)
        return path(u)+np.array([[cos(a),-sin(a)],[sin(a),cos(a)]])@HOME[i]

    b.xyz[:2] = path(t)
    b.xyz[2] = h
    b.rpy[2] = turn*t
    if n==3: b.rpy[0] = 3*sin(TAU*t)
    if n==4:
        b.rpy[1] = -6*sin(TAU*t)
        b.xyz[2] -= 7*cos(2*TAU*t)
    if n in (41,42):
        b.xyz[2] += 7*cos(2*TAU*(t-.06))
        if n==42: b.rpy[1] = -5*sin(TAU*t)
    if n==29: b.xyz[:2] -= (12,12)
    for i,offset in enumerate(offsets):
        u = (t-offset)%1
        start = t-u-(1-f)/2
        a = min(1.,u/f)
        w = rise(a,.18,.82) if n==10 else smooth(a)
        b.feet[i] = (1-w)*step(i,start)+w*step(i,start+1)
        b.lift[i] = lift*sin(pi*a)**2
        if n==35:
            b.feet[i,0] = HOME[i,0]+dx*(t+(.64*(u if u<.5 else 1-u))-.16)
            b.lift[i] = 14*sin(pi*a)**2
        if n==29 and i==0:
            b.feet[i] = HOME[i]+b.xyz[:2]+(14,8)
            b.lift[i] = 38


def posture(b,n,t):
    w = TAU*t
    a = pulse(t,.05,.41,.61,.98)
    if n==11: b.xyz[2] += 66*rise(t,0,.28)-93*rise(t,.28,.72)+27*rise(t,.72,1)
    if n==12: b.rpy[1] = 11*sin(w)
    if n==13: b.rpy[0] = 9*sin(w)
    if n==14: b.rpy[2] = 11*sin(w)
    if n==15: b.xyz[:2] = [35*sin(w),23*sin(2*w)]
    if n==16: b.xyz[:2] = [29*cos(w),27*sin(w)]
    if n==17:
        b.xyz += [-23*a,0,-4*a]
        b.rpy[1] = -12*a
    if n==18: b.xyz[2] -= 39*a
    if n==19:
        b.xyz += [-14*a,0,14*a]
        b.rpy[1] = 10*a
        b.feet[:2,0] += 47*a
        b.lift[:2] = 10*sin(pi*a)**2
    if n==20: b.xyz[2] += 25*cos(2*w)


def steps(b,n,t):
    # Each foot lands on a tread centre offset. Three treads span the stance.
    stride = 104.
    heights = ((12,26,8,32,14,26,6,20),(26,8,20,4,27,12,22,6))
    def level(j,side):
        if n==22: return heights[side][j%8]
        return {23:12,24:-12,26:0}[n]*(j-1.5)
    cycles = 4 if n==26 else 2
    time = t*cycles
    b.xyz[0] = time*stride
    b.xyz[2] = 118 if n==22 else 107+level(1.5+time,0)
    if n in (23,24): b.rpy[1] = -6 if n==23 else 6
    if n==26: b.block(208,0,24,565,31,0,GUARD)
    else:
        for j in range(-2,8):
            x = (j-1.5)*stride
            if n==22:
                for side in range(2):
                    b.block(x,190*(-1)**side,103,135,level(j,side),-6)
            else:
                b.block(x,0,103.5,572,level(j,0),-90,STAIRS[j%2])
    for i,offset in enumerate((0,.25,.5,.75)):
        u = (time-offset)%1
        j = floor(time-offset)+(3 if i<2 else 0)
        a = min(1.,u*4)
        x = (j-1.5+(offset-.375)*.48+rise(a,.15,.85))*stride
        b.feet[i,0] = x
        lo,hi = level(j,i%2),level(j+1,i%2)
        peak = max(lo,hi)+32
        if n==26 and j==3: peak = 56
        target = lo+(peak-lo)*rise(a,0,.41)-(peak-hi)*rise(a,.59,1)
        b.ground[i] = lo if x<(j-1)*stride else hi
        if n==26 and abs(x-208)<12: b.ground[i] = 31
        b.lift[i] = target-b.ground[i]


def terrain(b,n,t):
    if n in (22,23,24,26):
        steps(b,n,t)
    if n==21:
        b.xyz[2] = 99
        for i,h in enumerate([18,-12]):
            b.block(*HOME[i],118,100,h)
            b.ground[i] = h
            b.lift[i] = (48-h)*pulse(t-i*.46,0,.14,.17,.45)
        for i in (2,3): b.block(*HOME[i],118,100,0)
    if n==25:
        b.slope = .17*pulse(t,0,.45,.6,1)
        b.ground = b.feet[:,1]*b.slope
        b.xyz[2] = 82
    if n==27:
        b.block(-112,0,600,580,0)
        b.block(437,0,236,580,0)
        b.xyz[2] = 90
        b.feet[0,0] += 74*pulse(t,.15,.35,.67,.89)
        b.ground[0] = -65 if b.feet[0,0]>188 else 0
        b.lift[0] = 32*pulse(t,0,.16,.84,1)-62*pulse(t,.35,.51,.56,.68)-b.ground[0]
    if n==28:
        b.feet[1,1] -= 52*pulse(t,.09,.23,.54,.80)
        b.xyz[:2] = np.array([-18,25])*pulse(t,.18,.46,.75,1)
        b.lift[1] = 22*pulse(t,.46,.60,.72,.88)
    if n==30:
        i = min(3,int(t*4))
        u = t*4-i
        corner = (0,3,1,2)[i]
        b.xyz[:2] = -SIGNS[corner,:2]*21*pulse(u,0,.3,.7,1)
        b.lift[corner] = 23*pulse(u,.28,.45,.55,.72)


def gesture(b,n,t):
    a = pulse(t,0,.28,.72,1)
    w = TAU*t
    if n in (31,32):
        i = n-31
        b.xyz += [-10*a,(-1)**(i+1)*13*a,17*a]
        b.feet[i,0] += (47 if i==0 else 28)*a
        b.lift[i] = 48*a
        if i==0: b.lift[i] += 15*sin(4*w)*pulse(t,.19,.27,.73,.81)
        else: b.feet[i,1] += 32*sin(5*w)*a
    if n==33:
        b.rpy[1] = 14*a
        b.feet[:2,0] += 31*a
        b.lift[:2] = 7*sin(pi*a)**2
    if n==34:
        b.xyz += [0,20*sin(2*w),11*(1-cos(4*w))]
        b.rpy[2] = 6*sin(2*w)
        b.lift[:2] = np.maximum(0,np.array([1,-1])*sin(2*w))**2*25
    if n==36:
        b.xyz[2] += 15*sin(2*w)
        b.rpy[:2] = [4*sin(2*w),7*cos(2*w)]
    if n==37:
        look = lambda u:pulse(u,.01,.15,.32,.48)-pulse(u,.49,.63,.81,.97)
        b.rpy[:] = (7*look(t-.03),-4*abs(look(t)),8*look(t))
    if n==38:
        b.xyz[2] += -34+34*rise(t,0,.24)
        side = pulse(t,.23,.37,.44,.61)-pulse(t,.61,.74,.84,1)
        b.rpy[0] = 9*side
        b.xyz[1] = -21*side
    if n==40:
        sleep = pulse(t,0,.25,.62,.82)
        b.xyz[2] += (-35+2*sin(5*w))*sleep+12*pulse(t,.67,.82,.84,1)
        b.rpy[1] = 4*pulse(t,.58,.75,.79,1)


def jump(b,n,t):
    # Shape the extension and compression around the free-flight parabola.
    duration = MOVES[n-1].duration
    dt = t*duration-.65
    flight = .20
    u = min(1.,max(0.,dt/flight))
    height = 4905*flight**2*u*(1-u)
    crouch = pulse(dt,-.61,-.23,-.19,0)
    push = pulse(dt,-.19,0,flight,flight+.18)
    cushion = pulse(dt,flight,flight+.18,flight+.22,flight+.67)
    b.xyz[2] = 68-35*crouch+60*push-32*cushion+height
    # Match vertical velocity to free flight on either side.
    if -.19 < dt < 0:
        v = (dt+.19)/.19
        b.xyz[2] = 33+95*v**2*(3-2*v)+981*.19*v*v*(v-1)
    if flight < dt < flight+.18:
        v = (dt-flight)/.18
        b.xyz[2] = 128-92*v**2*(3-2*v)-981*.18*v*(1-v)**2
    b.lift[:] = height+34*sin(pi*u)**2
    if n==44:
        b.xyz[0] = 124*u-18*crouch+18*cushion
        b.feet[:,0] += 124*u


def recovery(b,t):
    fall = pulse(t,.03,.15,.19,.44)
    widen = rise(t,.19,.41)
    b.rpy[:] = [9*fall,3*fall,-4*fall]
    b.xyz += [0,-14*fall,-17*widen+8*fall]
    for i,offset in enumerate(DIAGONAL):
        u = (t-.18-offset*.46)/.23
        b.feet[i] += SIGNS[i,:2]*[11,29]*smooth(u)
        b.lift[i] = 19*sin(pi*min(1.,max(0.,u)))**2


def landing(b,t):
    dt = (t-.32)*MOVES[47].duration
    drop_time = sqrt(84/4905)
    d = max(0.,min(drop_time,dt+drop_time))
    drop = 84-4905*d*d
    settle = pulse(dt,0,.21,.27,.82)
    b.lift[:] = drop
    b.lift[2:] += 21*(1-rise(dt,0,.09))
    b.xyz[2] = 68+drop+35*(1-rise(dt,0,.2))-31*settle
    b.rpy[1] = 4*(1-rise(dt,0,.17))-3*settle


def sample(n,t):
    """Return the same frame for a time fraction whether playing or seeking."""
    if not 1<=n<=len(MOVES) or not 0<=t<=1: raise ValueError('Invalid clip or phase')
    if n in DISABLED: raise ValueError(DISABLED[n])
    b = Plan()
    if n in GAITS: walk(b,n,t)
    elif n<=20: posture(b,n,t)
    elif n<=30: terrain(b,n,t)
    elif n<=40: gesture(b,n,t)
    elif n in (43,44): jump(b,n,t)
    elif n==45: recovery(b,t)
    elif n==48: landing(b,t)
    return b.solve()
