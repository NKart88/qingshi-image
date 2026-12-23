import os, sys
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('NKART_NO_SETTINGS','1')
sys.path.insert(0, '.')
from PySide6.QtWidgets import QApplication, QWidget
import brand
from design import theme_manager as tm
from app import apply_global_theme
app = QApplication.instance() or QApplication(sys.argv)
os.makedirs('review/_about_probe', exist_ok=True)
for mode in ('light','dark'):
    tm.apply(mode)
    apply_global_theme(app)
    dlg = brand.about_dialog(None)
    dlg.show(); app.processEvents()
    print(mode, 'size', dlg.size().width(), dlg.size().height(), 'bg', dlg.palette().window().color().name())
    dlg.grab().save(f'review/_about_probe/about-{mode}.png')
    for w in dlg.findChildren(QWidget):
        if w.objectName():
            g=w.geometry(); print(' ', w.objectName(), type(w).__name__, g.x(), g.y(), g.width(), g.height())
    dlg.close()
