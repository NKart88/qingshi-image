import sys
from PySide6.QtWidgets import QApplication, QSlider, QWidget, QVBoxLayout
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QImage, QPainter, QColor
app = QApplication(sys.argv)
variants = {
 "a_999": "QSlider::groove:horizontal{height:4px;border-radius:999px;background:#e7ecfc;border:none;} QSlider::sub-page:horizontal{background:#4553d6;} QSlider::handle:horizontal{width:16px;height:16px;margin:-7px 0;border-radius:999px;background:#ffffff;border:2px solid #4553d6;}",
 "b_8": "QSlider::groove:horizontal{height:4px;border-radius:2px;background:#e7ecfc;border:none;} QSlider::sub-page:horizontal{background:#4553d6;} QSlider::handle:horizontal{width:16px;height:16px;margin:-7px 0;border-radius:8px;background:#4553d6;border:2px solid #ffffff;}",
 "c_50": "QSlider::groove:horizontal{height:6px;border-radius:3px;background:#e7ecfc;border:none;} QSlider::sub-page:horizontal{background:#4553d6;} QSlider::handle:horizontal{width:14px;height:14px;margin:-4px 0;border-radius:7px;background:#4553d6;border:none;}",
}
for name, qss in variants.items():
    w = QWidget(); l = QVBoxLayout(w); w.setStyleSheet(qss)
    s = QSlider(Qt.Orientation.Horizontal); s.setRange(0,100); s.setValue(50); s.setFixedWidth(160)
    l.addWidget(s); w.resize(180,40); w.show(); app.processEvents()
    img = QImage(180,40,QImage.Format.Format_ARGB32); img.fill(QColor("#ffffff"))
    p = QPainter(img); w.render(p, QPoint(0,0)); p.end()
    img.save(r"review\w134_rev5_slidetest_%s.png" % name)
    print(name, "saved")
