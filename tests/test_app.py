import unittest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication, QMessageBox
from unittest.mock import patch
import app


class AppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.qt = QApplication.instance() or QApplication([])
    def test_continuous_scrolling_and_page_local_edit(self):
        w = app.Window(); w.new()
        for _ in range(3): w.doc.new_page()
        w.refresh(); w.show(); self.qt.processEvents()
        self.assertEqual(len(w.canvas.rects), 4)
        self.assertLessEqual(w.tools.height(), 40)
        w.go(2); self.qt.processEvents(); self.assertEqual(w.index, 2)
        w.mode.setCurrentIndex(1)
        with patch.object(app.QInputDialog, "getMultiLineText", return_value=("Edited page three", True)):
            w.edit_area(QPointF(72*w.zoom, 72*w.zoom), QPointF(72*w.zoom, 72*w.zoom))
        self.assertIn("Edited page three", w.doc[2].get_text())
        self.assertNotIn("Edited page three", w.doc[0].get_text())
        w.undo(); self.assertNotIn("Edited page three", w.doc[2].get_text())
        w.dirty = False; w.close(); w.doc.close()
