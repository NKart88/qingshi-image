# -*- coding: utf-8 -*-
"""W193 红灯排查 2：aboutToQuit 触发时机 + 窗口关闭是否取消 _LIVE_THREADS。"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("NKART_THEME", "dark")

from PySide6.QtWidgets import QApplication, QMainWindow
import test_gui as T
import viewer as V

fired = []
T.main()
app = QApplication.instance()
app.aboutToQuit.connect(lambda: fired.append(1))
print("after main fired=%d" % len(fired), flush=True)

for fn in (T.test_target_size, T.test_format_labels, T.test_target_dimensions,
           T.test_pdf_merge, T.test_transform):
    b = len(fired)
    fn()
    print("STEP %s fired_delta=%d" % (fn.__name__, len(fired) - b), flush=True)

# 模拟 viewer 的退出钩子已安装后再关窗
V._ensure_quit_hook()


class Dummy:
    def __init__(self):
        self.cancelled = False
        self.waited = False

    def request_cancel(self):
        self.cancelled = True

    def wait(self, ms=0):
        self.waited = True


d = Dummy()
V._LIVE_THREADS.add(d)
b = len(fired)
w = QMainWindow()
w.show()
app.processEvents()
w.close()
print("close immediate: fired_delta=%d cancelled=%s" % (len(fired) - b, d.cancelled), flush=True)
app.processEvents()
print("after pe: fired_delta=%d cancelled=%s waited=%s" % (len(fired) - b, d.cancelled, d.waited), flush=True)
print("DBG_QUIT2 DONE", flush=True)
