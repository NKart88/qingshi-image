"""W134 rev5: 在真实 MediaWindow(1280x860, edit 模式, 亮色主题) 里量编辑页 8 个分组
每个按钮的几何：是否越出 250px 属性侧栏、contents 宽度是否够文字（截字）。

用法：python review\\w134_smoke\\probe_rotate_fit.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QFont, QFontDatabase  # noqa: E402
from PySide6.QtWidgets import QApplication, QGroupBox, QPushButton  # noqa: E402

import editor_ui as EU  # noqa: E402
from design import tokens_light, theme_manager as tm  # noqa: E402

SAMPLE = os.path.join(ROOT, "review", "w133", "sample.png")

app = QApplication.instance() or QApplication(sys.argv)
for fn in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf"):
    fp = os.path.join(r"C:\Windows\Fonts", fn)
    if os.path.exists(fp):
        QFontDatabase.addApplicationFont(fp)
fams = set(QFontDatabase.families())
for name in ("Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "Segoe UI"):
    if name in fams:
        app.setFont(QFont(name))
        break
print("FONT", app.font().family())
app.setStyleSheet(tokens_light.build_qss())

mw = EU.MediaWindow(SAMPLE)
mw.resize(1280, 860)
mw.show()
mw.set_mode("edit")
page = mw.page
props = page.props
print("props width", props.width())

overflow = []
clipped = []
for row in range(page.tools.count()):
    page.tools.setCurrentRow(row)
    props.setCurrentIndex(row)
    app.processEvents()
    cur = props.currentWidget()
    pg_min = cur.minimumSizeHint().width()
    print("--- page %d minHint=%d width=%d" % (row, pg_min, cur.width()))
    for b in cur.findChildren(QPushButton):
        txt = b.text()
        if not txt or not b.isVisible():
            continue
        tl = b.mapTo(props, b.rect().topLeft())
        adv = b.fontMetrics().horizontalAdvance(txt)
        avail = b.width() - 2 * 12 - 2
        margin = avail - adv
        right = tl.x() + b.width()
        flag = ""
        if tl.x() < 0 or right > props.width():
            flag += " OVERFLOW"
            overflow.append((row, txt, tl.x(), right))
        if margin < 0:
            flag += " CLIP"
            clipped.append((row, txt, b.width(), adv, margin))
        print("  %-14s x=%4d w=%4d right=%4d minW=%4d adv=%4d margin=%4d%s"
              % (txt, tl.x(), b.width(), right, b.minimumWidth(), adv, margin, flag))
    for g in cur.findChildren(QGroupBox):
        gl = g.mapTo(props, g.rect().topLeft())
        if gl.x() < 0 or gl.x() + g.width() > props.width():
            print("  GROUP OVERFLOW %r x=%d w=%d minHint=%d"
                  % (g.title(), gl.x(), g.width(), g.minimumSizeHint().width()))

for th in list(getattr(mw.viewer, "_open_threads", [])):
    th.wait(2000)
mw.close()
mw.deleteLater()
app.processEvents()
print("OVERFLOW_COUNT=%d" % len(overflow), overflow)
print("CLIP_COUNT=%d" % len(clipped), clipped)
