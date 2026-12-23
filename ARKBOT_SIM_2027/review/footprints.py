"""Read-only replay of the two gaits on a common 50 Hz timeline."""
import csv
import math
from pathlib import Path
from PySide6.QtCore import Qt, QPointF, QRectF, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QFont
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
                              QLabel, QPushButton, QComboBox, QSlider)

LEGS = ['FL','FR','RL','RR']
COLORS = {'Closed':'#4ae3bc','Touch':'#ffbd62','Open':'#96aac4','Overtravel':'#ff816f'}
MODES = {'Ideal angles':'ideal','Whole degrees':'degree',
         'v2.0.1 PWM estimate':'v2_counts','Nearest PWM count':'nearest_count'}
CENTER = Qt.AlignmentFlag.AlignCenter


class Diagram(QWidget):
    def __init__(self, title):
        super().__init__()
        self.title = title
        self.setMinimumSize(360,360)
        self.frame = None

    def paintEvent(self, event):
        if self.frame is None:
            return
        r = self.frame
        w,h = self.width(),self.height()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor('#142234'))
        p.drawRoundedRect(self.rect(),12,12)
        origin = QPointF(w/2,h/2+3)
        scale = min((w-80)/430,(h-120)/410)
        def screen(x,y):
            return origin + QPointF(-y*scale,-x*scale)
        def label(x,y,text,color='#e2edf7',size=13):
            p.setFont(QFont('Helvetica Neue',size,QFont.Weight.DemiBold))
            p.setPen(QColor(color))
            p.drawText(QRectF(x-165,y-14,330,28),CENTER,text)
        label(w/2,24,self.title,size=16)
        label(w/2,48,'↑   FRONT','#92a8c2',10)
        p.setPen(QPen(QColor('#24364a'),1))
        for i in range(-200,201,50):
            p.drawLine(screen(i,-210),screen(i,210))
            p.drawLine(screen(-200,i),screen(200,i))
        coords = {k:(float(r[k+'_x_mm']),float(r[k+'_y_mm'])) for k in LEGS}
        points = [coords[k] for k in LEGS if r[k]=='Closed']
        if len(points)>=3:
            points.sort(key=lambda q:math.atan2(q[1],q[0]))
            p.setBrush(QColor(65,222,186,42))
            p.setPen(QPen(QColor('#40c8a9'),2))
            p.drawPolygon(QPolygonF([screen(*q) for q in points]))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor('#a7bdd2'),1.5,Qt.PenStyle.DashLine))
        p.drawRoundedRect(QRectF(screen(109,80),screen(-109,-80)),5,5)
        for k,(x,y) in coords.items():
            q = screen(x,y)
            tint = QColor(COLORS[r[k]])
            p.setPen(QPen(tint,2))
            p.setBrush(tint if r[k]=='Closed' else QColor('#142234'))
            p.drawEllipse(q,8,8)
            label(q.x()+(-23 if y>0 else 23),q.y(),k,tint,11)
        value = r['margin_mm']
        tint = '#ff816f' if not value or float(value)<0 else '#4ae3bc'
        p.setPen(QPen(QColor('#101824'),2))
        p.setBrush(QColor('#ffc162'))
        p.drawEllipse(origin,5,5)
        message = f'{float(value):+.1f} mm from support edge' if value else 'Fewer than 3 valid contacts'
        label(w/2,h-36,message,tint)
        label(w/2,h-15,f"{r['usable']} valid   ·   {r['overtravel']} overtravel",'#b2c6d9',11)
        p.end()


class Compare(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('ARKBOT  |  Gait comparison')
        self.resize(1020,710)
        self.setStyleSheet("""
        QWidget { background:#0c1521; color:#d9e6f6; font:14px 'Helvetica Neue'; }
        QLabel#brand {font-size:21px;font-weight:700;color:#ffbe5e;}
        QComboBox,QPushButton {background:#223449; border:1px solid #445871; border-radius:6px; padding:7px 14px;}
        QPushButton {background:#ffbd5d;color:#172537;font-weight:700;}
        QSlider::groove:horizontal {height:5px;background:#31445d;}
        QSlider::sub-page:horizontal {background:#ffbd5d;}
        QSlider::handle:horizontal {background:#ffd483;width:14px;margin:-5px 0;border-radius:7px;}
        """)
        self.data = {}
        with Path(__file__).with_name('cycle.csv').open() as stream:
            for r in csv.DictReader(stream):
                if float(r['trigger_mm'])==.35:
                    self.data.setdefault((r['gait'],r['model']),[]).append(r)
        assert len(self.data)==8 and all(len(v)==200 for v in self.data.values())
        root=QVBoxLayout(self)
        root.setContentsMargins(20,16,20,16)
        root.setSpacing(12)
        header=QHBoxLayout()
        root.addLayout(header)
        brand=QLabel('ARKBOT    /    Gait comparison')
        brand.setObjectName('brand')
        header.addWidget(brand,1)
        self.mode=QComboBox()
        self.mode.addItems(list(MODES))
        header.addWidget(self.mode)
        note=QLabel('The gold dot marks the chassis centre. The green area joins closed feet within the travel limit.')
        note.setWordWrap(True)
        root.addWidget(note)
        pair=QHBoxLayout()
        root.addLayout(pair,1)
        self.views = [Diagram('Current simulator'),Diagram('Shift before lift')]
        for v in self.views: pair.addWidget(v,1)
        key=QHBoxLayout()
        root.addLayout(key)
        for state,color in COLORS.items():
            key.addWidget(QLabel(f'<font color="{color}">● &nbsp;{state}</font>'))
        key.addWidget(QLabel('0.35 mm trigger   ·   0.60 mm cap'))
        row=QHBoxLayout()
        root.addLayout(row)
        self.button=QPushButton('Play')
        self.button.setFixedWidth(96)
        row.addWidget(self.button)
        self.slider=QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0,199)
        self.slider.setValue(32)
        row.addWidget(self.slider,1)
        self.clock=QLabel()
        row.addWidget(self.clock)
        self.timer=QTimer(self)
        self.timer.setInterval(20)
        self.timer.timeout.connect(lambda:self.slider.setValue((self.slider.value()+1)%200))
        self.slider.valueChanged.connect(self.render_frame)
        self.mode.currentIndexChanged.connect(self.render_frame)
        self.button.clicked.connect(self.toggle)
        self.render_frame()

    def render_frame(self):
        i=self.slider.value()
        self.clock.setText(f'{i/50:.2f} / 4.00 s')
        for name,view in zip(('Robot','TransferRobot'),self.views):
            view.frame=self.data[name,MODES[self.mode.currentText()]][i]
            view.update()

    def toggle(self):
        if self.timer.isActive():
            self.timer.stop()
            self.button.setText('Play')
        else:
            self.timer.start()
            self.button.setText('Pause')


if __name__=='__main__':
    app=QApplication([])
    app.setStyle('Fusion')
    window=Compare()
    window.show()
    app.exec()
