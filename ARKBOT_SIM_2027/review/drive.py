"""Local joystick and keyboard drive window for both ARKBOT gait profiles."""
import os
import sys
from time import monotonic
from math import degrees, hypot
import numpy as np
if __package__:
    from .movement import legacy_ik, LinkedView
else:
    from movement import legacy_ik, LinkedView
from arkbot.steering import Walker, DT, rotation, normalized
from arkbot.model import LEGS
from arkbot.gui import open_library, STYLE, layout, panel, button, label
from arkbot.branding import BrandBadge
from arkbot.palette import CYAN, ORANGE, RED, HOT, SILVER, FIELD, LINE
from PySide6.QtCore import Qt, QPointF, QTimer, QEvent, QRectF
from PySide6.QtGui import QPainter, QPen, QColor, QPolygonF, QFont
from PySide6.QtWidgets import QApplication, QWidget, QComboBox


def deadzone(x,y,threshold):
    length=hypot(x,y)
    if length<=threshold:
        return np.zeros(2)
    return np.array([x,y])*min(1.,(length-threshold)/(1-threshold))/length


class Stick(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(148,148)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.value=np.zeros(2)
        self.down=False

    def mousePressEvent(self,event):
        if event.button()!=Qt.MouseButton.LeftButton:return
        self.down=True
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self,event):
        if not self.down:return
        offset=event.position()-QPointF(74,74)
        self.set_value(deadzone(offset.x()/53,offset.y()/53,.08))

    def set_value(self,v):
        if not np.array_equal(self.value,v):
            self.value=v
            self.update()

    def reset(self):
        self.down=False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.set_value(np.zeros(2))

    def mouseReleaseEvent(self,event):
        self.reset()

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        center=QPointF(74,74)
        p.setBrush(QColor(FIELD))
        p.setPen(QPen(QColor('#586875'),1.5))
        p.drawEllipse(center,68,68)
        p.setPen(QPen(QColor(LINE),1))
        p.drawEllipse(center,42,42)
        p.drawLine(15,74,133,74)
        p.drawLine(74,15,74,133)
        p.setPen(QPen(QColor(SILVER),2))
        for _ in range(4):
            p.drawPolyline(QPolygonF([QPointF(69,21),QPointF(74,16),QPointF(79,21)]))
            p.translate(center)
            p.rotate(90)
            p.translate(-center)
        grip=center+QPointF(*(self.value*50))
        p.setPen(QPen(QColor('#aa4b10'),5))
        p.drawLine(center,grip)
        p.setBrush(QColor(ORANGE))
        p.setPen(QPen(QColor('#ffac68'),2))
        p.drawEllipse(grip,16,16)
        p.setBrush(QColor('#b04000'))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(grip,5,5)
        p.end()


class Gamepad:
    """Optional SDL joystick polling. The hidden SDL event pump has no window or audio."""
    def __init__(self):
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT","1")
        os.environ.setdefault("SDL_VIDEODRIVER","dummy")
        os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS","1")
        import pygame
        self.pg=pygame
        pygame.display.init()
        pygame.joystick.init()
        pygame.event.pump()
        pygame.event.clear()
        if pygame.joystick.get_count()==0:raise RuntimeError('No controller detected')
        self.device=pygame.joystick.Joystick(0)
        self.device.init()
        if self.device.get_numaxes()<2:raise RuntimeError('Two axes required')
        self.armed=False

    def read(self):
        dev=self.device
        for event in self.pg.event.get():
            if event.type==self.pg.JOYDEVICEREMOVED and event.instance_id==dev.get_instance_id():
                raise RuntimeError('Controller disconnected')
        if not self.pg.joystick.get_count():raise RuntimeError('Controller disconnected')
        xy=deadzone(dev.get_axis(0),dev.get_axis(1),.16)
        if not np.any(xy):self.armed=True
        return xy if self.armed else np.zeros(2)


class FloorView(LinkedView):
    def paintEvent(self,event):
        # Preserve a world-fixed camera orientation as the chassis turns.
        az=self.az
        if not self.follow:self.az-=self.robot.bearing
        try:super().paintEvent(event)
        finally:self.az=az

    def draw_floor(self,p,pt):
        b=self.robot
        rot=rotation(b.heading).T
        def ground(x,y):
            return pt([*(rot@([x,y]-b.xy)),0])
        cx,cy=(np.floor(b.xy/100)*100).astype(int)
        for d in range(-1100,1101,25):
            p.setPen(QPen(QColor(144,169,186,70 if d%100==0 else 22),.9))
            p.drawLine(ground(cx+d,cy-1100),ground(cx+d,cy+1100))
            p.drawLine(ground(cx-1100,cy+d),ground(cx+1100,cy+d))
        p.setPen(QPen(QColor(ORANGE),2.3,Qt.PenStyle.DashLine))
        if len(b.path)>1:p.drawPolyline(QPolygonF([ground(*a) for a in b.path]))
        p.setPen(QPen(QColor(ORANGE),2))
        p.drawPolyline(QPolygonF([pt([236,14,0]),pt([257,0,0]),pt([236,-14,0])]))


