# -*- coding: utf-8 -*-
r"""W192 官网正式图重截（1.4.1 代码，进程内 QWidget.grab，1820x1024@2x）。

产出 site_assets\ 下 13 张新图（01-13），并复制到 site_assets\1.4.1-2026-12-22\ 留档。
全部真实控件/真实 OCR；不用离屏平台（缺字体会豆腐），不用屏幕 DC（不带桌面）。
用法：C:\Python314\python.exe -X utf8 review\w192_site_shots.py
"""
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import QEvent, QPointF, QSettings, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402
import brand  # noqa: E402

OUT = os.path.join(ROOT, "site_assets")
ARCH = os.path.join(OUT, "1.4.1-2026-12-22")
os.makedirs(ARCH, exist_ok=True)
DEMO = os.path.join(HERE, "_site_demo")
IMG = os.path.join(DEMO, "demo1.png")
OCR_IMG = os.path.join(DEMO, "ocr", "ocr_sample_cn.png")
W, H = 1820, 1024

# 隔离 QSettings：不动用户真实「最近打开」；每主题重置为 demo1/2/3 三条
INI = os.path.join(DEMO, "w192_recent.ini")
EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(INI, QSettings.Format.IniFormat))


def _reset_recent():
    if os.path.exists(INI):
        os.remove(INI)
    qs = QSettings(INI, QSettings.Format.IniFormat)
    qs.setValue(EU.MediaWindow._RECENT_KEY, json.dumps(
        [{"path": os.path.abspath(os.path.join(DEMO, n)),
          "kind": "file", "ts": 0} for n in ("demo1.png", "demo2.png", "demo3.png")],
        ensure_ascii=False))
    qs.sync()


ok = []


def _pump(n=14):
    for _ in range(n):
        app.processEvents()


def shot(widget, name):
    path = os.path.join(OUT, name)
    img = widget.grab().toImage()
    img.save(path)
    shutil.copyfile(path, os.path.join(ARCH, name))
    size = os.path.getsize(path) if os.path.exists(path) else 0
    good = size > 8000
    ok.append(good)
    print("[%s] %dx%d %d bytes %s" % (
        name, img.width(), img.height(), size, "OK" if good else "FAIL"))
    return good


def _open_view(mw, path=None):
    if path:
        assert mw.open(path), "打开样张失败: %s" % path
    assert mw.wait_loaded(), "等待图片加载失败"
    _pump(16)


def _hover_toolbar(v):
    canvas = getattr(v, "canvas", None)
    if canvas is None:
        return
    from PySide6.QtTest import QTest
    QTest.mouseMove(canvas, canvas.rect().center())
    c = canvas.rect().center()
    for et in (QEvent.Type.Enter, QEvent.Type.HoverMove):
        ev = QMouseEvent(et, QPointF(c), QPointF(c), QPointF(c),
                         Qt.MouseButton.NoButton,
                         Qt.MouseButton.NoButton,
                         Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(canvas, ev)
    _pump(10)


def _select_tool(mw, row):
    page = mw.page
    page.tools.setCurrentRow(row)
    page.props.setCurrentIndex(row)
    _pump(14)


def _new_media(path=None):
    mw = EU.MediaWindow()
    mw._geom_clamped = True
    mw.resize(W, H)
    mw.show()
    _pump(18)
    if path:
        _open_view(mw, path)
    return mw


for theme, tag in (("light", "浅色"), ("dark", "深色")):
    assert tm.apply(app, theme), f"apply({theme}) 失败"
    _reset_recent()

    # ---- 01 批量首屏（仅浅色；主窗添加步骤，空队列 + 预设磁贴）----
    from app import MainWindow  # noqa: E402
    win = MainWindow()
    win.resize(W, H)
    win.show()
    win._goto_page(0)              # 主窗会记住上次步骤，显式回①添加
    _pump(18)
    if theme == "light":
        shot(win, "01-批量首屏.png")

    # ---- 12/13 设置页（批量主窗步骤②）----
    win._goto_page(1)
    _pump(20)
    shot(win, "12-设置-浅.png" if theme == "light"
         else "13-设置-深.png")
    win.close()
    _pump(8)

    # ---- 02/03 空态（方案A，带最近打开 3 条）----
    mw = _new_media()
    shot(mw, "02-空态-浅色.png" if theme == "light"
         else "03-空态-深色.png")

    # ---- 04/05 看图（悬浮条 + 缩略条）----
    _open_view(mw, IMG)
    mw.set_mode("view")
    _pump(10)
    _hover_toolbar(getattr(mw, "viewer", None))
    shot(mw, "04-看图-浅.png" if theme == "light"
         else "05-看图-深.png")

    # ---- 06/07 编辑页·调色面板（新三组+数值列，带示例数值）----
    mw.set_mode("edit")
    _pump(10)
    _select_tool(mw, 2)
    page = mw.page
    for key, val in (("brightness", 38), ("contrast", -22),
                     ("highlights", -10), ("saturation", 15)):
        s = page.adj_sliders.get(key)
        if s is not None:
            s.setValue(val)
    _pump(14)
    shot(mw, "06-编辑-浅.png" if theme == "light"
         else "07-编辑-深.png")
    mw.close()
    _pump(8)

    # ---- 08 文字面板（仅浅色，干净画布）----
    if theme == "light":
        mw3 = _new_media(IMG)
        mw3.set_mode("edit")
        _pump(10)
        _select_tool(mw3, 6)
        shot(mw3, "08-文字面板-浅.png")
        mw3.close()
        _pump(8)

    # ---- 10/11 关于页 ----
    dlg = brand.about_dialog(None)
    dlg.show()
    _pump(14)
    shot(dlg, "10-关于-浅.png" if theme == "light"
         else "11-关于-深.png")
    dlg.close()
    _pump(6)

    # ---- 09 提取文字（仅浅色，真实 OCR）----
    if theme == "light":
        mw2 = _new_media(OCR_IMG)
        mw2.set_mode("view")
        _pump(10)
        v = mw2.viewer
        assert v is not None and v.btn_ocr.isEnabled(), "提取文字按钮不可用"
        v._open_ocr()
        t0 = time.time()
        dlg2 = v._ocr_dialog
        assert dlg2 is not None, "OCR 面板未创建"
        while time.time() - t0 < 90:
            _pump(4)
            if not v._ocr_busy and dlg2.txt.toPlainText().strip():
                break
            time.sleep(0.05)
        text = dlg2.txt.toPlainText().strip()
        assert text, "OCR 未出文本"
        print("OCR_TEXT:", text.replace("\n", " | "))
        dlg2.resize(620, 420)
        _pump(12)
        shot(dlg2, "09-提取文字-浅.png")
        dlg2.close()
        mw2.close()
        _pump(6)

print("W192 %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                           sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
