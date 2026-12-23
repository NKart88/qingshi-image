# -*- coding: utf-8 -*-
"""W251-3 盲水印 L3 离线原型：64bit 载荷 + 攻击矩阵鲁棒性实测
引擎：guofei9987/blind_watermark 0.4.4（MIT，DWT-DCT-SVD），pip blind-watermark。
载荷 64bit（规划 §4.1 口径）：用户盐(16) | 图片/订单指纹(32) | CRC8(8) | 版本(8)。
攻击矩阵（直接提取，无同步/无辅助）：JPEG q75/q50、10% 裁剪、±2° 旋转、缩至 50%（回原尺寸）、高斯噪声、截图缩放（平台二次压缩模拟）。
补测：几何类攻击在「ORB 配准回原图后再提取」（取证场景：指纹库有原图）下的恢复率。
产出：matrix_results.csv + matrix_summary.md + 控制台日志。
"""
import csv
import hashlib
import os
import time

import cv2
import numpy as np
from blind_watermark import WaterMark

HERE = os.path.dirname(os.path.abspath(__file__))
IMG_DIR = os.path.join(HERE, "images")
OUT_DIR = os.path.join(HERE, "attacked")
os.makedirs(OUT_DIR, exist_ok=True)

PASSWORD_WM = 0x5A17   # 原型固定密钥（产品化=用户盐+本地密钥库）
PASSWORD_IMG = 0x9E3B
WM_BITS = int(os.environ.get("WM_BITS", "64"))   # 64=规划 §4.1 定案；32=降级变体（仅降级评估用）
WM_SHAPE = (WM_BITS,)
SALT_16 = 0xBEEF
VER_8 = 0x01


def crc8(bits):
    """CRC-8/ATM poly=0x07, over 0/1 bit sequence, returns 8-bit int."""
    reg = 0
    for b in bits:
        reg ^= b
        for _ in range(8):
            reg = ((reg << 1) ^ 0x07) & 0xFF if (reg & 0x80) else (reg << 1) & 0xFF
    return reg


def payload64(src_path):
    with open(src_path, "rb") as f:
        fp = int.from_bytes(hashlib.sha256(f.read()).digest()[:4], "big")  # 32bit 图片指纹
    salt_bits = [(SALT_16 >> (15 - i)) & 1 for i in range(16)]
    fp_bits = [(fp >> (31 - i)) & 1 for i in range(32)]
    ver_bits = [(VER_8 >> (7 - i)) & 1 for i in range(8)]
    c = crc8(salt_bits + fp_bits + ver_bits)
    crc_bits = [(c >> (7 - i)) & 1 for i in range(8)]
    bits = salt_bits + fp_bits + crc_bits + ver_bits
    if WM_BITS == 32:
        # 降级变体：salt8|fp16|crc8（去版本、指纹/盐减半，测比特冗余提升是否救几何失步）
        fp32b = fp_bits[:16]
        salt8 = salt_bits[:8]
        c32 = crc8(salt8 + fp32b)
        bits = salt8 + fp32b + [(c32 >> (7 - i)) & 1 for i in range(8)]
    assert len(bits) == WM_BITS, (len(bits), WM_BITS)
    return bits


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


def embed_one(img_path, bits):
    bwm = WaterMark(password_wm=PASSWORD_WM, password_img=PASSWORD_IMG)
    bwm.read_img(img=imread_u(img_path))
    bwm.read_wm(bits, mode="bit")
    return bwm.embed()


def extract_bits(bgr):
    bwm = WaterMark(password_wm=PASSWORD_WM, password_img=PASSWORD_IMG)
    wm = bwm.extract(embed_img=bgr, wm_shape=WM_SHAPE, mode="bit")
    return (np.asarray(wm) >= 0.5).astype(np.uint8)


