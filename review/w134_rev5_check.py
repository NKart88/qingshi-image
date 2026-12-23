# -*- coding: utf-8 -*-
r"""W134 rev5 红/绿证据 + 修前/修后对照截图。

两项用户反馈：
① 编辑页「旋转 / 翻转」按钮被截字（顺时针 90°/180°/270°、水平翻转、垂直翻转）。
   旧实现：属性侧栏 250px，3 列网格每列 ~65px，按钮 sizeHint 90~98px → 文字溢出裁切。
   新实现：2 列 + 最小宽 = max(fontMetrics 文字宽 + padding + border, sizeHint)，
   并统一两列等宽；顺检编辑页 8 个分组全部按钮都不截字。
② 调色滑杆手柄是空心方块。
   旧实现：theme.qss 给 QSlider::handle 写 border-radius:@r-pill(999px)，Qt 的
   QSS 子控件不接受超半宽半径 → 退化成直角方块（实测 review\w134_rev5_slidetest_a_999.png）。
   新实现：实心主题色圆点 14px + 2px 白描边 = 18px 外框，border-radius 写精确
   半宽 9px；hover 外框 20px / radius 10px；滑槽 4px 胶囊圆头，已填充主题色。

用法：python review\w134_rev5_check.py
输出：review\w134\rev5_rotate_before_after_<theme>.png
      review\w134\rev5_adjust_before_after_<theme>.png
      review\w134\rev5_slider_handles_<theme>.png
      review\w134\rev5_result.txt（同时打印）
"""
from __future__ import annotations

import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "w134")
sys.path.insert(0, ROOT)
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRect, Qt            # noqa: E402
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetrics,  # noqa: E402
                           QImage, QPainter)
from PySide6.QtWidgets import QApplication, QPushButton, QSlider  # noqa: E402

from design import tokens, tokens_light, theme_manager as tm  # noqa: E402

SAMPLE = os.path.join(HERE, "w133", "sample.png")
BACKUP = os.path.join(ROOT, "backup")
LINES: list[str] = []
FAILS = [0]


def ck(name: str, cond: bool, detail: str = "") -> bool:
    ok = bool(cond)
    if not ok:
        FAILS[0] += 1
    LINES.append("PASS  %s%s" % (name, (" :: " + detail) if detail else "") if ok
                 else "FAIL  %s :: %s" % (name, detail))
    return ok


