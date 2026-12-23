from math import radians, sin, cos
import numpy as np
from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import QPainter, QColor, QPen, QFont, QLinearGradient, QRadialGradient
from PySide6.QtWidgets import QWidget
from .model import fk, LEGS
from .scene import parts, leg_frames, matrix
from .raster import Renderer

MINT = '#46e5ba'
GOLD = '#ffb54d'
RED = '#ff806e'


class View(QWidget):
    chosen=Signal(int)

    def __init__(self,robot):
        super().__init__()
        self.robot=robot
        self.renderer=Renderer()
        self.selected=0
        self.labels=[]
        self.camera("Orbit")
        self.setMinimumSize(370,300)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def camera(self,which):
        self.detail=which=="Switch"
        self.az,self.el={"Orbit":(28,30),"Side":(90,3),"Top":(90,89.9),"Switch":(-20,9)}[which]
        self.zoom=1.
        self.update()

    def mousePressEvent(self,event):
        self.start=self.last=event.position()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self,event):
        d=event.position()-self.last
        self.last=event.position()
        self.az-=d.x()*.4
        self.el=min(89.9,max(-85 if self.detail else 3,self.el+d.y()*.4))
        self.update()

    def mouseReleaseEvent(self,event):
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if (self.start-event.position()).manhattanLength()<4:
            for i,p in self.labels:
                if (event.position()-p).manhattanLength()<28:
                    self.chosen.emit(i)
                    break

    def wheelEvent(self,event):
        self.zoom=max(.4,min(4,self.zoom*1.12**(event.angleDelta().y()/120)))
        self.update()

    def paintEvent(self,event):
        w,h=self.width(),self.height()
        b=self.robot
        a,e=radians(self.az),radians(self.el)
        right=np.array([-sin(a),cos(a),0])
        up=np.array([-sin(e)*cos(a),-sin(e)*sin(a),cos(e)])
        eye=np.cross(right,up)
        rot=np.array([right,-up,eye])
        if self.detail:
            s=leg_frames(self.selected,b.angles[self.selected],0)['shin']
            # Camera expressed along the lever pivot, pad down on screen.
            rot=rot@np.array([[1,0,0],[0,0,1],[0,1,0]])@s[:3,:3].T
            center=(s@[-84,-134,14,1])[:3]+[0,0,b.height]
            scale=min(w/65,h/87)*self.zoom
        else:
            center=[0,0,(b.height+85)*.5]
            extent = max(268,max(np.linalg.norm(fk(i,a)[:2]) for i,a in enumerate(b.angles)))
            scale=min((w-100)/(2*extent),h/(2*extent*sin(e)+(b.height+125)*cos(e)+56))*self.zoom
        projection=matrix(rot*scale,center,[w*.5,h*.5,0])
        def pt(p):
            return QPointF(*(projection@[*p,1])[:2])
        painter=QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        grad=QLinearGradient(0,0,0,h)
        grad.setColorAt(0,QColor('#141f2e'))
        grad.setColorAt(1,QColor('#233448'))
        painter.fillRect(self.rect(),grad)
        self.labels=[]
        if not self.detail:
            if hasattr(self,'draw_floor'):
                self.draw_floor(painter,pt)
            else:
                for i in range(-1000,1001,25):
                    painter.setPen(QPen(QColor(122,161,190,48 if i%100==0 else 19),.8))
                    painter.drawLine(pt([i,-1000,0]),pt([i,1000,0]))
                    painter.drawLine(pt([-1000,i,0]),pt([1000,i,0]))
            shadow=QRadialGradient(pt([0,0,0]),185*scale)
            shadow.setColorAt(0,QColor(1,9,18,176))
            shadow.setColorAt(1,QColor(1,9,18,0))
            painter.setBrush(shadow)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(pt([0,0,0]),185*scale,185*scale)
            for i,c in enumerate(b.contacts):
                x,y,_=fk(i,b.angles[i])
                pos=pt([x,y,0])
                color=RED if c.excess>.001 else MINT if c.closed else '#95adc9'
                painter.setPen(QPen(QColor(color),1.5))
                shade=QColor(color)
                shade.setAlpha(55 if c.closed else 14)
                painter.setBrush(shade)
                painter.drawEllipse(pos,22*scale,max(2,22*scale*sin(e)))
                side=1 if pos.x()>w*.5 else -1
                px=pos.x()+side*(22*scale+20)
                py=pos.y()+5
                if 0 <= pos.x() <= w and 0 <= pos.y() <= h:
                    self.labels.append((i,QPointF(min(w-17,max(17,px)),min(h-12,max(12,py)))))
        factor=2
        image=self.renderer.draw(w*factor,h*factor,np.diag([factor,factor,factor,1])@projection,
                                 parts(b,self.selected,self.detail),scale*factor)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(self.rect(),image)
        painter.setFont(QFont("Helvetica Neue",12,QFont.Weight.Bold))
        for i,p in self.labels:
            rect=QRectF(p.x()-16,p.y()-11,32,22)
            sel=i==self.selected
            painter.setBrush(QColor(GOLD if sel else '#112030'))
            painter.setPen(QPen(QColor(GOLD if sel else '#506780'),1))
            painter.drawRoundedRect(rect,5,5)
            painter.setPen(QColor('#101925' if sel else '#cbd9e7'))
            painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,LEGS[i])
        if self.detail:
            painter.setPen(QColor('#b8c9dc'))
            painter.drawText(20,29,f'{LEGS[self.selected]}    /    Guard and shin hidden')
            c=b.contacts[self.selected]
            painter.setPen(QColor(RED if c.excess>.001 else MINT if c.closed else GOLD))
            painter.drawText(20,51,f'{c.state}    /    {c.travel:.2f} mm travel')
            if w>560 and .8<self.zoom<1.2 and abs(self.az+20)<20 and abs(self.el-9)<20:
                for text,point,offset in [('Switch',[-85,-110,18],-12),('Lever',[-85,-118,26],17),
                                          ('Sliding tip',[-83,-148,14],0)]:
                    base=pt((s@[*point,1])[:3]+[0,0,b.height])
                    anchor=QPointF(w*.78,base.y()+offset)
                    painter.setPen(QPen(QColor('#b1c6dc'),1))
                    painter.drawLine(base,anchor)
                    painter.drawEllipse(base,2,2)
                    painter.drawText(anchor+QPointF(8,4),text)
        else:
            origin=QPointF(52,h-48)
            for j,(letter,color) in enumerate(zip('XYZ',['#ff8477',MINT,'#83baff'])):
                v=QPointF(*rot[:2,j])
                if v.manhattanLength()<.12: continue
                painter.setPen(QPen(QColor(color),2))
                painter.drawLine(origin,origin+v*24)
                painter.drawText(origin+v*33+QPointF(-4,4),letter)
        painter.end()
