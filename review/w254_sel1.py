import os, sys, traceback
HERE=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,HERE); os.chdir(HERE)
import test_gui
from PySide6.QtWidgets import QApplication
app=QApplication.instance() or QApplication(sys.argv)
try:
    test_gui.test_w254_float_capsule_about(); print("SEL OK w254")
except Exception:
    traceback.print_exc(); print("SEL FAIL w254")
