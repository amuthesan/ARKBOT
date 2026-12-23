"""Interactive movement browser for ARKBOT. Simulation only."""
from time import monotonic
import numpy as np
from PySide6.QtCore import Qt,QTimer,QEvent
from PySide6.QtGui import QShortcut,QKeySequence
from PySide6.QtWidgets import QWidget,QLineEdit,QComboBox,QListWidget,QListWidgetItem
from .gui import STYLE,layout,panel,label,button
from .catalog import MOVES,GROUPS,DISABLED
from .motions import sample, GAITS
from .stage import Stage,Tracks,CAMERAS
from .branding import BrandBadge
from .model import LEGS,NAMES



def combo(row,items):
    box = QComboBox()
    box.addItems(items)
    row.addWidget(box)
    return box


class Library(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName('root')
        self.setWindowTitle('Quadruped - ARKBOT  |  Movement library')
        self.setStyleSheet(STYLE)
        area = self.screen().availableGeometry()
        self.resize(min(1300,area.width()-35),min(890,area.height()-45))
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(30)
        self.timer.timeout.connect(self.tick)
        self.phase = 0.
        self.clip = None
        root = layout(self,True,14,11)
        header = layout()
        root.addLayout(header)
        header.addWidget(BrandBadge())
        label(header,'   Movement library','title',1)
        label(header,'Balance and torque unverified','small')
        self.drive = None
        self.drive_button = button(header,'Joystick drive',self.open_drive)
        self.drive_button.setToolTip('Drive the walking simulator with the on-screen stick, keyboard or gamepad.')
        self.inspect_button = button(header,'Servos && IK',lambda:self.inspector.toggle(),True)
        body = layout(space=12)
        root.addLayout(body,1)
        side = panel(body,pad=11)
        side.parentWidget().setFixedWidth(265)
        row = layout()
        side.addLayout(row)
        label(row,'MOVEMENTS','heading',1)
        self.count = label(row,'','live')
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText('Find a name or number')
        side.addWidget(self.search)
        self.group = combo(side,['All categories',*GROUPS])
        self.list = QListWidget()
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for move in MOVES:
            item = QListWidgetItem(f'{move.number:02d}    {move.name}')
            if move.number in DISABLED:
                item.setFlags(Qt.ItemFlag.NoItemFlags)
                item.setText(f'{move.number:02d}    {move.name}  ·  Off')
            item.setToolTip(DISABLED.get(move.number,move.lesson))
            self.list.addItem(item)
        side.addWidget(self.list,1)
        self.empty = label(side,'No matches. Try another name.','small')
        self.empty.setWordWrap(True)
        self.reasons = label(side,'\n\n'.join(f'{i}   {reason}' for i,reason in DISABLED.items()),'small')
        self.reasons.setWordWrap(True)
        self.reasons.hide()
        self.why = button(side,'Why are 39, 46 and 47 off?',lambda:self.reasons.setVisible(self.why.isChecked()),True)
        clear = button(side,'Clear filters',self.clear_filters)
        clear.setToolTip('Clear both filters')
        right = layout(vertical=True,space=10)
        body.addLayout(right,1)
        top = panel(right,pad=12,weight=1)
        row = layout()
        top.addLayout(row)
        self.title = label(row,'','motion',1)
        self.category = label(row,'','heading')
        self.lesson = label(top,'','hint')
        self.lesson.setWordWrap(True)
        self.lesson.setMinimumHeight(33)
        self.view = Stage()
        top.addWidget(self.view,1)
        row = layout(space=6)
        top.addLayout(row)
        self.buttons = {s:button(row,s,lambda c=s:self.camera(c),True) for s in CAMERAS}
        row.addStretch()
        self.view.setToolTip('Drag to orbit  ·  Scroll to zoom')
        self.outline = button(row,'Support',self.overlay,True)
        self.outline.setToolTip('Join the closed foot switches. Orange marks the chassis centre. This outline does not predict balance.')
        self.paths = button(row,'Paths',self.overlay,True)
        self.names = button(row,'Labels',self.overlay,True)
        self.paths.setChecked(True)
        self.names.setChecked(True)
        bar = panel(right,pad=12)
        row = layout(space=6)
        bar.addLayout(row)
        self.prev = button(row,'Previous',lambda:self.move(-1))
        self.play = button(row,'Pause',self.toggle)
        self.play.setObjectName('play')
        self.play.setFixedWidth(85)
        self.next = button(row,'Next',lambda:self.move(1))
        self.mode = combo(row,['Repeat','Play all','Once'])
        self.mode.setToolTip('Play all advances through all visible results in order.')
        self.mode.activated.connect(self.play_mode)
        self.speed = combo(row,['0.1×','0.25×','0.5×','1×','1.5×','2×'])
        self.speed.setCurrentIndex(3)
        self.clock = label(row,'','',1)
        self.clock.setAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
        row = layout()
        bar.addLayout(row)
        label(row,'FOOT SWITCHES','heading')
        self.contact = label(row,'','live',1)
        label(row,'Cyan = closed   ·   Drag to inspect a frame','small')
        self.tracks = Tracks()
        bar.addWidget(self.tracks)
        row = layout()
        bar.addLayout(row)
        self.leg = label(row,'','caution')
        self.angles = label(row,'','',1)
        self.pad = label(row,'','small')
        from .inspector import Inspector
        self.inspector = Inspector(self,self.inspect_button,self.select_leg,body)
        self.search.textChanged.connect(self.filter)
        self.group.currentIndexChanged.connect(self.filter)
        self.list.currentRowChanged.connect(self.load_clip)
        self.view.chosen.connect(self.select_leg)
        self.tracks.select.connect(self.select_leg)
        self.tracks.seek.connect(self.seek)
        self.keys = []
        for key,fn in [('Space',self.toggle),('Left',lambda:self.step(-1)),('Right',lambda:self.step(1))]:
            shortcut = QShortcut(QKeySequence(key),self)
            shortcut.activated.connect(fn)
            self.keys.append(shortcut)
        self.search.installEventFilter(self)
        self.play.setToolTip('Space to play or pause. Left and right arrows step by 1/60 second.')
        self.filter()
        self.list.setFocus()
        self.toggle()

    def open_drive(self):
        from review.drive import Drive
        if self.timer.isActive():self.toggle()
        if self.drive is None:
            self.drive = Drive()
            self.drive.library = self
        if getattr(self.drive,'resume_from_library',False) and self.drive.paused:
            self.drive.toggle()
        self.drive.resume_from_library = False
        self.drive.showNormal()
        self.drive.raise_()
        self.drive.activateWindow()
        self.drive.setFocus()

    def eventFilter(self,obj,event):
        if obj is self.search and event.type() in (QEvent.Type.FocusIn,QEvent.Type.FocusOut):
            for k in self.keys:k.setEnabled(event.type()==QEvent.Type.FocusOut)
        return super().eventFilter(obj,event)

    def clear_filters(self):
        self.group.setCurrentIndex(0)
        self.search.clear()

    def filter(self):
        text = self.search.text().strip().lower()
        group = self.group.currentIndex()
        self.visible = []
        unavailable = []
        for i,move in enumerate(MOVES):
            item = self.list.item(i)
            match = (group==0 or GROUPS[group-1]==move.group) and text in item.text().lower()
            item.setHidden(not match)
            if match:
                if move.number in DISABLED: unavailable.append(DISABLED[move.number])
                else:self.visible.append(i)
        self.count.setText(f'{len(self.visible)} playable')
        self.empty.setText(unavailable[0] if unavailable else 'No matches. Try another name.')
        self.empty.setVisible(not self.visible)
        for b in (self.prev,self.next):b.setEnabled(len(self.visible)>1)
        if self.visible and self.list.currentRow() not in self.visible:
            self.list.setCurrentRow(self.visible[0])

    def move(self,delta):
        if not self.visible:return
        if self.list.currentRow() not in self.visible:
            self.list.setCurrentRow(self.visible[0])
            return
        k = self.visible.index(self.list.currentRow())
        self.list.setCurrentRow(self.visible[(k+delta)%len(self.visible)])

    def load_clip(self,index):
        if index<0 or MOVES[index].number in DISABLED:return
        c = self.clip = MOVES[index]
        self.phase = 0.
        self.title.setText(f'{c.number:02d}    {c.name}')
        self.category.setText(c.group.upper()+('   /   DEMO' if c.number>=41 else ''))
        self.lesson.setText(c.lesson)
        self.paths.setToolTip('Show each toe trajectory. Orange marks the selected leg.')
        self.view.number = c.number
        self.camera(c.camera)
        frames = [sample(c.number,t) for t in np.linspace(0,1,161)]
        self.view.frame_clip(frames)
        self.tracks.set_frames(frames)
        self.view.selected = self.tracks.selected = 1 if c.number in (28,32) else 0
        self.render()
        self.last = monotonic()

    def camera(self,c):
        self.view.camera(c)
        for name,w in self.buttons.items():w.setChecked(name==c)

    def overlay(self):
        self.view.show_support = self.outline.isChecked()
        self.view.show_paths = self.paths.isChecked()
        self.view.show_labels = self.names.isChecked()
        self.view.update()

    def play_mode(self,mode):
        if mode==1 and self.visible:
            self.list.setCurrentRow(self.visible[0])
            self.phase = 0.
            self.view.cycle = 0
            if not self.timer.isActive():self.toggle()
        elif mode==2:
            self.phase = 0.
            if not self.timer.isActive():self.toggle()

    def toggle(self):
        if self.timer.isActive():
            self.timer.stop()
            self.play.setText('Play')
        else:
            if self.phase>=1:self.phase = 0.
            self.last = monotonic()
            self.timer.start()
            self.play.setText('Pause')

    def step(self,direction):
        self.seek(min(1.,max(0.,self.phase+direction/(60*self.clip.duration))))

    def seek(self,phase):
        if self.timer.isActive():self.toggle()
        self.phase = phase
        self.render()

    def select_leg(self,i):
        self.view.selected = self.tracks.selected = i
        self.render()

    def tick(self):
        now = monotonic()
        dt = max(0.,now-self.last)
        self.last = now
        self.phase += dt*float(self.speed.currentText()[:-1])/self.clip.duration
        if self.phase>=1:
            if self.mode.currentIndex()==1 and len(self.visible)>1:
                self.move(1)
                return
            if self.mode.currentIndex()==2:
                self.seek(1.)
                return
            if self.clip.number in GAITS:self.view.cycle += int(self.phase)
            self.phase %= 1
        self.render()

    def render(self):
        c = self.clip
        frame = self.view.robot = self.tracks.frame = sample(c.number,self.phase)
        self.inspector.sync(frame,self.view.selected,f'{c.name}   ·   {self.phase*c.duration:.2f} s')
        self.tracks.phase = self.phase
        self.tracks.update()
        self.view.update()
        self.clock.setText(f'{self.phase*c.duration:0.2f}  /  {c.duration:.2f} s')
        self.contact.setText(f'  {sum(int(x.closed) for x in frame.contacts)} of 4 closed')
        i = self.view.selected
        a,b,k = frame.angles[i]
        self.leg.setText(f'{LEGS[i]}   {NAMES[i]}')
        self.angles.setText(f'   Yaw {a:.1f}°    Pitch {b:.1f}°    Knee {k:.1f}°')
        tip = frame.contacts[i]
        self.pad.setText(f'Gap {tip.gap:.1f} mm   ·   Travel {tip.travel:.2f} mm')

    def closeEvent(self,event):
        self.inspector.close()
        if self.timer.isActive():self.toggle()
        super().closeEvent(event)
