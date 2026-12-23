"""Transform local CAD meshes to the same body frame used by the solver."""
from math import sin, cos, radians
import numpy as np
from .palette import PAD_CLOSED, GUARD
from .model import HIP, PITCH, L1, SIGNS, MESH


def matrix(rot=np.eye(3), origin=(0,0,0), to=(0,0,0)):
    m = np.eye(4)
    m[:3,:3] = rot
    m[:3,3] = np.array(to)-m[:3,:3]@origin
    return m


def rx(a):
    c,s = cos(radians(a)),sin(radians(a))
    return np.array([[1,0,0],[0,c,-s],[0,s,c]])


def leg_frames(i,angles,travel):
    q,p,k = angles
    rotation = np.roll(rx(-q),(-1,-1),axis=(0,1))
    yaw = np.diag([*SIGNS[i],1])@matrix(rotation,to=HIP)
    hip = yaw@matrix(origin=(-36.5,10,0))
    pitch = yaw@matrix([[0,0,1],[0,1,0],[1,0,0]],(-36.5,10,32.5),(20.5,72.5,35.5))
    thigh = yaw@matrix(rx(p)@[[0,1,0],[-1,0,0],[0,0,1]],(-10.5,-51.5,10),PITCH)
    pivot = PITCH+rx(p)@[0,L1,0]
    shin = yaw@matrix(rx(p+90-k)@[[0,0,1],[-1,0,0],[0,1,0]],(-83,-17.5,0),pivot)
    knee = shin@matrix([[0,1,0],[1,0,0],[0,0,1]],(-36.5,10,32.5),(-83,-17.5,30.5))
    axis = (0,-114.895,11.595)
    return dict(hip=hip,pitch=pitch,thigh=thigh,knee=knee,shin=shin,guard=shin,
                pad=shin@matrix(to=(0,travel,0)),switch=shin,pins=shin,
                lever=shin@matrix(rx(-8.3*travel),axis,axis),button=shin@matrix(to=(0,.57*travel,0)))


def parts(robot, selected, detail):
    base = matrix(to=(109,60,robot.height))
    if not detail:
        for name in ('body','lid','yaw','yaw2','yaw3','yaw4'):
            yield name,base,{'body':0xBAC4CC,'lid':0xEDF1F4}.get(name,0x39434D)
    for i,angles in enumerate(robot.angles):
        if detail and i!=selected: continue
        c = robot.contacts[i]
        frames = leg_frames(i,angles,c.travel)
        colors = dict(hip=0x606F7B,thigh=0xA6B6C1,shin=0x73838F,guard=GUARD,
                      pad=PAD_CLOSED if c.closed else 0x9EAAB4, switch=0x0096BC,
                      pins=0xFF943F,lever=0xE9EFF2,button=0xFF643E)
        for name,m in frames.items():
            if detail and name not in ('switch','lever','pins','button','pad'):continue
            key='motor' if name in ('knee','pitch') else name
            yield key,matrix(to=(0,0,robot.height))@m,colors.get(name,0x39424C)
