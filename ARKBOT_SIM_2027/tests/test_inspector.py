import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import sys
import unittest
import numpy as np
from PySide6.QtCore import Qt,QPoint
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from arkbot.inspector import servo_targets,CHANNELS,solve_frame,support_hint
from arkbot.catalog import DISABLED,MOVES
from arkbot.model import PRESETS,Robot
from arkbot.library import Library
from arkbot.gui import Window
from arkbot.motions import sample


class ModelChecks(unittest.TestCase):
    def test_board_channels_and_mirroring(self):
        servo,counts=servo_targets(np.tile(PRESETS['Stand'],(4,1)))
        self.assertEqual(CHANNELS,((10,8,9),(4,2,3),(13,11,12),(7,5,6)))
        np.testing.assert_equal(servo,[[57,123,122],[123,57,58],[123,57,58],[57,123,122]])
        np.testing.assert_equal(counts,[[232,382,380],[382,232,234],[382,232,234],[232,382,380]])
        with self.assertRaises(ValueError):servo_targets(np.full((4,3),200))

    def test_inverse_replay(self):
        for clip in MOVES:
            if clip.number in DISABLED:continue
            for t in np.linspace(0,1,9):
                f=sample(clip.number,t)
                for i in range(4):
                    _,trace,result,error=solve_frame(f,i)
                    self.assertLess(error,1.e-6)
                    self.assertLessEqual(abs(trace['D']),1.000001)
                    np.testing.assert_allclose(result,f.angles[i],atol=.00002)
        for pose in PRESETS:
            r=Robot()
            r.preset(pose)
            solve_frame(r,1)
        self.assertIn('inside',support_hint(sample(12,0)))
        self.assertIn('Two contacts',support_hint(sample(2,.1)))
        self.assertIn('No feet',support_hint(sample(43,.42)))


class InspectorUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion')

    def test_live_inspection(self):
        w=Library()
        self.addCleanup(w.close)
        w.resize(1300,820)
        w.show()
        w.seek(.12)
        self.app.processEvents()
        w.inspect_button.click()
        self.app.processEvents()
        pane=w.inspector
        self.assertTrue(pane.isVisible())
        self.assertFalse(pane.floating)
        prev=pane.grid.values[0].copy()
        w.seek(.37)
        self.assertFalse(np.allclose(prev,pane.grid.values[0]))
        QTest.mouseClick(pane.grid,Qt.MouseButton.LeftButton,pos=QPoint(130,112))
        self.assertEqual(w.view.selected,2)
        self.assertIn('REAR LEFT',pane.where.text())
        pane.modes[1].click()
        np.testing.assert_equal(pane.grid.values[1],w.view.robot.angles)
        pane.modes[2].click()
        self.assertEqual(pane.grid.mode,2)
        pane.code.click()
        self.assertIn('def ik(',pane.source.toPlainText())
        pane.detach.click()
        self.app.processEvents()
        self.assertTrue(pane.isWindow())
        w.list.setCurrentRow(22)
        self.assertIn('Stair climbing',pane.context.text())
        pane.detach.click()
        self.app.processEvents()
        self.assertFalse(pane.isWindow())
        self.assertTrue(pane.isVisible())
        pane.close()
        self.assertFalse(w.inspect_button.isChecked())
        self.app.processEvents()
        w.inspect_button.click()
        self.assertTrue(pane.isVisible())

    def test_no_imposed_poses(self):
        w=Library()
        self.addCleanup(w.close)
        for k in DISABLED:
            self.assertFalse(w.list.item(k-1).flags()&Qt.ItemFlag.ItemIsEnabled)
        for start,end in ((38,40),(45,48)):
            w.list.setCurrentRow(start-1)
            w.move(1)
            self.assertEqual(w.clip.number,end)
            w.move(-1)
            self.assertEqual(w.clip.number,start)
        w.search.setText('begging')
        self.assertFalse(w.visible)
        self.assertIn('rear legs',w.empty.text())

    def test_other_windows(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'review'))
        from drive import Drive
        from movement import Movement
        for kind in (Drive,Movement,Window):
            w=kind()
            self.addCleanup(w.close)
            w.show()
            w.inspect_button.click()
            self.app.processEvents()
            self.assertTrue(w.inspector.isVisible())
            w.select(3)
            self.assertEqual(w.inspector.grid.selected,3)
            self.assertEqual(w.inspector.grid.values[0].shape,(4,3))
            w.inspector.close()
            w.close()
