# -*- coding: utf-8 -*-
r"""W206 缩略图同步专项取证：进程内 grab，60 张列表取第 1 / 第 30 / 末张 × 浅/深。

断言（每档）：
- strip.current_index == 主图索引（= MediaWindow(path) 对应文件）
- 当前缩略图在胶片条可视区内（不被滚回头部）
- 第 30 / 末张时滚动条 value > 0
用法：C:\Python314\python.exe -X utf8 review\w206_strip_shots.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402

OUT = os.path.join(HERE, "w206_shots")
os.makedirs(OUT, exist_ok=True)
SRC = os.path.join(OUT, "_src")
os.makedirs(SRC, exist_ok=True)
INI = os.path.join(OUT, "w206_recent.ini")
EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(INI, QSettings.Format.IniFormat))

N = 60
files = []
for i in range(N):
    p = os.path.join(SRC, "img%02d.png" % (i + 1))
    if not os.path.exists(p):
        im = Image.new("RGB", (640, 420), (40 + i * 3 % 160, 90 + i * 5 % 120, 150))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 120, 34), fill=(20, 20, 20))
        d.text((8, 8), "#%02d" % (i + 1), fill=(255, 255, 255))
        im.save(p)
    files.append(p)

ok = []


def _pump(n=16):
    for _ in range(n):
        app.processEvents()


def shot(widget, name):
    path = os.path.join(OUT, name)
    img = widget.grab().toImage()
    img.save(path)
    good = os.path.getsize(path) > 8000
    ok.append(good)
    print("[%s] %dx%d %d bytes %s" % (
        name, img.width(), img.height(), os.path.getsize(path),
        "OK" if good else "FAIL"))


def visible_in_strip(strip, idx):
    lbl = strip._labels[idx]
    bar = strip._scroll.horizontalScrollBar()
    vw = strip._scroll.viewport().width()
    x = lbl.x() - bar.value()
    return x >= -1 and x + lbl.width() <= vw + 1, (x, lbl.width(), vw,
                                                  bar.value(), bar.maximum())


for theme, tag in (("light", "浅"), ("dark", "深")):
    assert tm.apply(app, theme), "apply(%s) 失败" % theme
    mw = EU.MediaWindow()
    mw._geom_clamped = True
    mw.resize(1820, 1024)
    mw.show()
    _pump(18)
    assert mw.open(files[0]), "打开首图失败"
    assert mw.wait_loaded(60000), "等待首图加载失败"
    _pump(16)
    strip = mw.viewer.strip
    assert strip.set_directory(files[0]) == N, "胶片条目录数量不符"
    _pump(16)
    QTest.qWait(120)
    bar = strip._scroll.horizontalScrollBar()
    assert len(strip._labels) == N, "格子数不符 %d" % len(strip._labels)
    assert strip.current_index == 0 and bar.value() == 0, "初始状态不符"
    vis, info = visible_in_strip(strip, 0)
    assert vis, ("首张缩略图不在可视区", info)
    shot(mw, "w206-第1张-%s.png" % tag)

    # 第 30 张（索引 29）：真实点击缩略图
    QTest.mouseClick(strip._labels[29], Qt.MouseButton.LeftButton)
    assert mw.wait_loaded(60000), "点第 30 张后打开超时"
    _pump(16)
    QTest.qWait(140)
    assert strip.current_index == 29, ("点第 30 张后索引不符",
                                       strip.current_index)
    assert os.path.abspath(mw.path) == os.path.abspath(files[29]), \
        ("主图未同步到第 30 张", mw.path)
    assert strip._labels[29]._selected, "第 30 格未选中"
    assert bar.value() > 0, ("第 30 张滚动未居中（值 0）", bar.value())
    vis, info = visible_in_strip(strip, 29)
    assert vis, ("第 30 张缩略图不在可视区", info)
    shot(mw, "w206-第30张-%s.png" % tag)

    # 末张：真实点击第 60 张缩略图
    QTest.mouseClick(strip._labels[N - 1], Qt.MouseButton.LeftButton)
    assert mw.wait_loaded(60000), "点末张后打开超时"
    _pump(16)
    QTest.qWait(140)
    assert strip.current_index == N - 1, ("末张索引不符",
                                          strip.current_index)
    assert os.path.abspath(mw.path) == os.path.abspath(files[N - 1]), \
        ("主图未同步到末张", mw.path)
    assert strip._labels[N - 1]._selected, "末格未选中"
    assert bar.value() > 0, ("末张滚动值应 > 0", bar.value())
    vis, info = visible_in_strip(strip, N - 1)
    assert vis, ("末张缩略图不在可视区", info)
    shot(mw, "w206-末张-%s.png" % tag)

    # 键盘 ← 翻一张：索引/滚动同步（从末张回退到第 59 张）
    v_before = bar.value()
    QTest.keyClick(mw.viewer, Qt.Key.Key_Left)
    assert mw.wait_loaded(60000), "键盘 ← 后打开超时"
    _pump(16)
    QTest.qWait(140)
    assert strip.current_index == N - 2, ("键盘 ← 后索引不符",
                                          strip.current_index)
    assert bar.value() >= v_before - 1, "键盘翻页后滚动不应回头"
    vis, info = visible_in_strip(strip, N - 2)
    assert vis, ("键盘 ← 后缩略图不在可视区", info)
    print("[W206-%s] 1/30/末张 + 键盘 ← 索引与滚动同步 OK" % tag)

    mw.close()
    _pump(10)

print("W206SHOTS %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                                sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
