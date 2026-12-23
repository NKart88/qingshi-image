# -*- coding: utf-8 -*-
r"""W203：60 张大图（1000×750）列表，点末张缩略图——滚动保持/耗时/选中校验。
用法：C:\Python314\python.exe -X utf8 review\w203_50probe.py
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt, QPoint  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402

tm.apply(app, "light")
OUT = os.path.join(HERE, "w203_probe")
os.makedirs(OUT, exist_ok=True)
INI = os.path.join(OUT, "w203_recent.ini")
EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(INI, QSettings.Format.IniFormat))

files = []
for i in range(60):
    p = os.path.join(OUT, "big%02d.png" % (i + 1))
    if not os.path.exists(p):
        im = Image.new("RGB", (1000, 750), (30 + i * 3, 90 + (i * 5) % 120, 170))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 260, 70), fill=(15, 15, 15))
        d.text((10, 22), "BIG #%02d" % (i + 1), fill=(255, 255, 255))
        for k in range(0, 1000, 100):
            d.line((k, 0, k, 750), fill=(255, 255, 255), width=1)
        im.save(p)
    files.append(p)

mw = EU.MediaWindow()
mw.resize(1280, 860)
mw.show()
for _ in range(12):
    app.processEvents()
assert mw.open(files[0]), "打开首图失败"
assert mw.wait_loaded(60000), "首图加载超时"
t_dir0 = time.perf_counter()
n = mw.viewer.strip.set_directory(files[0])
t_dir = time.perf_counter() - t_dir0
for _ in range(20):
    app.processEvents()
strip = mw.viewer.strip
QTest.qWait(160)
assert n == 60, n
bar = strip._scroll.horizontalScrollBar()
assert len(strip._labels) == 60
cells_before = [id(c) for c in strip._labels]
print("set_directory 60 张耗时 %.1f ms; bar max=%d" % (t_dir * 1000, bar.maximum()))

# 先点第 30 张，再点末张（贴近用户操作）
t0 = time.perf_counter()
QTest.mouseClick(strip._labels[29], Qt.MouseButton.LeftButton)
assert mw.viewer.wait_loaded(60000), "点第30张后打开超时"
for _ in range(20):
    app.processEvents()
QTest.qWait(120)
v30 = bar.value()
el30 = time.perf_counter() - t0
assert strip.current_index == 29 and bar.value() > 0, ("第30张", strip.current_index, bar.value())

t1 = time.perf_counter()
QTest.mouseClick(strip._labels[59], Qt.MouseButton.LeftButton)
assert mw.viewer.wait_loaded(60000), "点末张后打开超时"
for _ in range(20):
    app.processEvents()
QTest.qWait(140)
el60 = time.perf_counter() - t1
print("第30张 点击→加载+渲染 %.0f ms, bar=%d/%d" % (el30 * 1000, v30, bar.maximum()))
print("末张   点击→加载+渲染 %.0f ms, bar=%d/%d" % (el60 * 1000, bar.value(), bar.maximum()))
assert strip.current_index == 59, strip.current_index
assert strip._labels[59]._selected
assert os.path.abspath(mw.path) == os.path.abspath(files[59]), mw.path
assert mw.lbl_file.text() == "big60.png", mw.lbl_file.text()
assert bar.value() > v30, ("末张滚动未继续前移", bar.value(), v30)
assert bar.value() <= bar.maximum()
assert [id(c) for c in strip._labels] == cells_before, "W195：同目录不应重建格子"
vp = strip._scroll.viewport()
tl = strip._labels[59].mapTo(vp, QPoint(0, 0))
lr = strip._labels[59].rect().translated(tl)
assert vp.rect().intersects(lr), ("末张不在可视区", lr, vp.rect())
print("末张可视区：label=%s viewport=%s" % (lr, vp.rect()))

# 键盘 ← 一次：仍保持（不回零）
v_last = bar.value()
QTest.keyClick(mw.viewer, Qt.Key.Key_Left)
assert mw.viewer.wait_loaded(60000)
for _ in range(20):
    app.processEvents()
QTest.qWait(120)
assert strip.current_index == 58 and strip._labels[58]._selected
assert bar.value() > 0, ("W206 键盘 ← 后回零", bar.value())
print("键盘 ← 后 index=%d bar=%d/%d" % (strip.current_index, bar.value(), bar.maximum()))
print("W203-60大图末张 通过 ✔")
mw.close()
for _ in range(10):
    app.processEvents()
