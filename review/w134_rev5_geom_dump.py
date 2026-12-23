# -*- coding: utf-8 -*-
"""W135 一次性几何转储：旋转/翻转组在各逻辑字体像素下的实际排版。

用法（字体像素由环境变量 NKART_DPI_FONT_PX 控制，默认 16）：
  $env:NKART_DPI_FONT_PX='24'; python review\\w134_rev5_geom_dump.py
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

SAMPLE = os.path.join(HERE, "w133", "sample.png")


def main() -> int:
    from PySide6.QtGui import QFont, QFontDatabase, QFontInfo
    from PySide6.QtWidgets import (QApplication, QGridLayout, QGroupBox,
                                   QPushButton, QVBoxLayout)
    import editor_ui as EU
    from design import theme_manager as tm

    fpx = int(os.environ.get("NKART_DPI_FONT_PX", "16"))
    app = QApplication(sys.argv)
    for fn in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf"):
        fp = os.path.join(r"C:\Windows\Fonts", fn)
        if os.path.exists(fp):
            QFontDatabase.addApplicationFont(fp)
    fams = set(QFontDatabase.families())
    for name in ("Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "Segoe UI"):
        if name in fams:
            f = QFont(name)
            f.setPixelSize(fpx)
            app.setFont(f)
            break
    tm.apply(app, os.environ.get("NKART_DPI_THEME", "light"))
    # W135：QSS 字号覆盖维度——真实「文本大小」放大等价于 QSS 字号变大
    qss_px = os.environ.get("NKART_DPI_QSS_FONT_PX", "")
    if qss_px:
        app.setStyleSheet(app.styleSheet()
                          + "\nQPushButton { font-size: %spx; }" % qss_px)
        app.processEvents()

    mw = EU.MediaWindow(SAMPLE)
    mw.resize(1280, 860)
    mw.show()
    mw.set_mode("edit")
    page, props = mw.page, mw.page.props
    for _ in range(5):
        app.processEvents()
    page.tools.setCurrentRow(1)
    props.setCurrentIndex(1)
    for _ in range(5):
        app.processEvents()

    cur = props.currentWidget()
    print("FONT_PX=%d QSS_FONT_PX=%s props.w=%d page.w=%d cur.w=%d "
          "rot_cols=%s rot_avail=%s"
          % (fpx, qss_px or "-", props.width(), page.width(), cur.width(),
             getattr(page, "_rot_cols", None),
             page._rot_avail() if hasattr(page, "_rot_avail") else None))
    for g in cur.findChildren(QGroupBox):
        if not g.title().startswith("旋转"):
            continue
        gl = g.mapTo(props, g.rect().topLeft())
        print("GROUP %r geo=(%d,%d %dx%d) x_in_props=%d right=%d"
              % (g.title(), g.x(), g.y(), g.width(), g.height(), gl.x(),
                 gl.x() + g.width()))
        for lay in g.findChildren(QGridLayout):
            m = lay.contentsMargins()
            cr = lay.contentsRect()
            print("  GRID spacing h=%d v=%d margins=(%d,%d,%d,%d) "
                  "contentsRect=(%d,%d %dx%d) count=%d"
                  % (lay.horizontalSpacing(), lay.verticalSpacing(),
                     m.left(), m.top(), m.right(), m.bottom(),
                     cr.x(), cr.y(), cr.width(), cr.height(), lay.count()))
        for v in cur.findChildren(QVBoxLayout):
            m = v.contentsMargins()
            print("  PAGE_VBOX margins=(%d,%d,%d,%d) spacing=%d"
                  % (m.left(), m.top(), m.right(), m.bottom(), v.spacing()))
        for b in g.findChildren(QPushButton):
            if not b.text():
                continue
            bl = b.mapTo(props, b.rect().topLeft())
            print("  BTN %-12r x=%3d y=%3d w=%3d h=%3d right=%3d minW=%3d "
                  "hint=%3d adv=%3d eff_font_px=%s fam=%s"
                  % (b.text(), bl.x(), bl.y(), b.width(), b.height(),
                     bl.x() + b.width(), b.minimumWidth(),
                     b.sizeHint().width(), b.fontMetrics().horizontalAdvance(b.text()),
                     QFontInfo(b.font()).pixelSize(), b.font().family()))
    for th in list(getattr(mw.viewer, "_open_threads", [])):
        th.wait(2000)
    mw.close()
    mw.deleteLater()
    app.processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
