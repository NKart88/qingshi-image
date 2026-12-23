# -*- coding: utf-8 -*-
r"""W250 取证截图：看图悬浮条「批量 / 编辑」内联矢量图标 + 未保存守卫浮条统一文案。

产出在 review\w250_shots\：
  w250-悬浮条-批量编辑图标-{浅,深}.png   看图态悬浮条（1280×860 整窗）
  w250-悬浮条-图标放大-{浅,深}.png       悬浮条工具栏区域 3× 放大（批量/编辑图标目检）
  w250-守卫-保存并看图-{浅,深}.png       编辑脏态点「取消」→ 守卫浮条（保存并看图/放弃并看图/取消）
  w250-守卫-浮条放大-{浅,深}.png         守卫浮条 3× 放大（文案统一目检）
用法：C:\Python314\python.exe -X utf8 review\w250_shots.py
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
from PySide6.QtCore import QCoreApplication, QPoint, QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

TMP = tempfile.mkdtemp(prefix="w250_shots_")
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  os.path.join(TMP, "qs"))
QCoreApplication.setOrganizationName("NkartW250Shots")
QCoreApplication.setApplicationName("NkartW250Shots")

from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402

OUT = os.path.join(HERE, "w250_shots")
os.makedirs(OUT, exist_ok=True)
SRC = os.path.join(OUT, "_src")
os.makedirs(SRC, exist_ok=True)

EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(os.path.join(TMP, "recent.ini"),
                      QSettings.Format.IniFormat))

src = os.path.join(SRC, "w250.png")
if not os.path.exists(src):
    im = Image.new("RGB", (1400, 900), (36, 92, 150))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 420, 100), fill=(18, 18, 24))
    d.text((20, 30), "W250 DEMO  1400x900", fill=(255, 255, 255))
    d.ellipse((880, 120, 1280, 520), fill=(242, 220, 130))
    im.save(src)

ok = []


def _pump(n=12):
    for _ in range(n):
        app.processEvents()


def _to_pil(qimg):
    return Image.frombytes("RGBA", (qimg.width(), qimg.height()),
                           qimg.constBits().tobytes(), "raw", "BGRA")


def _save(pil, name):
    p = os.path.join(OUT, name)
    pil.save(p)
    good = os.path.getsize(p) > 3000
    ok.append(good)
    print("[%s] %dx%d %d bytes %s" % (name, pil.width, pil.height,
                                      os.path.getsize(p),
                                      "OK" if good else "FAIL"))


def _crop_zoom(pil, x, y, w, h, scale=3, margin=14):
    x0 = max(0, x - margin)
    y0 = max(0, y - margin)
    x1 = min(pil.width, x + w + margin)
    y1 = min(pil.height, y + h + margin)
    c = pil.crop((x0, y0, x1, y1))
    return c.resize((c.width * scale, c.height * scale), Image.LANCZOS)


for theme, tag in ((tm.LIGHT, "浅"), (tm.DARK, "深")):
    assert tm.apply(app, theme), "切主题失败：%s" % theme
    _pump(6)

    mw = EU.MediaWindow()
    mw._geom_clamped = True
    mw.resize(1280, 860)
    mw.show()
    _pump(12)
    assert mw.open(src), "打开失败"
    assert mw.wait_loaded(60000), "加载超时"
    _pump(12)
    QTest.qWait(140)
    v = mw.viewer
    v._wake_dock()
    v._dock_timer.stop()
    _pump(4)
    fb, fe = v.btn_float_batch, v.btn_float_edit
    assert fb.isVisible() and fe.isVisible()
    assert not fb.icon().isNull() and not fe.icon().isNull()
    _pump(6)

    full = _to_pil(mw.grab().toImage())
    _save(full, "w250-悬浮条-批量编辑图标-%s.png" % tag)
    # 放大：批量/编辑两钮所在区域（tool_bar 的右半段）
    p = v.btn_float_batch.mapTo(mw, QPoint(0, 0))
    q = v.btn_float_edit.mapTo(mw, QPoint(0, 0))
    x0 = p.x()
    x1 = q.x() + fe.width()
    y0 = min(p.y(), q.y())
    h = max(p.y() + fb.height(), q.y() + fe.height()) - y0
    _save(_crop_zoom(full, x0, y0, x1 - x0, h, 3, 10),
          "w250-悬浮条-图标放大-%s.png" % tag)

    # 编辑态脏 → 底栏「取消」→ 守卫浮条（保存并看图/放弃并看图/取消）
    mw.set_mode("edit")
    _pump(20)
    QTest.qWait(140)
    page = mw.page
    page._on_inplace_edited()
    _pump(12)
    QTest.qWait(80)
    assert mw.lbl_dirty.text() == "● 未保存", mw.lbl_dirty.text()
    page.btn_cancel.click()
    _pump(16)
    QTest.qWait(100)
    assert mw._guard.isVisible(), "守卫浮条未出现"
    labels = [b.text() for b, _ in mw._guard._btns]
    assert labels == ["保存并看图", "放弃并看图", "取消"], labels
    full2 = _to_pil(mw.grab().toImage())
    _save(full2, "w250-守卫-保存并看图-%s.png" % tag)
    gp = mw._guard.mapTo(mw, QPoint(0, 0))
    _save(_crop_zoom(full2, gp.x(), gp.y(),
                     mw._guard.width(), mw._guard.height(), 3, 12),
          "w250-守卫-浮条放大-%s.png" % tag)
    mw.close()
    _pump(8)

print("W250SHOTS PASS %d/%d" % (sum(ok), len(ok)))
assert all(ok), "存在截图失败"
