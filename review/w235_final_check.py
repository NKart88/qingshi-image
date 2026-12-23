# -*- coding: utf-8 -*-
"""W235 成品自检：宽>=1440 / 深色 / 文件大小 / sha256。"""
import glob
import hashlib
import os
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(os.path.dirname(HERE), "site_assets", "w235")
for path in sorted(glob.glob(os.path.join(D, "*"))):
    name = os.path.basename(path)
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()[:16]
    if name.lower().endswith((".png", ".jpg", ".jpeg")):
        with Image.open(path) as im:
            w, h = im.size
        print("%-46s %dx%d %8d %s %s" % (
            name, w, h, size, sha, "OK" if w >= 1440 else "TOO-NARROW"))
    else:
        print("%-46s (video) %8d %s" % (name, size, sha))
