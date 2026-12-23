"""Read-only, frame-synchronous joint and drive previews for the 2027 model."""
import inspect
import numpy as np
from PySide6.QtCore import Qt, Signal, QRectF
from PySide6.QtGui import QColor, QPainter, QFont
from PySide6.QtWidgets import (QWidget, QScrollArea, QPlainTextEdit,
                               QStackedWidget, QSizePolicy)
from .gui import layout, button, label, STYLE
from .model import LEGS, NAMES, SIGNS, HIP, PITCH, OFFSET, LIMITS, L1, L2, fk, ik
from .palette import CYAN, HOT, SILVER, FIELD, TEXT, LINE

# drive_core.h legToBoard {2,0,3,1} applied to config.h SERVO_CHANNELS.
CHANNELS = ((10,8,9), (4,2,3), (13,11,12), (7,5,6))


def servo_targets(angles):
    """2027 jointToServo and toCount, with preview trims of zero."""
    angles = np.asarray(angles,dtype=np.float32)
    if angles.shape != (4,3):
        raise ValueError('Expected four sets of three angles.')
    servo = np.empty_like(angles)
    for i,(q,p,k) in enumerate(angles):
        if i in (0,3):  # FL, RR
            servo[i] = (90-q, 90+p, k)
        else:           # FR, RL
            servo[i] = (90+q, 90-p, 180-k)
    if not np.all((servo>=0)&(servo<=180)):
        raise ValueError('Servo target outside 0–180°')
    raw = 102 + 410*servo/180
    return servo,np.floor(raw+.5).astype(int)


def support_hint(frame):
    # Signed XY edge distance of the body origin, for the ARKBOT foot order.
    # Contact forces and mass distribution are unknown.
    legs = [i for i in (0,2,3,1) if frame.contacts[i].closed]
    if len(legs)<3:
        return ('No feet planted','Single foot contact','Two contacts   ·   Line support')[len(legs)]
    points = frame.toes[legs,:2]-frame.transform[:2,3]
    nxt = np.roll(points,-1,axis=0)
    edge = np.linalg.norm(nxt-points,axis=1)
    if min(edge)<1.e-6:return 'Coincident contacts'
    margin = min((points[:,0]*nxt[:,1]-points[:,1]*nxt[:,0])/edge)
    side = 'inside' if margin>=0 else 'outside'
    return f'Chassis centre   ·   {abs(margin):.1f} mm {side} foot polygon'


def solve_frame(robot,i):
    """Use the target from the movement plan, or reconstruct a manual joint pose."""
    if hasattr(robot,'toes'):
        T = robot.transform
        target = T[:3,:3].T @ (robot.toes[i]-T[:3,3])
    else:
        target = fk(i,robot.angles[i])
    trace = {}
    result = ik(i,target,trace=trace)
    error = np.linalg.norm(fk(i,result)-target)
    return target,trace,result,error


