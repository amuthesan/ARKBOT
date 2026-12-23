"""Inspection viewport and a switch timeline for the movement library."""
from math import sin,cos,radians
import numpy as np
from PySide6.QtCore import Qt,QPointF,QRectF,Signal
from PySide6.QtGui import QColor,QPainter,QPen,QLinearGradient,QPolygonF,QFont
from PySide6.QtWidgets import QWidget
from .model import LEGS, MESH
from .motions import GAITS
from .scene import matrix
from .view import View
from .palette import CYAN, ORANGE, HOT, SILVER, INK, FIELD, TEXT, LINE


CORNERS = np.array([[i&1,i>>1&1,i>>2&1] for i in range(8)],dtype='f')-.5
FACES = [[0,1,3,2],[4,5,7,6],[0,4,6,2],[1,5,7,3],[0,1,5,4],[2,3,7,6]]
BOX = CORNERS[[tri for a,b,c,d in FACES for tri in ((a,b,c),(a,d,c))]]
CAMERAS = {'Orbit':(32,29),'Profile':(-79,9),'Front':(6,10),'Top':(-90,89.9)}


def bounds(mesh):
    points = mesh.reshape(-1,3)
    return CORNERS*(points.max(0)-points.min(0))+(points.max(0)+points.min(0))/2


BOUNDS = {key:bounds(mesh) for key,mesh in MESH.items()}


class Stage(View):
    def __init__(self):
        super().__init__(None)
        self.renderer.mesh['block'] = BOX
        self.show_paths = True
        self.show_support = False
        self.show_labels = True
        self.setMinimumSize(395,225)
        self.setMouseTracking(False)

    def camera(self,name):
        self.az,self.el = CAMERAS[name]
        self.detail = False
        self.zoom = 1.
        self.update()

    def frame_clip(self,frames):
        # Fit a single camera to the whole clip to avoid zoom pumping.
        self.follow = self.number in (*GAITS,22,23,24,26)
        self.turn = self.number in (7,8)
        self.cycle = 0
        self.delta = frames[-1].transform[:2,3]-frames[0].transform[:2,3]
        self.yaw = GAITS[self.number][4] if self.turn else 0
        self.paths = np.array([f.toes for f in frames])
        points = []
        for frame in frames[::8]:
            offset = self.focus(frame)
            for key,m,_ in frame.geometry():
                points.append(BOUNDS[key]@m[:3,:3].T+m[:3,3]-offset)
        vertices = np.concatenate(points)
        low,high = vertices.min(0),vertices.max(0)
        self.centre = (low+high)/2
        self.extent = (high-low)/2
        if self.turn:
            self.centre[:2] = 0
            self.extent[:2] = np.linalg.norm(vertices[:,:2],axis=1).max()

    def focus(self,b):
        v = np.zeros(3)
        if self.follow:v[:2] = b.transform[:2,3]
        if self.number in (23,24):v[2] = b.transform[2,3]-107
        return v

    def geometry(self):
        yield from self.robot.geometry()
        for transform,color in self.robot.blocks:
            yield 'block',transform,color

    def paintEvent(self,event):
        if self.robot is None: return
        w,h = self.width(),self.height()
        b,n = self.robot,self.number
        a,e = radians(self.az-self.yaw*self.cycle),radians(self.el)
        right = np.array([-sin(a),cos(a),0])
        up = np.array([-sin(e)*cos(a),-sin(e)*sin(a),cos(e)])
        rot = np.array([right,-up,np.cross(right,up)])
        centre = self.centre+self.focus(b)
        radius = np.abs(rot[:2])@self.extent
        scale = min((w-86)/(2*radius[0]+20),(h-44)/(2*radius[1]+15))*self.zoom
        projection = matrix(rot*scale,centre,(w/2,h*.5,0))
        def pt(xyz): return QPointF(*(projection@[*xyz,1])[:2])
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QLinearGradient(0,0,0,h)
        bg.setColorAt(0,QColor('#12171c'))
        bg.setColorAt(1,QColor('#2e3943'))
        p.fillRect(self.rect(),bg)
        z = -65 if n in (21,27) else -90 if n in (23,24) else -6 if n==22 else 0
        # Keep grid landmarks continuous across repeated strides.
        shift = (self.delta*self.cycle)%100 if n in GAITS and not self.turn else (0,0)
        def ground(x,y): return pt((x-shift[0],y-shift[1],z+y*b.slope))
        for i in range(-1300,1301,50):
            p.setPen(QPen(QColor(144,169,186,43 if i%100==0 else 20),.85))
            p.drawLine(ground(i,-1300),ground(i,1300))
            p.drawLine(ground(-1300,i),ground(1300,i))
        factor = 2 if w*h < 900000 else 1
        img = self.renderer.draw(w*factor,h*factor,np.diag([factor,factor,factor,1])@projection,
                                 self.geometry(),scale*factor)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(self.rect(),img)
        if self.show_paths:
            for i in range(4):
                color = QColor(ORANGE if i==self.selected else '#74dffa')
                color.setAlpha(202 if i==self.selected else 110)
                p.setPen(QPen(color,2 if i==self.selected else 1.4))
                p.drawPolyline(QPolygonF([pt(x) for x in self.paths[:,i]]))
        if self.show_support:
            # Geometric support only. The chassis origin is not a computed COM.
            polygon = QPolygonF([pt([*b.toes[i,:2],b.ground[i]]) for i in (0,1,3,2) if b.contacts[i].closed])
            p.setPen(QPen(QColor(1,203,250,180),1.5,Qt.PenStyle.DashLine))
            p.setBrush(QColor(1,203,250,19))
            if len(polygon)>2:p.drawPolygon(polygon)
            elif len(polygon)==2:p.drawLine(polygon[0],polygon[1])
            p.setBrush(QColor(ORANGE))
            level = np.mean(b.ground) if n in (21,22,23,24) else 0
            p.drawEllipse(pt([*b.transform[:2,3],level]),4,4)
        self.labels = []
        p.setFont(QFont('Helvetica Neue',12,QFont.Weight.Bold))
        for i,c in enumerate(b.contacts):
            x,y,_ = b.toes[i]
            pos = pt([x,y,b.ground[i]])
            tip = pt(b.toes[i])
            color = QColor(CYAN if c.closed else SILVER)
            p.setPen(QPen(color,1.6))
            fill = QColor(color)
            fill.setAlpha(65 if c.closed else 12)
            p.setBrush(fill)
            r = max(6,min(26,17*scale))
            p.drawEllipse(pos,r,max(2.5,r*sin(e)))
            if not c.closed:
                p.setPen(QPen(color,1,Qt.PenStyle.DotLine))
                p.drawLine(tip,pos)
            if not self.show_labels or not self.rect().contains(tip.toPoint()): continue
            dx = -1 if tip.x()<w/2 else 1
            px = min(w-19,max(19,tip.x()+dx*(r+21)))
            py = min(h-15,max(15,tip.y()))
            for j,other in self.labels:
                if abs(other.x()-px)<37 and abs(other.y()-py)<26:
                    py = other.y()+(27 if other.y()<h/2 else -27)
            pos = QPointF(px,py)
            self.labels.append((i,pos))
            p.setPen(QPen(color,1))
            p.drawLine(tip,pos)
            rect = QRectF(px-16,py-11,32,22)
            p.setBrush(QColor(ORANGE if i==self.selected else FIELD))
            if i==self.selected:p.setPen(QPen(QColor(ORANGE),1))
            p.drawRoundedRect(rect,5,5)
            p.setPen(QColor(INK) if i==self.selected else color)
            p.drawText(rect,Qt.AlignmentFlag.AlignCenter,LEGS[i])
        # A direction marker tracks body yaw even in a plan view.
        nose = pt((b.transform@[111,0,44,1])[:3])
        v = QPointF(*(rot[:2]@b.transform[:3,0]))
        if v.manhattanLength()>.4:
            v /= max(.1,(v.x()**2+v.y()**2)**.5)
            side = QPointF(v.y(),-v.x())
            p.setPen(QPen(QColor(ORANGE),2.5))
            p.drawPolyline(QPolygonF([nose+v*7+side*6,nose+v*16,nose+v*7-side*6]))
        p.end()


