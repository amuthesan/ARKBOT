"""ARKBOT wordmark palette. Keep the CAD renderer usable without Qt."""
from string import Template

INK = '#101418'
PANEL = '#1e262f'
FIELD = '#151b21'
LINE = '#39454f'
SILVER = '#b0bec9'
TEXT = '#f3f6f9'
CYAN = '#01cbfa'
ORANGE = '#fd6c03'
# Brighter tints for small text on graphite.
HOT = '#ff9247'
ICE = '#56dcff'
RED = '#ff786f'

# CAD colours for the software rasterizer (packed RGB).
PAD_CLOSED = int(CYAN[1:],16)
GUARD = int(ORANGE[1:],16)
TERRAIN = 0x677984
STAIRS = (0x61737e,0x80919b)

STYLE = Template("""
QWidget { color:$TEXT; font-family:"Helvetica Neue",sans-serif; font-size:13px;
          selection-background-color:$CYAN; selection-color:$INK; }
QWidget#root {background:$INK;}
QFrame#panel, QWidget#inspector {background:$PANEL; border:1px solid #333e48; border-radius:10px;}
QWidget#sheet {background:$PANEL;}
QLabel#title {font-size:18px; font-weight:600;}
QLabel#small {color:$SILVER; font-size:12px;}
QLabel#heading {font-weight:700; color:$SILVER; font-size:11px; letter-spacing:1.4px;}
QLabel#motion {font-size:22px;font-weight:700;}
QLabel#hint {color:#d1dbe2;font-size:14px;}
QLabel#caution {color:$HOT;font-weight:600;}
QLabel#answer, QLabel#live {color:$ICE;font-weight:600;}
QLabel#equation {font-family:Menlo,monospace;color:#c6d2da;font-size:11px;}
QPushButton {background:#2b343d; border:1px solid #46535f; border-radius:5px; padding:7px 10px; font-weight:500;}
QPushButton:hover {background:#384550;border-color:#637583;}
QPushButton:checked {background:#103b49; color:#7ae6ff; border-color:$CYAN;}
QPushButton:checked:hover {background:#145367;}
QPushButton:disabled {background:#20262d; border-color:#36404a; color:#86939d;}
QPushButton#play {background:$ORANGE; color:$INK; font-weight:700; border:none; padding:8px 16px;}
QPushButton#play:hover {background:$HOT;}
QPushButton:pressed,QPushButton#play:pressed {background:$CYAN;color:$INK;}
QPushButton:focus {border-color:$ICE;}
QWidget#sheet QPushButton {padding:6px 8px;}
QLineEdit,QComboBox,QDoubleSpinBox,QPlainTextEdit {background:$FIELD;color:$TEXT;border:1px solid #45535f;
                                                 padding:6px 9px;border-radius:5px;}
QDoubleSpinBox {padding:5px 3px;}
QLineEdit:focus,QComboBox:focus,QDoubleSpinBox:focus,QPlainTextEdit:focus {border-color:$CYAN;}
QPlainTextEdit {color:#d0edf5; font-family:Menlo,monospace;font-size:12px;padding:5px;}
QComboBox QAbstractItemView {color:$TEXT;background:$PANEL;selection-background-color:#145367;selection-color:white;}
QListWidget {background:transparent;border:none;outline:none;}
QListWidget::item {padding:8px 5px;color:#d4dde4;border-radius:4px;border-left:3px solid transparent;}
QListWidget::item:disabled {color:#8b99a4;}
QListWidget::item:hover {background:#2e3b46;}
QListWidget::item:selected {color:#ff9e57;background:#392d26;font-weight:600;border-left-color:$ORANGE;}
QSlider::groove:horizontal {height:4px; background:#41505b; border-radius:2px;}
QSlider::sub-page:horizontal {background:$CYAN; border-radius:2px;}
QSlider::handle:horizontal {width:12px; margin:-4px 0; border-radius:6px; background:$ORANGE;}
QSlider::handle:horizontal:hover {background:$HOT;}
QScrollArea, QScrollArea > QWidget > QWidget {background:transparent; border:none;}
QScrollBar:vertical {width:6px;background:$FIELD;}
QScrollBar::handle:vertical {background:#536572; border-radius:3px;min-height:24px;}
QScrollBar::handle:vertical:hover {background:$CYAN;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QToolTip {background:$FIELD;color:$TEXT;border:1px solid #536572;padding:5px;}
""").substitute(globals())
