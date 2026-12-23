import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
import numpy as np
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt, QPoint

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'review'))
from drive import Drive, Gamepad, deadzone
from movement import legacy_ik
from arkbot.steering import Walker, rotation, normalized
from arkbot.model import fk


class Steering(unittest.TestCase):
    def test_anchors_and_stop(self):
        for profile in (None,legacy_ik(124,80,-100)):
            w=Walker(profile)
            for i in range(400):
                feet=w.feet.copy()
                moving=w.active
                w.step_drive([(1,0,0),(.6,0,.4),(-1,0,0),(0,1,0)][i//100])
                self.assertFalse(w.fault)
                self.assertGreaterEqual(sum(c.state=='Closed' for c in w.contacts),3)
                for j in range(4):
                    if j not in (moving,w.active):
                        world=w.xy+rotation(w.heading)@fk(j,w.angles[j])[:2]
                        np.testing.assert_allclose(world,feet[j],atol=1e-6)
            for _ in range(60):w.step_drive((0,0,0))
            self.assertIsNone(w.active)
            self.assertTrue(all(c.closed for c in w.contacts))
            self.assertTrue(145 < w.distance <= 151.2)  # smoothing reduces travel at reversal
            self.assertGreater(w.heading,0)

    def test_rotation(self):
        w=Walker()
        for _ in range(200):w.step_drive((0,0,-1))
        for _ in range(70):w.step_drive((0,0,0))
        self.assertLess(w.heading,0)
        self.assertEqual(w.distance,0)
        self.assertFalse(w.fault)
        w.reset()
        self.assertEqual(w.bearing,0)

    def test_pad(self):
        pad=Gamepad.__new__(Gamepad)
        pad.pg=Mock()
        pad.device=Mock()
        pad.armed=False
        pad.pg.event.get.return_value=[]
        pad.device.get_axis.side_effect=[1,0,.02,.02,0,-1]
        self.assertFalse(np.any(pad.read()))
        self.assertFalse(np.any(pad.read()))
        np.testing.assert_allclose(pad.read(),[0,-1])
        pad.pg.event.get.return_value=[SimpleNamespace(type=pad.pg.JOYDEVICEREMOVED,
                                                       instance_id=pad.device.get_instance_id())]
        with self.assertRaises(RuntimeError):pad.read()
        np.testing.assert_allclose(deadzone(.02,.03,.08),[0,0])

    def test_controls(self):
        app=QApplication.instance() or QApplication([])
        w=Drive()
        w.timer.stop()
        w.show()
        w.activateWindow()
        app.processEvents()
        QTest.mousePress(w.stick,Qt.MouseButton.LeftButton,pos=QPoint(74,21))
        np.testing.assert_allclose(w.command(),[1,0,0])
        QTest.mouseMove(w.stick,QPoint(127,74))
        np.testing.assert_allclose(w.command(),[0,0,-1])
        QTest.mouseRelease(w.stick,Qt.MouseButton.LeftButton,pos=QPoint(127,74))
        np.testing.assert_allclose(w.command(),[0,0,0])
        QTest.keyPress(w,Qt.Key.Key_W)
        QTest.keyPress(w,Qt.Key.Key_D)
        np.testing.assert_allclose(w.command(),[.5,0,-.5])
        w.strafe.click()
        self.assertLess(w.command()[1],0)
        QTest.keyClick(w,Qt.Key.Key_Space)
        self.assertTrue(w.paused)
        self.assertFalse(np.any(w.command()))
        w.toggle()
        for n in ('Chase','Top','Side'):
            w.camera(n)
            self.assertFalse(w.grab().isNull())
        w.close()
