import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import sys
import unittest
import numpy as np
from PySide6.QtWidgets import QApplication,QPushButton
from PySide6.QtCore import Qt,QPoint
from PySide6.QtTest import QTest
from arkbot.catalog import MOVES, DISABLED
from arkbot.model import fk,LIMITS,STROKE,MESH
from arkbot.motions import sample
from arkbot.library import Library
from arkbot.gui import Window

def switches(n,t):
    return ''.join('1' if c.closed else '0' for c in sample(n,t).contacts)


class Trajectories(unittest.TestCase):
    def test_full_library(self):
        self.assertEqual([x.number for x in MOVES],list(range(1,49)))
        self.assertEqual(len(set(c.name for c in MOVES)),48)
        limits = np.array(LIMITS)
        signatures=set()
        self.assertEqual(set(DISABLED),{39,46,47})
        for clip in MOVES:
            if clip.number in DISABLED:
                with self.assertRaises(ValueError):sample(clip.number,.5)
                continue
            frames = [sample(clip.number,t) for t in np.linspace(0,1,101)]
            angles = np.array([f.angles for f in frames])
            self.assertTrue((angles>=limits[:,0]).all() and (angles<=limits[:,1]).all(),clip.name)
            self.assertGreater(np.ptp(angles,axis=0).max(),1,clip.name)
            signatures.add(angles.round(2).tobytes())
            for f in frames:
                for i,c in enumerate(f.contacts):
                    self.assertTrue(0<=c.travel<=STROKE)
                    self.assertLess(c.excess,.001)
                    actual = (f.transform@[*fk(i,f.angles[i]),1])[:3]
                    self.assertLess(np.linalg.norm(actual-f.toes[i]),.0001)
        self.assertEqual(len(signatures),45)

    def test_footfall_sequences(self):
        self.assertEqual([switches(n,.12) for n in (1,2,3,4)],['1110','0110','0101','0011'])
        for n in (11,12,13,14,15,16):
            for t in np.linspace(0,1,9):self.assertEqual(switches(n,t),'1111')
        self.assertEqual(switches(27,.53),'0111')
        self.assertEqual(switches(27,1),'1111')
        self.assertEqual(switches(30,.12).count('1'),3)
        for n in (41,42,43,44):
            self.assertIn('0000',[switches(n,t) for t in np.linspace(0,1,101)])
        self.assertEqual(switches(48,.34),'1100')
        self.assertEqual(switches(48,1),'1111')

    def test_floor_geometry(self):
        for n in (12,13,21,22,23,24,25,26,27):
            for t in np.linspace(0,1,13):
                f = sample(n,t)
                pads = [m for k,m,_ in f.geometry() if k=='pad']
                for i,m in enumerate(pads):
                    world = MESH['pad'].reshape(-1,3)@m[:3,:3].T+m[:3,3]
                    gap = (world[:,2]-f.ground[i]-f.slope*(world[:,1]-f.toes[i,1])).min()
                    self.assertAlmostEqual(gap,f.contacts[i].gap,delta=.001)


class Browser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion')

    def test_navigation(self):
        w = Library()
        self.addCleanup(w.close)
        w.show()
        self.app.processEvents()
        w.group.setCurrentIndex(3)
        self.assertEqual(w.clip.number,21)
        w.search.setText('stair')
        self.assertEqual(w.visible,[22,23])
        w.mode.setCurrentIndex(1)
        w.play_mode(1)
        w.last -= 12
        w.tick()
        self.assertEqual(w.clip.number,24)
        w.next.click()
        self.assertEqual(w.clip.number,23)
        QTest.mouseClick(w.tracks,Qt.MouseButton.LeftButton,pos=QPoint(200,55))
        self.assertFalse(w.timer.isActive())
        self.assertEqual(w.view.selected,2)
        phase = w.phase
        QTest.keyClick(w,Qt.Key.Key_Right)
        self.assertGreater(w.phase,phase)
        w.search.setText('no results')
        self.assertEqual(w.visible,[])
        w.clear_filters()
        self.assertEqual(len(w.visible),45)
        w.mode.setCurrentIndex(2)
        w.play_mode(2)
        w.last -= 12
        w.tick()
        self.assertEqual(w.phase,1)
        self.assertFalse(w.timer.isActive())
        for b in w.buttons.values():
            b.click()
            self.assertFalse(w.grab().isNull())

    def test_launchers(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'review'))
        from drive import Drive
        from movement import Movement
        for host in (Window,Movement,Drive):
            w = host()
            self.addCleanup(w.close)
            next(b for b in w.findChildren(QPushButton) if b.text()=='Movements').click()
            self.assertTrue(w.library.isVisible())
            w.library.close()
            self.assertFalse(w.library.timer.isActive())
