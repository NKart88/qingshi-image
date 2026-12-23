# -*- coding: utf-8 -*-
r"""W132 rev3 红绿证据：旧实现（backup\*_w132_pre.py）判红 / 新实现判绿。

逐项：
  T1 翻页圆钮：旧 42x30（全局 QSS min-height 覆盖 setFixedSize）→ 新 42x42 正圆
  T2 圆钮底色：旧 bg-card 纯白（alpha 196）→ 新 bg-sunken 浅灰（#eceef3）
  T3 任务条底板：旧 _ViewerFloatDock 无 WA_StyledBackground、无底板绘制 → 新有
  T4 任务条内边距/距底：旧 (10,6,10,6) + 距底 12px → 新 (10,8,10,8) + 距底 20px
  T5 顶栏分段：旧 QSS min-height 30 内容 → 64x38 → 新 54x26 + radius 8

用法（offscreen）：
  python review\w133\red_green.py
输出 review\w133\red_green_result.txt 与 .png（对照图）。
"""
from __future__ import annotations

import importlib.util
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402


def _load_old(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _center_pixel(btn) -> tuple[int, int, int]:
    img = QImage(btn.width(), btn.height(), QImage.Format.Format_ARGB32)
    img.fill(0)
    btn.render(img)
    c = img.pixelColor(7, btn.height() // 2)
    return c.red(), c.green(), c.blue()


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    from design import theme_manager as tm
    import viewer as NEW
    import editor_ui as NEW_EU

    tm.apply(app, tm.LIGHT)
    OLD = _load_old("viewer_w132_old", r"backup\viewer_w132_pre.py")

    lines: list[str] = []
    fails = 0

    def check(name: str, old_val, new_val, want_old, ok_new):
        nonlocal fails
        old_red = old_val == want_old
        new_green = bool(ok_new(new_val))
        ok = old_red and new_green
        if not ok:
            fails += 1
        lines.append(
            f"{'PASS' if ok else 'FAIL'} {name}: old={old_val} want_old={want_old} "
            f"old_red={old_red} new={new_val} new_green={new_green}")

    # T1 圆钮尺寸：放进布局里量（旧版 sizeHint 高 30，被布局压成 42x30 椭圆）
    from PySide6.QtWidgets import QVBoxLayout

    def _in_layout(btn):
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(btn)
        host.resize(120, 120)
        host.show()
        for _ in range(5):
            app.processEvents()
        return host, (btn.width(), btn.height())

    ob = OLD._NavButton("left", circle=True, size=42)
    nb = NEW._NavButton("left", circle=True, size=42)
    oh, osz = _in_layout(ob)
    nh, nsz = _in_layout(nb)
    check("T1 圆钮尺寸(布局内)", osz, nsz, (42, 30),
          lambda v: v == (42, 42))
    check("T1 圆钮 sizeHint", (ob.sizeHint().width(), ob.sizeHint().height()),
          (nb.sizeHint().width(), nb.sizeHint().height()), (76, 30),
          lambda v: v == (42, 42))

    # T2 圆钮底色（取圆心左侧 7, h/2 的像素）
    oc = _center_pixel(ob)
    nc = _center_pixel(nb)
    check("T2 圆钮底色(取(7,h/2))", oc, nc, (255, 255, 255),
          lambda v: v[0] <= 245 and v[1] <= 245 and v[2] <= 248)

    # T3/T4 底板属性与尺寸
    od = OLD._ViewerFloatDock(QWidget(), QWidget())
    nd = NEW._ViewerFloatDock(QWidget(), QWidget())
    od.show(); nd.show()
    for _ in range(5):
        app.processEvents()
    od_attr = od.testAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    nd_attr = nd.testAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    check("T3 底板 WA_StyledBackground", od_attr, nd_attr, False, lambda v: v is True)
    om = od._grid.contentsMargins()
    nm = nd._grid.contentsMargins()
    check("T4 底板上内边距", om.top(), nm.top(), 6, lambda v: v == 8)
    check("T4 底板左内边距", om.left(), nm.left(), 10, lambda v: v == 10)

    # 距底：place(stage_w, stage_h) 后 dock.y + dock.height 与 stage_h 的差
    def _gap(mod, d):
        d.resize(d.sizeHint())
        sw, sh = 1200, 700
        d.place(sw, sh)
        return sh - (d.y() + d.height())

    og = _gap(OLD, od)
    ng = _gap(NEW, nd)
    check("T4 距底", og, ng, 12, lambda v: 16 <= v <= 24)

    # T5 顶栏分段：按各自源码真实构造（固定宽/固定尺寸 + 各自 _seg_qss），量布局内尺寸
    import re
    from PySide6.QtWidgets import QPushButton
    old_src = io.open(os.path.join(ROOT, r"backup\editor_ui_w132_pre.py"),
                      encoding="utf-8").read()
    new_src = io.open(os.path.join(ROOT, "editor_ui.py"), encoding="utf-8").read()
    OLD_EU = _load_old("editor_ui_w132_old",
                       r"backup\editor_ui_w132_pre.py")
    S, I, B, F = "#eef0ff", "#2b3a67", "#3b5bdb", "#666666"

    def _seg_sizes(mod, qss_fn, fixed):
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        b = QPushButton("看图")
        b.setCheckable(True)
        b.setChecked(True)
        b.setObjectName("segBtn")
        fixed(b)
        b.setStyleSheet(qss_fn(S, I, B, F))
        lay.addWidget(b)
        host.resize(140, 80)
        host.show()
        for _ in range(6):
            app.processEvents()
        return (b.width(), b.height())

    def _old_fixed(b):
        b.setFixedWidth(64)

    def _new_fixed(b):
        b.setFixedSize(54, 26)

    oseg = _seg_sizes(OLD_EU, OLD_EU.MediaWindow._seg_qss, _old_fixed)
    nseg = _seg_sizes(NEW_EU, NEW_EU.MediaWindow._seg_qss, _new_fixed)
    check("T5 分段尺寸(按源码构造+布局内)", oseg, nseg, (64, 38),
          lambda v: v == (54, 26))
    old_rad = re.search(r"border-radius:\s*(\d+)px", old_src[old_src.find("def _seg_qss"):
                        old_src.find("def _seg_qss") + 900])
    new_rad = re.search(r"border-radius:\s*(\d+)px", new_src[new_src.find("def _seg_qss"):
                        new_src.find("def _seg_qss") + 900])
    check("T5 分段圆角", old_rad.group(1) if old_rad else None,
          new_rad.group(1) if new_rad else None, "6", lambda v: v == "8")

    # 对照图：旧/新圆钮并排
    try:
        from PySide6.QtGui import QColor
        canvas = QImage(260, 80, QImage.Format.Format_ARGB32)
        canvas.fill(QColor("#f5f6f9"))
        p = QPainter(canvas)
        p.drawPixmap(30, 20, ob.grab())
        p.drawPixmap(160, 20, nb.grab())
        p.end()
        canvas.save(os.path.join(HERE, "red_green_arrow.png"))

        canvas2 = QImage(300, 80, QImage.Format.Format_ARGB32)
        canvas2.fill(QColor("#f5f6f9"))
        p = QPainter(canvas2)
        for i, pal in enumerate([(255, 255, 255), (236, 238, 243)]):
            p.fillRect(20 + i * 140, 20, 40, 40, QColor(*pal))
        p.end()
        canvas2.save(os.path.join(HERE, "red_green_bg.png"))
    except Exception as e:  # noqa: BLE001
        lines.append(f"WARN 对照图失败: {e}")

    lines.append(f"FAILS={fails}")
    text = "\n".join(lines)
    print(text)
    io.open(os.path.join(HERE, "red_green_result.txt"), "w",
            encoding="utf-8", newline="\n").write(text + "\n")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
