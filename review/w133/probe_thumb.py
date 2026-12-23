# -*- coding: utf-8 -*-
"""W133 探针：缩略图四周到底画了什么颜色（透明 PNG / 竖图 / 方图，浅色+深色）。"""
import os
import sys
from pathlib import Path

ROOT = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
sys.path.insert(0, ROOT)
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.chdir(ROOT)

from PIL import Image  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

tmp = Path(ROOT) / "review" / "w133" / "_probe_imgs"
tmp.mkdir(parents=True, exist_ok=True)
# 1) 透明边框 PNG：外圈 alpha=0，中间 60% 蓝色
im = Image.new("RGBA", (600, 800), (0, 0, 0, 0))
im.paste((40, 90, 200, 255), (120, 160, 480, 640))
im.save(tmp / "a_transparent.png")
# 2) 竖图 JPEG 白底
im2 = Image.new("RGB", (1200, 1600), (250, 250, 250))
im2.paste((220, 40, 40), (300, 400, 900, 1200))
im2.save(tmp / "b_portrait.jpg", quality=92)
# 3) 竖图 JPEG 黑底（源图本身黑边）
im3 = Image.new("RGB", (1200, 1600), (0, 0, 0))
im3.paste((240, 240, 240), (200, 250, 1000, 1350))
im3.save(tmp / "c_blackborder.jpg", quality=92)

app = QApplication.instance() or QApplication(sys.argv)
from design import theme_manager as tm  # noqa: E402
import viewer as V  # noqa: E402


def run(theme_name, tag):
    tm.apply(app, theme_name)
    strip = V.FilmStrip()
    strip.resize(900, 200)
    strip.show()
    files = [str(tmp / n) for n in ("a_transparent.png", "b_portrait.jpg",
                                     "c_blackborder.jpg")]
    strip.set_files(files, select=files[1])
    for _ in range(400):
        app.processEvents()
        if len(strip._done) == 3:
            break
    for _ in range(20):
        app.processEvents()
    out = strip.grab()
    out.save(str(Path(ROOT) / "review" / "w133" / ("probe_strip_%s.png" % tag)))
    for c in strip._labels:
        img = c.grab().toImage()
        w, h = img.width(), img.height()
        mx, my = V._ThumbCell._PAD + 2, V._ThumbCell._PAD + 2
        cc = img.pixelColor(mx, my)
        mid = img.pixelColor(w // 2, V._ThumbCell._PAD + 6)
        # 图片盒子正左上角外侧（cell 内边距处，阴影/背景区）
        padp = img.pixelColor(2, 2)
        print(tag, os.path.basename(c._path), "cell", w, h,
              "box-corner(%d,%d)=%s" % (mx, my, (cc.red(), cc.green(), cc.blue())),
              "box-topmid=%s" % ((mid.red(), mid.green(), mid.blue()),),
              "cell(2,2)=%s" % ((padp.red(), padp.green(), padp.blue()),),
              "pixmap", None if c._pixmap is None else
              (c._pixmap.width(), c._pixmap.height()))
    strip.close()


run(tm.LIGHT, "light")
run(tm.DARK, "dark")
print("DONE")