class Drive(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('ARKBOT  |  Joystick drive')
        self.setObjectName('root')
        self.setStyleSheet(STYLE)
        size=self.screen().availableGeometry()
        self.resize(min(size.width()-32,1340),min(size.height()-55,820))
        self.models=[Walker(legacy_ik(124,80,-100)),Walker()]
        self.keys=set()
        self.pad=None
        self.rate=1.
        self.paused=False
        self.chosen=0
        root=layout(self,True,12,10)
        header=layout()
        root.addLayout(header)
        header.addWidget(BrandBadge())
        label(header,'   Joystick drive','title',1)
        self.cameras={n:button(header,n,lambda n=n:self.camera(n),True)
                      for n in ('Chase','Top','Side')}
        self.cameras['Chase'].setChecked(True)
        from arkbot.inspector import Inspector
        self.inspect_button = button(header,'Servos && IK',lambda:self.inspector.toggle(),True)
        self.inspector = Inspector(self,self.inspect_button,self.select)
        self.browse=button(header,'Movements',self.open_movements)
        button(header,'Reset',self.reset)
        self.pause=button(header,'Pause',self.toggle)
        self.pause.setObjectName('play')
        pair=layout(space=10)
        root.addLayout(pair,1)
        self.cards=[]
        self.views=[]
        for i,robot in enumerate(self.models):
            card=panel(pair,pad=10,weight=1)
            row=layout()
            card.addLayout(row)
            label(row,'2027 gait' if i else 'v2.0.1 gait adaptation','title',1)
            stage=label(row,'Ready')
            stage.setStyleSheet('color:'+HOT+';font-weight:600;')
            label(card,('RR → FL → RL → FR    ·    23 mm lift' if i else
                        'FL → RR → FR → RL    ·    40 mm lift')+'    ·    2.72 s cycle','small')
            v=FloorView(robot)
            v.setMinimumSize(352,208)
            v.chosen.connect(self.select)
            card.addWidget(v,1)
            self.views.append(v)
            row=layout()
            card.addLayout(row)
            buttons=[button(row,k,lambda j=j:self.select(j),weight=1) for j,k in enumerate(LEGS)]
            info=label(card,'','small')
            self.cards.append((buttons,stage,info))
        self.views[0].other,self.views[1].other=self.views[::-1]
        self.camera('Chase')
        console=panel(root,False,pad=8)
        self.stick=Stick()
        console.addWidget(self.stick)
        inputs=layout(vertical=True,space=5)
        console.addLayout(inputs,2)
        label(inputs,'DRAG TO DRIVE','heading')
        label(inputs,'Up / down to walk    ·    Left / right to steer')
        label(inputs,'W S   walk      A D   turn      Q E   strafe','small')
        label(inputs,'Release to settle    ·    Space to pause','small')
        choices=layout()
        inputs.addLayout(choices)
        self.strafe=button(choices,'Strafe mode',lambda:None,True)
        self.gamepad=button(choices,'Gamepad',self.connect_pad,True)
        choices.addStretch()
        readouts=layout(vertical=True,space=6)
        console.addLayout(readouts,2)
        self.status=label(readouts,'','heading')
        self.speed=label(readouts,'','title')
        self.position=label(readouts,'','small')
        self.angle=label(readouts,'','small')
        self.scale=QComboBox()
        self.scale.addItems(['0.5× simulation','1× simulation','1.5× simulation','2× simulation'])
        self.scale.setCurrentIndex(1)
        self.scale.currentIndexChanged.connect(self.change_rate)
        readouts.addWidget(self.scale)
        self.hint=label(root,'Shared foot planner   ·   Floor grid 25 mm   ·   Select a foot for joint angles   ·   Simulated contact only','small')
        for w in self.findChildren(QWidget):
            if not isinstance(w,QComboBox):w.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFocus()
        self.last=monotonic()
        self.remainder=0.
        self.timer=QTimer(self)
        self.timer.setInterval(30)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.draw()
        self.timer.start()

    def open_movements(self):
        self.resume_from_library = not self.paused
        open_library(self, self.toggle if self.resume_from_library else None)
        self.library.drive = self

    def change_rate(self,index):
        self.rate=(.5,1.,1.5,2.)[index]
        self.setFocus()

    def connect_pad(self):
        self.release_controls()
        if not self.gamepad.isChecked():
            self.pad=None
            self.hint.setText('Controller off   ·   Use the on-screen stick or keyboard')
            return
        try:
            self.pad=Gamepad()
            self.hint.setText('Centre the stick to arm   ·   '+self.pad.device.get_name()[:46])
        except Exception as e:self.pad_error(e)

    def pad_error(self,error):
        self.pad=None
        self.gamepad.setChecked(False)
        self.release_controls()
        self.hint.setText(str(error)[:70]+'   ·   On-screen stick and keyboard available')

    def camera(self,name):
        for n,b in self.cameras.items():b.setChecked(n==name)
        for v in self.views:
            v.follow=name=='Chase'
            v.camera('Orbit' if v.follow else name)
            if name=='Chase':v.az,v.el=166,37
            if name=='Top':v.az=180

    def select(self,i):
        self.chosen=i
        for v in self.views:v.selected=i
        self.draw()

    def release_controls(self):
        self.keys.clear()
        self.stick.reset()
        if self.pad:self.pad.armed=False

    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type()==QEvent.Type.ActivationChange and not self.isActiveWindow() and hasattr(self,'stick'):
            self.release_controls()

    def toggle(self):
        self.paused=not self.paused
        self.release_controls()
        self.stick.setEnabled(not self.paused)
        self.pause.setText('Resume' if self.paused else 'Pause')
        self.last=monotonic()
        self.draw()

    def reset(self):
        self.release_controls()
        for r in self.models:r.reset()
        self.remainder=0.
        self.draw()

    def keyPressEvent(self,event):
        if event.isAutoRepeat():return
        code=event.key()
        if code==Qt.Key.Key_Space:self.toggle()
        elif code==Qt.Key.Key_Escape:self.release_controls()
        elif not self.paused:self.keys.add(code)

    def keyReleaseEvent(self,event):
        if not event.isAutoRepeat():self.keys.discard(event.key())

    def command(self):
        if not self.isActiveWindow() or self.paused:return np.zeros(3)
        def key(k):return int(getattr(Qt.Key,'Key_'+k) in self.keys)
        if self.stick.down:
            x,y=self.stick.value
        else:
            x=key('D')+key('Right')-key('A')-key('Left')
            y=key('S')+key('Down')-key('W')-key('Up')
            if self.pad and not (x or y):
                try:x,y=self.pad.read()
                except Exception as e:self.pad_error(e)
            self.stick.set_value(np.array([x,y])/max(1.,hypot(x,y)))
        lateral=key('Q')-key('E')
        if self.strafe.isChecked():return normalized([-y,lateral-x,0])
        return normalized([-y,lateral,-x])

    def tick(self):
        now=monotonic()
        dt=min(.12,now-self.last)
        self.last=now
        if self.paused:return
        command=self.command()
        if not np.any(command) and all(r.stage=='Ready' for r in self.models):return
        self.remainder+=dt*self.rate
        while self.remainder>=DT:
            for r in self.models:r.step_drive(command)
            self.remainder-=DT
            if any(r.fault for r in self.models):
                self.toggle()
                return
        self.draw()

    def draw(self):
        for robot,v,(buttons,stage,info) in zip(self.models,self.views,self.cards):
            stage.setText(robot.fault or ('Paused' if self.paused else robot.stage))
            for i,(button,c) in enumerate(zip(buttons,robot.contacts)):
                tint=RED if c.excess>.001 else CYAN if c.closed else ORANGE if c.state=='Touch' else SILVER
                edge=ORANGE if self.chosen==i else LINE
                if button.property('hint')!=(tint+edge):
                    button.setProperty('hint',tint+edge)
                    button.setStyleSheet(f'color:{tint};border-color:{edge};padding:5px 1px;')
                button.setText(LEGS[i]+'  '+c.state)
            q,p,k=robot.angles[self.chosen]
            info.setText(f'{LEGS[self.chosen]}     Yaw {q:.1f}°    ·    Pitch {p:.1f}°    ·    Knee {k:.1f}°    ·    Gap {robot.contacts[self.chosen].gap:.1f} mm')
            v.update()
        r=self.models[1]
        self.inspector.sync(r,self.chosen,'Joystick   ·   2027 gait')
        self.status.setText('PAUSED' if self.paused else 'BODY VELOCITY')
        self.speed.setText(f'{hypot(*r.velocity[:2]):.1f} mm/s     {degrees(r.velocity[2]):+.1f}°/s')
        self.position.setText(f'X {r.xy[0]:.1f} mm     Y {r.xy[1]:.1f} mm')
        self.angle.setText(f'Heading {r.bearing:+.1f}°     Distance {r.distance:.1f} mm')


if __name__=='__main__':
    app=QApplication([])
    app.setStyle('Fusion')
    w=Drive()
    w.show()
    w.raise_()
    w.activateWindow()
    sys.exit(app.exec())
