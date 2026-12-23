# -*- coding: utf-8 -*-
"""W251-3 盲水印 L3 原型：测试图夹具生成
真实图（用户素材，review/w61_smoke/src）：
  - 六分琦楠 (2).png 12244x5248 -> 缩放 2448x1048（全景电商图，≥1600px）
  - 图片节点 17 - 副本 (1).png -> 1:1 原生像素中心裁块 2400x2400（电商细节块）
  - 红土会安 (1).png -> 1:1 原生像素中心裁块 2400x2400（电商细节块）
合成夹具（披露：非真实拍摄，模拟两类背景）：
  - 渐变底 2000x1400
  - 纯色底 2000x2000
输出 review\l3_proto\images\*.png（无损）。
"""
import hashlib
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SRC = os.path.join(ROOT, "review", "w61_smoke", "src")
OUT = os.path.join(HERE, "images")
os.makedirs(OUT, exist_ok=True)


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    manifest = []

    # A：真实全景电商图（缩放到 2448 宽，保留 2.33:1 全景构图）
    p = os.path.join(SRC, "六分琦楠 (2).png")
    im = Image.open(p).convert("RGB")
    a = im.resize((2448, 1048), Image.LANCZOS)
    a.save(os.path.join(OUT, "imgA_电商全景_2448.png"))
    manifest.append(("imgA_电商全景_2448.png", f"真实图缩放 12244x5248->2448x1048，源 {os.path.basename(p)} sha256={sha256_file(p)[:16]}"))

    # B/C：真实图 1:1 原生像素中心裁块
    for name, fn in [("imgB_电商块_2400.png", "图片节点 17 - 副本 (1).png"),
                     ("imgC_电商块_2400b.png", "红土会安 (1).png")]:
        p = os.path.join(SRC, fn)
        im = Image.open(p).convert("RGB")
        w, h = im.size
        x0, y0 = (w - 2400) // 2, (h - 2400) // 2
        c = im.crop((x0, y0, x0 + 2400, y0 + 2400))
        c.save(os.path.join(OUT, name))
        manifest.append((name, f"真实图 1:1 原生像素中心裁块 2400x2400，源 {fn} sha256={sha256_file(p)[:16]}"))

    # D：渐变底夹具（合成）
    w, h = 2000, 1400
    yy, xx = np.mgrid[0:h, 0:w]
    g = (xx / w * 0.6 + yy / h * 0.4)
    arr = np.zeros((h, w, 3), np.uint8)
    arr[..., 0] = np.clip(255 * (0.15 + 0.75 * g), 0, 255)
    arr[..., 1] = np.clip(255 * (0.25 + 0.55 * (1 - g)), 0, 255)
    arr[..., 2] = np.clip(255 * (0.55 + 0.35 * g), 0, 255)
    im = Image.fromarray(arr)
    dr = ImageDraw.Draw(im)
    dr.ellipse((300, 350, 1100, 1150), fill=(250, 240, 220), outline=(120, 80, 40), width=6)
    dr.rectangle((1250, 500, 1750, 1100), fill=(255, 255, 255, 255), outline=(60, 60, 60), width=5)
    try:
        font = ImageFont.truetype("arial.ttf", 64)
    except Exception:
        font = ImageFont.load_default()
    dr.text((120, 80), "gradient-bg fixture 2000x1400", fill=(255, 255, 255), font=font)
    im.save(os.path.join(OUT, "imgD_渐变底_2000.png"))
    manifest.append(("imgD_渐变底_2000.png", "合成渐变底夹具 2000x1400（披露：程序生成，非真实拍摄）"))

    # E：纯色底夹具（合成，白底商品图样式）
    w, h = 2000, 2000
    im = Image.new("RGB", (w, h), (255, 255, 255))
    dr = ImageDraw.Draw(im)
    dr.rounded_rectangle((500, 450, 1500, 1750), radius=60, fill=(235, 235, 238), outline=(30, 30, 30), width=8)
    dr.ellipse((700, 650, 1300, 1250), fill=(200, 80, 60))
    dr.rectangle((850, 1350, 1150, 1650), fill=(60, 90, 160))
    dr.text((620, 220), "solid-bg fixture 2000x2000", fill=(20, 20, 20), font=font)
    im.save(os.path.join(OUT, "imgE_纯色底_2000.png"))
    manifest.append(("imgE_纯色底_2000.png", "合成纯色底夹具 2000x2000（披露：程序生成，非真实拍摄）"))

    with open(os.path.join(OUT, "manifest.txt"), "w", encoding="utf-8") as f:
        for name, desc in manifest:
            f.write(f"{name}\t{desc}\n")
            print(name, "|", desc)


if __name__ == "__main__":
    main()
