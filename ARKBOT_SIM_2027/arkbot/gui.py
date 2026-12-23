import csv
from time import monotonic
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QWidget,QLabel,QPushButton,QDoubleSpinBox,QSlider,
                              QHBoxLayout,QVBoxLayout,QFrame,QFileDialog,QScrollArea)
from .model import support, ik, Robot, LEGS, NAMES, LIMITS, PRESETS, HYST, fk, planted
from .view import View, MINT, GOLD, RED

STYLE = """
QWidget { color: #e4ebf5; font-family: "Helvetica Neue", sans-serif; font-size: 13px; }
QWidget#root {background:#0c1420;}
QFrame#panel {background:#142030; border:1px solid #26374c; border-radius:12px;}
QLabel#brand {font-weight:800; letter-spacing:2px; font-size:21px; color:#ffbb58;}
QLabel#title {font-size:18px; font-weight:600;}
QLabel#small {color:#9fb4cb; font-size:12px;}
QLabel#heading {font-weight:700; color:#9cb3ce; font-size:11px; letter-spacing:1.5px;}
QPushButton {background:#202f43; border:1px solid #34465c; border-radius:6px; padding:7px 11px; font-weight:500;}
QPushButton:hover {background:#314960;}
QPushButton:checked {background:#33445a; color:#ffbe61; border-color:#d19b53;}
QPushButton#play {background:#ffb54d; color:#192233; font-weight:700; border:none; padding:8px 18px;}
QPushButton#play:hover {background:#ffd490;}
QDoubleSpinBox {border:1px solid #34495e; background:#0f1a29; border-radius:5px; padding:5px 3px; color:#e6edf6;}
QSlider::groove:horizontal {height:4px; background:#36495e; border-radius:2px;}
QSlider::sub-page:horizontal {background:#e3a64f; border-radius:2px;}
QSlider::handle:horizontal {width:12px; margin:-4px 0; border-radius:6px; background:#ffc573;}
QScrollArea, QScrollArea > QWidget > QWidget {background:transparent; border:none;}
QScrollBar:vertical {width:6px;background:#132030;}
QScrollBar::handle:vertical {background:#445975; border-radius:3px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
"""


def layout(parent=None,vertical=False,pad=0,space=8):
    row=(QVBoxLayout if vertical else QHBoxLayout)(parent)
    row.setContentsMargins(pad,pad,pad,pad)
    row.setSpacing(space)
    return row


def panel(parent,vertical=True,pad=14,weight=0):
    frame=QFrame()
    frame.setObjectName('panel')
    parent.addWidget(frame,weight)
    return layout(frame,vertical,pad,9)


def label(row,text,style='',weight=0):
    w=QLabel(text)
    w.setObjectName(style)
    row.addWidget(w,weight)
    return w


def button(row,text,callback,check=False,weight=0):
    w=QPushButton(text)
    w.setCheckable(check)
    w.clicked.connect(lambda:callback())
    row.addWidget(w,weight)
    return w


