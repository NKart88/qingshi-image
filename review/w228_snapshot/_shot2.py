# -*- coding: utf-8 -*-
"""第 2 阶段截图：主窗口入口 / 看图 / 编辑（调色、文字），供 README 引用。

运行：python _shot2.py   （离屏渲染，输出到 docs/screenshots/）
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "docs", "screenshots")
SRC = os.path.join(OUT, "_src")          # 演示用素材（胶片条需要同目录多张）
os.makedirs(OUT, exist_ok=True)
os.makedirs(SRC, exist_ok=True)


def make_sample(name, size=(1280, 860)):
    """渐变 + 色块的演示图：直方图有内容，比纯色图更像真实照片。"""
    from PIL import Image, ImageDraw
    w, h = size
    im = Image.new("RGB", size)
    px = im.load()
    for y in range(h):
        for x in range(0, w, 4):
            r = int(40 + 180 * x / w)
            g = int(60 + 140 * y / h)
            b = int(200 - 120 * x / w)
            for k in range(4):
                if x + k < w:
                    px[x + k, y] = (r, g, b)
    d = ImageDraw.Draw(im)
    d.ellipse((120, 120, 460, 400), fill=(250, 200, 60))
    d.rectangle((560, 220, 980, 520), fill=(60, 170, 90))
    d.rectangle((240, 540, 760, 760), fill=(230, 90, 70))
    d.ellipse((900, 480, 1180, 780), fill=(250, 250, 250))
    p = os.path.join(SRC, name)
    im.save(p)
    return p


def shot(win, name, size=(1280, 860)):
    win.resize(*size)
    win.show()
    app = QApplication.instance()
    for _ in range(3):
        app.processEvents()
    pm = win.grab()
    path = os.path.join(OUT, name)
    pm.save(path)
    print("saved:", path)
    return path


def main():
    app = QApplication(sys.argv)
    for f in ("msyh.ttc", "msyhbd.ttc"):
        QFontDatabase.addApplicationFont(os.path.join(r"C:\Windows\Fonts", f))

    a = make_sample("demo_a.png")
    b = make_sample("demo_b.png", (1000, 700))
    c = make_sample("demo_c.png", (800, 600))

    # 1) 主窗口（双击行 = 主入口，顶部「查看 / 编辑」第二入口）
    from app import MainWindow
    win = MainWindow()
    win.add_paths([a, b, c])
    shot(win, "01_主窗口.png", (1240, 880))
    win.close()

    # 2) 看图模式
    from editor_ui import MediaWindow
    mw = MediaWindow(a)
    shot(mw, "02_看图.png")

    # 3) 编辑模式 · 调色（滑杆拖到非零，实时预览）
    mw.set_mode("edit")
    page = mw.page
    page.tools.setCurrentRow(2)                 # 调色
    page.adj_sliders["brightness"].setValue(28)
    page.adj_sliders["saturation"].setValue(35)
    page._commit_adj()
    shot(mw, "03_编辑_调色.png")

    # 4) 编辑模式 · 文字 + 形状（画布上有实际内容，右侧有撤销历史）
    ed = page.ed
    ed.apply("shape", label="矩形", kind="rect", x0=640, y0=140,
             x1=1160, y1=420, width=6, color="#FFD400")
    ed.apply("text", label="文字", text="示例文字", x=90, y=660, size=72,
             color="#FFFFFF", stroke_width=3, stroke_color="#102040", bold=True)
    page.tools.setCurrentRow(6)                 # 文字
    page.canvas.refresh()
    page._sync_history()
    shot(mw, "04_编辑_文字.png")

    mw.close()
    print("done")


if __name__ == "__main__":
    main()
