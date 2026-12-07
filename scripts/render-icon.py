"""Rebuild the Windows multi-resolution icon from its editable SVG source."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication
from PIL import Image

root = Path(__file__).resolve().parents[1]
app = QApplication.instance() or QApplication([])
image = QImage(1024, 1024, QImage.Format_ARGB32_Premultiplied)
image.fill(Qt.transparent)
painter = QPainter(image)
renderer = QSvgRenderer(str(root / "assets/app-icon.svg"))
if not renderer.isValid():
    raise ValueError("Invalid icon SVG")
renderer.render(painter)
painter.end()
image.save(str(root / "assets/app-icon.png"))
with Image.open(root / "assets/app-icon.png") as source:
    source.save(root / "assets/app-icon.ico", sizes=[(n,n) for n in (16,24,32,48,64,128,256)])
