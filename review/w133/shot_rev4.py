# -*- coding: utf-8 -*-
r"""W133 rev4 截图：胶片条修前/修后（旧 backup\viewer_w133_pre.py vs 新）、
缩略图 2x 放大、左右箭头同框（亮/暗）。offscreen 输出到 review\w133\。
"""
from __future__ import annotations

import importlib.util
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _files() -> list[str]:
    from PIL import Image, ImageDraw
    d = os.path.join(HERE, "_rev4_src")
    os.makedirs(d, exist_ok=True)
    specs = [("p1.png", (500, 800), (196, 140, 96)),
             ("p2.png", (800, 500), (90, 130, 180)),
             ("p3.png", (600, 600), (150, 90, 120)),
             ("p4.png", (420, 900), (210, 190, 120)),
             ("p5.png", (900, 420), (80, 150, 120)),
             ("p6.png", (520, 700), (130, 130, 160))]
    out = []
    for name, size, color in specs:
        fp = os.path.join(d, name)
        if not os.path.exists(fp):
            im = Image.new("RGB", size, color)
            dr = ImageDraw.Draw(im)
            for y in range(20, size[1] - 20, 60):
                dr.line([(20, y), (size[0] - 20, y)], fill=(30, 30, 30), width=3)
            dr.rectangle([10, 10, size[0] - 11, size[1] - 11],
                         outline=(255, 255, 255), width=8)
            im.save(fp)
        out.append(fp)
    # 透明底 PNG（检查非对称图不出黑边）
    ap = os.path.join(d, "p7_alpha.png")
    if not os.path.exists(ap):
        im = Image.new("RGBA", (300, 600), (0, 0, 0, 0))
        dr = ImageDraw.Draw(im)
        dr.ellipse([50, 100, 250, 500], fill=(220, 90, 70, 255))
        im.save(ap)
    out.append(ap)
    return out


def _wait_loaded_strip(v, n: int, secs: float = 8.0):
    t0 = time.time()
    while time.time() - t0 < secs:
        app.processEvents()
        cells = v.strip._labels[:n]
        if cells and all(c._pixmap is not None for c in cells):
            break
        time.sleep(0.02)
    for _ in range(20):
        app.processEvents()
        time.sleep(0.01)


def _shot(mod, files):
    v = mod.ImageViewer()
    v.resize(1280, 860)
    v.show()
    v.open(files[0])
    v.wait_loaded()
    v.strip.set_size("M")
    v.strip.set_files(files, select=files[0])
    _wait_loaded_strip(v, 5)
    return v


def main() -> int:
    global app
    app = QApplication.instance() or QApplication(sys.argv)
    from design import theme_manager as tm
    tm.apply(app, tm.LIGHT)
    import viewer as NEW
    OLD = _load("viewer_w133_old_shot", r"backup\viewer_w133_pre.py")
    files = _files()

    ov = _shot(OLD, files)
    nv = _shot(NEW, files)

    def strip_rect(v):
        sp = v.strip.mapTo(v, QPoint(0, 0))
        return sp.x(), sp.y(), v.strip.width(), v.strip.height()

    def crop_strip(v, pad=10):
        gi = v.grab().toImage()
        x, y, w, h = strip_rect(v)
        x0 = max(0, x - pad)
        y0 = max(0, y - pad)
        x1 = min(gi.width(), x + w + pad)
        y1 = min(gi.height(), y + h + pad)
        return gi.copy(x0, y0, x1 - x0, y1 - y0)

    oc = crop_strip(ov)
    nc = crop_strip(nv)
    oc.save(os.path.join(HERE, "before_strip.png"))
    nc.save(os.path.join(HERE, "after_strip.png"))
    W = max(oc.width(), nc.width()) + 24
    comp = QImage(W, oc.height() + nc.height() + 24, QImage.Format.Format_ARGB32_Premultiplied)
    comp.fill(QColor("#f4f6f9"))
    p = QPainter(comp)
    p.drawImage(12, 8, oc)
    p.drawImage(12, 8 + oc.height() + 8, nc)
    p.end()
    comp.save(os.path.join(HERE, "rev4_strip_before_after.png"))

    # 缩略图 2x 放大（取新版本胶片条）
    x0, y0, w0, h0 = strip_rect(nv)
    gi = nv.grab().toImage()
    cell_region = gi.copy(x0 + 14, y0 + 10, min(430, w0 - 28), min(150, h0 - 20))
    zoom = cell_region.scaled(cell_region.width() * 2, cell_region.height() * 2,
                              Qt.AspectRatioMode.KeepAspectRatio,
                              Qt.TransformationMode.SmoothTransformation)
    zoom.save(os.path.join(HERE, "rev4_thumbs_2x.png"))

    # 左右箭头同框（亮）
    def arrow_canvas(v, bg: str, name: str):
        tiles = []
        for b in (v.btn_edge_prev, v.btn_edge_next):
            gi = b.grab().toImage()
            tiles.append(gi.scaled(gi.width() * 3, gi.height() * 3,
                                   Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation))
        c = QImage(tiles[0].width() * 2 + 36, tiles[0].height() + 24,
                   QImage.Format.Format_ARGB32_Premultiplied)
        c.fill(QColor(bg))
        p = QPainter(c)
        p.drawImage(12, 12, tiles[0])
        p.drawImage(12 + tiles[0].width() + 12, 12, tiles[1])
        p.end()
        c.save(os.path.join(HERE, name))
        return c

    a_l = arrow_canvas(nv, "#f4f6f9", "rev4_arrows_light.png")
    nv.close()
    ov.close()

    tm.apply(app, tm.DARK)
    dv = _shot(NEW, files)
    dc = crop_strip(dv)
    dc.save(os.path.join(HERE, "after_strip_dark.png"))
    a_d = arrow_canvas(dv, "#0d1016", "rev4_arrows_dark.png")
    dv.close()
    tm.apply(app, tm.LIGHT)

    # 四格：左亮/右亮/左暗/右暗
    all_im = QImage(a_l.width(), a_l.height() + a_d.height() + 16,
                    QImage.Format.Format_ARGB32_Premultiplied)
    all_im.fill(QColor("#f4f6f9"))
    p = QPainter(all_im)
    p.drawImage(0, 0, a_l)
    p.drawImage(0, a_l.height() + 16, a_d)
    p.end()
    all_im.save(os.path.join(HERE, "rev4_arrows_both.png"))

    print("SAVED rev4_strip_before_after.png / rev4_thumbs_2x.png / rev4_arrows_both.png / after_strip_dark.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
