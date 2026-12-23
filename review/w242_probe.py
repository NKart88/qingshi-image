# -*- coding: utf-8 -*-
"""W242 信息面板增强纯函数探针（建临时图片 → image_info → 检查字段）。"""
import os
import sys
import tempfile

os.environ.setdefault("NKART_NO_SETTINGS", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, PngImagePlugin  # noqa: E402

import viewer  # noqa: E402

d = tempfile.mkdtemp(prefix="w242_probe_")
fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)
        print("FAIL", msg)
    else:
        print("ok", msg)


# JPEG q=90
jp = os.path.join(d, "q90.jpg")
im = Image.new("RGB", (320, 200), (200, 80, 40))
im.save(jp, quality=90, progressive=False)
info = viewer.image_info(jp)
det = dict(info["details"])
print("JPEG details:", info["details"])
check(any(k == "色度采样" for k, _ in info["details"]), "JPEG 色度采样")
check("基线" in det.get("扫描方式", ""), "JPEG 基线")
check("约 90" in det.get("估计质量", ""), "JPEG 估计质量 90")
check("EXIF 缩略图" in det, "JPEG EXIF 缩略图字段")
check(info["color"]["icc"] in ("sRGB", "无"), "JPEG ICC")
check(1 <= len(info["palette"]) <= 5, "JPEG palette 1..5")
check(info["palette"][0]["pct"] > 0, "palette pct")
check("长宽比" not in info, "info 不直接含长宽比（UI 计算）")

# PNG with text + RGBA
pn = os.path.join(d, "a.png")
met = PngImagePlugin.PngInfo()
met.add_text("Software", "Stable Diffusion WebUI")
Image.new("RGBA", (120, 80), (10, 120, 220, 128)).save(pn, pnginfo=met)
info = viewer.image_info(pn)
det = dict(info["details"])
print("PNG details:", info["details"], info["exif"], info["color"])
check(det.get("位深") == "8 bit", "PNG 位深")
check("RGBA" in det.get("颜色类型", ""), "PNG 颜色类型")
check(det.get("文本块") == "有", "PNG 文本块")
check(info["color"]["alpha"] is True, "PNG alpha")
check("Stable Diffusion" in info["exif"].get("AI 标记", ""), "PNG AI 文本匹配")
check("Software" in info["exif"], "PNG Software")

# GIF animated
gf = os.path.join(d, "a.gif")
frames = [Image.new("RGB", (40, 30), (i * 80, 0, 0)) for i in range(3)]
frames[0].save(gf, save_all=True, append_images=frames[1:], duration=100,
               loop=0)
info = viewer.image_info(gf)
det = dict(info["details"])
print("GIF details:", info["details"])
check(det.get("帧数") == "3", "GIF 帧数")
check(det.get("循环") == "无限循环", "GIF 循环")
check("平均" in det.get("延时", ""), "GIF 延时")

# WebP lossy/lossless
for lossless in (False, True):
    wp = os.path.join(d, f"a_{lossless}.webp")
    Image.new("RGB", (64, 48), (1, 200, 3)).save(wp, lossless=lossless)
    info = viewer.image_info(wp)
    print("WEBP", lossless, info["details"])
    exp = "无损" if lossless else "有损"
    check(exp in dict(info["details"]).get("压缩方式", ""),
          f"WEBP {exp}")

# TIFF 2 pages
tf = os.path.join(d, "a.tif")
pgs = [Image.new("RGB", (50, 40), (i * 50, 0, 0)) for i in range(2)]
pgs[0].save(tf, save_all=True, append_images=pgs[1:], compression="tiff_lzw")
info = viewer.image_info(tf)
det = dict(info["details"])
print("TIFF details:", info["details"], "pages", info.get("pages"))
check(info.get("pages") == 2, "TIFF 多页")
check(det.get("页数") == "2", "TIFF 页数 detail")
check("LZW" in det.get("首页压缩", ""), "TIFF LZW")

# 带 EXIF 的 JPEG（手写 exif）
from PIL import ExifTags  # noqa: E402
ex = Image.Exif()
ex[271] = "TestCam"
ex[272] = "X100"
ex[305] = "Photoshop"
ex[36867] = "2024:01:02 03:04:05"
ex[33437] = 2.8
ex[33434] = 0.004
ex[34855] = 400
ex[37386] = 50.0
ifd = ex.get_ifd(0x8769)
ifd[36867] = "2024:01:02 03:04:05"
ifd[33437] = 2.8
ifd[33434] = 0.004
ifd[34855] = 400
ifd[37386] = 50.0
gps = ex.get_ifd(0x8825)
gps[1] = "N"
gps[2] = (39.0, 54.0, 26.0)
gps[3] = "E"
gps[4] = (116.0, 23.0, 29.0)
jp2 = os.path.join(d, "exif.jpg")
Image.new("RGB", (300, 200), (90, 90, 90)).save(jp2, quality=70, exif=ex)
info = viewer.image_info(jp2)
print("EXIF:", info["exif"])
exd = info["exif"]
check(exd.get("相机") == "TestCam X100", "EXIF 相机")
check(exd.get("拍摄时间") == "2024:01:02 03:04:05", "EXIF 拍摄时间")
check(exd.get("光圈") == "f/2.8", "EXIF 光圈")
check(exd.get("快门") == "1/250 s", "EXIF 快门")
check(exd.get("ISO") == "ISO 400", "EXIF ISO")
check("50 mm" in exd.get("焦距", ""), "EXIF 焦距")
check("GPS" in exd, "EXIF GPS")
check(exd.get("Software") == "Photoshop", "EXIF Software")
check("AI 标记" not in exd, "无 AI 文本时无标记")

# InfoPanel 空/PDF 状信息
app = viewer.QApplication.instance() or viewer.QApplication([])
panel = viewer.InfoPanel()
panel.set_info({"name": "x.pdf", "size": 12345, "format": "PDF",
                "mode": "多页", "width": 0, "height": 0, "dpi": None,
                "pages": 3, "details": [("页数", "3")],
                "color": {"icc": "无", "alpha": False}, "palette": []})
check(panel.width() == 256, "InfoPanel 固定 256")
check("页数：3" in panel._lines.text(), "面板 PDF 页数")
check("1" in panel._lines.text() and "字节" in panel._lines.text(),
      "面板精确字节")
check(not panel._shoot_card.isVisible(), "无 EXIF 时拍摄卡隐藏")
check("页数：3" in panel._fmt_lines.text(), "PDF 格式卡页数")
panel.set_info({"name": "a.png", "size": 2000, "format": "PNG",
                "mode": "RGBA", "width": 400, "height": 300, "dpi": (72, 72),
                "exif": {"Software": "Photoshop"},
                "details": [("位深", "8 bit")],
                "color": {"icc": "sRGB", "alpha": True},
                "palette": [{"hex": "#FF0000", "pct": 50.0}]},
               arr=None, hist=None)
check("400 × 300 px" in panel._lines.text(), "面板尺寸")
check("4:3" in panel._lines.text(), "面板长宽比")
check("0.12 MP" in panel._lines.text(), "面板百万像素")
check("横图" in panel._lines.text(), "面板方向")
check("72 × 72" in panel._lines.text(), "面板 DPI")
check("Software：Photoshop" in panel._shoot_lines.text(), "面板 EXIF")
check(panel._shoot_card.isVisibleTo(panel), "有 EXIF 时拍摄卡显示")
check(any(w.text().startswith("#FF0000") for w in
          panel._palette_box.findChildren(viewer.QLabel)), "面板色板")
print("PROBE_FAILS", len(fails), fails)
sys.exit(1 if fails else 0)
