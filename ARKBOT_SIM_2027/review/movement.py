"""Replay the normal forward cycle from amuthesan/ARKBOT 50c6ee4 and Robot.step.

Firmware references in src/main.cpp: initKinematicsSites 591, cartesian_to_polar
608, set_site 667, kinematicsTask 724, stand 839, step_forward 880.
Both previews use the same 2027 CAD and ideal geometric angles. No motor I/O.
"""
import sys
from math import atan2, acos, hypot, degrees, cos, sin, radians
from time import monotonic
import numpy as np
if __package__:
    from .compare import TransferRobot, OLD_ORDER
else:
    from compare import TransferRobot, OLD_ORDER
from arkbot.model import Robot, LEGS, support, fk
from arkbot.gui import open_library, launch_drive, layout, label, panel, button, STYLE
from arkbot.view import View
from arkbot.branding import BrandBadge
from arkbot.palette import CYAN, ORANGE, RED, HOT, SILVER, LINE
from PySide6.QtWidgets import QApplication, QWidget, QComboBox, QSlider
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QShortcut, QKeySequence


def legacy_ik(x, y, z):
    v = hypot(x, y) - 72.5
    length = hypot(v, z)
    def angle(c):
        return acos(max(-1., min(1., c)))
    beta = angle((84**2 + 145**2 - length**2)/(2*84*145))
    alpha = atan2(z, v) + angle((84**2 - 145**2 + length**2)/(2*84*length))
    return degrees(atan2(y, x)), degrees(alpha), 180-degrees(beta)


def legacy_cycle():
    # Site order is FR, RR, FL, RL. Normal stand preserves initKinematicsSites Y.
    sites = np.array([[124., y, -100.] for y in (80,80,0,0)])
    initial = sites.copy()
    frames = []

    def move(target, speed, name):
        delta = target - sites
        length = np.linalg.norm(delta, axis=1)
        count = int(np.ceil(length.max()/speed))
        start = sites.copy()
        for tick in range(count):
            f = np.minimum(1., tick*speed/np.maximum(1.e-9,length))
            frames.append((start+delta*f[:,None],name))
        sites[:] = target

    def swing(index, goal):
        start = sites[index,1]
        for y,z,stage in [(start,-60,'lift'),(goal,-60,'swing'),(goal,-100,'lower')]:
            target = sites.copy()
            target[index] = (124,y,z)
            move(target,10,OLD_ORDER[index]+'  ·  '+stage)

    for first,second,body_y in [(2,1,(0,160,80,80)),(0,3,(80,80,0,160))]:
        swing(first,160)
        target = sites.copy()
        target[:,1] = body_y
        move(target,4,'Body transfer')
        swing(second,0)
    assert len(frames)==136 and np.array_equal(sites,initial)
    return frames


class Legacy(Robot):
    sites = legacy_cycle()
    seconds = len(sites)*.020

    def step(self,phase):
        sites,self.stage=self.sites[int((phase%1)*len(self.sites))]
        # Fit one fixed flat floor to the typical support pose on the new CAD.
        bottom,axis=support(legacy_ik(124,80,-100))
        self.height=-bottom-.50*axis
        self.angles=np.array([legacy_ik(*sites[OLD_ORDER.index(k)]) for k in LEGS])
        self.update()


class LinkedView(View):
    """Keep both cameras at the same scale even as the foot span changes."""
    def paintEvent(self,event):
        zoom=self.zoom
        e=radians(self.el)
        h=self.robot.height
        extent=max(268,max(np.linalg.norm(fk(i,a)[:2]) for i,a in enumerate(self.robot.angles)))
        def scale(r,height):
            return min((self.width()-100)/(2*r),self.height()/(2*r*sin(e)+(height+125)*cos(e)+56))
        self.zoom=zoom*scale(318.,70.)/scale(extent,h)
        try:
            super().paintEvent(event)
        finally:
            self.zoom=zoom

    def sync(self):
        self.other.az,self.other.el,self.other.zoom=self.az,self.el,self.zoom
        self.other.update()

    def mouseMoveEvent(self,event):
        super().mouseMoveEvent(event)
        self.sync()

    def wheelEvent(self,event):
        super().wheelEvent(event)
        self.sync()


