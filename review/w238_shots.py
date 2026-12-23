# -*- coding: utf-8 -*-
r"""W238/W241 取证截图：顶栏主题胶囊 / 批量顶栏统一 / 编辑 chip 小圆角 / 文字就地输入。

产出在 review\w238_shots\：
  w238-批量空态-{浅,深}.png      批量页空态 + 顶栏主题胶囊
  w238-批量队列-{浅,深}.png      批量页有队列 + 顶栏返回/标题/胶囊/窗控
  w238-看图-{浅,深}.png          看图页：顶栏胶囊 + 悬浮条「批量 / 编辑」
  w238-编辑-chip-{浅,深}.png     编辑页：未保存 chip 小圆角矩形
  w238-文字就地输入-{浅,深}.png  文字工具点画布后的内联输入框
用法：C:\Python314\python.exe -X utf8 review\w238_shots.py
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["NKART_NO_SETTINGS"] = "1"
os.environ.pop("NKART_THEME", None)

from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtCore import (QCoreApplication, QPoint, QSettings, Qt)  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

# 隔离 QSettings：不读写真实配置（几何/最近文件/主题都不落用户目录）
TMP = tempfile.mkdtemp(prefix="w238_shots_")
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  os.path.join(TMP, "qs"))
QCoreApplication.setOrganizationName("NkartW238Shots")
QCoreApplication.setApplicationName("NkartW238Shots")

from design import theme_manager as tm  # noqa: E402
import app as A  # noqa: E402
import editor_ui as EU  # noqa: E402
from PySide6.QtWidgets import QApplication as _QA  # noqa: E402

OUT = os.path.join(HERE, "w238_shots")
os.makedirs(OUT, exist_ok=True)
SRC = os.path.join(OUT, "_src")
os.makedirs(SRC, exist_ok=True)

EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(os.path.join(TMP, "recent.ini"),
                      QSettings.Format.IniFormat))

files = []
for i in range(6):
    p = os.path.join(SRC, "d%02d.png" % (i + 1))
    if not os.path.exists(p):
        im = Image.new("RGB", (1400, 900), (30 + i * 14, 80 + i * 6, 150 - i * 5))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 520, 130), fill=(18, 18, 24))
        d.text((20, 30), "W238 DEMO #%02d  1400x900" % (i + 1),
               fill=(255, 255, 255))
        d.ellipse((900, 100, 1300, 500), fill=(242, 220, 130))
        d.polygon([(140, 800), (720, 340), (1260, 800)], fill=(36, 44, 90))
        im.save(p)
    files.append(p)

ok = []


def _pump(n=12):
    for _ in range(n):
        app.processEvents()


def _to_pil(qimg):
    return Image.frombytes("RGBA", (qimg.width(), qimg.height()),
                           qimg.constBits().tobytes(), "raw", "BGRA")


def _save(widget, name):
    pil = _to_pil(widget.grab().toImage())
    p = os.path.join(OUT, name)
    pil.save(p)
    good = os.path.getsize(p) > 8000
    ok.append(good)
    print("[%s] %dx%d %d bytes %s" % (name, pil.width, pil.height,
                                      os.path.getsize(p),
                                      "OK" if good else "FAIL"))


for theme, tag in ((tm.LIGHT, "浅"), (tm.DARK, "深")):
    assert tm.apply(app, theme), "切主题失败：%s" % theme
    _pump(6)

    # 1) 批量页空态（无队列）
    win = A.MainWindow()
    win.resize(1280, 860)
    win.show()
    _pump(14)
    QTest.qWait(120)
    assert win.theme_switch.isVisible() and win.btn_back.isVisible()
    _save(win, "w238-批量空态-%s.png" % tag)

    # 2) 批量页有队列（顶栏：‹ 返回看图 / 批量处理 / 胶囊 / 关于 / 窗控）
    win.add_paths(files[:3])
    _pump(20)
    QTest.qWait(160)
    _save(win, "w238-批量队列-%s.png" % tag)
    win.close()
    _pump(6)

    # 3) 看图页（顶栏胶囊 + 悬浮条「批量 / 编辑」）
    mw = EU.MediaWindow()
    mw._geom_clamped = True
    mw.resize(1280, 860)
    mw.show()
    _pump(12)
    assert mw.open(files[0]), "打开失败"
    assert mw.wait_loaded(60000), "加载超时"
    _pump(12)
    QTest.qWait(140)
    mw.viewer._wake_dock()
    mw.viewer._dock_timer.stop()
    _pump(4)
    assert mw.viewer.btn_float_batch.isVisible()
    assert mw.viewer.btn_float_edit.isVisible()
    _save(mw, "w238-看图-%s.png" % tag)

    # 4) 编辑页未保存 chip（小圆角矩形）
    mw.set_mode("edit")
    _pump(20)
    QTest.qWait(160)
    mw.page._on_inplace_edited()
    _pump(12)
    QTest.qWait(100)
    assert mw.lbl_dirty.text() == "● 未保存", mw.lbl_dirty.text()
    assert "border-radius:8px" in mw.lbl_dirty.styleSheet()
    _save(mw, "w238-编辑-chip-%s.png" % tag)

    # 5) 文字工具：点画布 → 就地输入框
    mw.page.tools.setCurrentRow(6)
    _pump(8)
    cv = mw.page.canvas
    assert cv.mode == "text", cv.mode
    p = QPoint(cv.width() // 2, cv.height() // 2)
    QTest.mouseClick(cv, Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.NoModifier, p)
    _pump(8)
    ed = cv._inline
    assert ed is not None and ed.isVisible(), "内联输入框未出现"
    ed.setText("点击画布直接输入")
    _pump(6)
    _save(mw, "w238-文字就地输入-%s.png" % tag)
    # Esc 取消，别留下未收尾的输入框
    QTest.keyClick(ed, Qt.Key.Key_Escape)
    _pump(6)
    assert cv._inline is None
    mw.close()
    _pump(6)

print("W238SHOTS PASS %d/%d" % (sum(ok), len(ok)))
assert all(ok), "存在截图失败"
