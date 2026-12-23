# -*- coding: utf-8 -*-
"""W270 抽样：LZMA2 压缩余量实测（安装包口径折算依据 + UPX 收益判断）。
对 dist_142 大件逐个 lzma preset=3 压缩，输出 原始/压缩后/压缩比。
口径说明：Inno Setup lzma2/max 与 preset3 有差（max 更小），此表用于
"哪些文件还有可压余量 / UPX 后熵高则安装包不再收益" 的相对判断，不冒充安装包精确值。
"""
import lzma
import os
import sys

INTERNAL = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\dist_142\QingshiImage\_internal"
FILES = [
    r"cv2\cv2.pyd",
    r"cv2\opencv_videoio_ffmpeg510_64.dll",
    r"PySide6\opengl32sw.dll",
    r"PySide6\Qt6Core.dll",
    r"PySide6\Qt6Quick.dll",
    r"onnxruntime\capi\onnxruntime.dll",
]


def main():
    print("lzma preset=3 抽样（MB=10^6）")
    for rel in FILES:
        p = os.path.join(INTERNAL, rel)
        if not os.path.exists(p):
            print(f"{rel}: MISSING")
            continue
        raw = open(p, "rb").read()
        comp = lzma.compress(raw, format=lzma.FORMAT_RAW,
                             filters=[{"id": lzma.FILTER_LZMA2, "preset": 3}])
        print(f"{rel}: raw={len(raw)/1e6:.1f}MB lzma3={len(comp)/1e6:.1f}MB "
              f"ratio={len(raw)/len(comp):.2f}x")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
