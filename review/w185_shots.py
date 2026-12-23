# -*- coding: utf-8 -*-
"""W185 看图空态方案 A 验证截图 + 断言（浅/深 + 拖入态）。

进程内 grab 零桌面渗色；QSettings 隔离到临时 ini（不污染注册表）。
产出 review\\w185_after-空态-浅.png / -深.png / -空态拖入-浅.png。
用法：C:\\Python314\\python.exe -X utf8 review\\w185_shots.py
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import (QApplication, QFrame, QLabel,  # noqa: E402
                               QPushButton)

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
from editor_ui import MediaWindow  # noqa: E402

OUT = HERE
ok = []
tmpdir = tempfile.mkdtemp(prefix="w185_shots_")
ini = os.path.join(tmpdir, "recent.ini")
old_rs = MediaWindow._recent_settings
MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(ini, QSettings.Format.IniFormat))


def _pump(n=20):
    for _ in range(n):
        app.processEvents()


# 造 2 张演示文件 + 1 个文件夹（最近打开 3 项）
demo_dir = os.path.join(tmpdir, "W185演示")
os.makedirs(demo_dir, exist_ok=True)
files = []
try:
    from PIL import Image
    for i, col in enumerate([(230, 120, 80), (80, 140, 220)], 1):
        p = os.path.join(tmpdir, "演示图片%d.png" % i)
        Image.new("RGB", (96, 64), col).save(p)
        files.append(p)
    for i in range(2):
        Image.new("RGB", (40, 40), (90, 90, 90)).save(
            os.path.join(demo_dir, "a%d.png" % i))
except Exception:                               # noqa: BLE001
    pass

_mw0 = MediaWindow()
_mw0._recent_record(files[0], "file")
_mw0._recent_record(files[1], "file")
_mw0._recent_record(demo_dir, "folder")
_mw0 = None
_pump(6)

for theme, tag in (("light", "浅"), ("dark", "深")):
    assert tm.apply(app, theme), "apply(%s)" % theme
    mw = MediaWindow()
    mw._geom_clamped = True        # 截图用固定 1280×900，不做夹屏
    mw.resize(1280, 900)
    mw.show()
    _pump(16)
    # 截图固定宽屏形态：卡宽 760（offscreen 屏 800 宽会在 showEvent 收窄）
    for _x in (mw._empty_drop, mw._empty_alt, mw._empty_recent_block):
        if _x is not None:
            _x.setFixedWidth(760)
    _pump(16)
    assert mw.stack.currentWidget() is mw._empty, "启动应在空态页"
    page = mw._empty
    # 断言：竖版 lockup 高 140 / 主 44 次 42 / 拖放卡 760 / 最近打开 3 项
    brand_lbl = page.findChild(QLabel, "emptyBrand")
    assert brand_lbl is not None and not brand_lbl.pixmap().isNull()
    assert brand_lbl.pixmap().height() == 140, brand_lbl.pixmap().height()
    btns = {b.property("emptyBtnText"): b
            for b in page.findChildren(QPushButton)}
    assert set(btns) == {"选择图片", "打开文件夹", "批量处理"}, set(btns)
    assert btns["选择图片"].height() == 44, btns["选择图片"].height()
    assert btns["打开文件夹"].height() == 42, btns["打开文件夹"].height()
    assert btns["批量处理"].height() == 42, btns["批量处理"].height()
    drop = page.findChild(QFrame, "emptyDropFrame")
    assert drop is not None and drop.width() == 760, drop and drop.width()
    recent = page.findChild(QFrame, "emptyRecentItem")
    items = page.findChildren(QFrame, "emptyRecentItem")
    assert recent is not None and len(items) == 3, len(items)
    img = mw.grab().toImage()
    path = os.path.join(OUT, "w185_after-空态-%s.png" % tag)
    img.save(path)
    size = os.path.getsize(path) if os.path.exists(path) else 0
    good = size > 20000
    ok.append(good)
    print("[%s] %d bytes %s  win=%dx%d" % (
        os.path.basename(path), size, "OK" if good else "FAIL",
        mw.width(), mw.height()))
    if theme == "light":
        # 拖入态（整窗 drag-over → 拖放卡实线 brand 描边 + 浅洗底）
        mw._set_drop_active(True)
        _pump(10)
        assert drop.property("dropActive") is True
        img2 = mw.grab().toImage()
        p2 = os.path.join(OUT, "w185_after-空态拖入-浅.png")
        img2.save(p2)
        s2 = os.path.getsize(p2) if os.path.exists(p2) else 0
        ok.append(s2 > 20000)
        print("[%s] %d bytes %s" % (os.path.basename(p2), s2,
                                    "OK" if s2 > 20000 else "FAIL"))
        mw._set_drop_active(False)
    mw.close()
    mw = None
    _pump(8)

MediaWindow._recent_settings = old_rs
print("W185_SHOTS %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                                 sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
