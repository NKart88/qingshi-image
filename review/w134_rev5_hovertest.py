import sys
sys.path.insert(0, "review")
import w134_rev5_check as C
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
app = QApplication(sys.argv)
from design import tokens_light
C.CUR_THEME = "light"
qss = tokens_light.build_qss()
im, s = C._render_slider(qss, "light")
print("normal", C._measure_handle(im))
s.setAttribute(Qt.WidgetAttribute.WA_UnderMouse, True)
app.processEvents()
host = s.parentWidget()
img = host.grab().toImage()
print("hover", C._measure_handle(img))
