import os,sys
os.environ["QT_QPA_PLATFORM"]="offscreen"; os.environ["NKART_NO_SETTINGS"]="1"
sys.path.insert(0, r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool")
from PySide6.QtWidgets import QApplication
app=QApplication(sys.argv)
import app as AP
w=AP.MainWindow(); w.show()
for _ in range(6): app.processEvents()
for b in (w.btn_back,w.btn_about,w.btn_min,w.btn_close):
    print(b.objectName(), "h=",b.height(), "fixed=",b.minimumHeight(),b.maximumHeight(), "style=", b.styleSheet()[:200].replace("\n"," "))