def orb_warp_to_embed(suspect, emb):
    """ORB+RANSAC 配准：把嫌疑图对回原嵌入图坐标系（取证场景指纹库有原图）。
    任何异常按注册失败处理，不中断测量。
    OpenCV 5.x 注意：(1) detectAndCompute 内部自做 BGR→灰度，必须喂彩色图；(2) embed() 输出 float64，
    对 float 图 ORB 静默返回 0 特征点，必须先转 uint8。"""
    try:
        def u8(a):
            return np.clip(a, 0, 255).astype(np.uint8)
        suspect8 = u8(suspect)
        emb8 = u8(emb)
        orb = cv2.ORB_create(4000)
        k1, d1 = orb.detectAndCompute(suspect8, None)
        k2, d2 = orb.detectAndCompute(emb8, None)
        if d1 is None or d2 is None or len(k1) < 8 or len(k2) < 8:
            print(f"[ORB-DEBUG] few keypoints k1={0 if k1 is None else len(k1)} k2={0 if k2 is None else len(k2)} shapes={suspect.shape}/{emb.shape}")
            return None
        bf = cv2.BFMatcher(cv2.NORM_HAMMING)
        knn = bf.knnMatch(d1, d2, k=2)
        good = [m for pair in knn if len(pair) == 2 for m, n in [pair] if m.distance < 0.75 * n.distance]
        if len(good) < 12:
            print(f"[ORB-DEBUG] few good matches={len(good)} shapes={suspect.shape}/{emb.shape}")
            return None
        src = np.float32([k1[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
        dst = np.float32([k2[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
        H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
        if H is None or int(mask.sum()) < 10:
            print(f"[ORB-DEBUG] homography weak inliers={0 if mask is None else int(mask.sum())}")
            return None
        h, w = emb8.shape[:2]
        return cv2.warpPerspective(suspect8, H, (w, h))
    except Exception as e:
        print(f"[ORB-DEBUG] exception {type(e).__name__}: {e}; shapes={getattr(suspect,'shape',None)}/{getattr(emb,'shape',None)}")
        return None


def attacks(emb):
    h, w = emb.shape[:2]
    out = {}

    def jpeg(q):
        ok, buf = cv2.imencode(".jpg", emb, [cv2.IMWRITE_JPEG_QUALITY, q])
        assert ok
        return cv2.imdecode(buf, cv2.IMREAD_COLOR)

    out["jpeg_q75"] = jpeg(75)
    out["jpeg_q50"] = jpeg(50)

    # 10% 裁剪：四周各裁 5%（线性），保留 90%x90%
    x1, y1, x2, y2 = int(w * 0.05), int(h * 0.05), int(w * 0.95), int(h * 0.95)
    out["crop10"] = emb[y1:y2, x1:x2].copy()

    # ±2° 旋转（黑边填充，不裁）
    for name, ang in [("rot_p2", 2.0), ("rot_m2", -2.0)]:
        M = cv2.getRotationMatrix2D((w / 2, h / 2), ang, 1.0)
        out[name] = cv2.warpAffine(emb, M, (w, h), borderValue=(0, 0, 0))

    # 缩至 50% 再回原尺寸（INTER_AREA 下采样 + INTER_LINEAR 上采样）
    half = cv2.resize(emb, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    out["scale50"] = cv2.resize(half, (w, h), interpolation=cv2.INTER_LINEAR)

    # 高斯噪声 σ=5（8bit 量纲），固定种子
    rng = np.random.RandomState(20261223)
    noise = rng.normal(0, 5, emb.shape)
    out["noise_g5"] = np.clip(emb.astype(np.float64) + noise, 0, 255).astype(np.uint8)

    # 截图缩放（模拟平台二次压缩）：缩 75% → JPEG q60 → 回原尺寸
    s = cv2.resize(emb, (int(w * 0.75), int(h * 0.75)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", s, [cv2.IMWRITE_JPEG_QUALITY, 60])
    assert ok
    s = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    out["screenshot"] = cv2.resize(s, (w, h), interpolation=cv2.INTER_LINEAR)
    return out, (x1, y1, x2, y2)


def main():
    t0 = time.time()
    import blind_watermark, pywt, PIL
    print("== ENV ==")
    print("blind_watermark", getattr(blind_watermark, "__version__", "?"), "opencv", cv2.__version__,
          "numpy", np.__version__, "pywt", pywt.__version__, "PIL", PIL.__version__)
    print("payload layout: salt16|fp32|crc8|ver8, passwords:", hex(PASSWORD_WM), hex(PASSWORD_IMG))

    imgs = sorted(f for f in os.listdir(IMG_DIR) if f.lower().endswith(".png"))
    rows = []
    embed_rows = []

    for fn in imgs:
        path = os.path.join(IMG_DIR, fn)
        bits = payload64(path)
        orig = imread_u(path)
        emb = embed_one(path, bits)
        cv2.imwrite(os.path.join(OUT_DIR, "embed_" + fn), emb)
        p_embed = psnr(emb, orig)
        embed_rows.append((fn, p_embed))
        print(f"[EMBED] {fn} psnr={p_embed:.2f}dB shape={emb.shape}")

        # 自检：无攻击回环必须 100%（测量工具自检）
        clean = extract_bits(emb)
        ok_clean = int((clean == np.array(bits)).sum())
        print(f"[SELF-CHECK] {fn} clean bits ok {ok_clean}/{WM_BITS}")
        assert ok_clean == WM_BITS, f"clean roundtrip FAILED on {fn} — tool broken, abort"

        atk_map, crop_rect = attacks(emb)
        for name, atk in atk_map.items():
            bits_out = extract_bits(atk)
            errs = int((bits_out != np.array(bits)).sum())
            if name == "crop10":
                x1, y1, x2, y2 = crop_rect
                p = psnr(atk, emb[y1:y2, x1:x2])
            else:
                p = psnr(atk, emb)
            rows.append((fn, name, "direct", int(errs == 0), errs, round(p, 2)))
            print(f"[ATTACK] {fn} {name} direct success={int(errs==0)} biterr={errs} psnr={p:.2f}dB")

        # 补测：几何攻击 ORB 配准后提取
        for name in ("crop10", "rot_p2", "rot_m2", "scale50"):
            atk = atk_map[name]
            warped = orb_warp_to_embed(atk, emb)
            if warped is None:
                rows.append((fn, name, "orb", 0, WM_BITS, ""))
                print(f"[ORB] {fn} {name} registration FAILED")
                continue
            bits_out = extract_bits(warped)
            errs = int((bits_out != np.array(bits)).sum())
            rows.append((fn, name, "orb", int(errs == 0), errs, ""))
            print(f"[ORB] {fn} {name} success={int(errs==0)} biterr={errs}")

    # 汇总
    direct = [r for r in rows if r[2] == "direct"]
    orb = [r for r in rows if r[2] == "orb"]
    n_dir_ok = sum(r[3] for r in direct)
    n_orb_ok = sum(r[3] for r in orb)
    comp_dir = n_dir_ok / len(direct)
    # 综合（带补测回退）：direct 失败的几何攻击用 orb 结果顶上，非几何攻击保持 direct
    geo = {"crop10", "rot_p2", "rot_m2", "scale50"}
    comp_hybrid = 0
    for fn in imgs:
        for name in {r[1] for r in direct}:
            if name in geo:
                rec = [r for r in orb if r[0] == fn and r[1] == name]
                comp_hybrid += (rec[0][3] if rec else 0)
            else:
                rec = [r for r in direct if r[0] == fn and r[1] == name]
                comp_hybrid += rec[0][3]
    comp_hybrid /= len(direct)
    print("== SUMMARY ==")
    print(f"images={len(imgs)} pairs_direct={len(direct)} ok_direct={n_dir_ok} composite_direct={comp_dir:.1%}")
    print(f"pairs_orb={len(orb)} ok_orb={n_orb_ok} composite_hybrid={comp_hybrid:.1%}")
    for fn, p in embed_rows:
        print(f"embed_psnr {fn} {p:.2f}dB")
    verdict = "PASS" if (comp_dir >= 0.95 and all(p >= 36 for _, p in embed_rows)) else "FAIL"
    print(f"VERDICT(composite_direct>=95% and embed_psnr>=36dB): {verdict}")
    print(f"elapsed {time.time()-t0:.1f}s")

    with open(os.path.join(HERE, f"matrix_results_{WM_BITS}bit.csv"), "w", newline="", encoding="utf-8") as f:
        wtr = csv.writer(f)
        wtr.writerow(["image", "attack", "mode", "success", "bit_errors", "psnr_db"])
        wtr.writerows(rows)
        wtr.writerow([])
        wtr.writerow(["image", "embed_psnr_db"])
        for fn, p in embed_rows:
            wtr.writerow([fn, round(p, 2)])
    print("CSV written:", os.path.join(HERE, f"matrix_results_{WM_BITS}bit.csv"))


if __name__ == "__main__":
    main()
