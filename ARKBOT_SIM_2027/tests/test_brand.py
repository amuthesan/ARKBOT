import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
import numpy as np
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt,QPoint
from arkbot.branding import BrandBadge, wordmark
from arkbot.library import Library

class BrandAndDrive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion')

    def test_wordmark_and_input_handoff(self):
        lib=Library()
        self.addCleanup(lib.close)
        lib.show()
        self.app.processEvents()
        self.assertFalse(wordmark().isNull())
        self.assertTrue(lib.findChild(BrandBadge).isVisible())
        lib.drive_button.click()
        drive=lib.drive
        self.addCleanup(drive.close)
        self.app.processEvents()
        self.assertTrue(drive.isVisible())
        self.assertFalse(lib.timer.isActive())
        self.assertTrue(drive.findChild(BrandBadge).isVisible())
        QTest.keyPress(drive,Qt.Key.Key_W)
        np.testing.assert_allclose(drive.command(),[1,0,0])
        drive.browse.click()
        self.app.processEvents()
        self.assertIs(drive.library,lib)
        self.assertTrue(drive.paused)
        self.assertFalse(drive.keys)
        lib.drive_button.click()
        self.app.processEvents()
        self.assertIs(lib.drive,drive)
        self.assertFalse(drive.paused)
        self.assertTrue(drive.isActiveWindow())
        for key,command in [('W',[1,0,0]),('S',[-1,0,0]),('A',[0,0,1]),('D',[0,0,-1]),
                            ('Q',[0,1,0]),('E',[0,-1,0]),('Up',[1,0,0]),('Right',[0,0,-1])]:
            code=getattr(Qt.Key,'Key_'+key)
            QTest.keyPress(drive,code)
            np.testing.assert_allclose(drive.command(),command)
            QTest.keyRelease(drive,code)
        QTest.mousePress(drive.stick,Qt.MouseButton.LeftButton,pos=QPoint(74,21))
        np.testing.assert_allclose(drive.command(),[1,0,0])
        QTest.mouseRelease(drive.stick,Qt.MouseButton.LeftButton,pos=QPoint(74,21))
        np.testing.assert_allclose(drive.command(),[0,0,0])