class Control(QWidget):
    changed=Signal(float)

    def __init__(self,row,name,lo,hi,unit,step=.1):
        super().__init__()
        row.addWidget(self)
        line=layout(self)
        self.tag=label(line,name)
        self.tag.setFixedWidth(60)
        self.bar=QSlider(Qt.Orientation.Horizontal)
        self.bar.setRange(round(lo/step),round(hi/step))
        line.addWidget(self.bar,1)
        self.box=QDoubleSpinBox()
        self.box.setRange(lo,hi)
        self.box.setDecimals(2 if step<.1 else 1)
        self.box.setSingleStep(step)
        self.box.setSuffix(unit)
        self.box.setFixedWidth(101)
        self.box.setKeyboardTracking(False)
        self.box.setAlignment(Qt.AlignmentFlag.AlignRight)
        line.addWidget(self.box)
        self.step=step
        self.bar.valueChanged.connect(lambda v:self.changed.emit(v*step))
        self.box.valueChanged.connect(self.changed.emit)

    def set(self,v):
        for w,value in ((self.bar,round(v/self.step)),(self.box,float(v))):
            w.blockSignals(True)
            w.setValue(value)
            w.blockSignals(False)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName('root')
        self.setWindowTitle('Quadruped - ARKBOT  |  Kinematics')
        self.setStyleSheet(STYLE)
        self.resize(min(1250,self.screen().availableGeometry().width()-30),min(825,self.screen().availableGeometry().height()-50))
        self.bot=Robot()
        self.selected=0
        self.phase=None
        self.timer=QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.tick)
        root=layout(self,True,16,12)
        header=layout()
        root.addLayout(header)
        label(header,"ARKBOT","brand")
        header.addSpacing(9)
        label(header,"Quadruped kinematics","title")
        header.addStretch()
        for name in PRESETS:
            button(header,name,lambda name=name:self.preset(name))
        button(header,'Joystick',self.open_drive)
        self.walk=button(header,'Play walk',self.toggle)
        self.walk.setObjectName('play')
        body=layout(space=12)
        root.addLayout(body,1)
        left=layout(vertical=True,space=12)
        body.addLayout(left,1)
        viewport=panel(left,pad=10,weight=1)
        tools=layout()
        viewport.addLayout(tools)
        self.cameras={name:button(tools,name,lambda n=name:self.camera(n),True)
                      for name in ('Orbit','Side','Top','Switch')}
        self.cameras['Orbit'].setChecked(True)
        tools.addStretch()
        label(tools,'Drag to orbit   ·   Scroll to zoom','small')
        self.view=View(self.bot)
        viewport.addWidget(self.view,1)
        self.view.chosen.connect(self.select)
        time=layout()
        viewport.addLayout(time)
        label(time,'WALK CYCLE','heading')
        self.cycle=QSlider(Qt.Orientation.Horizontal)
        self.cycle.setRange(0,1000)
        self.cycle.valueChanged.connect(self.scrub)
        time.addWidget(self.cycle,1)
        self.percent=label(time,'0%')
        self.percent.setFixedWidth(42)
        self.speed=QDoubleSpinBox()
        self.speed.setRange(.2,2)
        self.speed.setSingleStep(.2)
        self.speed.setDecimals(1)
        self.speed.setValue(1.)
        self.speed.setSuffix(' ×')
        time.addWidget(self.speed)
        sensors=panel(left)
        row=layout()
        sensors.addLayout(row)
        label(row,'FOOT LIMIT SWITCHES','heading')
        row.addStretch()
        self.count=label(row,'')
        row=layout(space=12)
        sensors.addLayout(row)
        self.readings=[]
        for i,name in enumerate(LEGS):
            card=layout(vertical=True,space=4)
            row.addLayout(card,1)
            select=button(card,name,lambda i=i:self.select(i),True)
            state=label(card,'')
            value=label(card,'','small')
            state.setAlignment(Qt.AlignmentFlag.AlignCenter)
            value.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.readings.append((select,state,value))
        right=QScrollArea()
        right.setWidgetResizable(True)
        right.setFixedWidth(352)
        body.addWidget(right)
        inside=QWidget()
        right.setWidget(inside)
        stack=layout(inside,True,0,12)
        pose=panel(stack)
        row=layout()
        pose.addLayout(row)
        self.name=label(row,'','title',1)
        button(row,'Export CSV',self.export)
        row=layout()
        pose.addLayout(row)
        self.selectors=[button(row,k,lambda i=i:self.select(i),True,1) for i,k in enumerate(LEGS)]
        label(pose,'FOOT TARGET   /   INVERSE KINEMATICS','heading')
        label(pose,'Body frame   ·   X forward, Y left, Z up','small')
        self.xyz=[]
        for j,(name,lo,hi) in enumerate([('X',-410,410),('Y',-410,410),('Z',-210,270)]):
            c=Control(pose,name,lo,hi,' mm')
            c.changed.connect(lambda v,j=j:self.edit(j,v,True))
            self.xyz.append(c)
        row=layout()
        pose.addLayout(row)
        button(row,'Lift 15 mm',lambda:self.foot(True),weight=1)
        button(row,'Plant foot',lambda:self.foot(False),weight=1)
        label(pose,'JOINT ANGLES   /   FORWARD KINEMATICS','heading')
        self.joints=[]
        for j,(name,(lo,hi)) in enumerate(zip(('Yaw','Pitch','Knee'),LIMITS)):
            c=Control(pose,name,lo,hi,'°')
            c.changed.connect(lambda v,j=j:self.edit(j,v,False))
            self.joints.append(c)
        self.status=label(pose,'','small')
        self.status.setMinimumHeight(34)
        self.status.setWordWrap(True)
        ground=panel(stack)
        label(ground,'FLOOR & SWITCH SETTINGS','heading')
        self.height=Control(ground,'Height',10,230,' mm',.01)
        self.height.changed.connect(self.set_height)
        self.trigger=Control(ground,'Trigger',.15,.6,' mm',.01)
        self.trigger.changed.connect(self.set_trigger)
        self.info=label(ground,'','small')
        self.info.setWordWrap(True)
        row=layout()
        ground.addLayout(row)
        button(row,'Touch floor',lambda:self.set_gap(0),weight=1)
        button(row,'Press switch',lambda:self.set_gap(.5),weight=1)
        stack.addStretch()
        self.refresh()

    def open_drive(self):
        self.stop()
        launch_drive()

    def camera(self,which):
        self.view.camera(which)
        for n,w in self.cameras.items():w.setChecked(n==which)

    def select(self,i):
        self.selected=self.view.selected=i
        self.refresh()

    def stop(self):
        self.timer.stop()
        self.walk.setText('Play walk')

    def manual(self):
        self.stop()
        self.phase=None

    def preset(self,name):
        self.manual()
        self.bot.preset(name)
        self.refresh()

    def toggle(self):
        if self.timer.isActive():
            self.stop()
        else:
            self.walk.setText('Pause walk')
            self.last=monotonic()
            self.timer.start()
            self.tick()

    def tick(self):
        now=monotonic()
        self.phase=((self.phase or 0)+(now-self.last)*self.speed.value()/4)%1
        self.last=now
        self.bot.step(self.phase)
        self.refresh()

    def scrub(self,v):
        self.stop()
        self.phase=v/1000
        self.bot.step(self.phase)
        self.refresh()

    def edit(self,j,v,cartesian):
        self.manual()
        i=self.selected
        if cartesian:
            target=fk(i,self.bot.angles[i])
            target[j]=v
            try:self.bot.target(i,target)
            except ValueError as error:
                self.refresh(str(error))
                return
        else:
            requested=self.bot.angles[i].copy()
            requested[j]=v
            try:
                solution=ik(i,fk(i,requested))
                if max(abs(solution-requested))>1e-4:
                    raise ValueError("Choose a pose on the outward knee branch.")
            except ValueError as error:
                self.refresh(str(error))
                return
            self.bot.angles[i]=requested
            self.bot.update()
        self.refresh()

    def foot(self,lift):
        self.manual()
        i=self.selected
        point=fk(i,self.bot.angles[i])
        try:
            if lift:self.bot.target(i,point+[0,0,15])
            else:self.bot.angles[i]=planted(i,point,self.bot.height,max(.5,self.bot.trigger))
            self.bot.update()
            self.refresh()
        except ValueError as error:self.refresh(str(error))

    def set_height(self,v):
        self.manual()
        self.bot.height=float(v)
        self.bot.update()
        self.refresh()

    def set_gap(self,depth):
        bottom,axis=support(self.bot.angles[self.selected])
        value=-bottom-(max(depth,self.bot.trigger) if depth else 0)*axis
        if not 10<=value<=230 or axis<.3:
            self.refresh("Choose a downward foot within the height range.")
            return
        self.set_height(value)

    def set_trigger(self,v):
        self.bot.trigger=v
        self.bot.update()
        self.refresh()

    def refresh(self,error=''):
        b=self.bot
        i=self.selected
        self.name.setText(NAMES[i])
        self.cycle.blockSignals(True)
        self.cycle.setValue(round((self.phase or 0)*1000))
        self.cycle.blockSignals(False)
        self.percent.setText(f'{(self.phase or 0)*100:.0f}%')
        self.height.set(b.height)
        self.trigger.set(b.trigger)
        self.info.setText(f'Release at {b.trigger-HYST:.2f} mm   ·   Travel cap 0.60 mm\nHeight moves the entire chassis.')
        for c,v in zip(self.joints,b.angles[i]):c.set(v)
        for c,v in zip(self.xyz,fk(i,b.angles[i])):c.set(v)
        self.count.setText(f'{sum(c.closed for c in b.contacts)} / 4 closed')
        for j,(c,(w,s,v)) in enumerate(zip(b.contacts,self.readings)):
            self.selectors[j].setChecked(i==j)
            w.setChecked(i==j)
            color=RED if c.excess>.001 else MINT if c.closed else GOLD if c.state=='Touch' else '#a5b8ce'
            s.setText('●  '+c.state)
            s.setStyleSheet('font-weight:600;color:'+color)
            value,unit=(c.excess,'excess') if c.excess>.001 else (c.gap,'gap') if c.gap>.0001 else (c.travel,'travel')
            v.setText(f'{value:.2f} mm {unit}')
        warning=any(c.excess>.001 for c in b.contacts)
        self.status.setText(error or ('Travel exceeded. Raise the chassis or lift the affected foot.' if warning else
                            'XYZ tracks the uncompressed pad centre. Joint edits update the target.'))
        self.status.setStyleSheet('color:'+(RED if error or warning else '#a6b9cf'))
        self.view.update()

    def export(self):
        self.stop()
        path,_=QFileDialog.getSaveFileName(self,'Export pose','ARKBOT-pose.csv','CSV files (*.csv)')
        if path:
            try:
                self.write_pose(path)
            except OSError as error:
                self.refresh(str(error))

    def write_pose(self,path):
        with open(path,'w',newline='') as f:
            writer=csv.writer(f)
            writer.writerow('leg height_mm yaw_deg pitch_deg knee_deg x_mm y_mm z_mm gap_mm travel_mm trigger_mm closed excess_mm'.split())
            for i,(a,c) in enumerate(zip(self.bot.angles,self.bot.contacts)):
                values=[self.bot.height,*a,*fk(i,a),c.gap,c.travel,self.bot.trigger,int(c.closed),c.excess]
                writer.writerow([LEGS[i]]+[round(float(v),6) for v in values])


def launch_drive():
    import sys
    from pathlib import Path
    from PySide6.QtCore import QProcess
    script=Path(__file__).resolve().parents[1]/'review'/'drive.py'
    QProcess.startDetached(sys.executable,[str(script)])