class Movement(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('ARKBOT  |  Original vs current walk')
        self.setObjectName('root')
        self.setStyleSheet(STYLE)
        screen=self.screen().availableGeometry()
        self.resize(min(1380,screen.width()-36),min(790,screen.height()-58))
        self.elapsed=0.
        self.rate=1.
        self.locked=True
        self.last=monotonic()
        self.models=[Legacy(),Robot()]
        self.leg=0
        root=layout(self,True,14,12)
        top=layout()
        root.addLayout(top)
        top.addWidget(BrandBadge())
        label(top,'   Forward walk','title',1)
        self.cameras={n:button(top,n,lambda n=n:self.camera(n),True) for n in ('Orbit','Top','Side')}
        self.cameras['Orbit'].setChecked(True)
        from arkbot.inspector import Inspector
        self.inspect_button = button(top,'Servos && IK',lambda:self.inspector.toggle(),True)
        self.inspector = Inspector(self,self.inspect_button,self.select)
        button(top,'Movements',lambda:open_library(self,lambda:self.toggle() if self.timer.isActive() else None))
        button(top,'Joystick',self.open_drive)
        self.selector=QComboBox()
        self.selector.addItems(['Current simulator','Trial · shift before lift'])
        top.addWidget(self.selector)
        pair=layout(space=12)
        root.addLayout(pair,1)
        self.panels=[]
        self.views=[]
        for j,robot in enumerate(self.models):
            box=panel(pair,pad=12,weight=1)
            head=layout()
            box.addLayout(head)
            title=label(head,'Original   /   v2.0.1' if j==0 else 'Current   /   2027','title',1)
            stage=label(head,'')
            stage.setStyleSheet('color:'+HOT+';font-weight:600;')
            if j==0:
                label(box,'2.72 s cycle    ·    40 mm lift    ·    FL → RR → FR → RL','small')
            else:
                self.cadence=label(box,'','small')
            view=LinkedView(robot)
            view.chosen.connect(self.select)
            box.addWidget(view,1)
            self.views.append(view)
            line=layout()
            box.addLayout(line)
            switches=[button(line,k,lambda i=i:self.select(i),weight=1) for i,k in enumerate(LEGS)]
            info=label(box,'','small')
            self.panels.append((title,stage,switches,info))
        self.views[0].other,self.views[1].other=self.views[::-1]
        controls=layout()
        root.addLayout(controls)
        self.play=button(controls,'Pause',self.toggle)
        self.play.setObjectName('play')
        self.play.setFixedWidth(92)
        button(controls,'Restart',self.restart)
        self.sync=button(controls,'Match cycles',self.change_sync,True)
        self.sync.setChecked(True)
        self.sync.setToolTip('Match the current gait to the original cadence. Uncheck for the 4-second preview.')
        self.timeline=QSlider(Qt.Orientation.Horizontal)
        self.timeline.setRange(0,1000)
        self.timeline.valueChanged.connect(self.scrub)
        self.timeline.sliderPressed.connect(lambda:self.toggle() if self.timer.isActive() else None)
        controls.addWidget(self.timeline,1)
        self.time=label(controls,'')
        self.time.setFixedWidth(90)
        self.speed=QComboBox()
        self.speed.addItems(['0.25×','0.5×','1×','1.5×'])
        self.speed.setCurrentIndex(2)
        self.speed.currentIndexChanged.connect(self.change_speed)
        controls.addWidget(self.speed)
        self.selector.currentIndexChanged.connect(self.swap)
        hint=label(root,'Both use the 2027 CAD and simulated switches.  Cyan = closed     ·     Grey = open     ·     Red = overtravel     |     Space pauses     ·     Drag either view to orbit','small')
        hint.setWordWrap(True)
        self.shortcut=QShortcut(QKeySequence('Space'),self)
        self.shortcut.activated.connect(self.toggle)
        self.timer=QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.tick)
        self.draw()
        self.last=monotonic()
        self.timer.start()

    def open_drive(self):
        if self.timer.isActive():self.toggle()
        launch_drive()

    def camera(self,name):
        for n,b in self.cameras.items():b.setChecked(n==name)
        for view in self.views:view.camera(name)

    def select(self,i):
        self.leg=i
        for view in self.views:view.selected=i
        self.draw()

    def swap(self,i):
        self.views[1].robot=self.models[1]=TransferRobot() if i else Robot()
        self.panels[1][0].setText('Trial   /   Shift before lift' if i else 'Current   /   2027')
        self.draw()

    def change_speed(self,i):
        self.rate=(.25,.5,1.,1.5)[i]

    @property
    def period(self):
        return Legacy.seconds if self.locked else 4.0

    def change_sync(self):
        self.locked=self.sync.isChecked()
        self.restart()

    def toggle(self):
        if self.timer.isActive():
            self.timer.stop()
            self.play.setText('Play')
        else:
            self.play.setText('Pause')
            self.last=monotonic()
            self.timer.start()

    def restart(self):
        self.last=monotonic()
        self.elapsed=0.
        self.draw()

    def scrub(self,value):
        if self.timer.isActive():self.toggle()
        self.elapsed=self.period*(int(self.elapsed/self.period)+min(value/1000, .999999))
        self.draw()

    def tick(self):
        now=monotonic()
        self.elapsed+=(now-self.last)*self.rate
        self.last=now
        self.draw()

    def draw(self):
        period=self.period
        phase_now=(self.elapsed/period)%1.
        self.cadence.setText(f'{period:.2f} s cycle    ·    23 mm lift    ·    RR → FL → RL → FR')
        self.time.setText(f'{phase_now*period:.2f} / {period:.2f} s')
        self.timeline.blockSignals(True)
        self.timeline.setValue(round(phase_now*1000))
        self.timeline.blockSignals(False)
        for j,(robot,view,widgets) in enumerate(zip(self.models,self.views,self.panels)):
            title,stage,switches,info=widgets
            phase=phase_now if j else (self.elapsed/Legacy.seconds)%1
            robot.step(phase)
            action=robot.stage if j==0 else self.current_stage(phase)
            stage.setText(f'{action}    {int(phase*100):02d}%')
            for k,(control,c) in enumerate(zip(switches,robot.contacts)):
                color=RED if c.excess>.001 else CYAN if c.closed else ORANGE if c.state=='Touch' else SILVER
                edge=ORANGE if k==self.leg else LINE
                control.setStyleSheet(f'color:{color}; border-color:{edge};padding:6px 1px;')
                control.setText(LEGS[k]+'  '+c.state)
            q,p,knee=robot.angles[self.leg]
            info.setText(f'{LEGS[self.leg]}     Yaw {q:.1f}°    ·    Pitch {p:.1f}°    ·    Knee {knee:.1f}°    ·    Gap {robot.contacts[self.leg].gap:.1f} mm')
            view.update()

        profile = 'Weight transfer' if self.selector.currentIndex() else '2027 gait'
        self.inspector.sync(self.models[1],self.leg,f'{profile}   ·   {phase_now*period:.2f} s')

    def current_stage(self,phase):
        part=(phase*4)%1
        if self.selector.currentIndex():
            if part<.30:return 'Body transfer'
            part=(part-.30)/.70
        return ('RR','FL','RL','FR')[int(phase*4)]+('  ·  lift' if part<.5 else '  ·  lower')


if __name__=='__main__':
    app=QApplication([])
    app.setStyle('Fusion')
    window=Movement()
    window.show()
    sys.exit(app.exec())
