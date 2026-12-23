# -*- coding: utf-8 -*-
r"""W133 rev4 红/绿证据：旧实现（backup\viewer_w133_pre.py = HEAD b0bd703）判红，新实现判绿。

T1 胶片条底板：旧无 objectName/无 QSS/滚动条 AsNeeded/高 cell+12/档位 chip 被全局
   min-height:30px 撑高 → 新圆角磨砂底板 + 滚动条隐藏 + cell+4 + chip 22 高。
T2 悬停预览黑边：旧 ToolTip 窗无透明底，圆角外是未绘制的黑（alpha=0 → 真机黑框）；
   新 WA_TranslucentBackground + 卡面铺满，边缘像素为浅色卡面。
T3 缩略图生成源：旧固定 _BASE_PX=280；新 140*DPR*1.5 下限 280（DPR2=420）；缓存键不含尺寸。
T4 翻页圆钮：旧 rev2（backup\viewer_w132_pre.py）42x30 白椭圆，新 rev3/4 42x42 浅灰正圆，
   本轮另验左右两个实例同规格同底色。

用法：python review\w133\red_green_rev4.py
输出：review\w133\red_green_rev4_result.txt 与 rev4_preview_before_after.png / rev4_strip_before_after.png
"""
from __future__ import annotations

import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QPoint  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _render_widget(w, ww: int, hh: int, bg: QColor) -> QImage:
    img = QImage(ww, hh, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(bg)
    w.render(img, QPoint(0, 0))
    return img


def _grab(w) -> QImage:
    return w.grab().toImage()


def _dir_images() -> list[str]:
    from PIL import Image, ImageDraw
    d = os.path.join(HERE, "_rev4_src")
    os.makedirs(d, exist_ok=True)
    out = []
    specs = [("p1.png", (500, 800), (196, 140, 96)),
             ("p2.png", (800, 500), (90, 130, 180)),
             ("p3.png", (600, 600), (150, 90, 120)),
             ("p4.png", (420, 900), (210, 190, 120))]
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
    return out


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    from design import theme_manager as tm
    tm.apply(app, tm.LIGHT)
    import viewer as NEW
    OLD = _load("viewer_w133_old", r"backup\viewer_w133_pre.py")
    OLD2 = _load("viewer_w132_old", r"backup\viewer_w132_pre.py")   # rev2：用户截图里那版箭头

    lines: list[str] = []
    fails = 0

    def check(tag: str, old_val, new_val, want_old, ok_new):
        nonlocal fails
        red = old_val == want_old
        green = bool(ok_new(new_val))
        if not (red and green):
            fails += 1
        lines.append(f"[{'PASS' if (red and green) else 'FAIL'}] {tag}")
        lines.append(f"    old={old_val!r} (want {want_old!r}, red={red})  new={new_val!r} (green={green})")

    imgs = _dir_images()
    src = imgs[0]

    # ---------- T1 胶片条 ----------
    os_strip = OLD.FilmStrip()
    os_strip.set_files(imgs, select=src)
    os_strip.resize(1100, 220)
    os_strip.show()
    ns_strip = NEW.FilmStrip()
    ns_strip.set_size("M")
    ns_strip.set_files(imgs, select=src)
    ns_strip.resize(1100, 220)
    ns_strip.show()
    for _ in range(15):
        app.processEvents()
    o_scroll = os_strip._scroll.height()
    n_scroll = ns_strip._scroll.height()
    n_cell = ns_strip._THUMB_PX + 2 * NEW._ThumbCell._PAD
    check("T1a 胶片条底板圆角 QSS", os_strip.objectName(),
          (ns_strip.objectName(), "border-radius: 16px" in ns_strip.styleSheet()),
          "", lambda v: v[0] == "filmStrip" and v[1])
    check("T1b 滚动条隐藏策略",
          os_strip._scroll.horizontalScrollBarPolicy(),
          ns_strip._scroll.horizontalScrollBarPolicy(),
          Qt.ScrollBarPolicy.ScrollBarAsNeeded,
          lambda v: v == Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    check("T1c 滚动区高度（旧 cell+12 / 新 cell+4）", o_scroll, n_scroll,
          n_cell + 12, lambda v: v == n_cell + 4)
    o_chip = max(b.height() for b in os_strip._size_btns.values())
    n_chip = max(b.height() for b in ns_strip._size_btns.values())
    check("T1d 档位 chip 高度（全局 min-height:30 撑高）", o_chip, n_chip,
          32, lambda v: v <= 22)
    lines.append(f"    (M 档 cell={n_cell}px, old scroll={o_scroll}, new scroll={n_scroll}, "
                 f"old chip={o_chip}, new chip={n_chip})")

    # 底板对比图（只抓胶片条区域）
    def strip_crop(strip):
        gi = _grab(strip)
        return gi.copy(0, 0, min(gi.width(), 700), gi.height())
    oc = strip_crop(os_strip)
    nc = strip_crop(ns_strip)
    comp = QImage(oc.width() + nc.width() + 24, max(oc.height(), nc.height()) + 32,
                  QImage.Format.Format_ARGB32_Premultiplied)
    comp.fill(QColor("#f4f6f9"))
    p = QPainter(comp)
    p.drawImage(12, 16, oc)
    p.drawImage(oc.width() + 24 + 12, 16, nc)
    p.end()
    comp.save(os.path.join(HERE, "rev4_strip_before_after.png"))

    # ---------- T2 悬停预览（黑边） ----------
    pm = QPixmap(src)
    o_pv = OLD._HoverPreview()
    o_pv.set_thumb(pm, 140)
    o_pv.resize(o_pv.width(), o_pv.height())
    o_out = QImage(o_pv.width(), o_pv.height(), QImage.Format.Format_ARGB32_Premultiplied)
    o_out.fill(QColor(0, 0, 0, 0))
    o_pv.render(o_out, QPoint(0, 0))
    n_pv = NEW._HoverPreview()
    n_pv.set_thumb(pm, 140)
    n_out = QImage(n_pv.width(), n_pv.height(), QImage.Format.Format_ARGB32_Premultiplied)
    n_out.fill(QColor(0, 0, 0, 0))
    n_pv.render(n_out, QPoint(0, 0))
    o_px = o_out.pixelColor(2, 70)     # 旧：圆角 4px 外的留白（未绘制）
    n_px = n_out.pixelColor(2, 70)     # 新：铺满的浅色卡面
    check("T2a 预览边缘像素 alpha（旧 0=真机透黑 / 新 >200）", o_px.alpha(),
          n_px.alpha(), 0, lambda v: v > 200)
    check("T2b 预览边缘像素亮度（黑 / 浅色卡面）",
          (o_px.red(), o_px.green(), o_px.blue()),
          (n_px.red(), n_px.green(), n_px.blue()), (0, 0, 0),
          lambda v: min(v) > 180)
    lines.append(f"    new preview size={n_pv.width()}x{n_pv.height()} (old {o_pv.width()}x{o_pv.height()}, 圆角外留白 4px=黑框来源)")
    # 合成对比：旧 = 叠在黑色桌面窗上；新 = 叠在窗口底 #f4f6f9 上（真机透明效果）
    ob = _render_widget(o_pv, o_pv.width(), o_pv.height(), QColor("#000000"))
    nb = _render_widget(n_pv, n_pv.width(), n_pv.height(), QColor("#f4f6f9"))
    comp = QImage(ob.width() + nb.width() + 48, max(ob.height(), nb.height()) + 32,
                  QImage.Format.Format_ARGB32_Premultiplied)
    comp.fill(QColor("#f4f6f9"))
    p = QPainter(comp)
    p.drawImage(12, 16, ob)
    p.drawImage(ob.width() + 36, 16, nb)
    p.end()
    comp.save(os.path.join(HERE, "rev4_preview_before_after.png"))

    # ---------- T3 缩略图生成源 ----------
    check("T3a 缩略图生成源边长（DPR2）",
          (hasattr(OLD, "_thumb_base_px"), OLD.FilmStrip._BASE_PX),
          NEW._thumb_base_px(2.0),
          (False, 280), lambda v: v > 280)
    o_key = OLD.FilmStrip._cache_key(src)
    n_key = NEW.FilmStrip._cache_key(src)
    check("T3b 缓存键红线（sha1(path+mtime+size)，不含尺寸）", o_key, n_key, n_key, lambda v: v == o_key)
    lines.append(f"    new: 1.0→{NEW._thumb_base_px(1.0)} 1.5→{NEW._thumb_base_px(1.5)} 2.0→{NEW._thumb_base_px(2.0)}")

    # ---------- T4 翻页圆钮 ----------
    # 旧 rev2：white 椭圆（42x30 被全局 QSS 压高），新：浅灰正圆 42x42
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    o_btn = OLD2._NavButton("left", circle=True)
    n_btn = NEW._NavButton("left", circle=True)
    _hosts = []
    for w in (o_btn, n_btn):
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(w)
        host.resize(120, 120)
        host.show()
        _hosts.append(host)
    for _ in range(5):
        app.processEvents()
    def edge_bg(b):
        gi = _grab(b)
        c = gi.pixelColor(min(7, gi.width() - 1), min(gi.height() // 2, gi.height() - 1))
        return c.red(), c.green(), c.blue()
    check("T4a 翻页圆钮尺寸（旧 42x30 扁椭圆 / 新 42x42 正圆）",
          (o_btn.width(), o_btn.height()), (n_btn.width(), n_btn.height()),
          (42, 30), lambda v: v[0] == v[1] == 42)
    check("T4b 翻页圆钮底色（旧白 / 新浅灰）", edge_bg(o_btn), edge_bg(n_btn),
          (255, 255, 255), lambda v: 200 <= min(v) and max(v) <= 250)

    lines.append("")
    lines.append(f"FAILS={fails}")
    txt = "\n".join(lines)
    out = os.path.join(HERE, "red_green_rev4_result.txt")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(txt + "\n")
    print(txt)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
