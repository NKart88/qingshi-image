# -*- coding: utf-8 -*-
"""W244 ⑤ 信息面板增强正确性抽查（独立脚本，跑 0c7715c 快照代码）。

三项：
  A. demo_exif.jpg：image_info 字段值 ↔ Pillow 直读 EXIF 逐项数值等价
     （数值解析回比对，不比字符串格式）；
  B. 无 EXIF 图：拍摄信息卡整组隐藏；
  C. 16bit PNG：手写 IHDR chunk 位深解析正确（16 bit）。
"""
import os
import sys

os.environ.setdefault("NKART_NO_SETTINGS", "1")
SNAP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "w244_snapshot")
DEMO = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "w242_shots", "_src", "demo_exif.jpg")
sys.path.insert(0, SNAP)

import tempfile  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import viewer as V  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
fails = []


def check(cond, msg):
    tag = "ok" if cond else "FAIL"
    if not cond:
        fails.append(msg)
    print(tag, msg)


print("=" * 60)
print("[A] demo_exif.jpg 字段值 vs Pillow 直读")
print("DEMO exists:", os.path.isfile(DEMO), DEMO)
im = Image.open(DEMO)
raw = im.getexif()
print("Pillow raw EXIF keys:", sorted(raw.keys()))
info = V.image_info(DEMO)
exd = info["exif"]
det = dict(info["details"])
print("image_info exif:", exd)
print("image_info details:", info["details"])
print("image_info color:", info["color"])

# 基本属性
check(exd != {}, "A1 有 EXIF（demo_exif.jpg）")
# A12：demo 的 Software 就是 Stable Diffusion WebUI（真 AI 图），AI 标记应正确
# 命中（真阳性）；A13：无 AI 元数据的普通 JPEG 不得被误标。
check("Stable Diffusion" in exd.get("AI 标记", ""),
      "A12 AI 标记真阳性（Software=Stable Diffusion WebUI）：%r" % exd.get("AI 标记"))
import viewer as _V
plain_jpg = os.path.join(os.path.dirname(DEMO), "..", "w244_smoke", "_src", "plain_no_ai.jpg")
plain_jpg = os.path.normpath(plain_jpg)
os.makedirs(os.path.dirname(plain_jpg), exist_ok=True)
if not os.path.exists(plain_jpg):
    Image.new("RGB", (200, 120), (90, 60, 140)).save(plain_jpg, quality=92)
pj_exd = _V.image_info(plain_jpg).get("exif", {})
check("AI 标记" not in pj_exd,
      "A13 无 AI 元数据不误标：%r" % pj_exd.get("AI 标记"))
check(info["width"] == im.width and info["height"] == im.height,
      "A2 尺寸一致 %sx%s" % (im.width, im.height))
check(info["format"] == "JPEG", "A3 格式 JPEG")
check(info["size"] == os.path.getsize(DEMO), "A4 文件字节一致")

# 相机 = Make + Model
make = raw.get(271)
model = raw.get(272)
if make or model:
    exp = ("%s %s" % (make or "", model or "")).strip()
    check(exd.get("相机", "").strip() == exp,
          "A5 相机 %r == Pillow %r" % (exd.get("相机"), exp))
else:
    check("相机" not in exd, "A5 无相机 EXIF 时不显示相机")

# 数值回比对
def parse_float(s):
    import re
    m = re.search(r"[-+]?\d*\.?\d+", str(s).replace(",", "."))
    return float(m.group()) if m else None

ifd = raw.get_ifd(0x8769)
fnum = ifd.get(33437) or raw.get(33437)
if fnum:
    got = parse_float(str(exd.get("光圈", "")).split("/")[-1])
    check(got is not None and abs(got - float(fnum)) < 0.05,
          "A6 光圈 %r ↔ %s" % (exd.get("光圈"), fnum))
iso = ifd.get(34855) or raw.get(34855)
if iso:
    got = parse_float(exd.get("ISO", ""))
    check(got == float(iso), "A7 ISO %r ↔ %s" % (exd.get("ISO"), iso))
exp_t = ifd.get(33434) or raw.get(33434)
if exp_t:
    s = str(exd.get("快门", ""))
    if "/" in s:
        num, den = s.split("s")[0].strip().split("/")
        got = float(num) / float(den)
    else:
        got = parse_float(s)
    check(got is not None and abs(got - float(exp_t)) < max(0.001, float(exp_t) * 0.02),
          "A8 快门 %r ↔ %s" % (exd.get("快门"), exp_t))
fl = ifd.get(37386) or raw.get(37386)
if fl:
    got = parse_float(exd.get("焦距", ""))
    check(got is not None and abs(got - float(fl)) < 0.5,
          "A9 焦距 %r ↔ %s" % (exd.get("焦距"), fl))
sw = raw.get(305) or ifd.get(305)
if sw:
    check(exd.get("Software") == sw,
          "A10 Software %r ↔ %r" % (exd.get("Software"), sw))
gps = raw.get_ifd(0x8825)
if gps:
    check("GPS" in exd, "A11 GPS 存在 ↔ 显示 GPS（%s）" % exd.get("GPS"))
else:
    check("GPS" not in exd, "A11 无 GPS ↔ 不显示")

print()
print("[B] 无 EXIF 图：拍摄信息卡整组隐藏")
d = tempfile.mkdtemp(prefix="w244_info_")
plain = os.path.join(d, "plain.png")
Image.new("RGB", (120, 90), (30, 60, 90)).save(plain)
pi = V.image_info(plain)
check(pi["exif"] == {} or "相机" not in pi["exif"], "B1 无 EXIF 数据：%s" % pi["exif"])
panel = V.InfoPanel()
panel.resize(256, 620)
panel.show()
for _ in range(4):
    app.processEvents()
panel.set_info(pi)
for _ in range(4):
    app.processEvents()
check(not panel._shoot_card.isVisibleTo(panel), "B2 拍摄信息卡应整组隐藏")
panel.set_info(info)          # 反向对照：有 EXIF 必须显示
for _ in range(4):
    app.processEvents()
check(panel._shoot_card.isVisibleTo(panel), "B3 反向对照：有 EXIF 必须显示")
panel.close()

print()
print("[C] 16bit PNG：手写 chunk 位深")
p16 = os.path.join(d, "bit16.png")
arr = (np.arange(64 * 64, dtype=np.uint32).reshape(64, 64) % 4096).astype(np.uint16)
Image.fromarray(arr, mode="I;16").save(p16)
raw_ihdr = open(p16, "rb").read(33)
bit_depth_chunk = raw_ihdr[24]      # IHDR: len4 type4 w4 h4 bitdepth1 colortype1
print("chunk 手读 bit depth:", bit_depth_chunk)
check(bit_depth_chunk == 16, "C1 文件 IHDR 确为 16bit")
i16 = V.image_info(p16)
det16 = dict(i16["details"])
print("image_info details:", i16["details"])
check(det16.get("位深") == "16 bit", "C2 image_info 位深=16 bit：%r" % det16.get("位深"))

print()
print("=" * 60)
print("W244_INFO_CHECK:", "PASS" if not fails else ("FAIL %d" % len(fails)))
for f in fails:
    print("  -", f)
sys.exit(0 if not fails else 1)
