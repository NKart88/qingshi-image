# -*- coding: utf-8 -*-
"""W174 参数面板重做（§A 箭头修复 + §B 调色面板）验证截图，进程内 grab 零渗色。

产出（review\\）：
  w174_after-调色-浅.png / w174_after-调色-深.png
  w174_after-箭头-下拉-浅.png / -深.png   （裁剪页 比例 QComboBox）
  w174_after-箭头-步进-浅.png / -深.png   （文字页 字号 QSpinBox）
用法：python -X utf8 review\\w174_shots.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402
from PySide6.QtCore import QPoint, QRect  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402

OUT = HERE
IMG = os.path.join(ROOT, "review", "_site_demo", "demo1.png")
if not os.path.exists(IMG):
    IMG = os.path.join(ROOT, "pi_test", "ocr_sample.png")
ok = []


def _pump(n=14):
    for _ in range(n):
        app.processEvents()


def shot(widget, name):
    path = os.path.join(OUT, name + ".png")
    widget.grab().toImage().save(path)
    size = os.path.getsize(path) if os.path.exists(path) else 0
    good = size > 3000
    ok.append(good)
    print("[%s] %d bytes %s" % (os.path.basename(path), size,
                                "OK" if good else "FAIL"))


def shot_child(win, child, name):
    """从整窗 grab 里按控件几何裁剪——子控件单独 grab 会丢窗口背景（深色变白底）。"""
    img = win.grab().toImage()
    dpr = img.devicePixelRatio() or 1.0
    pos = child.mapTo(win, QPoint(0, 0))
    rect = QRect(int(pos.x() * dpr), int(pos.y() * dpr),
                 int(child.width() * dpr), int(child.height() * dpr))
    path = os.path.join(OUT, name + ".png")
    img.copy(rect).save(path)
    size = os.path.getsize(path) if os.path.exists(path) else 0
    good = size > 3000
    ok.append(good)
    print("[%s] %d bytes %s" % (os.path.basename(path), size,
                                "OK" if good else "FAIL"))


import editor_ui as EU  # noqa: E402

for theme, tag in (("light", "浅"), ("dark", "深")):
    assert tm.apply(app, theme), "apply(%s)" % theme
    mw = EU.MediaWindow(IMG)
    mw.resize(1280, 860)
    mw.show()
    mw.set_mode("edit")
    page, props = mw.page, mw.page.props
    _pump(16)

    # --- 调色面板：填非零值验证数值列颜色/双极填充 ---
    page.tools.setCurrentRow(2)
    props.setCurrentIndex(2)
    _pump(6)
    for key, val in (("brightness", 38), ("contrast", -22),
                     ("saturation", 15), ("highlights", -10)):
        s = page.adj_sliders.get(key)
        if s is not None:
            s.setValue(val)
    _pump(8)
    assert page.adj_sliders["brightness"].value() == 38
    txt = page._adj_value_lbls["contrast"].text()
    assert txt == "\u221222", txt
    print("受控断言：数值列 brightness=%r contrast=%r 重置全部按钮=%s" % (
        page._adj_value_lbls["brightness"].text(), txt,
        any(b.text() == "重置全部" for b in props.findChildren(QPushButton))))
    assert page._adj_value_lbls["saturation"].text() == "+15"
    assert page._adj_value_lbls["highlights"].text() == "\u221210"
    shot_child(mw, props, "w174_after-调色-%s" % tag)

    # 重置全部连 _adj_reset：回零后标签全 0
    page._adj_reset()
    _pump(4)
    assert all(s.value() == 0 for s in page.adj_sliders.values())
    assert all(l.text() == "0" for l in page._adj_value_lbls.values())
    print("重置全部后归零断言 OK")

    # --- 箭头：裁剪页 比例下拉 ---
    page.tools.setCurrentRow(0)
    props.setCurrentIndex(0)
    _pump(8)
    shot_child(mw, props, "w174_after-箭头-下拉-%s" % tag)

    # --- 文字面板（§C）：对齐分段 + 色块字段（含字体下拉/字号步进两处箭头）---
    page.tools.setCurrentRow(6)
    props.setCurrentIndex(6)
    _pump(8)
    shot_child(mw, props, "w174_after-文字-%s" % tag)
    page._align_btns["center"].click()
    _pump(3)
    assert page.canvas.p["text_align"] == "center", page.canvas.p["text_align"]
    page._align_btns["left"].click()
    _pump(3)
    assert page.canvas.p["text_align"] == "left"
    print("对齐分段写回断言 OK（center→left）")

    # --- §E：画笔/马赛克/模糊/形状 ---
    for row_idx, name in ((3, "画笔"), (4, "马赛克"), (5, "模糊"), (7, "形状")):
        page.tools.setCurrentRow(row_idx)
        props.setCurrentIndex(row_idx)
        _pump(6)
        shot_child(mw, props, "w174_after-%s-%s" % (name, tag))
    assert page._swatch_btn("shape_color", "描边色").objectName() == "fieldBtn"

    mw.close()
    _pump(6)

print("W174_SHOTS %s (%d/%d)" % (
    "PASS" if all(ok) else "FAIL", sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
