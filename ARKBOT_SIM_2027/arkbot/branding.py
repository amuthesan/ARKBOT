"""Header badge using the original transparent ARKBOT wordmark."""
from functools import lru_cache
from pathlib import Path
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QPainter, QPolygonF, QColor, QPixmap
from PySide6.QtWidgets import QWidget
from .palette import CYAN, ORANGE, PANEL


@lru_cache(maxsize=1)
def wordmark():
    source = Path(__file__).resolve().parents[1] / 'assets' / 'Arkbot.png'
    # Only display the lettering area of the 2688 × 1512 artboard.
    image = QPixmap(str(source))
    if image.isNull():
        return image
    return image.copy(444,590,1800,300).scaledToWidth(348,Qt.TransformationMode.SmoothTransformation)


class BrandBadge(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(228,46)
        self.setAccessibleName('ARKBOT')
        self.mark = wordmark()

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setPen(Qt.PenStyle.NoPen)
        def shape(color,vertices):
            p.setBrush(QColor(color))
            p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in vertices]))
        shape('#f7f8fa',[(0,6),(6,0),(207,0),(185,46),(0,46)])
        shape(CYAN,[(211,0),(218,0),(196,46),(189,46)])
        shape(ORANGE,[(222,0),(228,0),(206,46),(200,46)])
        if self.mark.isNull():
            p.setPen(QColor(PANEL))
            p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,'ARKBOT')
        else:
            p.drawPixmap(QRectF(10,8.5,174,29),self.mark,QRectF(self.mark.rect()))
        p.end()
