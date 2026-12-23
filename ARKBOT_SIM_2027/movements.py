import sys
from PySide6.QtWidgets import QApplication
from arkbot.library import Library

if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    window = Library()
    window.show()
    if "--inspect" in sys.argv:window.inspect_button.click()
    sys.exit(app.exec())