class ServoGrid(QWidget):
    chosen = Signal(int)
    mode = 0
    row_height = 39
    top = 21

    def __init__(self):
        super().__init__()
        self.setFixedHeight(self.top+4*self.row_height)
        self.setMinimumWidth(328)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip('Select a leg to follow its calculation. Each bar shows the value within its range.')
        self.values = None

    def mousePressEvent(self,event):
        row = int((event.position().y()-self.top)//self.row_height)
        if 0 <= row < 4:self.chosen.emit(row)

    def paintEvent(self,event):
        if self.values is None:return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        cell = (self.width()-46)/3
        centre = Qt.AlignmentFlag.AlignCenter
        normal = QFont('Helvetica Neue')
        normal.setPixelSize(12)
        small = QFont(normal)
        small.setPixelSize(10)
        big = QFont(normal)
        big.setPixelSize(15)
        big.setBold(True)
        p.setFont(normal)
        p.setPen(QColor(SILVER))
        for j,name in enumerate(('Yaw','Pitch','Knee')):
            p.drawText(QRectF(46+j*cell,0,cell,20),centre,name)
        for i,leg in enumerate(LEGS):
            y = self.top+self.row_height*i
            active = self.selected==i
            color = QColor(HOT if active else CYAN)
            p.fillRect(0,y,self.width(),self.row_height-2,QColor('#382c26' if active else FIELD))
            if active:p.fillRect(0,y,3,self.row_height-2,color)
            p.setFont(big)
            p.setPen(color if active else QColor(TEXT))
            p.drawText(QRectF(4,y,42,35),centre,leg)
            for j in range(3):
                x = 46+j*cell
                value = self.values[self.mode][i,j]
                low,high = ((0,180),LIMITS[j],(102,512))[self.mode]
                fraction = max(0.,min(1.,(value-low)/(high-low)))
                p.setFont(small)
                p.setPen(QColor(SILVER))
                p.drawText(QRectF(x,y+2,30,25),centre,f'CH{CHANNELS[i][j]}')
                p.setFont(big)
                p.setPen(QColor(TEXT))
                text = str(int(value)) if self.mode==2 else f'{value:.1f}°'
                p.drawText(QRectF(x+27,y+2,cell-27,25),centre,text)
                p.fillRect(QRectF(x+5,y+29,cell-10,2.3),QColor(LINE))
                p.fillRect(QRectF(x+5,y+29,(cell-10)*fraction,2.3),color)
        p.end()




class Inspector(QWidget):
    def __init__(self,host,control,select,dock=None):
        super().__init__(host)
        self.setObjectName('inspector')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,True)
        self.setStyleSheet(STYLE)
        self.setWindowTitle('ARKBOT  |  Servos & inverse kinematics')
        self.host,self.control,self.dock = host,control,dock
        self.floating = False
        self.snapshot = None
        self.hide()
        outer = layout(self,True,5,0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sheet = QWidget()
        sheet.setObjectName('sheet')
        scroll.setWidget(sheet)
        outer.addWidget(scroll)
        col = layout(sheet,True,9,7)
        head = layout()
        col.addLayout(head)
        label(head,'Servo monitor','title',1)
        if dock is not None:self.detach = button(head,'Pop out',self.swap)
        button(head,'Close',self.close)
        self.context = label(col,'','small')
        row = layout(space=4)
        col.addLayout(row)
        self.modes = [button(row,name,lambda j=i:self.mode(j),True,1) for i,name in
                      enumerate(('Servo °','Joint °','PWM ticks'))]
        self.grid = ServoGrid()
        self.grid.chosen.connect(select)
        col.addWidget(self.grid)
        self.note = label(col,'','small')
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(30)
        self.mode(0)
        col.addSpacing(2)
        title = layout()
        col.addLayout(title)
        label(title,'Inverse kinematics','title',1)
        self.code = button(title,'Python',self.flip,True)
        self.where = label(col,'','heading')
        self.body = label(col,'','answer')
        self.stack = QStackedWidget()
        col.addWidget(self.stack,1)
        page = QWidget()
        self.stack.addWidget(page)
        math = layout(page,True,0,5)
        self.origin = label(math,'','small')
        self.origin.setWordWrap(True)
        self.origin.setMinimumHeight(30)
        self.lines = []
        for equation in ('x, y, z = signs × target − hip',
                         'r = √(x² + y² − d²)     u = r − 72.5',
                         'q = atan2(x,y) − atan2(d,r)',
                         'D = (u² + v² − L₁² − L₂²) / (2 L₁ L₂)',
                         'p = atan2(v,u) + atan2(L₂ sin k, L₁ + L₂ cos k)'):
            label(math,equation,'equation')
            self.lines.append(label(math,'','answer'))
            math.addSpacing(2)
        self.mapping = label(math,'','small')
        self.mapping.setWordWrap(True)
        self.mapping.setMinimumHeight(31)
        math.addStretch()
        self.source = QPlainTextEdit()
        self.source.setReadOnly(True)
        self.source.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.source.setMinimumHeight(225)
        self.source.setPlainText(
            '# ARKBOT • live solver source\n'
            'from math import sin, cos, sqrt, hypot, acos, atan2\n'
            'import numpy as np\n'
            '# i = FL, FR, RL, RR (0 to 3)\n'
            f'HIP = {HIP.tolist()}\nPITCH = {PITCH.tolist()}\n'
            f'L1, L2, OFFSET = {L1}, {L2}, {OFFSET}\n'
            f'SIGNS = np.array({SIGNS.tolist()})\n'
            f'LIMITS = {LIMITS}\n\n'+
            '\n\n'.join(inspect.getsource(fn) for fn in (ik,fk,servo_targets)))
        self.stack.addWidget(self.source)
        self.error = label(col,'','small')
        if dock is not None:
            self.support = label(col,'','small')
            self.support.setToolTip('Top view of the chassis origin relative to closed foot switches. This is a geometric check only. The centre of mass and forces are unknown.')
        for w in (self.context,self.body,self.error,self.where,*self.lines):
            w.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.setMinimumHeight(300)
        self.setMinimumWidth(380)

    def flip(self):
        code = self.code.isChecked()
        self.stack.setCurrentIndex(int(code))
        self.code.setText('Equations' if code else 'Python')

    def mode(self,n):
        for i,b in enumerate(self.modes):b.setChecked(i==n)
        self.grid.mode = n
        self.note.setText((
            '2027 servo targets with zero trim. The simulator estimates commands without motor feedback.',
            'CAD angles. Yaw −10° to 80°, pitch −65° to 70°, knee 0° to 150°.',
            'PCA9685 preview with zero trim. Counts are rounded from 102 + 410 × servo degrees / 180.'
        )[n])
        self.grid.update()

    def toggle(self):
        if not self.control.isChecked():
            self.close()
            return
        room = self.host.width()-self.host.minimumSizeHint().width()
        self.present(self.dock is None or (self.floating or room<391))

    def swap(self):
        self.present(not self.floating)

    def present(self,floating):
        if not floating and self.dock is not None:
            required = self.host.minimumSizeHint().width()+394
            if required>max(self.host.width(),self.host.screen().availableGeometry().width()-15):
                self.detach.setToolTip('More horizontal space is needed for the side panel.')
                return
        self.floating = floating
        if self.dock is not None:
            self.dock.removeWidget(self)
            self.detach.setText('Dock' if floating else 'Pop out')
            available = max(self.host.width(),self.host.screen().availableGeometry().width()-15)
            can_dock = not floating or available>=self.host.minimumSizeHint().width()+394
            self.detach.setEnabled(can_dock)
            self.detach.setToolTip('' if can_dock else 'The screen is too narrow for docking.')
        if floating:
            self.setParent(self.host,Qt.WindowType.Tool)
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,True)
            self.setMaximumWidth(16777215)
            self.setMinimumWidth(380)
            area = self.host.screen().availableGeometry()
            self.resize(406,min(780,area.height()-65))
            owner = self.host.frameGeometry()
            x = min(owner.right()+6, area.right()-self.width()-8)
            self.move(x,max(area.top()+25,min(owner.top()+20,area.bottom()-self.height()-28)))
        else:
            if self.host.width()<required:
                self.host.resize(required,self.host.height())
            self.setParent(self.host,Qt.WindowType.Widget)
            self.setFixedWidth(380)
            self.dock.addWidget(self)
        self.control.setChecked(True)
        self.show()
        self.refresh()

    def closeEvent(self,event):
        self.control.setChecked(False)
        super().closeEvent(event)

    def sync(self,robot,i,name):
        self.snapshot = (robot,i,name)
        if self.isVisible():self.refresh()

    def refresh(self):
        if self.snapshot is None:return
        robot,i,name = self.snapshot
        self.context.setText(name)
        if self.dock is not None:self.support.setText(support_hint(robot))
        angles = robot.angles
        servo,pwm = servo_targets(angles)
        self.grid.selected = i
        self.grid.values = (servo,angles.copy(),pwm)
        self.grid.update()
        self.where.setText(f'{LEGS[i]}   /   {NAMES[i].upper()}   ·   BODY FRAME   /   mm')
        try:
            target,t,(q,p,k),err = solve_frame(robot,i)
        except ValueError as problem:
            self.body.setText(str(problem))
            for w in (*self.lines,self.mapping,self.error,self.origin):w.clear()
            return
        self.body.setText('Toe target     '+'     '.join(f'{a}  {v:.2f}' for a,v in zip('XYZ',target)))
        self.origin.setText(f'Hip (72.5, 70, 0)   ·   Signs ({int(SIGNS[i,0]):+}, {int(SIGNS[i,1]):+}, +1)\n'
                            'L₁ = 84    L₂ = 144.5    d = 4    v = z − 35.5')
        results = [
            f"x  {t['x']:.2f}      y  {t['y']:.2f}      z  {t['z']:.2f}",
            f"r  {t['r']:.2f}      u  {t['u']:.2f}      v  {t['v']:.2f}",
            f'Yaw  q = {q:.2f}°',
            f"Knee  k = acos(D) = {k:.2f}°     D = {t['D']:.4f}",
            f'Pitch  p = {p:.2f}°',
        ]
        for w,text in zip(self.lines,results):w.setText(text)
        mapping = '(90 − q, 90 + p, k)' if i in (0,3) else '(90 + q, 90 − p, 180 − k)'
        self.mapping.setText(f'Servo angles   {mapping}\n'+
            '     '.join(f'CH{ch}  {v:.1f}°' for ch,v in zip(CHANNELS[i],servo[i])))
        self.error.setText(f'Forward check   ·   Toe position error {err:.4f} mm')
