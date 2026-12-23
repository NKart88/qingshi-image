# -*- coding: utf-8 -*-
"""W186 看图细节优化（顶栏分段槽 / 关于钮 / 缩略图 S/M/L 槽 / 字体）验证截图。

进程内 grab 零桌面渗色；产出 review\\w186_after-*.png + 几何与像素断言。
用法：C:\\Python314\\python.exe -X utf8 review\\w186_shots.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton, QWidget  # noqa: E402
from PySide6.QtCore import QPoint, QRect  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402
import viewer as V  # noqa: E402

OUT = HERE
IMG = os.path.join(ROOT, "review", "_site_demo", "demo1.png")
if not os.path.exists(IMG):
    IMG = os.path.join(ROOT, "pi_test", "ocr_sample.png")
ok = []


def _pump(n=14):
    for _ in range(n):
        app.processEvents()


def shot_child(win, child, name):
    img = win.grab().toImage()
    dpr = img.devicePixelRatio() or 1.0
    pos = child.mapTo(win, QPoint(0, 0))
    rect = QRect(int(pos.x() * dpr), int(pos.y() * dpr),
                 int(child.width() * dpr), int(child.height() * dpr))
    path = os.path.join(OUT, name + ".png")
    img.copy(rect).save(path)
    size = os.path.getsize(path) if os.path.exists(path) else 0
    good = size > 800
    ok.append(good)
    print("[%s] %d bytes %s" % (os.path.basename(path), size,
                                "OK" if good else "FAIL"))
    return img


def px(img, widget, x, y):
    dpr = img.devicePixelRatio() or 1.0
    return img.pixelColor(int(x * dpr), int(y * dpr))


for theme, tag in (("light", "浅"), ("dark", "深")):
    assert tm.apply(app, theme), "apply(%s)" % theme
    col = tm.modules().COLORS
    mw = EU.MediaWindow(IMG)
    mw.resize(1280, 860)
    mw.show()
    mw.set_mode("view")
    _pump(16)
    tb = mw.findChild(QWidget, "titleBar")
    img = shot_child(mw, tb, "w186_after-顶栏-看图中-%s" % tag)

    # 几何断言：槽 34 高、段 54×28、关于 34 高、三键 46×32、顶栏 40
    assert tb.height() == 40, tb.height()
    tr = mw.seg_track
    assert tr.height() == 34, tr.height()
    for b in (mw.btn_view, mw.btn_edit):
        assert (b.width(), b.height()) == (54, 28), (b.width(), b.height())
    assert mw.btn_about.height() == 34, mw.btn_about.height()
    for b in (mw.btn_min, mw.btn_max, mw.btn_close):
        assert (b.width(), b.height()) == (46, 32), (b.width(), b.height())
    assert (mw.title_sep.width(), mw.title_sep.height()) == (1, 20)
    # 水平相邻关系：seg → 8 → sep → 8 → about → 16 → min
    p_seg = tr.mapTo(mw, QPoint(0, 0))
    p_sep = mw.title_sep.mapTo(mw, QPoint(0, 0))
    p_ab = mw.btn_about.mapTo(mw, QPoint(0, 0))
    p_min = mw.btn_min.mapTo(mw, QPoint(0, 0))
    assert p_sep.x() - (p_seg.x() + tr.width()) == 8, (p_seg.x(), p_sep.x())
    assert p_ab.x() - (p_sep.x() + 1) == 8, (p_sep.x(), p_ab.x())
    assert p_min.x() - (p_ab.x() + mw.btn_about.width()) == 16, \
        (p_ab.x(), p_min.x())

    # 像素：槽底色 == bg-sunken；选中段底色 == brand
    sel = mw.btn_view
    sp = sel.mapTo(mw, QPoint(0, 0))
    c_sel = px(img, mw, sp.x() + 2, sp.y() + 14)
    exp = QColor(col["brand"])
    assert max(abs(c_sel.red() - exp.red()), abs(c_sel.green() - exp.green()),
               abs(c_sel.blue() - exp.blue())) <= 8, \
        ("selected seg color", c_sel.name(), exp.name())
    tp = tr.mapTo(mw, QPoint(0, 0))
    c_tr = px(img, mw, tp.x() + 1, tp.y() + 17)  # 槽左缘中部（槽底）
    exp_s = QColor(col["bg-sunken"])
    assert max(abs(c_tr.red() - exp_s.red()), abs(c_tr.green() - exp_s.green()),
               abs(c_tr.blue() - exp_s.blue())) <= 10, \
        ("track color", c_tr.name(), exp_s.name())
    print("  [%s] track px=%s exp=%s" % (tag, c_tr.name(), exp_s.name()))

    # 编辑选中态
    mw.set_mode("edit")
    _pump(10)
    shot_child(mw, tb, "w186_after-顶栏-编辑中-%s" % tag)

    # ---- 缩略图 S/M/L 槽 ----
    folder = os.path.join(ROOT, "review", "_site_demo")
    files = [os.path.join(folder, n) for n in
             ("demo1.png", "demo2.png", "demo3.png")]
    v = V.ImageViewer()
    v.resize(1100, 700)
    v.show()
    try:
        assert v.open(IMG) and v.wait_loaded()
        strip = v.strip
        strip.set_files(files, select=files[0])
        _pump(20)
        foot = strip._foot
        img2 = shot_child(v, foot, "w186_after-缩略图-%s" % tag)
        shot_child(v, strip, "w186_after-胶片条全条-%s" % tag)
        tt = strip._thumb_track
        assert tt.height() == 34, tt.height()
        for b in strip._size_btns.values():
            assert (b.width(), b.height()) == (34, 28), (b.width(), b.height())
        lbl = strip.findChild(QLabel, "thumbSizeLbl")
        assert lbl is not None and lbl.styleSheet() == "", lbl.styleSheet()
        # 未选 / 选中像素
        sb = strip._size_btns[strip.size_key]
        full = v.grab().toImage()
        sp2 = sb.mapTo(v, QPoint(0, 0))
        c2 = px(full, v, sp2.x() + 2, sp2.y() + 14)
        assert max(abs(c2.red() - exp.red()), abs(c2.green() - exp.green()),
                   abs(c2.blue() - exp.blue())) <= 8, \
            ("checked thumb color", c2.name(), exp.name())
        # 切主题后标签色刷新（W186 修掉一次性内联样式）
        tm.apply(app, "light" if theme == "dark" else "dark")
        _pump(10)
        assert strip._foot.styleSheet() != "", "foot QSS 未重挂"
        last = strip.findChild(QLabel, "thumbSizeLbl")
        assert last is not None and last.styleSheet() == ""
        tm.apply(app, theme)
        _pump(8)
    finally:
        v.close()
        v = None
        _pump(6)

    mw.close()
    mw = None
    _pump(6)

print("W186_SHOTS %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                                 sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
