# -*- coding: utf-8 -*-
r"""W254/W255 取证截图（放大对照，取景对齐用户 12-23 10:56/11:01 实拍）。

产出在 review\w254_shots\：
  w254-悬浮条-放大-{浅,深}.png       看图态悬浮条「批量/编辑」区域 3× 放大
  w254-顶栏-胶囊关于-放大-{浅,深}.png 顶栏「主题胶囊 + 关于」区域 3× 放大
  w255-底栏-放大-{浅,深}.png          编辑态底栏整排（撤销/重做/对比原图/取消/另存为/完成）2× 放大
  w254-窗口-看图-{浅,深}.png / w254-窗口-编辑-{浅,深}.png 整窗 1280×860
用法：C:\Python314\python.exe -X utf8 review\w254_shots.py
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
from PySide6.QtCore import QCoreApplication, QPoint, QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

TMP = tempfile.mkdtemp(prefix="w254_shots_")
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  os.path.join(TMP, "qs"))
QCoreApplication.setOrganizationName("NkartW254Shots")
QCoreApplication.setApplicationName("NkartW254Shots")

from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402

OUT = os.path.join(HERE, "w254_shots")
os.makedirs(OUT, exist_ok=True)
SRC = os.path.join(OUT, "_src")
os.makedirs(SRC, exist_ok=True)

EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(os.path.join(TMP, "recent.ini"),
                      QSettings.Format.IniFormat))

src = os.path.join(SRC, "w254.png")
if not os.path.exists(src):
    im = Image.new("RGB", (1400, 900), (36, 92, 150))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 420, 100), fill=(18, 18, 24))
    d.text((20, 30), "W254 DEMO  1400x900", fill=(255, 255, 255))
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


def _crop_zoom(pil, x, y, w, h, scale=3, margin=10):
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
    _pump(6)

    full = _to_pil(mw.grab().toImage())
    _save(full, "w254-窗口-看图-%s.png" % tag)

    # 悬浮条：批量/编辑 区域（对齐用户实拍取景）
    fb, fe = v.btn_float_batch, v.btn_float_edit
    p = fb.mapTo(mw, QPoint(0, 0))
    q = fe.mapTo(mw, QPoint(0, 0))
    x0 = p.x()
    x1 = q.x() + fe.width()
    y0 = min(p.y(), q.y())
    h = max(p.y() + fb.height(), q.y() + fe.height()) - y0
    _save(_crop_zoom(full, x0, y0, x1 - x0, h, 3, 8),
          "w254-悬浮条-放大-%s.png" % tag)

    # 顶栏：主题胶囊 + 关于（对齐用户实拍取景）
    pcap = mw.theme_switch.mapTo(mw, QPoint(0, 0))
    pab = mw.btn_about.mapTo(mw, QPoint(0, 0))
    x0 = pcap.x()
    x1 = pab.x() + mw.btn_about.width()
    y0 = max(0, pcap.y() - 4)
    h = (pab.y() + mw.btn_about.height()) - y0
    _save(_crop_zoom(full, x0, y0, x1 - x0, h, 3, 8),
          "w254-顶栏-胶囊关于-放大-%s.png" % tag)

    # 编辑态底栏
    mw.set_mode("edit")
    _pump(20)
    QTest.qWait(120)
    page = mw.page
    full2 = _to_pil(mw.grab().toImage())
    _save(full2, "w254-窗口-编辑-%s.png" % tag)
    btns = [page.btn_undo, page.btn_redo, page.btn_compare,
            page.btn_cancel, page.btn_saveas, page.btn_save]
    pts = [b.mapTo(mw, QPoint(0, 0)) for b in btns]
    x0 = min(pp.x() for pp in pts)
    x1 = max(pp.x() + b.width() for pp, b in zip(pts, btns))
    y0 = min(pp.y() for pp in pts)
    y1 = max(pp.y() + b.height() for pp, b in zip(pts, btns))
    _save(_crop_zoom(full2, x0, y0, x1 - x0, y1 - y0, 2, 8),
          "w255-底栏-放大-%s.png" % tag)

    # W255 追加：按用户 10:58 实拍取景（对比原图|分隔线|取消|另存为…|完成，2×）
    four = [page.btn_compare, page.btn_cancel, page.btn_saveas, page.btn_save]
    pts4 = [b.mapTo(mw, QPoint(0, 0)) for b in four]
    fx0 = min(pp.x() for pp in pts4)
    fx1 = max(pp.x() + b.width() for pp, b in zip(pts4, four))
    fy0 = min(pp.y() for pp in pts4)
    fy1 = max(pp.y() + b.height() for pp, b in zip(pts4, four))
    _save(_crop_zoom(full2, fx0, fy0, fx1 - fx0, fy1 - fy0, 2, 8),
          "w255-底栏-四钮-放大-%s.png" % tag)
    mw.close()
    _pump(8)

print("W254SHOTS PASS %d/%d" % (sum(ok), len(ok)))
assert all(ok), "存在截图失败"
