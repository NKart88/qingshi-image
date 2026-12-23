# -*- coding: utf-8 -*-
"""W251-3 全尺寸抽查：真实 12244x5248 原生尺寸图的嵌入/提取（无攻击 + JPEG q75）。
目的：验证原型结论在原生 8K 级尺度下不因降采样而虚高/虚低（尺度无关性抽查）。
源图不改动（读入内存处理，不落盘改写）。
"""
import hashlib
import os
import time

import cv2
import numpy as np
from blind_watermark import WaterMark

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SRC = os.path.join(ROOT, "review", "w61_smoke", "src", "红土会安 (1).png")
PASSWORD_WM = 0x5A17
PASSWORD_IMG = 0x9E3B
SALT_16 = 0xBEEF
VER_8 = 0x01


def crc8(bits):
    reg = 0
    for b in bits:
        reg ^= b
        for _ in range(8):
            reg = ((reg << 1) ^ 0x07) & 0xFF if (reg & 0x80) else (reg << 1) & 0xFF
    return reg


def payload64(path):
    with open(path, "rb") as f:
        fp = int.from_bytes(hashlib.sha256(f.read()).digest()[:4], "big")
    salt_bits = [(SALT_16 >> (15 - i)) & 1 for i in range(16)]
    fp_bits = [(fp >> (31 - i)) & 1 for i in range(32)]
    ver_bits = [(VER_8 >> (7 - i)) & 1 for i in range(8)]
    c = crc8(salt_bits + fp_bits + ver_bits)
    crc_bits = [(c >> (7 - i)) & 1 for i in range(8)]
    return salt_bits + fp_bits + crc_bits + ver_bits


def psnr(a, b):
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    mse = np.mean((a - b) ** 2)
    return 99.0 if mse == 0 else 10 * np.log10(255.0 * 255.0 / mse)


def imread_u(path, flags=cv2.IMREAD_UNCHANGED):
    """Unicode-safe imread：cv2.imread 在 Windows 打不开非 ASCII 路径，走 imdecode。"""
    buf = np.fromfile(path, dtype=np.uint8)
    img = cv2.imdecode(buf, flags)
    assert img is not None, f"imread_u failed: {path}"
    return img


def main():
    t0 = time.time()
    print("SRC", SRC)
    img = imread_u(SRC)
    print("shape", img.shape, "read %.1fs" % (time.time() - t0))
    bits = payload64(SRC)

    t1 = time.time()
    bwm = WaterMark(password_wm=PASSWORD_WM, password_img=PASSWORD_IMG)
    bwm.read_img(img=img)
    bwm.read_wm(bits, mode="bit")
    emb = bwm.embed()
    print("embed %.1fs psnr=%.2f dB" % (time.time() - t1, psnr(emb, img)))

    t2 = time.time()
    bwm2 = WaterMark(password_wm=PASSWORD_WM, password_img=PASSWORD_IMG)
    wm = bwm2.extract(embed_img=emb, wm_shape=(64,), mode="bit")
    out = (np.asarray(wm) >= 0.5).astype(np.uint8)
    errs = int((out != np.array(bits)).sum())
    print("extract_clean %.1fs biterr=%d success=%d" % (time.time() - t2, errs, int(errs == 0)))

    t3 = time.time()
    ok, buf = cv2.imencode(".jpg", emb, [cv2.IMWRITE_JPEG_QUALITY, 75])
    atk = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    bwm3 = WaterMark(password_wm=PASSWORD_WM, password_img=PASSWORD_IMG)
    wm = bwm3.extract(embed_img=atk, wm_shape=(64,), mode="bit")
    out = (np.asarray(wm) >= 0.5).astype(np.uint8)
    errs = int((out != np.array(bits)).sum())
    print("extract_jpeg_q75 %.1fs biterr=%d success=%d" % (time.time() - t3, errs, int(errs == 0)))
    print("TOTAL %.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main()
