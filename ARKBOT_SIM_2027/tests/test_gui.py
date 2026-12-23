import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from arkbot.gui import Window


class Interface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion')

    def test_controls(self):
        w=Window()
        w.resize(1250,825)
        w.show()
        self.app.processEvents()
        for camera,button in w.cameras.items():
            button.click()
            self.assertEqual(w.view.detail,camera=='Switch')
            self.assertFalse(w.grab().isNull())
        for i,btn in enumerate(w.selectors):
            btn.click()
            self.assertEqual(w.selected,i)
            w.foot(True)
            self.assertFalse(w.bot.contacts[i].closed)
            w.foot(False)
            self.assertTrue(w.bot.contacts[i].closed)
        w.xyz[0].box.setValue(410)
        self.assertTrue('reach' in w.status.text() or 'requires' in w.status.text())
        w.joints[0].bar.setValue(300)
        self.assertEqual(w.bot.angles[3,0],30)
        w.set_gap(0)
        self.assertEqual(w.bot.contacts[3].state,"Touch")
        w.set_gap(.5)
        self.assertEqual(w.bot.contacts[3].state,"Closed")
        w.walk.click()
        self.assertTrue(w.timer.isActive())
        w.cycle.setValue(125)
        self.assertFalse(w.timer.isActive())
        self.assertEqual(sum(c.closed for c in w.bot.contacts),3)
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'pose.csv'
            with patch('arkbot.gui.QFileDialog.getSaveFileName',return_value=(str(path),'')):
                w.export()
            with path.open() as f:rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),4)
            self.assertEqual(rows[-1]['closed'],'0.0')
        w.close()
