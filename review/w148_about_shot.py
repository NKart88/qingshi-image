# -*- coding: utf-8 -*-
"""W148：关于页亮/暗双主题截图（brand.about_dialog）。"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool")
os.chdir(r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool")

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
from brand import about_dialog  # noqa: E402

for tag, mode in (("light", tm.LIGHT), ("dark", tm.DARK)):
    ok = tm.apply(app, mode)
    dlg = about_dialog(None)
    dlg.show()
    app.processEvents()
    out = os.path.join("review", "w148_about_%s.png" % tag)
    pm = dlg.grab()
    pm.save(out)
    print(tag, "theme_ok=", ok, "size=", pm.width(), "x", pm.height(),
          "->", out, os.path.getsize(out), "bytes")
    dlg.close()
    app.processEvents()
print("DONE")
