# -*- coding: utf-8 -*-
"""W131 真窗口验证用启动器：原生平台起 MediaWindow，状态变化写日志。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("NKART_THEME", "dark")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
from editor_ui import MediaWindow

mw = MediaWindow()
mw.resize(1280, 860)
mw.show()
LOG = os.path.join(HERE, "w131_state.log")
last = [None]


def dump():
    try:
        v = mw.viewer
        st = (mw._mode, mw.stack.currentIndex(), mw.geometry().getRect(),
              round(float(v.canvas._scale), 4), bool(v.float_dock.isVisible()))
        if st != last[0]:
            last[0] = st
            from PySide6.QtCore import QPoint as _Q
            from PySide6.QtWidgets import QPushButton as _PB
            with open(LOG, "a", encoding="utf-8") as f:
                f.write("STATE mode=%s stack=%s geom=%s scale=%.4f dock=%s\n"
                        % (st[0], st[1], st[2], st[3], st[4]))
                for b in mw.findChildren(_PB):
                    if b.isVisible() and b.width() > 0:
                        p = b.mapTo(mw, _Q(0, 0))
                        f.write("BTN %r %d %d %d %d\n" % (
                            b.text(), p.x(), p.y(), b.width(), b.height()))
    except Exception as e:  # noqa: BLE001
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("ERR %r\n" % (e,))


with open(LOG, "w", encoding="utf-8") as f:
    f.write("HWND %s\n" % int(mw.winId()))
t = QTimer()
t.timeout.connect(dump)
t.start(120)
_OPEN = os.environ.get("NKART_OPEN", "")
if _OPEN and os.path.exists(_OPEN):
    QTimer.singleShot(500, lambda: mw.open(_OPEN))
QTimer.singleShot(25000, app.quit)
app.exec()
