# -*- coding: utf-8 -*-
"""W245 放大对照裁图：chip 紧跟文件名 + 底栏三钮（取消/另存为/完成）。"""
import os
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "w238_shots")
OUT = os.path.join(HERE, "w245_shots")
os.makedirs(OUT, exist_ok=True)
for tag in ("浅", "深"):
    im = Image.open(os.path.join(SRC, "w238-编辑-chip-%s.png" % tag)).convert("RGB")
    # 顶栏左区：文件名 + chip
    top = im.crop((0, 0, 420, 46)).resize((420 * 3, 46 * 3), Image.LANCZOS)
    top.save(os.path.join(OUT, "w245-顶栏-chip紧跟文件名-放大-%s.png" % tag))
    # 底栏：对比原图 | 取消 另存为… 完成
    bot = im.crop((650, 792, 1010, 860)).resize((360 * 3, 68 * 3), Image.LANCZOS)
    bot.save(os.path.join(OUT, "w245-底栏-取消另存为完成-放大-%s.png" % tag))
    # 右侧裁剪面板成对按钮（W242 回归，随 W245 一并留档）
    panel = im.crop((1000, 40, 1280, 400)).resize((280 * 2, 360 * 2), Image.LANCZOS)
    panel.save(os.path.join(OUT, "w245-裁剪面板-成对按钮-%s.png" % tag))
print("W245 CROPS PASS 6/6")
