# -*- coding: utf-8 -*-
"""W110 看图窗截图 + 像素核验（按用户参考图标准）。

用法：NKART_THEME=light python _shot_w110.py   （或 dark）
输出：review\\w110_viewer_{theme}.png（常图）/ w110_viewer_long_{theme}.png（长图）
核对点：①整窗浅色底（mediaWindow 命名规则）· ②图片区=底栏以上全部区域、
        图片等比居中四周留浅色底 · ③底栏独立一条不 overlay ·
        ④翻页圆钮在图片区左右边缘垂直居中不压图 ·
        像素核验：画布四角应为浅色（light>150 灰阶）、底栏与画布不相交。
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
THEME = os.environ.get("NKART_THEME", "light")
os.environ["NKART_THEME"] = THEME
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtGui import QFontDatabase, QFont  # noqa: E402
from PIL import Image  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "review")
os.makedirs(OUT_DIR, exist_ok=True)
WORK = os.path.join(HERE, "_shot")
os.makedirs(WORK, exist_ok=True)


def make_src(name, size):
    p = os.path.join(WORK, name)
    im = Image.new("RGB", size, (40, 90, 170))
    for i in range(0, size[0], 60):
        for j in range(0, size[1], 60):
            im.putpixel((i, j), (255, 255, 255))
    im.save(p)
    return p


def main():
    app = QApplication(sys.argv)
    for fn in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf"):
        fp = os.path.join(r"C:\Windows\Fonts", fn)
        if os.path.exists(fp):
            try:
                QFontDatabase.addApplicationFont(fp)
            except Exception:
                pass
    fams = set(QFontDatabase.families())
    for name in ("Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "DengXian"):
        if name in fams:
            app.setFont(QFont(name))
            break
    from design import theme_manager as tm
    ok = tm.apply(app, THEME)
    print("theme =", THEME, "apply =", ok)

    # 真实打开路径 = MediaWindow（app.py open_editor 同款）：顶行文件名 +
    # 看图页 ImageViewer；裸 ImageViewer 只是测试件，窗口底由父级 mediaWindow
    # 规则提供，单独截图会露黑底，不代表用户所见。
    from editor_ui import MediaWindow
    src = make_src("w110_shot.png", (1200, 900))
    long_src = make_src("w110_shot_long.png", (180, 1400))
    mw = MediaWindow(src)
    mw.resize(1240, 900)
    mw.show()
    for _ in range(6):
        app.processEvents()
    v = mw.viewer

    # --- 常图 ---
    out1 = os.path.join(OUT_DIR, f"w110_viewer_{THEME}.png")
    mw.grab().save(out1)
    print("SHOT1 =", out1)

    # --- 像素核验：整窗四角（应为浅色底，非黑） ---
    import tempfile
    probe = os.path.join(tempfile.gettempdir(), "w110_probe.png")
    win_px = mw.grab()
    for tag, pt in (("TL", (6, 26)), ("TR", (win_px.width() - 14, 26)),
                    ("BL", (6, win_px.height() - 8)),
                    ("BR", (win_px.width() - 14, win_px.height() - 8))):
        win_px.copy(pt[0], pt[1], 8, 8).save(probe)
        px = Image.open(probe).convert("RGB")
        lum = sum(sum(px.getpixel((x, y))) / 3
                  for x in range(8) for y in range(8)) / 64
        print(f"CORNER_{tag}_LUM = {lum:.0f}")
        if THEME == "light":
            assert lum > 150, f"浅色整窗四角应为浅色底 {tag}：{lum}"
        else:
            assert lum < 80, f"深色整窗四角应为深色底 {tag}：{lum}"

    # --- 底栏与画布不相交（参考图：底栏独立一条；stage 内同坐标系） ---
    cg = v.canvas.geometry()
    bar = v.ctl_bar.parentWidget().geometry()
    tool = v.tool_bar.parentWidget().geometry()
    assert bar.top() >= cg.bottom(), f"控制条压画布：{bar} vs {cg}"
    assert tool.top() >= bar.bottom(), f"工具条叠控制条：{tool} vs {bar}"
    print(f"NO_OVERLAP_OK canvas.bottom={cg.bottom()} "
          f"bar={bar.top()}-{bar.bottom()} tool={tool.top()}-{tool.bottom()}")

    # --- 翻页圆钮在图片区左右边缘、不压图 ---
    ep, en = v.btn_edge_prev.geometry(), v.btn_edge_next.geometry()
    assert ep.right() <= cg.left() and en.left() >= cg.right(), \
        f"翻页钮压图：{ep} {en} vs {cg}"
    print(f"EDGE_OK prev={ep} next={en}")

    # --- 长图（真实路径：MediaWindow.open） ---
    assert mw.open(long_src), "open 长图失败"
    for _ in range(6):
        app.processEvents()
    out2 = os.path.join(OUT_DIR, f"w110_viewer_long_{THEME}.png")
    mw.grab().save(out2)
    print("SHOT2 =", out2)
    mw.close()
    print("ALL_OK theme =", THEME)


if __name__ == "__main__":
    main()