def _load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _save_combo(images, labels, path):
    """2 张图横向拼，每张上面留 22px 标签条。

    面板宽取 max(图宽, 标签文字宽 + 16)，标签不再被画布右缘截断
    （旧实现直接按图宽排版，长标签会被裁掉一半）。
    """
    font = QFont("Microsoft YaHei UI", 10)
    fm = QFontMetrics(font)
    widths = [max(im.width(), fm.horizontalAdvance(lab) + 16)
              for im, lab in zip(images, labels)]
    w = sum(widths)
    h = max(im.height() for im in images) + 22
    out = QImage(w, h, QImage.Format.Format_ARGB32)
    out.fill(QColor("#ffffff"))
    p = QPainter(out)
    p.setFont(font)
    x = 0
    for im, lab, pw in zip(images, labels, widths):
        p.fillRect(x, 0, pw, 22, QColor("#e9edf5"))
        p.setPen(QColor("#14161c"))
        p.drawText(x + 8, 16, lab)
        p.drawImage(x + (pw - im.width()) // 2, 22, im)
        x += pw
    p.end()
    out.save(path)


def _brand_rgb(theme: str):
    return (0x45, 0x53, 0xD6) if theme == "light" else (0x4F, 0x5F, 0xD6)


def _is_brand(c: QColor, tol: int = 40) -> bool:
    rgb = _brand_rgb(CUR_THEME)
    return (abs(c.red() - rgb[0]) + abs(c.green() - rgb[1])
            + abs(c.blue() - rgb[2])) <= tol


CUR_THEME = "light"


def _measure_handle(img: QImage):
    """按主题色像素定位手柄，返回 {cx, center(实心?), diag(四角描边数), height}。

    旧实现是蓝描边空心方块：中心像素非主题色、对角 (±7,±7) 落在描边环上；
    新实现是实心主题色圆点（14px 实心 + 2px 白描边 = 外框 18px，半径 9）：
    中心为主题色、对角在圆外。"""
    h = img.height()
    mid = h // 2
    counts = {}
    for x in range(img.width()):
        counts[x] = sum(1 for y in range(h)
                        if _is_brand(QColor(img.pixel(x, y))))
    mx = max(counts.values()) if counts else 0
    if mx < 8:
        return None
    cols = [x for x, c in counts.items() if c >= mx - 1]
    cx = sum(cols) // len(cols)
    cy = mid
    center = _is_brand(QColor(img.pixel(cx, cy)))
    diag = 0
    for dx, dy in ((7, 7), (-7, 7), (7, -7), (-7, -7)):
        x, y = cx + dx, cy + dy
        if 0 <= x < img.width() and 0 <= y < h and _is_brand(QColor(img.pixel(x, y))):
            diag += 1
    ys = [y for y in range(h) if _is_brand(QColor(img.pixel(cx, y)))]
    height = (max(ys) - min(ys) + 1) if ys else 0
    return {"cx": cx, "cy": cy, "center": center, "diag": diag, "height": height}


def _render_slider(qss: str, theme: str, value: int = 50, hover: bool = False,
                   w: int = 180):
    app = QApplication.instance()
    app.setStyleSheet(qss)
    from PySide6.QtWidgets import QWidget, QVBoxLayout
    host = QWidget()
    host.resize(w, 34)
    lay = QVBoxLayout(host)
    lay.setContentsMargins(6, 10, 6, 10)
    s = QSlider(Qt.Orientation.Horizontal)
    s.setRange(-100, 100)
    s.setValue(value)
    lay.addWidget(s)
    host.show()
    app.processEvents()
    if hover:
        from PySide6.QtTest import QTest
        r = s.style().subControlRect(s.style().ComplexControl.CC_Slider, _opt(s),
                                     s.style().SubControl.SC_SliderHandle, s)
        QTest.mouseMove(s, r.center())
        app.processEvents()
    img = host.grab().toImage()
    host.hide()
    host.deleteLater()
    app.processEvents()
    return img, s


def _opt(s: QSlider):
    from PySide6.QtWidgets import QStyleOptionSlider
    o = QStyleOptionSlider()
    s.initStyleOption(o)
    return o


def _extract_handle_rule(qss: str):
    """解析 QSlider::handle:horizontal 的 width/height/border/border-radius。"""
    out = {}
    for sel, key in ((r"QSlider::handle:horizontal\s*\{([^}]*)\}", "normal"),
                     (r"QSlider::handle:horizontal:hover\s*\{([^}]*)\}", "hover")):
        m = re.search(sel, qss)
        if not m:
            continue
        body = m.group(1)
        d = {}
        for name in ("width", "height", "border-radius", "border", "background"):
            mm = re.search(r"%s\s*:\s*([^;]+);" % name, body)
            if mm:
                d[name] = mm.group(1).strip()
        out[key] = d
    return out


def _px(v: str):
    m = re.search(r"([0-9.]+)", v or "")
    return float(m.group(1)) if m else None


def _render_props(ui_mod, theme: str, row: int, qss: str):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    app.setStyleSheet(qss)
    mw = ui_mod.MediaWindow(SAMPLE)
    mw.resize(1280, 860)
    mw.show()
    mw.set_mode("edit")
    page = mw.page
    page.tools.setCurrentRow(row)
    page.props.setCurrentIndex(row)
    app.processEvents()
    full = mw.grab().toImage()
    pw = page.props
    pg = page.grab().toImage()
    crop = pg.copy(pw.x(), 0, pw.width(), pg.height())
    for th in list(getattr(mw.viewer, "_open_threads", [])):
        th.wait(2000)
    mw.close()
    mw.deleteLater()
    app.processEvents()
    return crop, full


def _btn_clip_report(ui_mod, theme: str, qss: str):
    """遍历编辑页 8 个分组，返回 (clipped_list, min_margin)。"""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    app.setStyleSheet(qss)
    mw = ui_mod.MediaWindow(SAMPLE)
    mw.resize(1280, 860)
    mw.show()
    mw.set_mode("edit")
    page = mw.page
    clipped = []
    min_margin = 10 ** 6
    for row in range(page.tools.count()):
        page.tools.setCurrentRow(row)
        page.props.setCurrentIndex(row)
        app.processEvents()
        cur = page.props.currentWidget()
        for b in cur.findChildren(QPushButton):
            txt = b.text()
            if not txt or not b.isVisible():
                continue
            bw = b.width()
            adv = b.fontMetrics().horizontalAdvance(txt)
            avail = bw - 2 * 12 - 2          # QSS padding 0 12px + 1px 边框
            margin = avail - adv
            min_margin = min(min_margin, margin)
            if margin < 0:
                clipped.append((txt, bw, adv, margin))
    for th in list(getattr(mw.viewer, "_open_threads", [])):
        th.wait(2000)
    mw.close()
    mw.deleteLater()
    app.processEvents()
    return clipped, min_margin


def main():
    global CUR_THEME
    os.makedirs(OUT, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv)
    for fn in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf"):
        fp = os.path.join(r"C:\Windows\Fonts", fn)
        if os.path.exists(fp):
            QFontDatabase.addApplicationFont(fp)
    fams = set(QFontDatabase.families())
    for name in ("Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "Segoe UI"):
        if name in fams:
            app.setFont(QFont(name))
            break

    old_ui = _load("ui_old_rev5", os.path.join(BACKUP, "editor_ui_w134_rev5_pre.py"))
    import editor_ui as new_ui

    old_dark_qss = tokens.build_qss(os.path.join(BACKUP, "theme_w134_rev5_pre.qss"))
    old_light_qss = tokens_light.build_qss(os.path.join(BACKUP, "theme_light_w134_rev5_pre.qss"))
    new_dark_qss = tokens.build_qss()
    new_light_qss = tokens_light.build_qss()

    # ---------------- T1 按钮不截字（红/绿） ----------------
    old_clip, old_min = _btn_clip_report(old_ui, "light", old_light_qss)
    new_clip, new_min = _btn_clip_report(new_ui, "light", new_light_qss)
    old_rot = [c for c in old_clip if c[0].startswith("顺时针") or "翻转" in c[0]]
    ck("T1 旧实现：旋转/翻转组按钮被截字（判红）",
       len(old_clip) >= 1 and len(old_rot) == 5,
       "clipped=%d %s min_margin=%d" % (len(old_clip), [c[0] for c in old_clip], old_min))
    ck("T1 新实现：编辑页 8 组所有按钮不截字（判绿）",
       not new_clip and new_min >= 0,
       "clipped=%d min_margin=%d" % (len(new_clip), new_min))
    # 文案保持完整（不靠缩短文案规避）
    # （从新实现旋转页按钮文本核对）
    app.setStyleSheet(new_light_qss)
    mw = new_ui.MediaWindow(SAMPLE)
    mw.resize(1280, 860)
    mw.show()
    mw.set_mode("edit")
    mw.page.tools.setCurrentRow(1)
    app.processEvents()
    texts = [b.text() for b in mw.page.props.currentWidget().findChildren(QPushButton)]
    for lab in ("顺时针 90°", "顺时针 180°", "顺时针 270°", "水平翻转", "垂直翻转"):
        ck("T1 文案完整：%s" % lab, lab in texts, str(texts))
    mw.close()
    mw.deleteLater()
    app.processEvents()

    # ---------------- T2 滑杆手柄（QSS 规则红/绿） ----------------
    h_old = _extract_handle_rule(old_light_qss)
    h_new = _extract_handle_rule(new_light_qss)
    h_new_dark = _extract_handle_rule(new_dark_qss)

    def _radius_ok(rule):
        w = _px(rule.get("width", "")) or 0
        bw = _px(rule.get("border", "")) or 0
        r = _px(rule.get("border-radius", "")) or 0
        outer = w + 2 * bw
        return r, outer

    r_old, o_old = _radius_ok(h_old.get("normal", {}))
    r_new, o_new = _radius_ok(h_new.get("normal", {}))
    r_new_d, o_new_d = _radius_ok(h_new_dark.get("normal", {}))
    ck("T2 旧 QSS 规则判红：border-radius(999) 远超手柄半宽",
       r_old > o_old / 2 + 1, "radius=%s outer=%s" % (r_old, o_old))
    ck("T2 新 QSS 规则判绿：border-radius == 手柄外框半宽",
       abs(r_new - o_new / 2) <= 1, "radius=%s outer=%s" % (r_new, o_new))
    ck("T2 新实现：手柄外框 18px（14px 实心圆点 + 2px 白描边）", 16 <= o_new <= 20,
       "outer=%s" % o_new)
    ck("T2 新实现：2px 白描边（亮/暗同值 #ffffff）",
       h_new.get("normal", {}).get("border", "").strip() == "2px solid #ffffff"
       and h_new_dark.get("normal", {}).get("border", "").strip() == "2px solid #ffffff",
       "light=%s dark=%s" % (h_new.get("normal", {}).get("border"),
                             h_new_dark.get("normal", {}).get("border")))
    ck("T2 深色同规则：border-radius == 半宽",
       abs(r_new_d - o_new_d / 2) <= 1, "radius=%s outer=%s" % (r_new_d, o_new_d))
    ck("T2 新实现：实心主题色圆点（背景=brand）",
       h_new.get("normal", {}).get("background", "").strip() in ("#4553d6",),
       str(h_new.get("normal")))
    ck("T2 新实现：hover 外框更大（微放大）",
       _px(h_new.get("hover", {}).get("width", "")) or 0 > (_px(h_new.get("normal", {}).get("width", "")) or 0),
       "hover=%s normal=%s" % (h_new.get("hover"), h_new.get("normal")))

    # ---------------- T3 滑杆渲染像素（红/绿，亮暗双主题） ----------------
    for theme, old_q, new_q in (("light", old_light_qss, new_light_qss),
                                ("dark", old_dark_qss, new_dark_qss)):
        CUR_THEME = theme
        im_old, _s1 = _render_slider(old_q, theme)
        im_new, _s2 = _render_slider(new_q, theme)
        mo = _measure_handle(im_old)
        mn = _measure_handle(im_new)
        ck("T3[%s] 旧实现：空心方块（中心非主题色、对角落描边）（判红）" % theme,
           mo is not None and (not mo["center"]) and mo["diag"] >= 2,
           "handle=%s" % mo)
        ck("T3[%s] 新实现：实心圆点 + 四角在圆外（判绿）" % theme,
           mn is not None and mn["center"] and mn["diag"] == 0,
           "handle=%s" % mn)
        ck("T3[%s] 新实现：手柄实心圆直径 14px（+2px 白描边=外框 18px）" % theme,
           mn is not None and 12 <= mn["height"] <= 18,
           "height=%s" % (mn["height"] if mn else None))
        # 截图：旧|新 手柄特写（裁滑杆行）
        _save_combo([im_old, im_new],
                    ["%s 旧：空心方块 (999px 半径失效)" % theme,
                     "%s 新：实心主题色圆点 + 白描边圆环" % theme],
                    os.path.join(OUT, "rev5_slider_handles_%s.png" % theme))

    # ---------------- T4 对照截图（亮/暗 × 旋转/调色） ----------------
    for theme in ("light", "dark"):
        old_q = old_light_qss if theme == "light" else old_dark_qss
        new_q = new_light_qss if theme == "light" else new_dark_qss
        for row, nm, cn in ((1, "rotate", "旋转 / 翻转"), (2, "adjust", "调色滑杆")):
            im_o, _ = _render_props(old_ui, theme, row, old_q)
            im_n, _ = _render_props(new_ui, theme, row, new_q)
            _save_combo([im_o, im_n],
                        ["%s 修前（%s）" % (theme, cn), "%s 修后（%s）" % (theme, cn)],
                        os.path.join(OUT, "rev5_%s_before_after_%s.png" % (nm, theme)))

    LINES.append("FAILS=%d" % FAILS[0])
    txt = "\n".join(LINES) + "\n"
    with open(os.path.join(OUT, "rev5_result.txt"), "w", encoding="utf-8") as fh:
        fh.write(txt)
    print(txt)
    sys.exit(1 if FAILS[0] else 0)


if __name__ == "__main__":
    main()
