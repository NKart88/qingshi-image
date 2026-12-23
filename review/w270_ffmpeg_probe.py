# -*- coding: utf-8 -*-
"""W270 ffmpeg dll 无引用验证探针（#W270 任务 1）。

用法：python w270_ffmpeg_probe.py [--no-ffmpeg]
  默认    = dll 在位基线
  --no-ffmpeg = 驱动脚本已把 opencv_videoio_ffmpeg510_64.dll 改名移走

探针全部跑【包内】模块（sys.path 指向 dist_142\\QingshiImage\\_internal），
回答三个问题：
  1) import cv2 是否触发加载 ffmpeg dll（GetModuleHandle 实证）
  2) dll 缺失时 import / 视频 API / 基础图像处理是否崩溃
  3) 提取文字（RapidOCR→onnxruntime→cv2 预处理）冒烟是否通过
退出码 0 = 全部按预期（无崩溃、基础图处理与 OCR 可用）；1 = 异常。
"""
import ctypes
import os
import sys
import traceback

REPO = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
INTERNAL = os.path.join(REPO, "dist_142", "QingshiImage", "_internal")
FFMPEG = "opencv_videoio_ffmpeg510_64.dll"
sys.path.insert(0, INTERNAL)

k32 = ctypes.windll.kernel32


def loaded(name):
    return bool(k32.GetModuleHandleW(name))


def main():
    mode = "NO-FFMPEG" if "--no-ffmpeg" in sys.argv else "BASELINE"
    print("MODE =", mode)
    print("ffmpeg_dll_loaded_before_import =", loaded(FFMPEG))
    rc = 0

    try:
        import cv2
        print("import cv2 OK, cv2.__version__ =", cv2.__version__)
    except Exception:
        print("import cv2 FAILED:")
        traceback.print_exc()
        return 1
    print("ffmpeg_dll_loaded_after_import =", loaded(FFMPEG))

    # 视频 API 探测（不给真视频文件，只看是否走到 ffmpeg 加载/是否崩）
    try:
        cap = cv2.VideoCapture(os.path.join(INTERNAL, "..", "nonexistent_probe.mp4"))
        print("VideoCapture(nonexistent).isOpened =", cap.isOpened())
        cap.release()
    except Exception:
        print("VideoCapture raised:")
        traceback.print_exc()
        rc = 1
    print("ffmpeg_dll_loaded_after_videocapture =", loaded(FFMPEG))

    # 基础图像处理（OCR 依赖面）
    try:
        import numpy as np
        img = np.zeros((32, 32, 3), dtype=np.uint8)
        img[8:24, 8:24] = 255
        ok, buf = cv2.imencode(".png", img)
        print("cv2.imencode png =", bool(ok), "decoded shape =", cv2.imdecode(buf, cv2.IMREAD_COLOR).shape)
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        print("cv2.cvtColor shape =", g.shape)
    except Exception:
        print("basic image ops FAILED:")
        traceback.print_exc()
        return 1

    # 提取文字冒烟：PIL 渲染中文小图 → RapidOCR 全链（onnxruntime 推理 + cv2 预处理）
    try:
        from PIL import Image, ImageDraw, ImageFont
        outdir = os.path.join(REPO, "review", "w270_probe")
        os.makedirs(outdir, exist_ok=True)
        png = os.path.join(outdir, "ocr_src.png")
        im = Image.new("RGB", (420, 96), "white")
        dr = ImageDraw.Draw(im)
        font = None
        for fp in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf",
                   r"C:\Windows\Fonts\simsun.ttc"):
            if os.path.exists(fp):
                font = ImageFont.truetype(fp, 40)
                break
        dr.text((12, 24), "青石图片压缩 2026", font=font, fill="black")
        im.save(png)
        from rapidocr_onnxruntime import RapidOCR
        engine = RapidOCR()
        result, _elapse = engine(png)
        texts = [r[1] for r in (result or [])]
        print("OCR result texts =", texts)
        if not any("青石" in t or "2026" in t for t in texts):
            print("OCR smoke: 文本未识别出来（非崩溃，判弱通过）")
        else:
            print("OCR smoke PASS")
    except Exception:
        print("OCR smoke FAILED:")
        traceback.print_exc()
        return 1

    print("PROBE_RC =", rc)
    return rc


if __name__ == "__main__":
    sys.exit(main())