class Tracks(QWidget):
    seek = Signal(float)
    select = Signal(int)
    left = 92
    phase = 0.
    selected = 0

    def __init__(self):
        super().__init__()
        self.setFixedHeight(88)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip('Click a row to inspect a leg. Drag across the bars to scrub time.')

    def set_frames(self,frames):
        self.ranges = []
        for leg in range(4):
            on = [f.contacts[leg].closed for f in frames]
            # Each cell spans one sample, with half cells at the two ends.
            starts = np.flatnonzero(np.diff([False]+on+[False]))
            self.ranges.append(np.clip((starts.reshape(-1,2)-.5)/(len(on)-1),0,1))

    def mousePressEvent(self,event):
        self.select.emit(min(3,max(0,int(event.position().y()/22))))
        if event.position().x()>=self.left:self.mouseMoveEvent(event)

    def mouseMoveEvent(self,event):
        self.seek.emit(max(0.,min(1.,(event.position().x()-self.left)/(self.width()-self.left-6))))

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        span = self.width()-self.left-6
        p.setPen(Qt.PenStyle.NoPen)
        for i,ranges in enumerate(self.ranges):
            y = 22*i+5
            p.setBrush(QColor(LINE))
            p.drawRoundedRect(QRectF(self.left,y,span,12),3,3)
            p.setBrush(QColor(CYAN if i==self.selected else '#0798bc'))
            for a,b in ranges:
                p.drawRoundedRect(QRectF(self.left+a*span,y,(b-a)*span,12),2,2)
            p.setPen(QColor(HOT if i==self.selected else TEXT))
            p.drawText(2,y+11,LEGS[i])
            contact = self.frame.contacts[i]
            p.setPen(QColor(CYAN if contact.closed else SILVER))
            p.drawText(30,y+11,contact.state)
            p.setPen(Qt.PenStyle.NoPen)
        for i in range(1,4):
            x = self.left+span*i/4
            p.setPen(QPen(QColor(16,20,24,140),1))
            p.drawLine(QPointF(x,1),QPointF(x,87))
        x = self.left+self.phase*span
        p.setPen(QPen(QColor(ORANGE),2))
        p.drawLine(QPointF(x,0),QPointF(x,88))
        p.end()
