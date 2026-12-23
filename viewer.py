# -*- coding: utf-8 -*-
"""
看图模块（第 2 阶段 W6）——「查看器 + 编辑器」里的**看图**部分。

结构（全部可离屏实例化，方便 ``test_gui.py`` 用 QTest 直接点）：

- ``load_frames(path)``   纯函数：读图 / GIF 多帧，返回 PIL 帧列表
- ``image_info(path)``    纯函数：尺寸、格式、模式、DPI、大小、EXIF 摘要、页数
- ``histogram(arr)``      纯函数：RGB + Luma 直方图（256 桶）
- ``ImageCanvas``         画布：滚轮以光标为中心缩放、空格/中键平移、双击适应窗口、
                          1:1、显示层面的旋转/翻转（不动文件）
- ``HistogramWidget``     直方图绘制
- ``InfoPanel``           信息面板
- ``FilmStrip``           同目录缩略图胶片条（←/→ 切换）
- ``ImageViewer``         把上面几块拼成一个完整查看器（含 PDF 多页 / GIF 帧切换）

不依赖任何新库：Pillow + numpy + PySide6。
"""
from __future__ import annotations

import io
import math
import os
import threading
import time
from collections import OrderedDict
from typing import Optional

from PIL import Image, ImageSequence

from PySide6.QtCore import (QEasingCurve, QEvent, QObject, QPoint, QPointF,
                            QPropertyAnimation, Property, QRectF, QRunnable,
                            QSize, Qt, QThread, QThreadPool, QTimer, Signal)
from PySide6.QtGui import (QColor, QContextMenuEvent, QCursor, QIcon, QImage,
                           QKeyEvent, QKeySequence, QLinearGradient, QMouseEvent,
                           QPainter, QPainterPath, QPaintEvent, QPen, QPixmap,
                           QWheelEvent)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog,
                               QDoubleSpinBox, QFrame, QGraphicsOpacityEffect,
                               QGridLayout, QHBoxLayout, QLabel, QMenu,
                               QPushButton, QScrollArea, QSizePolicy, QSlider,
                               QSpinBox, QTextEdit, QToolButton, QVBoxLayout,
                               QWidget)

__all__ = [
    "load_frames", "image_info", "histogram", "to_qimage",
    "ImageCanvas", "HistogramWidget", "InfoPanel", "FilmStrip", "ImageViewer",
    "CompressDialog",
]

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".jpe", ".jfif", ".webp", ".avif",
              ".bmp", ".tif", ".tiff", ".gif", ".jxl", ".jp2", ".pdf"}


# ==========================================================================
# 纯函数层（无 Qt，可直接单测）
# ==========================================================================

def load_frames(path: str) -> list[Image.Image]:
    """
    打开图片，返回帧列表（GIF/WebP 动图是多帧，其余是 1 帧）。

    JPEG 走 ``draft()`` 低内存快解；PDF 由 QtPdf 处理，这里会抛 ValueError。
    """
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    if os.path.splitext(path)[1].lower() == ".pdf":
        raise ValueError("PDF 由 QtPdf 打开，不走 Pillow")
    im = Image.open(path)
    if os.path.splitext(path)[1].lower() in (".jpg", ".jpeg", ".jpe", ".jfif"):
        try:
            im.draft("RGB", (4096, 4096))
        except Exception:                     # noqa: BLE001
            pass
    frames = []
    n = getattr(im, "n_frames", 1)
    if n > 1:
        for i in range(n):
            im.seek(i)
            frames.append(im.convert("RGBA").copy())
    else:
        im.load()
        frames.append(im.convert("RGBA") if im.mode in ("RGBA", "LA", "P")
                      else im.convert("RGB"))
    return frames


def _exif_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bytes):
        try:
            v = v.decode("utf-8", "replace")
        except Exception:                     # noqa: BLE001
            v = v.decode("latin-1", "replace")
    return str(v).strip().strip("\x00")


def _exif_num(v) -> Optional[float]:
    if v is None:
        return None
    try:
        if isinstance(v, (tuple, list)):
            v = v[0] if v else None
        if v is None:
            return None
        return float(v)
    except Exception:                         # noqa: BLE001
        return None


def _exif_has_thumbnail(im: Image.Image) -> bool:
    """EXIF IFD1 里是否有缩略图（只判断有无，不取图）。"""
    try:
        exif = im.getexif()
        if not exif:
            return False
        try:
            from PIL.ExifTags import IFD
            ifd1 = exif.get_ifd(IFD.IFD1)
        except Exception:                     # noqa: BLE001
            ifd1 = exif.get_ifd(-1)
        return bool(ifd1)
    except Exception:                         # noqa: BLE001
        return False


# 常见 AI 生图/编辑工具的 Software / parameters 文本标记（只做文本匹配）
_AI_SOFTWARE_KEYS = (
    ("stable diffusion", "Stable Diffusion"),
    ("automatic1111", "Stable Diffusion WebUI"),
    ("sd-webui", "Stable Diffusion WebUI"),
    ("comfyui", "ComfyUI"),
    ("invokeai", "InvokeAI"),
    ("novelai", "NovelAI"),
    ("midjourney", "Midjourney"),
    ("dall-e", "DALL·E"),
    ("dall·e", "DALL·E"),
    ("dall e", "DALL·E"),
)


def _exif_summary(im: Image.Image) -> dict:
    """EXIF 拍摄信息（含 Exif / GPS 子 IFD）+ PNG 文本元数据中的 Software。

    没有拍摄字段时返回空 dict（信息面板整组隐藏）。
    """
    out: dict = {}
    exif = None
    try:
        exif = im.getexif()
    except Exception:                         # noqa: BLE001
        exif = None

    base = {}
    exif_ifd = {}
    gps_ifd = {}
    if exif:
        try:
            base = dict(exif.items())
        except Exception:                     # noqa: BLE001
            base = {}
        # 0x8769 = Exif 子 IFD，0x8825 = GPS 子 IFD
        for ptr in (0x8769, 0x8825):
            try:
                d = dict(exif.get_ifd(ptr) or {})
            except Exception:                 # noqa: BLE001
                d = {}
            if ptr == 0x8769:
                exif_ifd = d
            else:
                gps_ifd = d
    merged = {}
    merged.update(exif_ifd)
    merged.update(base)
    # 顶层没有时用 Exif 子 IFD 覆盖（部分相机把 Exif 字段放在子 IFD）
    for k, v in exif_ifd.items():
        merged.setdefault(k, v)

    make = _exif_text(merged.get(271))
    model = _exif_text(merged.get(272))
    if make and model:
        camera = model if model.lower().startswith(make.lower()) \
            else f"{make} {model}"
    else:
        camera = model or make
    if camera:
        out["相机"] = camera
    lens = _exif_text(merged.get(42036))
    if lens:
        out["镜头"] = lens
    dt = _exif_text(merged.get(36867) or merged.get(306))
    if dt:
        out["拍摄时间"] = dt

    fnum = _exif_num(merged.get(33437))
    if fnum is not None:
        out["光圈"] = f"f/{fnum:g}"
    exp = _exif_num(merged.get(33434))
    if exp is not None and exp > 0:
        if exp < 1:
            denom = max(1, int(round(1.0 / exp)))
            out["快门"] = f"1/{denom} s"
        else:
            out["快门"] = f"{exp:g} s"
    iso = merged.get(34855)
    if isinstance(iso, (tuple, list)):
        iso = iso[0] if iso else None
    iso_v = _exif_num(iso)
    if iso_v is not None:
        out["ISO"] = f"ISO {iso_v:g}"
    focal = _exif_num(merged.get(37386))
    if focal is not None:
        out["焦距"] = f"{focal:g} mm"
    focal35 = _exif_num(merged.get(41989))
    if focal35 is not None:
        out["等效焦距"] = f"{focal35:g} mm"

    # GPS 度分秒 → 十进制度（只显示坐标，不联网）
    def _deg(vals):
        if not isinstance(vals, (tuple, list)) or len(vals) < 3:
            return None
        d, m, s = (_exif_num(x) for x in vals[:3])
        if d is None or m is None or s is None:
            return None
        return d + m / 60.0 + s / 3600.0

    lat = _deg(gps_ifd.get(2))
    lon = _deg(gps_ifd.get(4))
    if lat is not None and lon is not None:
        lat_ref = _exif_text(gps_ifd.get(1))
        lon_ref = _exif_text(gps_ifd.get(3))
        out["GPS"] = (f"{lat:.6f}° {lat_ref}, "
                      f"{lon:.6f}° {lon_ref}").strip()

    # Software：EXIF Software + PNG 文本块（Software / parameters 等）
    sw_vals = []
    sw = _exif_text(merged.get(305))
    if sw:
        sw_vals.append(sw)
    texts = {}
    try:
        t = getattr(im, "text", None)
        if isinstance(t, dict):
            texts.update({str(k): v for k, v in t.items()})
    except Exception:                         # noqa: BLE001
        pass
    for k in ("Software", "software", "parameters", "prompt", "workflow",
              "Comment", "comment"):
        if k in im.info:
            texts.setdefault(k, im.info[k])
    sw2 = _exif_text(texts.get("Software") or texts.get("software"))
    if sw2:
        sw_vals.append(sw2)
    param_blobs = []
    for k in ("parameters", "prompt", "workflow", "Comment", "comment"):
        val = texts.get(k)
        if val:
            param_blobs.append(_exif_text(val))
    if sw_vals:
        out["Software"] = " / ".join(dict.fromkeys(sw_vals))
    elif param_blobs:
        out["Software"] = "PNG 文本元数据（parameters 等）"
    combined = " ".join(sw_vals + param_blobs).lower()
    if combined:
        matched = [label for key, label in _AI_SOFTWARE_KEYS if key in combined]
        if matched:
            out["AI 标记"] = "文本匹配：" + "、".join(dict.fromkeys(matched))
    return out


def _png_details(path: str) -> dict:
    """手写扫描 PNG chunk：IHDR 位深/颜色类型/隔行 + gAMA/iCCP/文本块。"""
    out = {"chunks": {}}
    try:
        with open(path, "rb") as f:
            if f.read(8) != b"\x89PNG\r\n\x1a\n":
                return out
            while True:
                hdr = f.read(8)
                if len(hdr) < 8:
                    break
                length = int.from_bytes(hdr[:4], "big")
                typ = hdr[4:8].decode("latin-1", "replace")
                out["chunks"][typ] = True
                if typ == "IHDR":
                    data = f.read(length)
                    if len(data) >= 13:
                        out["bit_depth"] = int(data[8])
                        out["color_type"] = int(data[9])
                        out["interlaced"] = bool(data[12])
                else:
                    f.seek(length, 1)
                f.seek(4, 1)                  # CRC
                if typ == "IEND":
                    break
    except Exception:                         # noqa: BLE001
        pass
    return out


_PNG_COLOR_TYPES = {0: "灰度", 2: "RGB", 3: "索引色",
                    4: "灰度+Alpha", 6: "RGBA"}


def _jpeg_subsampling(im: Image.Image) -> Optional[str]:
    try:
        layer = getattr(im, "layer", None)
        if not layer:
            return None
        h_s, v_s = int(layer[0][1]), int(layer[0][2])
        return {(2, 2): "4:2:0", (2, 1): "4:2:2", (1, 1): "4:4:4",
                (1, 2): "4:4:0"}.get((h_s, v_s), f"{h_s}:{v_s}")
    except Exception:                         # noqa: BLE001
        return None


# JPEG 标准亮度量化表（自然顺序），用于反推估计质量
_STD_LUMA_Q = [
    16, 11, 10, 16, 24, 40, 51, 61,
    12, 12, 14, 19, 26, 58, 60, 55,
    14, 13, 16, 24, 40, 57, 69, 56,
    14, 17, 22, 29, 51, 87, 80, 62,
    18, 22, 37, 56, 68, 109, 103, 77,
    24, 35, 55, 64, 81, 104, 113, 92,
    49, 64, 78, 87, 103, 121, 120, 101,
    72, 92, 95, 98, 112, 100, 103, 99,
]


def _estimate_jpeg_quality(im: Image.Image) -> Optional[int]:
    """按 libjpeg 质量缩放公式反推量化表，返回 1..100 的估计质量。"""
    try:
        qt = getattr(im, "quantization", None) or {}
        tables = [list(q) for q in qt.values() if len(q) == 64]
        if not tables:
            return None
        actual = tables[0]
        best = None
        best_err = None
        for q in range(1, 101):
            scale = 5000 // q if q < 50 else 200 - 2 * q
            err = 0
            for a, b in zip(actual, _STD_LUMA_Q):
                cand = (b * scale + 50) // 100
                cand = max(1, min(255, cand))
                err += abs(a - cand)
                if best_err is not None and err > best_err:
                    break
            if best_err is None or err < best_err:
                best_err = err
                best = q
        return best
    except Exception:                         # noqa: BLE001
        return None


def _webp_lossless(path: str) -> Optional[bool]:
    """读 RIFF/WEBP 的 VP8/VP8L FourCC：False=有损，True=无损。"""
    try:
        with open(path, "rb") as f:
            head = f.read(12)
            if head[:4] != b"RIFF" or head[8:12] != b"WEBP":
                return None
            while True:
                hdr = f.read(8)
                if len(hdr) < 8:
                    return None
                fourcc = hdr[:4]
                size = int.from_bytes(hdr[4:8], "little")
                if fourcc == b"VP8L":
                    return True
                if fourcc == b"VP8 ":
                    return False
                f.seek(size + (size & 1), 1)
    except Exception:                         # noqa: BLE001
        return None


_TIFF_COMPRESSION = {
    1: "无压缩", 2: "CCITT RLE", 3: "CCITT G3", 4: "CCITT G4",
    5: "LZW", 6: "JPEG（旧）", 7: "JPEG", 8: "Deflate",
    32946: "Deflate", 32773: "PackBits", 34712: "JPEG 2000",
    50000: "ZSTD", 50001: "WebP",
}


def _icc_name(im: Image.Image, png_chunks: Optional[dict] = None) -> str:
    raw = im.info.get("icc_profile")
    if not raw:
        if png_chunks and png_chunks.get("iCCP"):
            return "有 ICC（名称未知）"
        return "无"
    try:
        from PIL import ImageCms
        prof = ImageCms.ImageCmsProfile(io.BytesIO(raw))
        desc = str(prof.profile.profile_description or "").strip()
    except Exception:                         # noqa: BLE001
        return "有 ICC（名称未知）"
    low = desc.lower()
    if "srgb" in low:
        return "sRGB"
    if "display p3" in low or "p3" in low:
        return "Display P3"
    if "adobe rgb" in low or "adobe" in low:
        return "Adobe RGB"
    return desc or "有 ICC（名称未知）"


def _palette_from_pil(im: Image.Image, n: int = 5) -> list:
    """从图片抽样出主色调 top N（hex + 占比%），不改变原 im 的尺寸。"""
    try:
        small = im.copy()
        small.thumbnail((64, 64))
        small = small.convert("RGB")
        q = small.quantize(colors=max(1, n),
                           method=Image.Quantize.MEDIANCUT,
                           dither=Image.Dither.NONE)
        counts = q.getcolors(maxcolors=256) or []
        pal = q.getpalette() or []
        total = sum(c for c, _ in counts) or 1
        out = []
        for c, idx in sorted(counts, reverse=True)[:n]:
            if idx * 3 + 2 < len(pal):
                r, g, b = pal[idx * 3:idx * 3 + 3]
                out.append({"hex": f"#{r:02X}{g:02X}{b:02X}",
                            "pct": round(c * 100.0 / total, 1)})
        return out
    except Exception:                         # noqa: BLE001
        return []


def _palette_from_array(arr, n: int = 5) -> list:
    """从已解码帧数组抽样主色调（UI 线程后备路径）。"""
    try:
        import numpy as np
        a = np.asarray(arr)
        if a.ndim == 2:
            a = np.dstack([a, a, a])
        a = a[:, :, :3].astype(np.uint8, copy=False)
        h, w = a.shape[:2]
        step = max(1, int(math.ceil(max(h, w) / 64.0)))
        small = a[::step, ::step]
        return _palette_from_pil(Image.fromarray(small, "RGB"), n=n)
    except Exception:                         # noqa: BLE001
        return []


def _format_details(path: str, im: Image.Image, fmt: str,
                    png: dict) -> list:
    """按格式生成（字段名, 值）列表，供信息面板「格式」卡片。"""
    out = []
    frames = int(getattr(im, "n_frames", 1) or 1)
    if fmt in ("JPEG", "MPO"):
        sub = _jpeg_subsampling(im)
        if sub:
            out.append(("色度采样", sub))
        prog = bool(im.info.get("progressive")
                    or im.info.get("progression"))
        out.append(("扫描方式", "渐进" if prog else "基线"))
        q = _estimate_jpeg_quality(im)
        if q is not None:
            out.append(("估计质量", f"约 {q}（估计）"))
        try:
            out.append(("EXIF 缩略图",
                        "有" if _exif_has_thumbnail(im) else "无"))
        except Exception:                     # noqa: BLE001
            out.append(("EXIF 缩略图", "未知"))
    elif fmt == "PNG":
        if "bit_depth" in png:
            out.append(("位深", f"{png['bit_depth']} bit"))
        if "color_type" in png:
            ct = png["color_type"]
            out.append(("颜色类型",
                        f"{ct}（{_PNG_COLOR_TYPES.get(ct, '未知')}）"))
        if "interlaced" in png:
            out.append(("隔行", "是（Adam7）" if png["interlaced"] else "否"))
        chunks = png.get("chunks") or {}
        if chunks:
            out.append(("gAMA", "有" if chunks.get("gAMA") else "无"))
            out.append(("iCCP", "有" if chunks.get("iCCP") else "无"))
            has_text = any(chunks.get(k)
                           for k in ("tEXt", "iTXt", "zTXt"))
            out.append(("文本块", "有" if has_text else "无"))
    elif fmt == "GIF":
        loop = im.info.get("loop")
        if loop is None:
            loop_text = "未指定"
        elif int(loop) == 0:
            loop_text = "无限循环"
        else:
            loop_text = f"{int(loop)} 次"
        out.append(("帧数", str(frames)))
        out.append(("循环", loop_text))
        durations = []
        try:
            for i in range(frames):
                im.seek(i)
                durations.append(int(im.info.get("duration", 0) or 0))
            im.seek(0)
        except Exception:                     # noqa: BLE001
            pass
        if durations:
            total = sum(durations) / 1000.0
            avg = sum(durations) / max(1, len(durations))
            out.append(("延时", f"总 {total:.2f} s · 平均 {avg:.0f} ms"))
    elif fmt == "WEBP":
        lossless = _webp_lossless(path)
        if lossless is True:
            out.append(("压缩方式", "无损（VP8L）"))
        elif lossless is False:
            out.append(("压缩方式", "有损（VP8）"))
        else:
            out.append(("压缩方式", "未知"))
        if frames > 1:
            out.append(("帧数", str(frames)))
    elif fmt in ("TIFF", "TIF"):
        out.append(("页数", str(frames)))
        try:
            comp = im.tag_v2.get(259)
            if comp is not None:
                out.append(("首页压缩",
                            _TIFF_COMPRESSION.get(int(comp),
                                                  f"代码 {comp}")))
        except Exception:                     # noqa: BLE001
            pass
    return out


def image_info(path: str, im: Optional[Image.Image] = None) -> dict:
    """
    文件信息：``{path, name, size, format, mode, width, height, dpi,
    frames, pages, exif, details, color, palette}``。
    PDF 的 pages 由调用方（QtPdf）补。
    """
    if im is None:
        im = Image.open(path)
    info = {
        "path": path,
        "name": os.path.basename(path),
        "size": os.path.getsize(path) if os.path.exists(path) else 0,
        "format": (im.format or os.path.splitext(path)[1].lstrip(".")).upper(),
        "mode": im.mode,
        "width": im.width,
        "height": im.height,
        "dpi": im.info.get("dpi"),
        "frames": int(getattr(im, "n_frames", 1) or 1),
        "exif": _exif_summary(im),
    }
    fmt = info["format"]
    if fmt == "TIFF" and info["frames"] > 1:
        info["pages"] = info["frames"]
    try:
        png = _png_details(path) if fmt == "PNG" else {}
        details = _format_details(path, im, fmt, png)
        info["details"] = details
        info["color"] = {
            "icc": _icc_name(im, png if fmt == "PNG" else None),
            "alpha": bool(im.mode in ("RGBA", "LA", "PA", "RGBa", "La")
                          or "transparency" in im.info
                          or (fmt == "PNG"
                              and png.get("color_type") in (4, 6))),
        }
        info["palette"] = _palette_from_pil(im)
    except Exception:                         # noqa: BLE001
        info.setdefault("details", [])
        info.setdefault("color", {"icc": "无", "alpha": False})
        info.setdefault("palette", [])
    return info


def histogram(arr: np.ndarray, bins: int = 256) -> dict:
    """
    RGB + Luma 直方图。输入 HWC uint8（或 HW 灰度），输出
    ``{r, g, b, luma}``，每个是长度 ``bins`` 的 list[int]。
    """
    import numpy as np  # 惰性 import：模块导入不依赖 numpy

    a = np.asarray(arr)
    if a.ndim == 2:
        a = np.dstack([a, a, a])
    a = a[:, :, :3].astype(np.uint8, copy=False)
    out = {}
    for i, key in enumerate(("r", "g", "b")):
        out[key] = np.bincount(a[:, :, i].ravel(), minlength=bins)[:bins].tolist()
    luma = (a[:, :, 0].astype(np.uint32) * 299
            + a[:, :, 1].astype(np.uint32) * 587
            + a[:, :, 2].astype(np.uint32) * 114) // 1000
    out["luma"] = np.bincount(luma.ravel().astype(np.uint8),
                              minlength=bins)[:bins].tolist()
    return out


def to_qimage(im: Image.Image) -> QImage:
    """PIL → QImage（不复制多余通道；带 alpha 的保留透明）。"""
    if im.mode not in ("RGB", "RGBA", "L", "LA"):
        im = im.convert("RGBA" if "A" in im.mode else "RGB")
    data = im.tobytes("raw", im.mode)
    if im.mode == "L":
        return QImage(data, im.width, im.height, im.width,
                      QImage.Format.Format_Grayscale8)
    fmt = QImage.Format.Format_RGBA8888 if im.mode in ("RGBA", "LA") \
        else QImage.Format.Format_RGB888
    if im.mode == "LA":
        im = im.convert("RGBA")
        data = im.tobytes("raw", "RGBA")
    bpl = len(data) // max(1, im.height)
    return QImage(data, im.width, im.height, bpl, fmt)


# ==========================================================================
# 画布
# ==========================================================================

class ImageCanvas(QWidget):
    """显示画布：缩放 / 平移 / 显示层面旋转翻转。"""

    scaleChanged = Signal(float)
    cursorMoved = Signal(int, int)            # 悬停像素坐标

    def __init__(self, parent=None):
        super().__init__(parent)
        self._image: Optional[QImage] = None
        self._scale = 1.0
        self._fit_mode: Optional[str] = None   # W105③ "window"/"width"/None(手动)
        self._offset = QPoint(0, 0)
        self._rot = 0                          # 显示旋转 0/90/180/270
        self._flip_h = False
        self._flip_v = False
        self._panning = False
        self._pan_start = QPoint()
        self._space = False
        self._dark = True
        # W110①：画布底色起步即随主题（令牌键是 "canvas"：看图区底）
        self._bg = QColor(_tok("canvas", "#0b0d12"))
        # W77 批4：右键菜单由宿主 ImageViewer 提供（默认 None，画布不自建菜单）
        self.context_menu_provider = None
        # 1.3.3-④：paintEvent 预缩放缓存——大图每帧平滑缩放实测 0.46s/帧，
        # 改成「缩放/旋转/换图时预缩放一次，重绘只贴缓存（平移不重建）」。
        self._paint_cache: Optional[QImage] = None
        self._paint_key = None
        self._paint_src = None
        self._paint_tw = 0
        self._paint_th = 0
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Expanding)
        self.setMinimumSize(200, 150)

    # ---- 属性 ----
    @property
    def scale(self) -> float:
        return self._scale

    @property
    def image_size(self) -> QSize:
        return self._image.size() if self._image else QSize()

    @property
    def displayed_size(self) -> QSize:
        """旋转/翻转后的显示尺寸（90°/270° 时宽高互换）。"""
        return self._displayed_size()

    def has_image(self) -> bool:
        return self._image is not None

    def set_dark(self, dark: bool) -> None:
        self._dark = dark
        # W110①：底色随主题令牌（原 24,24,26 / 240,240,242 字面量）
        self._bg = QColor(_tok("canvas", "#0b0d12") if dark
                          else _tok("canvas", "#f4f5f8"))
        self.update()

    def _invalidate_paint_cache(self) -> None:
        self._paint_cache = None
        self._paint_key = None
        self._paint_src = None
        self._paint_tw = self._paint_th = 0

    def set_image(self, im: Optional[Image.Image], *, keep_view: bool = False):
        """换图；``keep_view=True`` 时保留缩放/平移（多页翻页用）。"""
        self._image = to_qimage(im) if im is not None else None
        self._invalidate_paint_cache()
        if not keep_view:
            self._rot = 0
            self._flip_h = self._flip_v = False
            self.fit_initial()                 # W105③：首屏长图按宽铺满
        else:
            self._update_pan_cursor()
            self.update()

    def set_qimage(self, qimg: Optional[QImage], *, keep_view: bool = False,
                   copy: bool = True):
        """直接喂 QImage（PDF 页、编辑器导出的合成结果）。

        ``copy=False`` 给「后台线程刚解出来的图」用：调用方已独占所有权，
        省掉一次整张图拷贝（64MP 约 192MB）。
        """
        self._image = (qimg.copy() if (qimg is not None and copy)
                       else qimg) if qimg is not None else None
        self._invalidate_paint_cache()
        if not keep_view:
            self._rot = 0
            self._flip_h = self._flip_v = False
            self.fit_initial()
        else:
            self._update_pan_cursor()
            self.update()

    # ---- 视图操作 ----
    def _displayed_size(self) -> QSize:
        """旋转/翻转后的显示尺寸。"""
        if not self._image:
            return QSize()
        s = self._image.size()
        if self._rot in (90, 270):
            return QSize(s.height(), s.width())
        return s

    def fit_window(self) -> None:
        if not self._image:
            return
        self._fit_mode = "window"              # W105③：记录适应模式供 resize 重 fit
        disp = self._displayed_size()
        if disp.width() <= 0 or disp.height() <= 0:
            return
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return
        self._scale = min(w / disp.width(), h / disp.height())
        self._scale = max(self._scale, 1e-4)
        self._offset = QPoint(0, 0)
        self.scaleChanged.emit(self._scale)
        self._update_pan_cursor()
        self.update()

    def fit_width(self) -> None:
        if not self._image:
            return
        self._fit_mode = "width"               # W105③：长图首屏模式
        disp = self._displayed_size()
        if disp.width() <= 0:
            return
        self._scale = max(1e-4, self.width() / disp.width())
        self._offset = QPoint(0, 0)
        self.scaleChanged.emit(self._scale)
        self._update_pan_cursor()
        self.update()

    def is_long_image(self) -> bool:
        """W105③ 长图判定：显示尺寸 高/宽 > 2.5。"""
        if not self._image:
            return False
        disp = self._displayed_size()
        if disp.width() <= 0 or disp.height() <= 0:
            return False
        return (disp.height() / disp.width()) > 2.5

    def fit_initial(self) -> None:
        """W105③ 首屏：长图按宽度铺满（纵向可滚），普通图整图适应窗口。"""
        if self.is_long_image():
            self.fit_width()
        else:
            self.fit_window()
        self._update_pan_cursor()

    def _is_pannable(self) -> bool:
        """W237 追加第 5 条：内容超出当前视口且不在「适应窗口/按宽铺满」态时
        可左键直接拖拽平移（自动手掌光标）。"""
        if not self._image or self._fit_mode in ("window", "width"):
            return False
        disp = self._displayed_size()
        if disp.width() <= 0 or disp.height() <= 0:
            return False
        return (disp.width() * self._scale > self.width() + 1
                or disp.height() * self._scale > self.height() + 1)

    def _update_pan_cursor(self) -> None:
        """平移中=合手；空格临时平移或超出视口可平移=张手；否则默认箭头。"""
        if self._panning:
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif self._space or self._is_pannable():
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def resizeEvent(self, event) -> None:      # noqa: N802
        """W105③ 窗口缩放/最大化/还原后按当前适应模式重新 fit。"""
        super().resizeEvent(event)
        if self._fit_mode == "width":
            self.fit_width()
        elif self._fit_mode == "window":
            self.fit_window()
        else:
            self._update_pan_cursor()          # W237 第5条：视口变化也重判手掌光标

    def actual_size(self) -> None:
        """1:1。"""
        self._fit_mode = None                  # W105③：进入手动缩放，resize 不再重 fit
        self._scale = 1.0
        self._offset = QPoint(0, 0)
        self.scaleChanged.emit(1.0)
        self._update_pan_cursor()
        self.update()

    def zoom_at(self, factor: float, anchor: QPoint) -> None:
        """以锚点（光标）为中心缩放，光标下的像素不动。"""
        if not self._image:
            return
        import numpy as np  # 惰性 import：模块导入不依赖 numpy

        new_scale = float(np.clip(self._scale * factor, 0.02, 32.0))
        if abs(new_scale - self._scale) < 1e-9:
            return
        self._fit_mode = None                  # W105③：手动缩放后 resize 不重 fit
        disp = self._displayed_size()
        center = QPoint(self.width() // 2, self.height() // 2)
        # 锚点对应的图像坐标
        img_pt = QPointF((anchor.x() - center.x() - self._offset.x())
                         / self._scale,
                         (anchor.y() - center.y() - self._offset.y())
                         / self._scale)
        self._scale = new_scale
        self._offset = QPoint(int(round(anchor.x() - center.x()
                                        - img_pt.x() * self._scale)),
                              int(round(anchor.y() - center.y()
                                        - img_pt.y() * self._scale)))
        self.scaleChanged.emit(self._scale)
        self._update_pan_cursor()
        self.update()

    def rotate_view(self, angle: int = 90) -> None:
        """显示层面旋转（不动文件）。"""
        self._rot = (self._rot + int(angle)) % 360
        self.fit_initial()                     # W105③：旋转后宽高可能互换

    def reset_view(self) -> None:
        self._rot = 0
        self._flip_h = self._flip_v = False
        self.fit_initial()

    def flip_view(self, horizontal: bool = True) -> None:
        if horizontal:
            self._flip_h = not self._flip_h
        else:
            self._flip_v = not self._flip_v
        self.fit_initial()

    def _transformed(self) -> Optional[QImage]:
        if not self._image:
            return None
        img = self._image
        if self._flip_h:
            img = img.mirrored(True, False)
        if self._flip_v:
            img = img.mirrored(False, True)
        if self._rot:
            from PySide6.QtGui import QTransform
            img = img.transformed(QTransform().rotate(self._rot),
                                  Qt.TransformationMode.SmoothTransformation)
        return img

    # ---- 事件 ----
    def contextMenuEvent(self, event: QContextMenuEvent) -> None:  # noqa: N802
        """画布右键：空白/图片上均可弹当前文件菜单（菜单由宿主提供）。"""
        provider = self.context_menu_provider
        if provider is None:
            return
        menu = provider()
        if menu is None:
            return
        self._exec_menu(menu, event.globalPos())

    def _exec_menu(self, menu, pos) -> None:
        """弹出右键菜单（独立成方法便于离线测试注入，不真开模态循环）。"""
        menu.exec(pos)

    def wheelEvent(self, event: QWheelEvent) -> None:        # noqa: N802
        if not self._image:
            return
        steps = event.angleDelta().y() / 120.0
        if steps == 0:
            return
        factor = 1.25 ** steps
        # Ctrl+滚轮与普通滚轮都是缩放（Chief #W6 要求两者都支持）
        self.zoom_at(factor, event.position().toPoint())
        event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:   # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.fit_initial()                 # W105③：长图双击=按宽铺满
            event.accept()

    def mousePressEvent(self, event: QMouseEvent) -> None:    # noqa: N802
        if (event.button() == Qt.MouseButton.MiddleButton) or \
                (event.button() == Qt.MouseButton.LeftButton
                 and (self._space or self._is_pannable())):
            self._panning = True
            self._pan_start = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:     # noqa: N802
        pos = event.position().toPoint()
        if self._panning:
            delta = pos - self._pan_start
            self._pan_start = pos
            self._offset += delta
            self.update()
            event.accept()
            return
        # 悬停像素坐标
        disp = self._displayed_size()
        center = QPoint(self.width() // 2, self.height() // 2)
        ix = (pos.x() - center.x() - self._offset.x()) / self._scale
        iy = (pos.y() - center.y() - self._offset.y()) / self._scale
        if 0 <= ix < disp.width() and 0 <= iy < disp.height():
            self.cursorMoved.emit(int(ix), int(iy))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._panning and event.button() in (
                Qt.MouseButton.MiddleButton, Qt.MouseButton.LeftButton):
            self._panning = False
            self._update_pan_cursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:        # noqa: N802
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space = True
            self._update_pan_cursor()
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:      # noqa: N802
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space = False
            self._update_pan_cursor()
            event.accept()
            return
        super().keyReleaseEvent(event)

    def _paint_cache_key(self):
        """缓存键：换图 / 旋转 / 翻转 / 缩放 / DPR 变化才重建；平移不重建。

        W134 ⑤：DPR 必须进键——窗口拖到另一块不同缩放的屏幕上时物理像素
        目标尺寸变了，沿用旧缓存会被拉伸发糊。
        """
        if self._image is None:
            return None
        return (self._rot, self._flip_h, self._flip_v,
                round(float(self._scale), 6),
                round(float(self.devicePixelRatioF()), 3))

    def _ensure_paint_cache(self) -> Optional[QImage]:
        key = self._paint_cache_key()
        if (self._paint_cache is not None and self._paint_src is self._image
                and self._paint_key == key):
            return self._paint_cache
        img = self._transformed()
        if img is None:
            self._invalidate_paint_cache()
            return None
        disp = img.size()
        if self._scale >= 1.0:
            # 放大 / 1:1：不缓存放大的巨图（白占内存），存变换后的原图即可
            self._paint_cache = img
            self._paint_tw, self._paint_th = disp.width(), disp.height()
        else:
            # W134 ⑤ 画质修复（用户：「只有 1:1 才清晰」）：
            # 旧实现按**逻辑像素**算缓存尺寸（忽略 devicePixelRatio）且用
            # QImage.scaled(bilinear) 预缩，DPR>1 时缓存再被拉伸 → 必糊，
            # DPR=1 时也比旧版直接平滑绘制更软（实测 lap 61 vs 69）。
            # 现在按**物理像素** `disp * scale * dpr` 生成缓存：一次性用
            # QPainter+SmoothPixmapTransform 从全分辨率原图缩到目标物理
            # 像素（与 1.3.2 每帧的绘制路径同一滤镜，清晰度不低于旧版），
            # paintEvent 再按 1:1 物理像素贴上去（不每帧重采样、不再二次缩放）。
            dpr = max(1.0, float(self.devicePixelRatioF()))
            tw = max(1, int(round(disp.width() * self._scale * dpr)))
            th = max(1, int(round(disp.height() * self._scale * dpr)))
            buf = QImage(tw, th, QImage.Format.Format_ARGB32_Premultiplied)
            buf.fill(Qt.GlobalColor.transparent)
            qp = QPainter(buf)
            qp.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            qp.drawImage(QRectF(0.0, 0.0, float(tw), float(th)), img)
            qp.end()
            self._paint_cache = buf
            # paintEvent 目标用逻辑尺寸：tw / dpr 映射回设备像素正好 1:1
            self._paint_tw, self._paint_th = tw / dpr, th / dpr
        self._paint_src = self._image
        self._paint_key = key
        return self._paint_cache

    def paintEvent(self, event: QPaintEvent) -> None:         # noqa: N802
        p = QPainter(self)
        p.fillRect(self.rect(), self._bg)
        img = self._ensure_paint_cache()
        if img is None:
            # W110④：空态文字随主题（原 150,150,150 字面量）
            p.setPen(QColor(_tok("fg-2", "#aab3c5")))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "双击「打开」选择图片，或把图片拖进来")
            p.end()
            return
        center = QPoint(self.width() // 2, self.height() // 2)
        if self._scale >= 1.0:
            disp = img.size()
            target_w = disp.width() * self._scale
            target_h = disp.height() * self._scale
            target = QRectF(center.x() - target_w / 2 + self._offset.x(),
                            center.y() - target_h / 2 + self._offset.y(),
                            target_w, target_h)
        else:
            # 已预缩放到物理像素目标尺寸（W134 ⑤）：把目标左上角吸到设备
            # 像素网格，再按 1:1 贴图——避免亚像素偏移让 nearest 重采样发虚。
            dpr = max(1.0, float(self.devicePixelRatioF()))
            px = round((center.x() + self._offset.x()) * dpr
                       - self._paint_tw * dpr / 2)
            py = round((center.y() + self._offset.y()) * dpr
                       - self._paint_th * dpr / 2)
            target = QRectF(px / dpr, py / dpr,
                            float(self._paint_tw), float(self._paint_th))
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.drawImage(target, img)
        # 1:1 以上时画一圈边框，避免白图看不出边界
        if self._scale >= 1.0:
            # W110④：边框随主题（原 120,120,150 字面量 → line-input 两主题可辨）
            p.setPen(QPen(QColor(_tok("line-input", "#5a6478")), 1))
            p.drawRect(target)
        p.end()


# ==========================================================================
# 直方图 / 信息面板
# ==========================================================================


class HistogramWidget(QWidget):
    """RGB + Luma 直方图（叠加绘制，暗色底）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._data: dict = {}
        self.setMinimumHeight(84)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Fixed)

    def set_data(self, data: dict) -> None:
        self._data = data or {}
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:         # noqa: N802
        p = QPainter(self)
        # W110④：直方图底/占位字随主题（原 18,18,20 / 140,140,140 字面量）
        p.fillRect(self.rect(), QColor(_tok("bg-table", "#12151b")))
        if not self._data:
            p.setPen(QColor(_tok("fg-2", "#aab3c5")))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "直方图")
            p.end()
            return
        w, h = self.width(), self.height()
        colors = {"r": QColor(235, 80, 80), "g": QColor(90, 210, 120),
                  "b": QColor(90, 140, 240), "luma": QColor(235, 235, 235)}
        peak = 1
        for key in colors:
            arr = self._data.get(key) or []
            if arr:
                peak = max(peak, max(arr))
        for key in ("r", "g", "b", "luma"):
            arr = self._data.get(key)
            if not arr:
                continue
            pen = QPen(colors[key], 1 if key != "luma" else 1)
            if key == "luma":
                # W110④：luma 线随主题字色（原纯白 110 透明，浅色底上隐形）
                _lc = QColor(_tok("fg", "#dfe5ef"))
                _lc.setAlpha(110)
                pen.setColor(_lc)
            p.setPen(pen)
            n = len(arr)
            prev = None
            for i, v in enumerate(arr):
                x = i * (w - 1) / max(1, n - 1)
                y = (h - 2) * (1.0 - v / float(peak))
                pt = (x, y)
                if prev is not None:
                    p.drawLine(QPointF(*prev), QPointF(*pt))
                prev = pt
        p.end()


class _InfoRows(QWidget):
    """信息卡「标签：数值」行列表（W259/W260 对齐专项）。

    每一行渲染为「标签列 + 数值列」两列网格：同卡所有行共享同一标签列宽与
    数值列左缘，标签与数值首行基线一致（不再把整段 `k：v` 塞进一个 QLabel
    导致换行后左缘参差/看起来「不居中」）。``text()`` / ``setText()`` 保持
    旧的整段文本接口，既有断言与悬停读数追加逻辑照旧。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._raw = ""
        self._rows = []            # [(QLabel 标签, QLabel 数值)]，测试用
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(4)
        self._grid.setVerticalSpacing(4)
        self._grid.setColumnStretch(1, 1)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,
                           QSizePolicy.Policy.Preferred)

    def text(self) -> str:                        # noqa: D401 - 兼容 QLabel
        return self._raw

    def _clear(self) -> None:
        while self._grid.count():
            it = self._grid.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self._rows = []

    def setText(self, text: str) -> None:         # noqa: N802 - QLabel API
        self._raw = str(text or "")
        self._clear()
        lines = [ln for ln in self._raw.split("\n") if ln != ""]
        if not lines:
            return
        col0 = 0
        for r, line in enumerate(lines):
            if "：" in line:
                k, v = line.split("：", 1)
                lab = QLabel(k + "：")
                val = QLabel(v)
            else:
                lab = QLabel(line)
                val = QLabel("")
            lab.setAlignment(Qt.AlignmentFlag.AlignLeft
                             | Qt.AlignmentFlag.AlignVCenter)
            val.setAlignment(Qt.AlignmentFlag.AlignLeft
                             | Qt.AlignmentFlag.AlignVCenter)
            val.setWordWrap(True)
            val.setSizePolicy(QSizePolicy.Policy.Ignored,
                              QSizePolicy.Policy.Preferred)
            for lbl in (lab, val):
                lbl.setTextInteractionFlags(
                    Qt.TextInteractionFlag.TextSelectableByMouse)
            self._grid.addWidget(lab, r, 0)
            self._grid.addWidget(val, r, 1)
            self._rows.append((lab, val))
            col0 = max(col0, lab.sizeHint().width())
        # 同一张卡标签列同宽 → 数值列左缘一致
        self._grid.setColumnMinimumWidth(0, col0)

    def rows(self):
        return list(self._rows)


class InfoPanel(QWidget):
    """右侧信息面板：分组卡片（基础/格式/色彩/拍摄信息/直方图）。

    W237-8 起固定宽 256；W242 增强为卡片分组 + 纵向滚动，仍保持固定宽，
    悬停像素读数不得撑开面板（否则画布重新居中会整屏抖动）。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lines = _InfoRows()
        self._fmt_lines = _InfoRows()
        self._color_lines = _InfoRows()
        self._shoot_lines = _InfoRows()
        self._hist = HistogramWidget()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(6)
        title = QLabel("信息")
        title.setStyleSheet("font-weight:600;")
        outer.addWidget(title)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        content = QWidget()
        cv = QVBoxLayout(content)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(6)
        cv.addWidget(self._card("基础", [self._lines]))
        cv.addWidget(self._card("格式", [self._fmt_lines]))

        # 色彩卡片：ICC / Alpha + 主色调色板
        self._palette_box = QWidget()
        self._palette_lay = QVBoxLayout(self._palette_box)
        self._palette_lay.setContentsMargins(0, 0, 0, 0)
        self._palette_lay.setSpacing(2)
        pal_title = QLabel("主色调（top 5）")
        pal_title.setObjectName("barInfo")
        self._color_card = self._card(
            "色彩", [self._color_lines, pal_title, self._palette_box])
        cv.addWidget(self._color_card)

        # 拍摄信息：有 EXIF/Software 才显示，无则整组隐藏
        self._shoot_card = self._card("拍摄信息", [self._shoot_lines])
        self._shoot_card.setVisible(False)
        cv.addWidget(self._shoot_card)

        hist_card = QFrame()
        hist_card.setObjectName("groupCard")
        hv = QVBoxLayout(hist_card)
        hv.setContentsMargins(8, 8, 8, 8)
        hv.setSpacing(4)
        htitle = QLabel("直方图（R/G/B + 亮度）")
        htitle.setStyleSheet("font-weight:600;")
        hv.addWidget(htitle)
        hv.addWidget(self._hist)
        cv.addWidget(hist_card)
        cv.addStretch(1)
        self._scroll.setWidget(content)
        outer.addWidget(self._scroll, 1)
        self.setFixedWidth(256)

    @staticmethod
    def _new_label() -> QLabel:
        lbl = QLabel("")
        lbl.setWordWrap(True)
        # W237-8：像素读数/长字段不得撑开面板宽度
        lbl.setSizePolicy(QSizePolicy.Policy.Ignored,
                          QSizePolicy.Policy.Preferred)
        lbl.setAlignment(Qt.AlignmentFlag.AlignTop
                         | Qt.AlignmentFlag.AlignLeft)
        lbl.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        return lbl

    @staticmethod
    def _card(title: str, widgets: list) -> QFrame:
        card = QFrame()
        card.setObjectName("groupCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(4)
        head = QLabel(title)
        head.setStyleSheet("font-weight:600;")
        lay.addWidget(head)
        for w in widgets:
            lay.addWidget(w)
        return card

    @staticmethod
    def _size_text(size) -> str:
        try:
            raw = int(size)
        except Exception:                     # noqa: BLE001
            raw = 0
        v = float(raw)
        u = "B"
        for unit in ("B", "KB", "MB", "GB"):
            u = unit
            if v < 1024:
                break
            v /= 1024.0
        if u == "B":
            return f"{raw:,} 字节"
        return f"{raw:,} 字节（{v:.1f} {u}）"

    @staticmethod
    def _dpi_text(dpi) -> str:
        if not dpi:
            return "未知"
        if isinstance(dpi, (tuple, list)) and len(dpi) >= 2:
            try:
                return f"{float(dpi[0]):g} × {float(dpi[1]):g}"
            except Exception:                 # noqa: BLE001
                pass
        return str(dpi)

    @staticmethod
    def _aspect_text(w: int, h: int) -> str:
        # W271：比例口径 = 宽 ÷ 高（与裁剪预设的「宽:高」同为宽在前，不再
        # 输出 691:1121 这类易被误读的约分假分数；方向显式标注）。
        if not w or not h:
            return "—"
        if w > h:
            orient = "横图"
        elif w < h:
            orient = "竖图"
        else:
            orient = "方图"
        return f"{w / h:.2f}（宽 ÷ 高 · {orient}）"

    @staticmethod
    def _orientation(w: int, h: int) -> str:
        if not w or not h:
            return "—"
        if w > h:
            return "横图"
        if w < h:
            return "竖图"
        return "方图"

    def _set_palette(self, palette: list) -> None:
        while self._palette_lay.count():
            it = self._palette_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        if not palette:
            lbl = QLabel("—")
            lbl.setObjectName("barInfo")
            self._palette_lay.addWidget(lbl)
            return
        for item in palette:
            hold = QWidget()
            row = QHBoxLayout(hold)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(6)
            sw = QFrame()
            sw.setFixedSize(14, 14)
            sw.setStyleSheet(
                f"background:{item.get('hex', '#000000')};"
                "border:1px solid rgba(128,128,128,0.55);"
                "border-radius:2px;")
            lbl = QLabel(f"{item.get('hex', '')}   "
                         f"{float(item.get('pct', 0)):.1f}%")
            lbl.setObjectName("barInfo")
            row.addWidget(sw)
            row.addWidget(lbl)
            row.addStretch(1)
            self._palette_lay.addWidget(hold)

    def set_info(self, info: dict, arr: Optional[np.ndarray] = None,
                 hist: Optional[dict] = None) -> None:
        info = info or {}
        w = int(info.get("width") or 0)
        h = int(info.get("height") or 0)
        rows = [f"文件：{info.get('name', '')}"]
        if w and h:
            rows.append(f"尺寸：{w} × {h} px")
            rows.append(f"长宽比：{self._aspect_text(w, h)}")
            # 注意：不要以「像素：」开头，_on_hover 用 "\n像素：" 截断追加读数
            rows.append(f"百万像素：{w * h / 1e6:.2f} MP")
            rows.append(f"方向：{self._orientation(w, h)}")
        else:
            rows.append(f"尺寸：{w} × {h} px")
        rows.append(f"大小：{self._size_text(info.get('size', 0))}")
        rows.append(f"DPI：{self._dpi_text(info.get('dpi'))}")
        rows.append(f"格式：{info.get('format', '')}    "
                    f"模式：{info.get('mode', '')}")
        if info.get("pages"):
            rows.append(f"页数：{info['pages']}")
        elif info.get("frames", 1) > 1:
            rows.append(f"帧数：{info['frames']}")
        self._lines.setText("\n".join(rows))

        details = list(info.get("details") or [])
        if not details and info.get("pages"):
            details = [("页数", str(info["pages"]))]
        if details:
            self._fmt_lines.setText(
                "\n".join(f"{k}：{v}" for k, v in details))
        else:
            self._fmt_lines.setText("—")

        color = info.get("color") or {}
        self._color_lines.setText(
            f"ICC：{color.get('icc', '无')}\n"
            f"Alpha：{'有' if color.get('alpha') else '无'}")
        palette = list(info.get("palette") or [])
        if not palette and arr is not None:
            palette = _palette_from_array(arr)
        self._set_palette(palette)

        exif = info.get("exif") or {}
        self._shoot_lines.setText(
            "\n".join(f"{k}：{v}" for k, v in exif.items()))
        self._shoot_card.setVisible(bool(exif))

        if hist is not None:
            # 1.3.3-④：后台线程已算好直方图，UI 线程直接贴
            self._hist.set_data(hist)
        elif arr is not None:
            self._hist.set_data(histogram(arr))
        else:
            self._hist.set_data({})


# ==========================================================================
# 胶片条
# ==========================================================================

class _ThumbSignals(QObject):
    """缩略图后台线程 → GUI 线程的回传通道（跨线程 queued 连接）。"""

    done = Signal(int, str, object)      # 索引, 路径, QImage|None


class _ThumbTask(QRunnable):
    """后台解码一张缩略图（基础位图长边 ``base_px``；JPEG 先 draft 降采样）。

    1.3.4：基础位图按最大档（L140 的 2×）解到 ``_BASE_PX=280``，切档时
    只重缩放不发新解码任务；缓存键仍是 ``sha1(path+mtime+size)``，**不含
    尺寸**（红线）。

    注意：``QPixmap`` 只能在 GUI 线程创建，worker 里产出 ``QImage``
    （QImage 可跨线程），由主线程 ``QPixmap.fromImage`` 转 pixmap。
    """

    def __init__(self, index: int, path: str, signals: _ThumbSignals,
                 base_px: int = 280, gen_box=None, gen: int = 0):
        super().__init__()
        self._index = index
        self._path = path
        self._signals = signals
        self._base_px = max(64, int(base_px))
        # 1.3.4：代际号（列表切换 / 胶片条隐藏时 +1）——排队中或旧一代的
        # 任务直接作废，不占 CPU、不回填过期缩略图（照 nomacs 取消在飞任务）。
        self._gen_box = gen_box
        self._gen = gen

    def _stale(self) -> bool:
        return self._gen_box is not None and self._gen_box[0] != self._gen

    def run(self):                          # pragma: no cover - 线程体
        if self._stale():
            return
        img = None
        try:
            with Image.open(self._path) as im:
                try:
                    # JPEG draft：先按 2× 目标降采样，再thumbnail，省内存
                    im.draft("RGB", (self._base_px * 2, self._base_px * 2))
                except Exception:                 # noqa: BLE001
                    pass
                im.thumbnail((self._base_px, self._base_px))
                img = to_qimage(im.convert("RGBA"))
        except Exception:                     # noqa: BLE001 — 失败不挡路
            img = None
        if self._stale():
            return
        self._signals.done.emit(self._index, self._path, img)


class _HoverPreview(QWidget):
    """胶片条 hover 0.5s 放大预览浮层（1.3.4 · 照 DigiKam hover 思路）。

    无边框 ToolTip 顶层浮窗，不抢焦点、不吃鼠标；显示基础位图放大到
    约 2× 目标档（长边 ``size_px``），带 1px 描边与圆角。
    """

    def __init__(self):
        super().__init__(None, Qt.WindowType.ToolTip
                         | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        # W133 B（用户 18:48「缩略图的黑色边框要去除」）：真机无边框 ToolTip
        # 窗口在圆角外/四周 4px 留白处没有任何绘制，DWM 无 alpha 合成时透出
        # 黑色，放大预览就成了「图片四周一圈黑边」。改 WA_TranslucentBackground
        # + 整窗圆角卡面：圆角外真正透明，卡面本身填满 bg-overlay，不再有黑框。
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._pm: Optional[QPixmap] = None
        self._size_px = 224
        self._MARGIN = 0          # 卡面铺满整窗（圆角外才透明），四周零留白

    def set_thumb(self, pm: Optional[QPixmap], size_px: int) -> None:
        self._pm = pm
        self._size_px = max(96, int(size_px))
        self.resize(self._size_px + 2 * self._MARGIN,
                    self._size_px + 2 * self._MARGIN)
        self.update()

    def paintEvent(self, ev: QPaintEvent) -> None:      # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        m = float(self._MARGIN) + 0.5
        r = QRectF(m, m, self.width() - 2 * m, self.height() - 2 * m)
        radius = 10.0
        path = QPainterPath()
        path.addRoundedRect(r, radius, radius)
        p.save()
        p.setClipPath(path)
        # 卡面：与悬浮任务条同源的浅灰磨砂底（亮色浅灰 / 暗色深灰），
        # 图片未填满处也落在这块卡面上，不再透出窗口黑底。
        card_bg = QColor(_tok("bg-overlay", "#ffffff"))
        card_bg.setAlphaF(0.98)
        p.fillRect(r, card_bg)
        if self._pm is not None and not self._pm.isNull():
            inner = QRectF(r).adjusted(8, 8, -8, -8)
            ipath = QPainterPath()
            ipath.addRoundedRect(inner, 8, 8)
            p.setClipPath(ipath)
            scaled = self._pm.scaled(
                int(inner.width()), int(inner.height()),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation)
            x = int(inner.x() + (inner.width() - scaled.width()) / 2)
            y = int(inner.y() + (inner.height() - scaled.height()) / 2)
            p.drawPixmap(x, y, scaled)
        p.restore()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(_tok("line-hover")), 1))
        p.drawRoundedRect(r, radius, radius)
        p.end()


class _ThumbCell(QWidget):
    """胶片条单个缩略图格（1.3.4）。

    - contain 等比完整显示（``KeepAspectRatio``），圆角 8px，四周留白
      用 ``bg-raise`` 填满固定 cell；
    - 选中：2px brand 描边 + 3px 外发光（``rgba(brand,0.18)``）+ 上浮 2px；
    - hover：上浮 3px + ``theme_manager._SHADOW`` lg 柔影 + 0.5s 放大预览；
    - 未解码：骨架 shimmer 横扫（brand-soft → transparent）。
    """

    _PAD = 7                     # cell 内边距（容纳 glow/阴影/上浮）
    _RADIUS = 8.0
    _LIFT_MS = 140

    def __init__(self, strip: "FilmStrip", index: int, path: str,
                 size_px: int):
        super().__init__(strip._inner)
        self._strip = strip
        self._index = index
        self._path = path
        self._size_px = int(size_px)
        self._pixmap: Optional[QPixmap] = None
        self._scaled: Optional[QPixmap] = None
        self._scaled_key: Optional[tuple] = None
        self._error = False
        self._selected = False
        self._hover = False
        self._lift = 0.0
        self._anim = None
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(self._size_px + 2 * self._PAD,
                          self._size_px + 2 * self._PAD)
        self.setProperty("index", index)
        self.setToolTip(os.path.basename(path))
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(500)
        self._preview_timer.timeout.connect(self._show_preview)

    # ---- 状态 ----

    def set_size_px(self, px: int) -> None:
        self._size_px = int(px)
        self._scaled = None
        self._scaled_key = None
        self.setFixedSize(self._size_px + 2 * self._PAD,
                          self._size_px + 2 * self._PAD)
        self.update()

    def set_pixmap(self, pm: QPixmap) -> None:
        self._pixmap = pm
        self._error = False
        self._scaled = None
        self._scaled_key = None
        self.update()

    def set_error(self) -> None:
        self._pixmap = None
        self._error = True
        self.update()

    def set_selected(self, on: bool) -> None:
        if self._selected == on:
            return
        self._selected = on
        self._animate_lift()

    def set_hover(self, on: bool) -> None:
        if self._hover == on:
            return
        self._hover = on
        self._set_shadow(on)
        self._animate_lift()

    def _lift_target(self) -> float:
        if self._hover:
            return 3.0
        if self._selected:
            return 2.0
        return 0.0

    def _animate_lift(self) -> None:
        target = self._lift_target()
        if abs(target - self._lift) < 0.01:
            return
        try:
            from PySide6.QtCore import QEasingCurve, QPropertyAnimation
            anim = QPropertyAnimation(self, b"lift", self)
            anim.setDuration(self._LIFT_MS)
            anim.setStartValue(float(self._lift))
            anim.setEndValue(float(target))
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
            self._anim = anim
        except Exception:                       # noqa: BLE001
            self._lift = target
            self.update()

    def _get_lift(self) -> float:
        return self._lift

    def _set_lift(self, v) -> None:
        self._lift = float(v)
        self.update()

    lift = Property(float, _get_lift, _set_lift)

    def _set_shadow(self, on: bool) -> None:
        """hover 柔影：直接复用 theme_manager._SHADOW 的 lg 档。"""
        try:
            if not on:
                self.setGraphicsEffect(None)
                return
            from design import theme_manager as _tm
            from PySide6.QtWidgets import QGraphicsDropShadowEffect
            spec = _tm._SHADOW.get(_tm.current(),
                                   _tm._SHADOW[_tm.LIGHT]).get("lg")
            if spec is None:
                self.setGraphicsEffect(None)
                return
            blur, off, rgba = spec
            eff = QGraphicsDropShadowEffect(self)
            eff.setBlurRadius(blur)
            eff.setOffset(off[0], off[1])
            eff.setColor(QColor(*rgba))
            self.setGraphicsEffect(eff)
        except Exception:                       # noqa: BLE001
            pass

    # ---- 鼠标 / hover ----

    def enterEvent(self, ev) -> None:               # noqa: N802
        self.set_hover(True)
        if self._pixmap is not None:
            self._preview_timer.start()
        super().enterEvent(ev)

    def leaveEvent(self, ev) -> None:               # noqa: N802
        self._preview_timer.stop()
        self._strip._hide_preview()
        self.set_hover(False)
        super().leaveEvent(ev)

    def _show_preview(self) -> None:
        if self._hover and self._pixmap is not None and not self._pixmap.isNull():
            self._strip._show_preview_for(self)

    def mousePressEvent(self, ev: QMouseEvent) -> None:   # noqa: N802
        if ev.button() == Qt.MouseButton.LeftButton:
            self._strip._pick(self._index)
            ev.accept()
            return
        super().mousePressEvent(ev)

    # ---- 绘制 ----

    def _scaled_pixmap(self) -> Optional[QPixmap]:
        if self._pixmap is None or self._pixmap.isNull():
            return None
        key = (self._size_px, id(self._pixmap))
        if self._scaled is not None and self._scaled_key == key:
            return self._scaled
        inner = max(8, self._size_px - 4)
        self._scaled = self._pixmap.scaled(
            inner, inner, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation)
        self._scaled_key = key
        return self._scaled

    def paintEvent(self, ev: QPaintEvent) -> None:        # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        w, h = self.width(), self.height()
        lift = self._lift
        box = QRectF(self._PAD, self._PAD - lift,
                     w - 2 * self._PAD, h - 2 * self._PAD)
        radius = self._RADIUS
        # 选中外发光：0 0 0 3px rgba(brand,0.18)
        if self._selected:
            gc = QColor(_tok("brand"))
            gc.setAlpha(46)
            pen = QPen(gc, 3.0)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box.adjusted(-1.5, -1.5, 1.5, 1.5),
                              radius + 2.0, radius + 2.0)
        # 底 + 图（裁圆角）
        path = QPainterPath()
        path.addRoundedRect(box, radius, radius)
        p.save()
        p.setClipPath(path)
        p.fillRect(box, QColor(_tok("bg-raise")))
        if self._pixmap is not None and not self._pixmap.isNull():
            pm = self._scaled_pixmap()
            if pm is not None:
                x = box.x() + (box.width() - pm.width()) / 2.0
                y = box.y() + (box.height() - pm.height()) / 2.0
                p.drawPixmap(int(round(x)), int(round(y)), pm)
        elif self._error:
            p.setPen(QColor(_tok("fg-muted")))
            f = p.font()
            f.setPointSize(12)
            p.setFont(f)
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, "✗")
        else:
            # 骨架 shimmer：brand-soft → transparent 横扫
            phase = self._strip._shimmer_phase
            x0 = box.x() - box.width() + phase * (box.width() * 2.0)
            hi = QColor(_tok("brand-soft"))
            hi.setAlpha(70)
            tr = QColor(hi)
            tr.setAlpha(0)
            grad = QLinearGradient(x0, 0.0, x0 + box.width(), 0.0)
            grad.setColorAt(0.0, tr)
            grad.setColorAt(0.5, hi)
            grad.setColorAt(1.0, tr)
            p.fillRect(box, grad)
        p.restore()
        # 边框：选中 2px brand；hover 1px line-hover；否则无
        if self._selected:
            pen = QPen(QColor(_tok("brand")), 2.0)
        elif self._hover:
            pen = QPen(QColor(_tok("line-hover")), 1.0)
        else:
            pen = QPen(QColor(0, 0, 0, 0), 1.0)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(box, radius, radius)
        p.end()


def _tok2(first: str, second: str) -> str:
    """取第一个存在的令牌，缺省回落第二个（深/浅令牌名不完全对称时用）。"""
    v = _tok(first, "")
    return v if v else _tok(second)


def _strip_qss() -> str:
    """W133 A：胶片条容器 QSS——与底部悬浮任务条同一套底板语言
    （浅灰半透明磨砂 + 细边框 + 圆角；亮色浅灰 / 暗色深灰）。
    """
    return """
QFrame#filmStrip {
    background: %s;
    border: 1px solid %s;
    border-radius: 16px;
}
QFrame#filmStrip QScrollBar:horizontal {
    height: 4px; margin: 0px 4px 0px 4px;
    background: transparent; border: none;
}
QFrame#filmStrip QScrollBar::handle:horizontal {
    min-width: 24px; border-radius: 2px;
    background: %s;
}
QFrame#filmStrip QScrollBar::add-line:horizontal,
QFrame#filmStrip QScrollBar::sub-line:horizontal {
    width: 0px; height: 0px; border: none; background: none;
}
QFrame#filmStrip QScrollBar::add-page:horizontal,
QFrame#filmStrip QScrollBar::sub-page:horizontal {
    background: transparent;
}
""" % (
        _rgba("bg-sunken", "#eceef3", 0.90),
        _rgba("line", "#2a3140", 0.95),
        _rgba("line-hover", "#aab2c0", 0.85),
    )


def _thumb_base_px(dpr: float = 1.0) -> int:
    """W133 C：缩略图生成源边长——最大档 140 × DPR × 1.5 上限，不低
    于历史值 280。缓存键仍是 ``sha1(path+mtime+size)``，**不含尺寸**。

    DPR 1 → 280（历史下界）；DPR 1.5 → 315；DPR 2 → 420。
    """
    try:
        d = max(1.0, float(dpr or 1.0))
    except (TypeError, ValueError):
        d = 1.0
    return max(280, int(round(140.0 * d * 1.5)))


class FilmStrip(QFrame):
    """同一目录的缩略图；点击 / ←→ 切换，发 ``fileSelected(str)``。

    W123-④：**占位优先 + 后台逐张生成**。
    W134（1.3.4）：三档尺寸 S88/M112/L140（默认 M，QSettings 记住）、
    contain 完整显示、选中/hover 浮起与柔影 + 0.5s 放大预览、骨架
    shimmer、当前项居中、两端翻页、>200 张序号跳转。
    红线：**缓存键 ``sha1(path+mtime+size)`` 不含尺寸**，切档只重绘
    不重新解码。
    """

    fileSelected = Signal(str)
    thumbProgress = Signal(int, int)        # 已生成数, 总数

    _SIZES = (("S", 88), ("M", 112), ("L", 140))
    _SIZE_DEFAULT = "M"
    _BASE_PX = 280                          # 基础位图长边（L140 的 2×）
    _CACHE_BYTES = 64 * 1024 * 1024         # 缩略图缓存上限（按字节成本 LRU）
    _JUMP_THRESHOLD = 200                   # 超过此数量出序号跳转
    _LABEL_PX = 112                         # 兼容旧属性（默认 M 的缩略图边长）
    _UI_SPACING = 6
    _SETTINGS_KEY = "viewer/thumbSize"

    def __init__(self, parent=None):
        super().__init__(parent)
        # W133 A：整条改成圆角磨砂底板（与悬浮任务条同语言），不再是一块
        # 生硬直角浅灰长方形；QSS 背景必须开 WA_StyledBackground 才会画。
        self.setObjectName("filmStrip")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(_strip_qss())
        self._files: list[str] = []
        self._index = -1
        self._labels: list[_ThumbCell] = []
        self._done: set[int] = set()         # 已出图的索引
        self._inflight: set[int] = set()     # 后台正在解码的索引
        self._pending: list[int] = []        # 待解码（按优先级排队）
        self._gen_box = [0]                  # 缩略图任务代际号（set_files / hide 时 +1）
        self._paused = False                 # 胶片条隐藏后暂停调度（打开看图关闭时止损）
        self._cache: "OrderedDict[str, tuple[QPixmap, int]]" = OrderedDict()
        self._cache_cost = 0
        self._shimmer_phase = 0.0
        self._size_key = self._read_size_key()
        self._THUMB_PX = dict(self._SIZES)[self._size_key]
        self._STEP_PX = self._THUMB_PX + 2 * _ThumbCell._PAD + self._UI_SPACING
        self._compact = False                 # W224：编辑态紧凑胶片条（44px/64 高）
        # 专用线程池：缩略图解码不与 GUI 线程抢，也不占全局池名额
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(4)
        self._signals = _ThumbSignals(self)
        self._signals.done.connect(self._on_thumb_ready)
        # 骨架 shimmer 动画（仅未解码格需要）
        self._shimmer_timer = QTimer(self)
        self._shimmer_timer.setInterval(50)
        self._shimmer_timer.timeout.connect(self._tick_shimmer)
        self._hover_preview = _HoverPreview()

        # ---- 顶部：>200 张时的序号跳转行（默认隐藏） ----
        self._top_row = QWidget()
        top_lay = QHBoxLayout(self._top_row)
        top_lay.setContentsMargins(14, 4, 14, 0)
        top_lay.setSpacing(6)
        self._count_label = QLabel("")
        self._count_label.setStyleSheet(
            "QLabel{color:%s; background:transparent; font-size:11px;}"
            % _tok("fg-muted"))
        self._count_spin = QSpinBox()
        self._count_spin.setFixedWidth(76)
        self._count_spin.setToolTip("输入序号跳转并打开该图")
        self._count_spin.valueChanged.connect(self._on_count_spin)
        top_lay.addWidget(self._count_label)
        top_lay.addWidget(self._count_spin)
        top_lay.addStretch(1)
        self._top_row.setVisible(False)

        # ---- 中部：翻页箭头 + 水平滚动缩略图行 ----
        scroll_row = QWidget()
        srow = QHBoxLayout(scroll_row)
        srow.setContentsMargins(6, 0, 6, 0)
        srow.setSpacing(2)
        self._page_prev = QPushButton("‹")
        self._page_prev.setObjectName("stripPage")
        self._page_prev.setFixedSize(22, 60)
        self._page_prev.setToolTip("上一屏")
        self._page_next = QPushButton("›")
        self._page_next.setObjectName("stripPage")
        self._page_next.setFixedSize(22, 60)
        self._page_next.setToolTip("下一屏")
        self._page_prev.clicked.connect(lambda: self._page(-1))
        self._page_next.clicked.connect(lambda: self._page(+1))
        for b in (self._page_prev, self._page_next):
            b.setStyleSheet(_strip_page_qss())
            b.setVisible(False)
        # W105③：缩略图行放进水平滚动区——最小宽度不再随缩略图数量/
        # 图片像素膨胀，顶层窗口尺寸不会被布局最小值撑出屏幕。
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        # W133 A：滚动条隐藏（保留滚动能力：滚轮/翻页钮/拖拽），不再露出
        # 一条生硬的长方形浅灰条；厚度靠 `_strip_qss` 兜底（若被强制显示）。
        self._scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        self._inner = QWidget()
        self._row = QHBoxLayout(self._inner)
        self._row.setContentsMargins(6, 2, 6, 2)
        self._row.setSpacing(self._UI_SPACING)
        self._row.addStretch(1)
        self._hint = QLabel("同一目录的图片会显示在这里")
        # W110①：说明文字随主题令牌（原 #888 字面量，浅色主题下几乎看不见）
        self._hint.setStyleSheet("color:%s;" % _tok("fg-2"))
        self._row.insertWidget(0, self._hint)
        self._scroll.setWidget(self._inner)
        # 滚动位置变了 → 可视区变了 → 重排优先级（当前项优先补进）+ 翻页钮
        self._scroll.horizontalScrollBar().valueChanged.connect(
            self._reprioritize)
        self._scroll.horizontalScrollBar().rangeChanged.connect(
            lambda *_: self._update_page_buttons())
        srow.addWidget(self._page_prev)
        srow.addWidget(self._scroll, 1)
        srow.addWidget(self._page_next)

        # ---- 底部：尺寸档位 S/M/L（照 DigiKam 滑块位，档位更贴合懒加载） ----
        # W186（看图细节优化 §3.2）：S/M/L 进 34 高浅灰槽，与顶栏分段同一套模板
        self._foot = QWidget()
        foot = QHBoxLayout(self._foot)
        foot.setContentsMargins(14, 0, 14, 6)
        foot.setSpacing(8)
        foot.addStretch(1)
        lbl = QLabel("缩略图")
        lbl.setObjectName("thumbSizeLbl")   # W186：样式进 _strip_page_qss，随主题刷新
        foot.addWidget(lbl)
        self._thumb_track = QFrame()
        self._thumb_track.setObjectName("thumbTrack")
        self._thumb_track.setFixedHeight(34)
        # W186：QSS 槽底须显式开启 WA_StyledBackground 才会绘制（同 floatDock）
        self._thumb_track.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        track_lay = QHBoxLayout(self._thumb_track)
        track_lay.setContentsMargins(3, 3, 3, 3)
        track_lay.setSpacing(0)
        self._size_btns: dict[str, QPushButton] = {}
        for key, _px in self._SIZES:
            b = QPushButton(key)
            b.setObjectName("thumbSizeBtn")
            b.setCheckable(True)
            b.setToolTip("缩略图尺寸 %dpx" % _px)
            b.clicked.connect(lambda _=False, k=key: self.set_size(k))
            track_lay.addWidget(b)
            self._size_btns[key] = b
        self._size_btns[self._size_key].setChecked(True)
        foot.addWidget(self._thumb_track)
        self._foot.setStyleSheet(_strip_page_qss())

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        # 底板自带的圆角/描边占 1px，内容再由各子行 margin 收进来
        lay.addWidget(self._top_row)
        lay.addWidget(scroll_row)
        lay.addWidget(self._foot)
        self._update_heights()

    # ---- 尺寸档位 ----

    @classmethod
    def _read_size_key(cls) -> str:
        try:
            from PySide6.QtCore import QSettings
            v = QSettings("NkartImageEditor", "NkartImageEditor").value(
                cls._SETTINGS_KEY, cls._SIZE_DEFAULT)
            v = str(v or cls._SIZE_DEFAULT).strip().upper()
            return v if v in dict(cls._SIZES) else cls._SIZE_DEFAULT
        except Exception:                       # noqa: BLE001
            return cls._SIZE_DEFAULT

    def _write_size_key(self) -> None:
        try:
            from PySide6.QtCore import QSettings
            QSettings("NkartImageEditor", "NkartImageEditor").setValue(
                self._SETTINGS_KEY, self._size_key)
        except Exception:                       # noqa: BLE001
            pass

    def set_size(self, key: str) -> None:
        """切换档位：**只重绘不重解码**（缓存键不含尺寸）。"""
        key = str(key or "").strip().upper()
        sizes = dict(self._SIZES)
        if key not in sizes:
            return
        self._size_key = key
        self._THUMB_PX = sizes[key]
        self._STEP_PX = self._disp_px() + 2 * _ThumbCell._PAD + self._UI_SPACING
        for cell in self._labels:
            if _sb_alive(cell):
                cell.set_size_px(self._disp_px())
        for k, b in self._size_btns.items():
            b.setChecked(k == key)
        self._update_heights()
        self._write_size_key()
        self._reprioritize()
        self._update_page_buttons()

    # ---- W224：编辑态紧凑胶片条（同一个实例，不重建） ----
    def _disp_px(self) -> int:
        """当前显示用缩略图边长：紧凑态 44，否则用户档位。"""
        return 44 if getattr(self, "_compact", False) else self._THUMB_PX

    def set_compact(self, on: bool) -> None:
        """编辑态切紧凑（44px 缩略图、隐藏 S/M/L 条与序号行）；返回看图还原。"""
        on = bool(on)
        if on == getattr(self, "_compact", False):
            return
        self._compact = on
        self._foot.setVisible(not on)
        if on:
            self._top_row.setVisible(False)
        px = self._disp_px()
        self._STEP_PX = px + 2 * _ThumbCell._PAD + self._UI_SPACING
        for cell in self._labels:
            if _sb_alive(cell):
                cell.set_size_px(px)
        self._update_heights()
        self._reprioritize()
        self._update_page_buttons()

    @property
    def size_key(self) -> str:
        return self._size_key

    def _update_heights(self) -> None:
        cell_px = self._disp_px() + 2 * _ThumbCell._PAD
        # W133 A：滚动条隐藏后不再预留 12px 滚动槽，整体高度收紧
        self._scroll.setFixedHeight(cell_px + 4)

    def _thumb_base_px(self) -> int:
        """当前屏幕 DPR 下缩略图生成源边长（W133 C：140×DPR×1.5，下界 280）。"""
        try:
            dpr = float(self.devicePixelRatioF())
        except Exception:                       # noqa: BLE001
            dpr = 1.0
        return _thumb_base_px(dpr)

    def wheelEvent(self, ev) -> None:             # noqa: N802
        """W133 A：滚动条隐藏后保留横向滚轮滚动（滚轮/触控板横滑）。"""
        bar = self._scroll.horizontalScrollBar()
        dy = ev.angleDelta().y() or ev.angleDelta().x()
        if not dy:
            dy = ev.pixelDelta().y() or ev.pixelDelta().x()
        if dy and bar.maximum() > bar.minimum():
            bar.setValue(bar.value() - dy)
            ev.accept()
            return
        super().wheelEvent(ev)

    def refresh_chrome(self) -> None:
        """主题切换时刷新尺寸条/页码钮/计数行样式（令牌值随主题变）。"""
        self.setStyleSheet(_strip_qss())
        qss = _strip_page_qss()
        self._foot.setStyleSheet(qss)
        for b in (self._page_prev, self._page_next):
            b.setStyleSheet(qss)
        self._count_label.setStyleSheet(
            "QLabel{color:%s; background:transparent; font-size:11px;}"
            % _tok("fg-muted"))

    # ---- 缩略图调度（后台生成） ----

    def _visible_range(self) -> tuple[int, int]:
        """当前胶片条可视区对应的文件索引区间（按滚动位置估算）。"""
        n = len(self._files)
        if n == 0:
            return (0, -1)
        bar = self._scroll.horizontalScrollBar()
        x = bar.value()
        w = max(1, self._scroll.viewport().width())
        lo = max(0, int(x // self._STEP_PX))
        hi = min(n - 1, int((x + w) // self._STEP_PX))
        return lo, hi

    def _reprioritize(self) -> None:
        """按「可视区 → 当前项邻居 → 其余」重排待解码队列并开跑。"""
        n = len(self._files)
        if not n:
            self._emit_progress()
            self._update_page_buttons()
            return
        lo, hi = self._visible_range()
        cur = self._index if 0 <= self._index < n else lo
        order: list[int] = []
        seen: set[int] = set()

        def push(i: int) -> None:
            if 0 <= i < n and i not in seen:
                seen.add(i)
                order.append(i)

        push(cur)                                   # 当前项最优先
        for i in range(lo, hi + 1):                 # 可视区
            push(i)
        for d in (1, 2, 3):                         # 当前项邻居 + 可视区左右 3 张预取
            push(cur - d)
            push(cur + d)
        for i in range(lo, hi + 1):
            push(i)
        for i in range(lo - 3, lo):
            push(i)
        for i in range(hi + 1, hi + 4):
            push(i)
        for i in range(n):                          # 其余
            push(i)
        self._pending = [i for i in order
                         if i not in self._done and i not in self._inflight]
        self._schedule()
        self._update_page_buttons()

    def _schedule(self) -> None:
        """把待解码的图补进线程池（只补到池容量，不一次塞满）。"""
        if self._paused:
            return
        cap = self._pool.maxThreadCount()
        while self._pending and len(self._inflight) < cap:
            i = self._pending.pop(0)
            if i in self._done or i >= len(self._files):
                continue
            path = self._files[i]
            cached = self._cache_get(self._cache_key(path))
            if cached is not None:                  # 命中缓存直接贴（不重解码）
                self._apply(i, cached)
                continue
            self._inflight.add(i)
            self._pool.start(_ThumbTask(i, path, self._signals,
                                        self._thumb_base_px(),
                                        self._gen_box, self._gen_box[0]))
        self._update_shimmer_timer()
        self._emit_progress()

    def _visible_pending(self) -> bool:
        """当前可视区是否还有未出图的格子（决定 shimmer 要不要转）。"""
        lo, hi = self._visible_range()
        for i in range(max(0, lo), min(len(self._files) - 1, hi) + 1):
            if i not in self._done:
                return True
        return False

    def _update_shimmer_timer(self) -> None:
        need = (not self._paused and self.isVisible()
                and self._visible_pending())
        if need:
            if not self._shimmer_timer.isActive():
                self._shimmer_timer.start()
        else:
            if self._shimmer_timer.isActive():
                self._shimmer_timer.stop()
                self._tick_shimmer(advance_only=False)

    def _tick_shimmer(self, advance_only: bool = True) -> None:
        # 1.3.4 性能修复：只重绘**可视区**里还没出图的格子。旧写法每 50ms
        # 把全部格子（目录可能有上千张）都 update() 一遍，离屏/真机都白烧
        # CPU，还让 UI 线程每次事件循环卡 ~50ms（回归：W122 空窗期 tick 7）。
        if self._paused or not self.isVisible():
            if self._shimmer_timer.isActive():
                self._shimmer_timer.stop()
            return
        lo, hi = self._visible_range()
        cells = [c for c in self._labels[max(0, lo):hi + 1]
                 if _sb_alive(c) and c._pixmap is None and not c._error]
        if not cells:
            if self._shimmer_timer.isActive():
                self._shimmer_timer.stop()
            return
        if advance_only:
            self._shimmer_phase = (self._shimmer_phase + 0.045) % 1.0
        for cell in cells:
            cell.update()
        if not advance_only:
            self._shimmer_phase = 0.0

    def _on_thumb_ready(self, index: int, path: str, img) -> None:
        """后台解码完成（GUI 线程）→ 回填标签。"""
        if self._paused:
            return
        self._inflight.discard(index)
        # 过期任务（列表已重置 / 文件已换）直接丢弃
        if index >= len(self._files) or self._files[index] != path:
            self._schedule()
            return
        if img is None:
            self._apply_error(index)
        else:
            pm = QPixmap.fromImage(img)
            self._cache_put(self._cache_key(path), pm)
            self._apply(index, pm)
        self._schedule()

    def _apply(self, index: int, pm: QPixmap) -> None:
        if index >= len(self._labels):
            return
        cell = self._labels[index]
        if not _sb_alive(cell):
            return
        cell.set_pixmap(pm)
        self._done.add(index)

    def _apply_error(self, index: int) -> None:
        if index >= len(self._labels):
            return
        cell = self._labels[index]
        if not _sb_alive(cell):
            return
        cell.set_error()
        self._done.add(index)

    # ---- 缩略图缓存（按字节成本 LRU；键 sha1(path+mtime+size)，不含尺寸） ----

    @staticmethod
    def _cache_key(path: str) -> str:
        import hashlib
        try:
            st = os.stat(path)
            raw = "%s|%d|%d" % (os.path.abspath(path), st.st_mtime_ns,
                                st.st_size)
        except OSError:
            raw = os.path.abspath(path)
        return hashlib.sha1(raw.encode("utf-8", "surrogatepass")).hexdigest()

    def _cache_get(self, key: str) -> Optional[QPixmap]:
        item = self._cache.get(key)
        if item is None:
            return None
        self._cache.move_to_end(key)
        return item[0]

    def _cache_put(self, key: str, pm: QPixmap) -> None:
        cost = max(1, pm.width() * pm.height() * 4)
        if key in self._cache:
            self._cache_cost -= self._cache[key][1]
            del self._cache[key]
        self._cache[key] = (pm, cost)
        self._cache_cost += cost
        while self._cache_cost > self._CACHE_BYTES and len(self._cache) > 1:
            _, (_pm, c) = self._cache.popitem(last=False)
            self._cache_cost -= c

    def _emit_progress(self) -> None:
        self.thumbProgress.emit(len(self._done), len(self._files))

    # ---- 当前项 / 翻页 / 序号跳转 ----

    def _pick(self, i: int):
        if 0 <= i < len(self._files):
            self._highlight(i)
            self.fileSelected.emit(self._files[i])

    def _highlight(self, i: int):
        self._index = i
        for cell in self._labels:
            if _sb_alive(cell):
                cell.set_selected(int(getattr(cell, "_index", -1)) == i)
        if 0 <= i < len(self._labels) and _sb_alive(self._labels[i]):
            self._center_on(i)
        if self._top_row.isVisible() or len(self._files) > self._JUMP_THRESHOLD:
            self._count_spin.blockSignals(True)
            self._count_spin.setValue(i + 1)
            self._count_spin.blockSignals(False)

    def _center_on(self, i: int) -> None:
        """当前项滚入可视区并居中（照 1.3.4 B5）。

        W195/W206：列表刚重建时布局尚未算完、滚动条 maximum 还是 0，立即
        setValue 会把滚动位置打回 0（首屏）。这里先算一次，再单次事件循环
        后再算一次——第二次布局已完成，选中项一定居中。
        """
        self._center_pending = i
        self._apply_center(i)
        QTimer.singleShot(0, self._apply_center_pending)

    def _apply_center_pending(self) -> None:
        self._apply_center(getattr(self, "_center_pending", -1))

    def _apply_center(self, i: int) -> None:
        try:
            if not (0 <= i < len(self._labels)):
                return
            cell = self._labels[i]
            if not _sb_alive(cell):
                return
            lay = self._inner.layout()
            if lay is not None:
                lay.activate()
            bar = self._scroll.horizontalScrollBar()
            if bar.maximum() <= bar.minimum():
                return                      # 还没排完（或整条放得下，无需滚动）
            x = cell.x() + cell.width() // 2 - self._scroll.viewport().width() // 2
            bar.setValue(max(bar.minimum(), min(bar.maximum(), x)))
        except Exception:                       # noqa: BLE001
            pass

    def _update_page_buttons(self) -> None:
        bar = self._scroll.horizontalScrollBar()
        need = bar.maximum() > bar.minimum()
        for b in (self._page_prev, self._page_next):
            b.setVisible(need)
        if need:
            self._page_prev.setEnabled(bar.value() > bar.minimum())
            self._page_next.setEnabled(bar.value() < bar.maximum())

    def _page(self, delta: int) -> None:
        bar = self._scroll.horizontalScrollBar()
        step = max(1, self._scroll.viewport().width() - self._STEP_PX)
        bar.setValue(bar.value() + delta * step)
        self._update_page_buttons()

    def _on_count_spin(self, value: int) -> None:
        i = int(value) - 1
        if 0 <= i < len(self._files):
            self._pick(i)

    def _update_count_row(self) -> None:
        n = len(self._files)
        show = n > self._JUMP_THRESHOLD
        self._count_label.setText("本目录 %d 张 · 输入序号跳转" % n)
        if show:
            self._count_spin.blockSignals(True)
            self._count_spin.setRange(1, n)
            self._count_spin.setValue(max(1, self._index + 1))
            self._count_spin.blockSignals(False)
        self._top_row.setVisible(show and not getattr(self, "_compact", False))

    # ---- hover 放大预览浮层 ----

    def _show_preview_for(self, cell: "_ThumbCell") -> None:
        if not _sb_alive(cell) or cell._pixmap is None:
            return
        pv = self._hover_preview
        pv.set_thumb(cell._pixmap, self._disp_px() * 2)
        try:
            g = cell.mapToGlobal(QPoint(
                cell.width() // 2 - pv.width() // 2,
                -pv.height() + 2))
            pv.move(g)
        except Exception:                       # noqa: BLE001
            pass
        pv.show()
        pv.raise_()

    def _hide_preview(self) -> None:
        try:
            self._hover_preview.hide()
        except Exception:                       # noqa: BLE001
            pass

    def hideEvent(self, ev) -> None:                   # noqa: N802
        self._pause_thumbs()
        super().hideEvent(ev)

    def showEvent(self, ev) -> None:                   # noqa: N802
        super().showEvent(ev)
        self._paused = False
        if self._files:
            self._reprioritize()

    def _pause_thumbs(self) -> None:
        """胶片条隐藏（关看图窗/切模式/切文件）→ 停 shimmer、丢排队、
        作废在飞任务（代际号 +1），防止关闭后后台还在解码整目录。"""
        self._hide_preview()
        if self._shimmer_timer.isActive():
            self._shimmer_timer.stop()
        self._paused = True
        self._gen_box[0] += 1
        self._pool.clear()
        self._pending.clear()
        self._inflight.clear()

    # ---- 列表 / 主题 ----

    def set_directory(self, path: str, *, exts=None) -> int:
        """收集同目录图片，返回数量。"""
        exts = exts or IMAGE_EXTS
        folder = os.path.dirname(os.path.abspath(path))
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            names = []
        files = [os.path.join(folder, n) for n in names
                 if os.path.splitext(n)[1].lower() in exts]
        # W195/W206：同一目录再次打开（点缩略图/键盘翻页/编辑切回看图）不重建
        # 缩略图格子，只同步选中项与居中——重建会让布局未完成时滚动条被打回 0。
        if files and self._same_files(files):
            self.select(path)
            return len(files)
        self.set_files(files, select=path)
        return len(files)

    def _same_files(self, files: list[str]) -> bool:
        if len(files) != len(self._files):
            return False
        try:
            return all(os.path.abspath(a) == os.path.abspath(b)
                       for a, b in zip(files, self._files))
        except Exception:                       # noqa: BLE001
            return False

    def set_files(self, files: list[str], *, select: Optional[str] = None):
        # W195/W206：列表没变（同目录重开）走轻量分支，保留现有格子与滚动位置
        if files and self._same_files(list(files)):
            if select:
                self.select(select)
            elif self._files:
                self._highlight(0)
            return
        self._files = list(files)
        # 丢掉上一轮**还没开始**的任务；已在跑的靠代际号 + 路径校验丢弃结果
        self._pool.clear()
        self._gen_box[0] += 1
        self._paused = False
        self._done.clear()
        self._inflight.clear()
        self._pending.clear()
        self._hide_preview()
        # W121 B4：只回收**缩略图格**，保留常驻 _hint 与尾部 stretch。
        # 旧循环 `takeAt(0)` 会把排在最前的 _hint 一并 deleteLater——第一次
        # 调用后 _hint 的 C++ 对象随事件循环销毁，第二张图再碰它就抛
        # `libshiboken: Internal C++ object (QLabel) already deleted`。
        i = 0
        while i < self._row.count():
            item = self._row.itemAt(i)
            w = item.widget() if item is not None else None
            if w is None or w is self._hint:
                i += 1
                continue
            self._row.takeAt(i)
            w.deleteLater()
        self._labels = []
        if _sb_alive(self._hint):
            self._hint.setVisible(not self._files)
        for i, f in enumerate(self._files):
            cell = _ThumbCell(self, i, f, self._disp_px())
            self._row.insertWidget(self._row.count() - 1, cell)
            self._labels.append(cell)
        self._update_count_row()
        if select:
            self.select(select)
        elif self._files:
            self._highlight(0)
        else:
            self._index = -1
            self._update_page_buttons()
        self._reprioritize()

    def refresh_theme(self) -> None:
        """W110①：主题切换后刷新提示色与缩略图选中边框色（令牌值随主题变）。"""
        self._hint.setStyleSheet("color:%s;" % _tok("fg-2"))
        self.refresh_chrome()
        for cell in self._labels:
            if _sb_alive(cell):
                cell.update()
        self._hide_preview()

    def select(self, path: str):
        try:
            i = self._files.index(os.path.abspath(path))
        except ValueError:
            i = -1
        if i >= 0:
            self._highlight(i)

    def sync_current(self, path: str) -> None:
        """W195/W206：外部已切换当前图时只同步高亮/居中（不重建、不重置滚动）。"""
        if not path:
            return
        self.select(path)

    @property
    def current_index(self) -> int:
        return self._index

    def step(self, delta: int) -> Optional[str]:
        """←/→ 切换，返回新路径（没有则 None）。"""
        if not self._files:
            return None
        i = self._index if self._index >= 0 else 0
        i = (i + delta) % len(self._files)
        self._highlight(i)
        return self._files[i]

    def closeEvent(self, ev) -> None:                  # noqa: N802
        try:
            self._hover_preview.close()
        except Exception:                       # noqa: BLE001
            pass
        super().closeEvent(ev)


def _strip_page_qss() -> str:
    """胶片条翻页钮 + 尺寸档位槽（W186 统一分段模板：浅灰槽底 + 实心 brand
    白字 + 去描边；随主题令牌刷新）。"""
    return """
QPushButton#stripPage {
    background: transparent; border: 1px solid transparent;
    border-radius: 8px; color: %s; font-size: 16px; padding: 0;
    min-width: 22px; max-width: 22px; min-height: 60px; max-height: 60px;
}
QPushButton#stripPage:hover { background: %s; color: %s; }
QPushButton#stripPage:disabled { color: %s; }
QFrame#thumbTrack { background: %s; border: none; border-radius: 9px; }
QLabel#thumbSizeLbl { color: %s; background: transparent; font-size: 12px; }
QPushButton#thumbSizeBtn {
    background: transparent; border: none; border-radius: 6px;
    color: %s; font-size: 13px; font-weight: 400; padding: 0;
    min-width: 34px; max-width: 34px; min-height: 28px; max-height: 28px;
}
QPushButton#thumbSizeBtn:hover { background: %s; color: %s; }
QPushButton#thumbSizeBtn:checked { background: %s; color: #ffffff; font-weight: 700; }
QPushButton#thumbSizeBtn:checked:hover { background: %s; }
QPushButton#thumbSizeBtn:checked:pressed { background: %s; }
""" % (
        _tok("fg-2"), _tok("bg-input-hover"), _tok("fg"),
        _tok("fg-disabled"),
        _tok("bg-sunken"), _tok("fg-2"), _tok("fg-muted"),
        _tok("bg-input-hover"), _tok("fg"),
        _tok("brand"), _tok("brand-hover"), _tok("brand-pressed"),
    )

# ==========================================================================
# 查看器
# ==========================================================================

# ==========================================================================
# W77 批1：浮动控制层样式 + 缩放滑块映射
# ==========================================================================
def _sb_alive(w) -> bool:
    """W121 B4：shiboken 对象存活检查——C++ 侧已 delete 的控件（如被
    deleteLater 的 QLabel）访问会抛 `libshiboken: Internal C++ object ...
    already deleted` 崩溃，先查再用。查不到 shiboken 时保守放行。"""
    if w is None:
        return False
    try:
        from shiboken6 import isValid
        return bool(isValid(w))
    except Exception:                       # noqa: BLE001
        return True


def _tok(name: str, default: str = "#000000") -> str:
    """当前主题令牌值（W110①：widget 级 QSS 按主题取色，不再写字面量）。

    design.theme_manager.modules() 按 current() 返回深/浅 tokens 模块；
    取不到时回落 default（调用处选的令牌名在两套 tokens 里都存在）。
    """
    try:
        from design import theme_manager
        return str(theme_manager.modules().COLORS.get(name, default))
    except Exception:  # noqa: BLE001 — 设计系统缺席时控件仍要能起来
        return default


def _rgba(token: str, default: str, alpha: float) -> str:
    """主题令牌色 + 透明度 → QSS rgba()（W134 ④ 磨砂半透明任务条）。"""
    c = QColor(_tok(token, default))
    return "rgba(%d,%d,%d,%d)" % (c.red(), c.green(), c.blue(),
                                  int(round(255 * max(0.0, min(1.0, alpha)))))


def _is_light() -> bool:
    """当前是否浅色主题（W157：悬浮条 hover 分浅/深两套取色）。"""
    try:
        from design import theme_manager as _tm
        return _tm.current() == _tm.LIGHT
    except Exception:                         # noqa: BLE001
        return True


def _float_button_icon(kind: str, size: int = 14, color: str | None = None) -> QIcon:
    """W250①：悬浮条「批量 / 编辑」两钮的内联矢量图标（QPainter 线稿，18 网格）。

    与编辑页 ``_stroke_icon`` 同风格（圆头 1.6px 线稿、透明底），颜色按主题
    令牌：批量=@brand-ink（浅）/@brand-soft（深），编辑=白；禁用态 @fg-muted。
    不引新依赖（PyInstaller 无需打包资源文件）。
    """
    if color is None:
        color = _tok("brand-ink") if _is_light() else _tok("brand-soft")
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        k = size / 18.0
        pen = QPen(QColor(color), max(1.0, 1.6 * k))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        def ln(x1, y1, x2, y2):
            p.drawLine(QPointF(x1 * k, y1 * k), QPointF(x2 * k, y2 * k))

        if kind == "batch":
            # 网格/叠框（mock ⧉）：两枚错位圆角方框
            p.drawRoundedRect(QRectF(2.0 * k, 4.8 * k, 9.6 * k, 9.6 * k),
                              1.6 * k, 1.6 * k)
            p.drawRoundedRect(QRectF(6.4 * k, 2.4 * k, 9.6 * k, 9.6 * k),
                              1.6 * k, 1.6 * k)
        elif kind == "edit":
            # 笔（mock ✎）
            ln(11.6, 4.0, 14.0, 6.4)
            ln(11.6, 4.0, 4.2, 11.4)
            ln(14.0, 6.4, 6.6, 13.8)
            ln(4.2, 11.4, 3.0, 15.0)
            ln(3.0, 15.0, 6.6, 13.8)
    finally:
        p.end()
    return QIcon(pm)


def _bar_qss(radius: int = 16) -> str:
    """W134 ④：底部**一条**居中悬浮任务条 QSS（主题令牌）。

    W142 ①（用户 12:42「两侧改为圆形」）：条体圆角改**胶囊**——radius=条高/2
    （一行 46px → 23px；窄屏两行更高 → 更大），由 _ViewerFloatDock
    .apply_style() 按实际高度传入；默认 16 仅作首帧兜底。

    W157（design\\悬浮条整改稿-2026-12-21 六条反馈 + #W143 全局交互态规范）：
    ① 条体统一 @bg-card + @line 发丝边 + 柔影（原 bg-sunken 半透明白边）；
    ② 钮默认透明（原 ctlChip/toolBtn 白方块底），高 32 / padding 0 12 /
       radius 8 / 字 13 —— 治「固定高30+padding5」截字；
    ③ hover/press 全覆盖：浅 hover=@brand-soft 底、深 hover=@bg-input-hover
       底（字色浅 @brand-ink / 深 @brand-soft，按 #W143 §5 Top1 P0——mock 表
       里的 @brand 字改 @brand-ink），press=@bg-sel 两主题同；
    ④ 滑杆补 ::add-page（缺了就是白底面板元凶），handle 16×16 去白描边；
    ⑤ 箭头/步进/图标钮品牌色（浅 @brand-ink / 深 @brand-soft）。
    """
    light = _is_light()
    hov_bg = _tok("brand-soft") if light else _tok("bg-input-hover")
    hov_fg = _tok("brand-ink") if light else _tok("brand-soft")
    arrow_fg = _tok("brand-ink") if light else _tok("brand-soft")
    outline_fg = _tok("brand-ink") if light else _tok("brand-soft")
    return """
QWidget#floatDock {
    background: %s;
    border: 1px solid %s;
    border-radius: %dpx;
}
QWidget#floatDock QPushButton, QWidget#floatDock QToolButton {
    background: transparent;
    border: none;
    /* W259 P1-1（样式基线 §2）：条内文字钮统一 30 高 / r6 / padding 0 10 / fs12 */
    border-radius: 6px;
    min-height: 30px;
    padding: 0 10px;
    color: %s;
    font-size: 12px;
}
QWidget#floatDock QPushButton:hover, QWidget#floatDock QToolButton:hover {
    background: %s;
    color: %s;
}
QWidget#floatDock QPushButton:pressed, QWidget#floatDock QToolButton:pressed {
    background: %s;
    color: %s;
}
QWidget#floatDock QPushButton#ctlArrow, QWidget#floatDock QPushButton#ctlStep {
    padding: 0;
    min-width: 30px;
    font-size: 16px;
    color: %s;
}
QWidget#floatDock QPushButton#ctlIcon {
    padding: 0;
    min-width: 30px;
    font-size: 20px;
    color: %s;
}
QWidget#floatDock QSlider#sldZoom {
    background: transparent;
    border: none;
    min-height: 20px;
    max-height: 20px;
}
QWidget#floatDock QSlider#sldZoom::groove:horizontal {
    height: 4px;
    background: %s;
    border-radius: 2px;
}
QWidget#floatDock QSlider#sldZoom::sub-page:horizontal {
    background: %s; /* W110①：随主题品牌色（原字面量 #4553d6 只对浅色） */
    border-radius: 2px;
}
QWidget#floatDock QSlider#sldZoom::add-page:horizontal {
    background: %s; /* W157 ③：缺了 add-page 就是「滑杆白底面板」的元凶 */
    border-radius: 2px;
}
QWidget#floatDock QSlider#sldZoom::handle:horizontal {
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
    background: %s;
    border: none;
}
/* W130 ②：QToolButton 自带的下拉三角（menu-indicator）在圆角+padding
   下会被画到胶囊圆角外（转格式按钮的 ▾ 重复且越界）。按钮文本已自带
   "▾"（或 "⋯"），这里把样式层的 indicator 收掉。 */
QWidget#floatDock QToolButton#toolBtn::menu-indicator {
    image: none;
    width: 0px;
    height: 0px;
    subcontrol-position: top right;
    subcontrol-origin: padding;
}
/* W238/W241：悬浮条右端批量（描边次级）/ 编辑（实心主 CTA） */
QWidget#floatDock QFrame#toolSep {
    background: %s;
    border: none;
}
QWidget#floatDock QPushButton#floatBatch {
    background: transparent;
    border: 1px solid %s;
    color: %s;
    /* W254：用户实拍「批量/编辑还是大了点、显示不完整」——内容高 32→28
       （+1px 边框 = 实高 30），横向 padding 12→10，字 13→12，14px 图标保留 */
    min-height: 28px;
    max-height: 28px;
    padding: 0 10px;
    font-size: 12px;
    font-weight: 500;
}
QWidget#floatDock QPushButton#floatBatch:hover {
    background: %s;
    border: 1px solid %s;
    color: %s;
}
QWidget#floatDock QPushButton#floatBatch:pressed {
    background: %s;
    color: %s;
}
QWidget#floatDock QPushButton#floatEdit {
    background: %s;
    border: 1px solid %s;
    color: #ffffff;
    /* W254：同 #floatBatch（内容高 28、实高 30、padding 0 10、字 12） */
    min-height: 28px;
    max-height: 28px;
    padding: 0 10px;
    font-size: 12px;
    font-weight: 600;
}
QWidget#floatDock QPushButton#floatEdit:hover {
    background: %s;
    border: 1px solid %s;
    color: #ffffff;
}
QWidget#floatDock QPushButton#floatEdit:pressed {
    background: %s;
    border: 1px solid %s;
    color: #ffffff;
}
QWidget#floatDock QPushButton#floatBatch:disabled,
QWidget#floatDock QPushButton#floatEdit:disabled {
    background: transparent;
    border: 1px solid %s;
    color: %s;
}
""" % (
        # W157 ⑤：条体统一 @bg-card（柔影由 _dock_shadow 兄弟遮影给）
        _tok("bg-card"), _rgba("line", "#2a3140", 0.95),
        int(radius),
        _tok("fg"), hov_bg, hov_fg,
        _tok("bg-sel"), hov_fg,
        arrow_fg, arrow_fg,
        _tok("line-input"), _tok("brand"), _tok("line-input"), _tok("brand"),
        _tok("line"),
        _tok("brand"), outline_fg,
        hov_bg, _tok("brand"), hov_fg,
        _tok("bg-sel"), hov_fg,
        _tok("brand"), _tok("brand"),
        _tok("brand-hover"), _tok("brand-hover"),
        _tok("brand-pressed"), _tok("brand-pressed"),
        _tok("line-input"), _tok("fg-muted"),
    )


class _NavButton(QPushButton):
    """W134 ④：翻页箭头——圆形磨砂半透明 / 条内扁平两种形态。

    用户 15:27 反馈旧箭头「样式丑、观感不统一」（细线方框里的 `>` 与
    大灰圆底白 `>`）。统一为 **主题色 chevron 图标（QPainterPath 绘制，
    不用文字字符）**：圆形版约 42px、细描边、半透明圆底、hover 加深上浮、
    禁用降透明度；条内版同款 chevron 去圆底。左右对称，看图/编辑同源。
    """

    def __init__(self, direction: str = "right", *, circle: bool = True,
                 size: int = 42, parent=None):
        super().__init__("", parent)
        self._dir = "left" if direction == "left" else "right"
        self._circle = bool(circle)
        self._hover = False
        self._size = int(size)
        self.setObjectName("edgeNav" if circle else "ctlArrow")
        self.setFixedSize(self._size, self._size)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFlat(True)
        # W132 rev3①（用户 18:42）：全局 QPushButton 的 min-height:30px 会压
        # 过 setFixedSize → 42 宽×30 高被画成**压扁的椭圆**。widget 级 QSS
        # 显式锁死宽高（样式表 min/max 优先于 setFixedSize），并让 sizeHint
        # 也返回正方形，布局怎么摆都是正圆。
        self.setStyleSheet(
            "QPushButton{background:transparent; border:none; padding:0px;"
            " min-width:%dpx; max-width:%dpx;"
            " min-height:%dpx; max-height:%dpx;}"
            % (self._size, self._size, self._size, self._size))

    def sizeHint(self) -> QSize:             # noqa: N802
        return QSize(self._size, self._size)

    def minimumSizeHint(self) -> QSize:      # noqa: N802
        return QSize(self._size, self._size)

    def enterEvent(self, e):                 # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):                 # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, e):                 # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if not self.isEnabled():
            p.setOpacity(0.4)
        r = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        if self._circle:
            # W132 rev3①（用户 18:42）：底色改**浅灰**（bg-sunken；暗色主题
            # 自动成深灰），且按短边取正方形画圆——即便被布局挤扁也仍是正圆。
            side = min(r.width(), r.height())
            r = QRectF(r.center().x() - side / 2.0,
                       r.center().y() - side / 2.0, side, side)
            bg = QColor(_tok("bg-sunken", "#eceef3"))
            if self._hover:                   # 亮色略加深 / 暗色略提亮
                tint = QColor(_tok("fg", "#242a35"))
                t = 0.08 if bg.lightness() > 128 else 0.12
                bg = QColor(round(bg.red() * (1 - t) + tint.red() * t),
                            round(bg.green() * (1 - t) + tint.green() * t),
                            round(bg.blue() * (1 - t) + tint.blue() * t))
            bg.setAlpha(244 if self._hover else 224)
            p.setPen(QPen(QColor(_tok("line", "#2a3140")), 1))
            p.setBrush(bg)
            p.drawEllipse(r)
        elif self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            # W157 ③：条内箭头 hover 底按主题分——浅 @brand-soft / 深 @bg-input-hover
            _hov = _tok("brand-soft", "#eef0fd") if _is_light() \
                else _tok("bg-input-hover", "#232a38")
            p.setBrush(QColor(_hov))
            p.drawRoundedRect(r, 8, 8)
        # W143 §5 Top1 P0：brand 图标/文字统一 @brand-ink（浅）/ @brand-soft（深），
        # 不再直接用实心 @brand（@brand 只留作实心 CTA 底）。
        _chev = _tok("brand-ink", "#4a9eff") if _is_light() \
            else _tok("brand-soft", "#4a9eff")
        pen = QPen(QColor(_chev), 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        cx = self.width() / 2.0
        cy = self.height() / 2.0 + (-1.0 if self._hover else 0.0)
        w, h = (9.0, 14.0) if self._circle else (7.0, 11.0)
        if self._dir == "left":
            pts = [(cx + w / 2 - 1.0, cy - h / 2),
                   (cx - w / 2 - 1.0, cy),
                   (cx + w / 2 - 1.0, cy + h / 2)]
        else:
            pts = [(cx - w / 2 + 1.0, cy - h / 2),
                   (cx + w / 2 + 1.0, cy),
                   (cx - w / 2 + 1.0, cy + h / 2)]
        path = QPainterPath()
        path.moveTo(*pts[0])
        path.lineTo(*pts[1])
        path.lineTo(*pts[2])
        p.drawPath(path)
        p.end()


def _viewer_hint_qss() -> str:
    """W89 非模态提示条 QSS（W110①：rgba(0,0,0,.78)+白字 → 主题令牌）。"""
    return ("QLabel#viewerHint{background:%s; color:%s; border:1px solid %s;"
            " padding:6px 14px; border-radius:6px; font-size:13px;}"
            % (_tok("bg-overlay"), _tok("fg"), _tok("line-input")))


def _scale_to_slider(scale: float) -> int:
    """ImageCanvas.scale（0.02–32，对数）→ 滑块值（0–1000）。"""
    s = min(max(scale, 0.02), 32.0)
    return int(round(math.log(s / 0.02) / math.log(32.0 / 0.02) * 1000.0))


def _slider_to_scale(value: int) -> float:
    """滑块值（0–1000）→ ImageCanvas.scale（0.02–32，对数）。"""
    v = min(max(int(value), 0), 1000)
    return 0.02 * (32.0 / 0.02) ** (v / 1000.0)


class _ViewerFloatDock(QWidget):
    """W134 ④：底部**一条**居中悬浮任务条（磨砂半透明，浮在画面上）。

    用户 15:28：「把现有左缩放组、右操作组（转格式/压缩/打印/图片信息/…）
    和被移出的按钮整合成**一条**底部居中悬浮任务条（磨砂半透明、浮在画
    面上）」——取代 W130 的「左右两组齐平」。

    - 宽够（stage 宽 >= 两组宽和 + 间距 + 边距）：缩放组 ▸ 操作组 一行；
    - 窄了自动折成两行（仍是同一条圆角底板，不撑宽顶层最小宽）。
    """

    def __init__(self, ctl: QWidget, tool: QWidget, parent=None):
        super().__init__(parent)
        self.setObjectName("floatDock")
        # W132 rev3③（用户 18:42）：纯 QWidget 子类默认不画 QSS 的 background，
        # 必须开 WA_StyledBackground，整条浅灰圆角底板才会画出来。
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._ctl = ctl
        self._tool = tool
        self._grid = QGridLayout(self)
        # 四周均匀内边距（ctl_bar/tool_bar 自身 margin 清零，见 ImageViewer）
        # W142 ③：端帽 10→16（8 倍数，右缘「批量处理…」不再贴边）；
        # 按钮间距 6→8（@sp-4，8 倍数令牌）。
        self._grid.setContentsMargins(16, 8, 16, 8)
        self._grid.setSpacing(8)
        self._grid.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._one_row = None
        self._radius = None
        self._relayout(False)

    def minimumSizeHint(self) -> QSize:      # noqa: N802
        s = super().minimumSizeHint()
        return QSize(0, s.height())

    def apply_style(self, force: bool = False) -> None:
        """W142 ①：按当前条高重建局部 QSS——条体圆角=条高/2（两端全圆）。

        高度随一行/两行切换变化，place() 每次重算；主题切换传 force=True
        （圆角没变但令牌换了也要重挂）。
        """
        r = max(12, self.height() // 2)
        if not force and self._radius == r:
            return
        self._radius = r
        self.setStyleSheet(_bar_qss(r))

    def _need_one_row(self) -> int:
        m = self._grid.contentsMargins()
        return (self._ctl.sizeHint().width() + self._tool.sizeHint().width()
                + self._grid.horizontalSpacing() + m.left() + m.right())

    def _relayout(self, one_row: bool) -> None:
        if self._one_row == one_row:
            return
        self._one_row = one_row
        g = self._grid
        g.removeWidget(self._ctl)
        g.removeWidget(self._tool)
        if one_row:
            g.addWidget(self._ctl, 0, 0, Qt.AlignmentFlag.AlignVCenter)
            g.addWidget(self._tool, 0, 1, Qt.AlignmentFlag.AlignVCenter)
        else:
            g.addWidget(self._ctl, 0, 0, Qt.AlignmentFlag.AlignHCenter)
            g.addWidget(self._tool, 1, 0, Qt.AlignmentFlag.AlignHCenter)
        g.invalidate()

    def place(self, stage_w: int, stage_h: int) -> None:
        """按可用舞台尺寸重排并摆到「水平居中、距底 24px」。"""
        self._relayout(stage_w >= self._need_one_row() + 24)
        self.adjustSize()
        self.apply_style()
        w, h = self.width(), self.height()
        # W132 rev3③ 要求距底 16-24px；W142 ⑥ 取上限 24：深浅两主题
        # _SHADOW.lg（blur30/offset8、blur28/offset10）竖向外扩最大 ≈24px，
        # 原 20px 会把柔影尾巴在舞台底缘裁出一条硬线。
        self.move(max(0, (stage_w - w) // 2), max(0, stage_h - h - 24))


class _OpenThread(QThread):
    """1.3.3-④：后台打开图片——Pillow 解码 + 元信息 + 首帧 QImage/直方图。

    借鉴 qView 的单飞行教训（见 review/1.3.3-代码借鉴调研.md §2）：只做
    「新请求覆盖旧请求」会吞掉快速切图的结果，所以每个请求带代际号 ``gen``，
    GUI 线程只接受 ``gen == 当前代际`` 的结果，过期请求返回即丢弃。
    线程体只碰 Pillow / numpy，不碰任何 QWidget（``QPixmap`` 更不能碰）。
    """

    loaded = Signal(int, str, object, dict, object, object)
    failed = Signal(int, str, str)

    def __init__(self, gen: int, path: str, parent=None):
        super().__init__(parent)
        self._gen = gen
        self._path = path
        self._cancel = threading.Event()

    def request_cancel(self) -> None:
        self._cancel.set()

    def _stale(self) -> bool:
        return self._cancel.is_set()

    def run(self) -> None:                     # pragma: no cover - 线程体
        try:
            if self._stale():
                return
            frames = load_frames(self._path)
            if self._stale():
                return
            info = image_info(self._path)
            q0 = None
            hist0 = None
            if frames:
                try:
                    q0 = to_qimage(frames[0])
                except Exception:             # noqa: BLE001 — 首帧转换失败退回 UI 线程
                    q0 = None
                try:
                    import numpy as np
                    hist0 = histogram(np.asarray(frames[0]))
                except Exception:             # noqa: BLE001 — 直方图失败不挡打开
                    hist0 = None
            if self._stale():
                return
            self.loaded.emit(self._gen, self._path, frames, info, q0, hist0)
        except Exception as e:                # noqa: BLE001
            if not self._stale():
                self.failed.emit(self._gen, self._path,
                                 f"{type(e).__name__}: {e}")


def _ocr_extract(path: str) -> str:
    """W159 提取文字：RapidOCR 识别图片文字（延迟 import，引擎进程内复用）。

    实测（2026-12-22，RapidOCR 标准模型）：冷启动首张约 7.3s（含模型加载），
    后续 2.3~6.5s/张，均 <8s/张 门槛。测试用替换本函数的方式注入假识别结果。
    """
    from rapidocr_onnxruntime import RapidOCR
    engine = getattr(_ocr_extract, "_engine", None)
    if engine is None:
        engine = RapidOCR()
        _ocr_extract._engine = engine
    result, _elapse = engine(path)
    lines = []
    for item in (result or []):
        # RapidOCR 返回 [[box, text, score], ...]；text 在 index 1
        if isinstance(item, (list, tuple)) and len(item) >= 2 and item[1]:
            lines.append(str(item[1]))
    return "\n".join(lines)


def _ocr_detect(path: str) -> list:
    """W215 主图体检慢档：复用同一个 RapidOCR 单例，返回 [(box, text, score), ...]。

    与 _ocr_extract 同引擎（_ocr_extract._engine），不重复加载模型。
    """
    from rapidocr_onnxruntime import RapidOCR
    engine = getattr(_ocr_extract, "_engine", None)
    if engine is None:
        engine = RapidOCR()
        _ocr_extract._engine = engine
    result, _elapse = engine(path)
    out = []
    for item in (result or []):
        if isinstance(item, (list, tuple)) and len(item) >= 3:
            out.append((item[0], str(item[1] or ""), float(item[2] or 0.0)))
    return out


class _OcrSignals(QObject):
    done = Signal(str)
    failed = Signal(str)


class _OcrTask(QRunnable):
    """W159：OCR 走 QThreadPool（与缩略图同路），不阻塞 UI、退出时线程池收尾。"""

    def __init__(self, path: str):
        super().__init__()
        self.path = path
        self.sig = _OcrSignals()

    def run(self) -> None:
        try:
            self.sig.done.emit(_ocr_extract(self.path))
        except Exception as e:      # noqa: BLE001 —— OCR 失败不许拖垮主窗
            self.sig.failed.emit(str(e) or e.__class__.__name__)


class _OcrResultDialog(QDialog):
    """W159：OCR 结果面板——只读查看 / 复制 / 存 txt（非模态，单实例复用）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("提取文字")
        self.setObjectName("ocrDialog")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        self.txt = QTextEdit(self)
        self.txt.setReadOnly(True)
        self.txt.setObjectName("ocrText")
        self.txt.setPlaceholderText("正在识别…")
        lay.addWidget(self.txt, 1)
        row = QHBoxLayout()
        self.btn_copy = QPushButton("复制")
        self.btn_save = QPushButton("存 txt")
        self.btn_close = QPushButton("关闭")
        for b in (self.btn_copy, self.btn_save, self.btn_close):
            b.setFixedHeight(32)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        # 模态拦截技能：文件对话框留纯 Python 钩子，测试注入而不补丁 Qt 类
        self._ask_save_name = self._default_ask_save_name
        self.btn_copy.clicked.connect(self._copy)
        self.btn_save.clicked.connect(self._save)
        self.btn_close.clicked.connect(self.close)
        self.resize(440, 340)

    def set_running(self) -> None:
        self.txt.setEnabled(False)
        self.btn_copy.setEnabled(False)
        self.btn_save.setEnabled(False)
        self.txt.clear()
        self.txt.setPlaceholderText("正在识别…")

    def set_result(self, text: str) -> None:
        self.txt.setEnabled(True)
        self.btn_copy.setEnabled(True)
        self.btn_save.setEnabled(bool(text.strip()))
        self.txt.setPlainText(text)
        if not text.strip():
            self.txt.setPlaceholderText("未识别到文字")

    def set_error(self, msg: str) -> None:
        self.txt.setEnabled(True)
        self.btn_copy.setEnabled(False)
        self.btn_save.setEnabled(False)
        self.txt.clear()
        self.txt.setPlaceholderText("识别失败：%s" % msg)

    def _copy(self) -> None:
        QApplication.clipboard().setText(self.txt.toPlainText())

    @staticmethod
    def _default_ask_save_name(parent):
        from PySide6.QtWidgets import QFileDialog
        return QFileDialog.getSaveFileName(
            parent, "存为文本", "提取文字.txt",
            "文本文件 (*.txt);;所有文件 (*)")[0]

    def _save(self) -> None:
        dst = self._ask_save_name(self)
        if not dst:
            return
        try:
            with open(dst, "w", encoding="utf-8") as f:
                f.write(self.txt.toPlainText())
        except OSError as e:
            self.txt.setPlaceholderText("保存失败：%s" % e)


# ---- W193：Delete 删除当前图片到回收站（对标 XnView/IrfanView：Del=回收站 + 确认模式）----
def recycle_path(path: str) -> bool:
    """W193：用 Shell API 把单个文件移入回收站（FOF_ALLOWUNDO）。

    绝不调用 os.remove / os.unlink 永久删除：只走 SHFileOperationW，
    用户可从回收站恢复。返回 True 仅当 Shell 调用成功且路径已不存在。
    """
    import ctypes
    from ctypes import wintypes
    if not path:
        return False
    ap = os.path.abspath(path)
    if not os.path.exists(ap):
        return False

    class _SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR),
            ("pTo", wintypes.LPCWSTR),
            ("fFlags", wintypes.WORD),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    FO_DELETE = 3
    FOF_SILENT = 0x0004
    FOF_NOCONFIRMATION = 0x0010
    FOF_ALLOWUNDO = 0x0040
    FOF_NOERRORUI = 0x0400
    op = _SHFILEOPSTRUCTW()
    op.hwnd = 0
    op.wFunc = FO_DELETE
    op.pFrom = ap + "\0\0"          # Shell 要求双 NUL 结尾
    op.pTo = None
    op.fFlags = (FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI)
    try:
        res = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    except Exception:                   # noqa: BLE001 — 非 Windows / Shell 异常
        return False
    if res != 0 or op.fAnyOperationsAborted:
        return False
    return not os.path.exists(ap)


class ImageViewer(QWidget):
    """完整查看器：画布 + 信息面板 + 胶片条 + 键盘快捷键。"""

    fileOpened = Signal(str)
    openFailed = Signal(str)
    fileDeleted = Signal(str, str)      # W193：(被删路径, 下一张路径；空=已无图)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.path: str = ""
        self.frames: list[Image.Image] = []
        self.frame_index = 0
        self.pages: list = []                 # PDF 页（QPdfDocument 页图）
        self.page_index = 0
        self.info: dict = {}
        # 1.3.3-④：异步打开——代际号（只认最新一次请求）+ 首帧预计算缓存
        self._load_gen = 0
        self._load_pending = False
        self._open_threads: list = []
        self._pre_qframes: dict = {}
        self._pre_hists: dict = {}

        self.canvas = ImageCanvas()
        self.canvas.context_menu_provider = self._build_ctx_menu  # 批4：画布右键菜单
        self.panel = InfoPanel()
        self.strip = FilmStrip()

        # ---- W77 批1：浮动控制层（参考图复刻）----
        # A. 顶部信息由 MediaWindow 顶栏负责；此处只做 B/C：底部居中控制条、
        #    画布左右半透明切图钮、右下工具条；InfoPanel 默认隐藏（图片信息钮切换）。
        self.panel.setVisible(False)

        self.ctl_bar = QWidget()
        self.ctl_bar.setObjectName("ctlBar")
        self.ctl_bar.setFixedHeight(32)      # W259 P1-1：同工具行 32，两行对齐
        ctl = QHBoxLayout(self.ctl_bar)
        ctl.setContentsMargins(0, 0, 0, 0)   # W132 rev3③：内边距统一由 floatDock 给
        ctl.setSpacing(8)                   # W142 ③：6→8（@sp-4，8 倍数令牌）

        # W134 ④：翻页箭头统一 _NavButton（主题色 chevron 自绘，非文字字符）
        # W157 ②：30→32（钮高 32 基准，治「高30+padding5」截字）
        self.btn_prev = _NavButton("left", circle=False, size=30)
        self.btn_prev.setObjectName("ctlArrow")
        self.btn_prev.setToolTip("上一张")
        self.btn_next = _NavButton("right", circle=False, size=30)
        self.btn_next.setObjectName("ctlArrow")
        self.btn_next.setToolTip("下一张")
        self.btn_prev.clicked.connect(self.prev_frame)
        self.btn_next.clicked.connect(self.next_frame)

        self.btn_zoom_out = QPushButton("−")
        self.btn_zoom_out.setObjectName("ctlStep")
        self.btn_zoom_out.setFixedSize(30, 30)   # W259 P1-1：条内统一 30
        self.btn_zoom_out.setToolTip("缩小")
        self.btn_zoom_in = QPushButton("+")
        self.btn_zoom_in.setObjectName("ctlStep")
        self.btn_zoom_in.setFixedSize(30, 30)    # W259 P1-1：条内统一 30
        self.btn_zoom_in.setToolTip("放大")
        # W142 P0：+/- 两钮历史上从未接 clicked（键盘 +/- 走 keyPressEvent
        # 直调 zoom_in/zoom_out、滑杆走 valueChanged，故一直没被发现）。
        # 补接线后点击与快捷键走同一路径。
        self.btn_zoom_out.clicked.connect(self.zoom_out)
        self.btn_zoom_in.clicked.connect(self.zoom_in)

        self.sld_zoom = QSlider(Qt.Orientation.Horizontal)
        self.sld_zoom.setObjectName("sldZoom")
        self.sld_zoom.setFixedWidth(140)
        # W259 P1-1（样式基线 §2）：滑杆高 ≤20、宽 140，不再与钮同高顶满
        self.sld_zoom.setFixedHeight(20)
        self.sld_zoom.setRange(0, 1000)
        self.sld_zoom.setValue(_scale_to_slider(1.0))
        self.sld_zoom.setToolTip("缩放（与画布 scale 同步）")

        self.btn_fit = QPushButton("适应窗口")
        self.btn_fit.setObjectName("ctlChip")
        self.btn_actual = QPushButton("1:1")
        self.btn_actual.setObjectName("ctlChip")
        # W142 ④（红框 旋转|转格式）：同排按钮统一高——QSS 里 chip 由
        # padding 撑到 25、QToolButton 是 28，重心上下跳；高度补齐后与圆角
        # （同 r8）、内边距一致。W157 ②：30→32（钮高 32 基准）。
        # W229：看图态悬浮条四写文件钮（旋转↻/转格式/压缩/打印）收进 ⋯ 菜单，
        # 条上只留看图控件；旋转走 ⋯ 里的左转/右转/翻转。
        for _chip in (self.btn_fit, self.btn_actual):
            _chip.setFixedHeight(30)
        self.btn_fit.clicked.connect(self.fit_initial)
        self.btn_actual.clicked.connect(self.actual_size)
        # W105③：长图模式的 muted 提示（仅长图时可见）
        self.lbl_fit_hint = QLabel("长图已按宽度铺满，可上下滚动")
        # W110①：胶囊内说明文字随主题（白胶囊 → 浅色 fg-muted 对比度够）
        self.lbl_fit_hint.setStyleSheet(
            "QLabel{color:%s; background:transparent; font-size:12px;}"
            % _tok("fg-muted"))
        self.lbl_fit_hint.setVisible(False)

        # W123-④：底部状态行第二段——「正在生成缩略图 45/300 ░░░░░░」
        # （胶片条缩略图后台逐张生成时的进度汇总）
        self.lbl_thumb_status = QLabel("")
        self.lbl_thumb_status.setObjectName("thumbStatus")
        self.lbl_thumb_status.setStyleSheet(
            "QLabel{color:%s; background:transparent; font-size:12px;}"
            % _tok("fg-muted"))
        self.lbl_thumb_status.setVisible(False)

        for w in (self.btn_prev, self.btn_next, self.btn_zoom_out,
                  self.sld_zoom, self.btn_zoom_in, self.btn_fit):
            ctl.addWidget(w)
        ctl.addWidget(self.lbl_fit_hint)
        for w in (self.btn_actual,):
            ctl.addWidget(w)

        # 画布左右悬浮翻页圆钮（W134 ④：42px 圆形磨砂 + 主题色 chevron）
        self.btn_edge_prev = _NavButton("left", circle=True, size=42)
        self.btn_edge_prev.setObjectName("edgeNav")
        self.btn_edge_prev.setToolTip("上一张")
        self.btn_edge_next = _NavButton("right", circle=True, size=42)
        self.btn_edge_next.setObjectName("edgeNav")
        self.btn_edge_next.setToolTip("下一张")
        self.btn_edge_prev.clicked.connect(self.prev_frame)
        self.btn_edge_next.clicked.connect(self.next_frame)

        # 右下工具条：图片信息 / 提取文字 / ⋯（W229：转格式/压缩/打印已收进 ⋯）
        self.tool_bar = QWidget()
        self.tool_bar.setObjectName("toolBar")
        # W259 P1-1：钮收 30 高后固定工具行 32，钮在其中上下各留 1px（W254 断言）
        self.tool_bar.setFixedHeight(32)
        tb = QHBoxLayout(self.tool_bar)
        tb.setContentsMargins(0, 0, 0, 0)    # W132 rev3③：内边距统一由 floatDock 给
        tb.setSpacing(8)                     # W142 ③：6→8（@sp-4，8 倍数令牌）
        self.btn_info = QPushButton("图片信息")
        self.btn_info.setObjectName("toolBtn")
        self.btn_info.setCheckable(True)
        self.btn_info.setChecked(False)
        self.btn_info.setToolTip("显示/隐藏图片信息面板")
        self.btn_info.toggled.connect(self._toggle_info)
        # W159 提取文字（OCR）：右下工具条入口，结果进非模态面板
        self.btn_ocr = QPushButton("提取文字")
        self.btn_ocr.setObjectName("toolBtn")
        self.btn_ocr.setEnabled(False)      # open() 有图后启用（PDF 页不启用）
        self.btn_ocr.setToolTip("提取图片中的文字（OCR）")
        self.btn_ocr.clicked.connect(self._open_ocr)
        self._ocr_dialog = None             # 单实例复用（关了再开不重建）
        self._ocr_busy = False              # 识别进行中：不重复起任务
        self.btn_more = QToolButton()
        self.btn_more.setObjectName("toolBtn")
        self.btn_more.setText("⋯")
        self.btn_more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_more.setMenu(self._build_more_menu())
        # W237 追加第 3 条（用户 00:04）：⋯ 鼠标悬停自动弹开菜单（250ms
        # 延时防路过误弹），鼠标离开菜单区自动收起；点击弹菜单的既有行为保留。
        self._more_menu = self.btn_more.menu()
        self._more_timer = QTimer(self)
        self._more_timer.setSingleShot(True)
        self._more_timer.setInterval(250)
        self._more_timer.timeout.connect(self._show_more_on_hover)
        self._more_hide_timer = QTimer(self)
        self._more_hide_timer.setSingleShot(True)
        self._more_hide_timer.setInterval(180)
        self._more_hide_timer.timeout.connect(self._hide_more_if_outside)
        self.btn_more.installEventFilter(self)
        self._more_menu.installEventFilter(self)
        # W238/W241：悬浮条右端常驻「批量」「编辑」（看图/编辑两个功能钮）。
        # 编辑不再是顶栏分段槽；批量与编辑都只在有图时可用（PDF 不可编辑）。
        self._tool_sep = QFrame()
        self._tool_sep.setObjectName("toolSep")
        self._tool_sep.setFixedSize(1, 20)
        self.btn_float_batch = QPushButton("批量")
        self.btn_float_batch.setObjectName("floatBatch")
        self.btn_float_batch.setToolTip("批量处理当前图片（Ctrl+B）")
        self.btn_float_batch.setEnabled(False)
        self.btn_float_batch.clicked.connect(self._float_open_batch)
        self.btn_float_edit = QPushButton("编辑")
        self.btn_float_edit.setObjectName("floatEdit")
        self.btn_float_edit.setToolTip("编辑当前图片")
        self.btn_float_edit.setEnabled(False)
        self.btn_float_edit.clicked.connect(self._float_open_edit)
        for w in (self.btn_info, self.btn_ocr, self.btn_more):
            w.setFixedHeight(30)   # W259 P1-1：条内统一 30 高
            tb.addWidget(w)
        tb.addWidget(self._tool_sep)
        for w in (self.btn_float_batch, self.btn_float_edit):
            # W254：实高 30（QSS 内容盒 28 + 1px 边框×2）；比同排 32 的纯文字
            # 工具钮略矮一点，悬浮条总高 46 不再显得顶满圆角容器。
            w.setFixedHeight(30)
            w.setIconSize(QSize(14, 14))     # W250①：内联 SVG 14px 图标
            tb.addWidget(w)
        self._refresh_float_icons()

        # W143 §3.4：Tier1 悬浮条按钮统一 hover（140ms 上浮 + lg 柔影），
        # 单一入口 design.interaction.apply_feature_hover；状态色仍走 QSS。
        # btn_prev/btn_next 是自绘 _NavButton（自带 hover 抬升与底色），不挂。
        from design.interaction import apply_feature_hover as _afh
        for _w in (self.btn_zoom_out, self.btn_zoom_in, self.btn_fit,
                   self.btn_actual, self.btn_info, self.btn_ocr,
                   self.btn_more):
            _afh(_w)

        # 浮动控件样式（widget 级局部 QSS，不外溢到信息面板/胶片条）
        # W110①：原 _BAR_QSS/_EDGE_QSS 常量 → 按当前主题令牌构建的函数
        # W134 ④：样式改挂在悬浮任务条 float_dock 上（ctl/tool 已无独立底板）
        self.ctl_bar.setStyleSheet("")
        self.tool_bar.setStyleSheet("")

        # 滑块 ↔ 画布 scale 双向同步
        self.sld_zoom.valueChanged.connect(self._on_slider)
        self.canvas.scaleChanged.connect(self._on_canvas_scale)

        # W110②2b：底栏入布局——控制条/工具条移到画布下方独立行，
        # 画布可视区（grid 行0）与底栏（grid 行1）不再同格叠放：
        #   ① fit_window/fit_width 用画布 widget 自身尺寸 = 纯画布可视区，
        #      图适配后底边不被工具条遮住；② 行高不重叠（setRowStretch
        #      0 拉伸/1 固定），画布底边 ≤ 底栏顶边；③ 左右翻页圆钮与
        #      顶部提示仍在画布格内叠放（Chief 允许的"画布边缘"悬浮）。
        stage = QWidget()
        grid = QGridLayout(stage)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(0)
        # W110②（对齐参考图）：翻页圆钮放画布左右侧列、垂直居中——不再与
        # 画布同格叠放，任何缩放（含长图按宽铺满）下都不压在图片上。
        grid.addWidget(self.btn_edge_prev, 0, 0,
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        grid.addWidget(self.canvas, 0, 1)
        grid.addWidget(self.btn_edge_next, 0, 2,
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        grid.setColumnStretch(1, 1)

        # W89：非模态提示（压缩导出成功后顶部居中短暂显示，不打断操作）
        self._hint_lbl = QLabel("")
        self._hint_lbl.setObjectName("viewerHint")
        self._hint_lbl.setStyleSheet(_viewer_hint_qss())
        self._hint_lbl.hide()
        self._hint_timer = QTimer(self)
        self._hint_timer.setSingleShot(True)
        self._hint_timer.timeout.connect(self._hint_lbl.hide)
        grid.addWidget(self._hint_lbl, 0, 1,
                       Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)

        # W134 ④：底栏改**悬浮任务条**（一条、居中、浮在画布底部），不再
        # 占独立布局行——主界面只剩纯画布（信息面板仍可停靠右侧）。
        self._stage = stage
        self.float_dock = _ViewerFloatDock(self.ctl_bar, self.tool_bar, stage)
        self.float_dock.apply_style()
        # W142 ⑥（DESIGN §15.1「lg 只属浮层」）：条体被不透明度淡出效果占着
        # effect 槽，柔影改挂**兄弟遮影**——同胶囊 QSS 的透明容器（鼠标全透），
        # 压在条体下层，与条同几何/同显隐；淡出时先藏影，避免空壳闪现。
        from design import theme_manager as _tm
        self._dock_shadow = QWidget(stage)
        self._dock_shadow.setObjectName("floatDock")
        self._dock_shadow.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._dock_shadow.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._dock_shadow.setStyleSheet(self.float_dock.styleSheet())
        _tm.shadow(self._dock_shadow, tier="lg")
        self._dock_shadow.stackUnder(self.float_dock)
        self._dock_shadow.hide()
        self._dock_eff = QGraphicsOpacityEffect(self.float_dock)
        self._dock_eff.setOpacity(1.0)
        self.float_dock.setGraphicsEffect(self._dock_eff)
        self.float_dock.show()
        self._dock_timer = QTimer(self)
        self._dock_timer.setSingleShot(True)
        self._dock_timer.timeout.connect(self._fade_dock)
        self._dock_manual_hide = False
        self._dock_hide_ms = 2500
        self._dock_anim = None
        stage.installEventFilter(self)
        self._place_dock()

        grid.setRowStretch(0, 1)

        for floating in (self.btn_edge_prev, self.btn_edge_next,
                         self._hint_lbl):
            floating.raise_()
        self.float_dock.raise_()

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(stage, 1)
        body.addWidget(self.panel, 0)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addLayout(body, 1)
        # W133 A：圆角底板悬浮在画布下方，四周留白（不贴窗口边），与悬浮
        # 任务条同一套「浮起来的卡片」观感。
        strip_row = QHBoxLayout()
        strip_row.setContentsMargins(12, 6, 12, 8)
        strip_row.setSpacing(0)
        strip_row.addWidget(self.strip, 1)
        self._strip_row = strip_row            # W224：编辑态搬走/还原胶片条用
        root.addLayout(strip_row, 0)
        root.addWidget(self.lbl_thumb_status, 0)

        self.canvas.cursorMoved.connect(self._on_hover)
        self.canvas.cursorMoved.connect(self._wake_dock)
        self.strip.fileSelected.connect(self.open)
        self.strip.thumbProgress.connect(self._on_thumb_progress)

        # W110①：主题切换后重建本窗 widget 级 QSS（QApplication 级样式表
        # Qt 自动换，widget 级的不换）；窗口销毁时注销，避免回调打到已删对象。
        from design import theme_manager as _tm
        self._unreg_theme = _tm.register(self._on_theme_changed)
        self.destroyed.connect(lambda *_: self._unreg_theme())

    def _refresh_float_icons(self) -> None:
        """W250①：悬浮条「批量 / 编辑」两钮图标（颜色跟主题令牌 + 禁用态）。"""
        batch_col = _tok("fg-muted") if not self.btn_float_batch.isEnabled() \
            else (_tok("brand-ink") if _is_light() else _tok("brand-soft"))
        edit_col = _tok("fg-muted") if not self.btn_float_edit.isEnabled() \
            else "#ffffff"
        self.btn_float_batch.setIcon(_float_button_icon("batch", 14, batch_col))
        self.btn_float_edit.setIcon(_float_button_icon("edit", 14, edit_col))

    def _on_theme_changed(self) -> None:
        """W110①：主题切换 → 重建控件级样式 + 刷新胶片条选中色。"""
        from design import theme_manager as _tm
        # 画布底是 paintEvent 用的 QColor（widget 级），必须手动随主题重取
        self.canvas.set_dark(_tm.current() == _tm.DARK)
        self._refresh_float_icons()
        self.float_dock.apply_style(force=True)
        self._sync_dock_shadow()
        # 影档随主题换（浅 lg 30/8/31% ↔ 深 lg 28/10/140%）
        _tm.shadow(self._dock_shadow, tier="lg")
        for nav in (self.btn_edge_prev, self.btn_edge_next,
                    self.btn_prev, self.btn_next):
            nav.update()
        self._hint_lbl.setStyleSheet(_viewer_hint_qss())
        self.lbl_fit_hint.setStyleSheet(
            "QLabel{color:%s; background:transparent; font-size:12px;}"
            % _tok("fg-muted"))
        self.lbl_thumb_status.setStyleSheet(
            "QLabel{color:%s; background:transparent; font-size:12px;}"
            % _tok("fg-muted"))
        self.strip.refresh_theme()

    # ---- W134 ④：悬浮任务条自动隐藏 / 摆放 / 外部挂载 ----
    def _place_dock(self) -> None:
        """把悬浮任务条摆到舞台底部居中（距底 24px；窄了自动折两行）。"""
        stage = getattr(self, "_stage", None)
        if stage is None:
            return
        self.float_dock.place(stage.width(), stage.height())
        self._sync_dock_shadow()

    def _sync_dock_shadow(self) -> None:
        """W142 ⑥：兄弟遮影与任务条同几何/同样式/同显隐（影挂 _SHADOW.lg）。"""
        sh = getattr(self, "_dock_shadow", None)
        if sh is None:
            return
        if sh.styleSheet() != self.float_dock.styleSheet():
            sh.setStyleSheet(self.float_dock.styleSheet())
        sh.setGeometry(self.float_dock.geometry())
        sh.setVisible(self.float_dock.isVisible())

    def take_strip(self) -> None:
        """W224：编辑态接手同一个 FilmStrip 实例（不重建、不丢滚动/选中）。"""
        try:
            if self._strip_row.indexOf(self.strip) >= 0:
                self._strip_row.removeWidget(self.strip)
            self.strip.setParent(None)
        except Exception:                         # noqa: BLE001
            pass

    def restore_strip(self) -> None:
        """W224：从编辑态回到看图——把同一实例放回画布下方。"""
        try:
            if self._strip_row.indexOf(self.strip) < 0:
                self._strip_row.addWidget(self.strip, 1)
            self.strip.show()
        except Exception:                         # noqa: BLE001
            pass

    def add_dock_widget(self, w: QWidget) -> None:
        """把额外按钮（如编辑模式的「批量处理…」）并入悬浮任务条末尾。"""
        if isinstance(w, (QPushButton, QToolButton)):
            # W142 ④：并入条内的按钮与同排等高（编辑窗 btn_batch 原 25px）
            w.setFixedHeight(30)
        self.tool_bar.layout().addWidget(w)
        self.float_dock.adjustSize()
        self._place_dock()

    def _wake_dock(self, *_a) -> None:
        """鼠标动 / 进窗 / 弹层：任务条立刻可见并重置 2.5s 自动隐藏。"""
        if getattr(self, "_dock_manual_hide", False):
            return
        if not hasattr(self, "float_dock"):
            return
        self._stop_dock_anim()
        if not self.float_dock.isVisible():
            self.float_dock.show()
            self._place_dock()
        self.float_dock.raise_()
        self._sync_dock_shadow()   # W142 ⑥：淡出中途唤醒时影也要回来
        self._dock_eff.setOpacity(1.0)
        self._dock_timer.start(self._dock_hide_ms)

    def _fade_dock(self) -> None:
        """静止 2.5s 后 180ms 淡出（磨砂条不挡图）。"""
        if not self.float_dock.isVisible():
            return
        self._dock_timer.stop()
        # W142 ⑥：影没有不透明度通道，淡出开始就先收影，避免空壳闪现
        if getattr(self, "_dock_shadow", None) is not None:
            self._dock_shadow.hide()
        anim = QPropertyAnimation(self._dock_eff, b"opacity", self)
        # W143 §1：裸时长改引 MOTION_MS——180 → base=200（淡出与淡入同拍）
        from design.tokens import MOTION_MS
        anim.setDuration(MOTION_MS["base"])
        anim.setStartValue(self._dock_eff.opacity())
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(self._hide_dock_now)
        self._dock_anim = anim
        anim.start()

    def _stop_dock_anim(self) -> None:
        a = getattr(self, "_dock_anim", None)
        if a is not None:
            try:
                a.stop()
            except RuntimeError:
                pass
            self._dock_anim = None

    def _hide_dock_now(self) -> None:
        self.float_dock.hide()
        if getattr(self, "_dock_shadow", None) is not None:
            self._dock_shadow.hide()
        self._dock_eff.setOpacity(1.0)

    def _set_dock_visible(self, on: bool) -> None:
        self._dock_manual_hide = not on
        if on:
            self._wake_dock()
        else:
            self._stop_dock_anim()
            self._dock_timer.stop()
            self.float_dock.hide()
            self._sync_dock_shadow()

    def _toggle_dock(self) -> None:
        """H 键 / ⋯ 菜单：一键隐藏或恢复任务条（自动隐藏仍照常）。"""
        if self._dock_manual_hide or not self.float_dock.isVisible():
            self._set_dock_visible(True)
        else:
            self._set_dock_visible(False)
            self._show_hint("任务条已隐藏（按 H 恢复）")

    def eventFilter(self, obj, ev):          # noqa: N802
        if obj is getattr(self, "_stage", None) and ev.type() == QEvent.Type.Resize:
            self._place_dock()
        # W237 追加第 3 条：⋯ 按钮 Enter 起 250ms 延时；菜单 Enter 取消收起，
        # 按钮/菜单 Leave 起 180ms 收起计时（光标还在菜单/子菜单内则到点不收）。
        elif obj is getattr(self, "btn_more", None):
            if ev.type() == QEvent.Type.Enter:
                if not self._more_menu.isVisible():
                    self._more_timer.start()
            elif ev.type() == QEvent.Type.Leave:
                self._more_timer.stop()
                if self._more_menu.isVisible():
                    self._more_hide_timer.start()
        elif obj is getattr(self, "_more_menu", None):
            if ev.type() == QEvent.Type.Enter:
                self._more_hide_timer.stop()
            elif ev.type() == QEvent.Type.Leave:
                self._more_hide_timer.start()
        return super().eventFilter(obj, ev)

    def showEvent(self, ev):                 # noqa: N802
        super().showEvent(ev)
        self._place_dock()
        self._wake_dock()

    def resizeEvent(self, ev):               # noqa: N802
        super().resizeEvent(ev)
        self._place_dock()

    def _on_thumb_progress(self, done: int, total: int) -> None:
        """W123-④：底部状态行第二段——缩略图生成进度汇总。

        文案：「正在生成缩略图 45/300 ████░░░░░░」（10 格进度条）。
        全部生成完（或没有图）就隐藏这行，不占地方。
        """
        if total <= 0:
            self.lbl_thumb_status.setVisible(False)
            return
        if done >= total:
            self.lbl_thumb_status.setVisible(False)
            return
        blocks = 10
        filled = max(1, min(blocks, int(round(done / total * blocks))))
        bar = "█" * filled + "░" * (blocks - filled)
        self.lbl_thumb_status.setText(
            "正在生成缩略图 %d/%d %s" % (done, total, bar))
        self.lbl_thumb_status.setVisible(True)

    # ---- W77 批1：浮动控件动作 ----
    def _toggle_info(self, checked: bool) -> None:
        """图片信息钮：显示/隐藏 InfoPanel。"""
        self.panel.setVisible(checked)

    def _on_canvas_scale(self, s: float) -> None:
        """画布 scaleChanged → 回写滑块（阻断信号防回环）。"""
        self.sld_zoom.blockSignals(True)
        self.sld_zoom.setValue(_scale_to_slider(s))
        self.sld_zoom.blockSignals(False)

    def _on_slider(self, v: int) -> None:
        """滑块 → 画布缩放（以画布中心为锚点）。"""
        if not self.canvas.has_image():
            return
        cur = self.canvas.scale
        if cur <= 0:
            return
        target = _slider_to_scale(v)
        if abs(target - cur) < 1e-9:
            return
        self.canvas.zoom_at(
            target / cur,
            QPoint(self.canvas.width() // 2, self.canvas.height() // 2),
        )

    def _open_ocr(self) -> None:
        """W159 提取文字：对当前图片跑 OCR，结果进非模态面板（单实例复用）。

        引擎在 QThreadPool 后台跑（首张约 7s 含模型加载），识别中不重复起任务。
        """
        path = getattr(self, "path", "") or ""
        if not path:
            return
        dlg = self._ocr_dialog
        if dlg is None:
            dlg = _OcrResultDialog(self)
            self._ocr_dialog = dlg
        if not dlg.isVisible():
            dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        if self._ocr_busy:
            return                  # 识别中：面板保持「正在识别…」等结果
        self._ocr_busy = True
        dlg.set_running()
        task = _OcrTask(path)
        task.sig.done.connect(self._ocr_done)
        task.sig.failed.connect(self._ocr_failed)
        QThreadPool.globalInstance().start(task)

    def _ocr_done(self, text: str) -> None:
        self._ocr_busy = False
        if self._ocr_dialog is not None:
            self._ocr_dialog.set_result(text)

    def _ocr_failed(self, msg: str) -> None:
        self._ocr_busy = False
        if self._ocr_dialog is not None:
            self._ocr_dialog.set_error(msg)

    def _build_more_menu(self) -> QMenu:
        """右下 ⋯ 菜单：旋转/翻转/全屏/转格式/压缩/打印/另存为/在文件夹中显示。

        W229（用户拍板方案 A）：看图态悬浮条上的四个写文件钮（旋转↻/转格式/
        压缩/打印）收进本菜单，悬浮条只留看图控件；旋转走左转/右转/翻转。
        """
        m = QMenu(self)
        m.addAction("左转 90°", lambda: self.rotate_view(-90))
        m.addAction("右转 90°", lambda: self.rotate_view(90))
        m.addAction("水平翻转", lambda: self.flip_view(True))
        m.addAction("垂直翻转", lambda: self.flip_view(False))
        m.addAction("全屏", self._toggle_fullscreen)
        m.addAction("显示/隐藏任务条（H）", self._toggle_dock)
        m.addSeparator()
        self.act_convert = m.addMenu(self._build_convert_menu())
        self.act_convert.setText("转格式")
        self.act_convert.setEnabled(False)      # open() 有图后启用
        self.act_convert.setToolTip("转格式：PDF / Word / Excel")
        self.act_compress = m.addAction("压缩…", self._open_compress)
        self.act_compress.setEnabled(False)     # open() 有图后启用
        self.act_compress.setToolTip("压缩：目标体积 / 分辨率")
        self.act_print = m.addAction("打印…", self._print)
        self.act_print.setEnabled(False)        # open()/open_pdf() 有图后启用（批4）
        self.act_print.setToolTip("打印当前图片")
        m.addSeparator()
        m.addAction("另存为…", self._save_as)
        m.addAction("在文件夹中显示", self._reveal_in_folder)
        m.addSeparator()
        m.addAction("粘贴图片", self.paste_image)   # 1.3.3 ②C
        m.addSeparator()
        # W238/W241：主题入口（⋯ 内冗余项；主入口是顶栏主题胶囊）
        self.act_theme = m.addAction("切换深色主题", self._toggle_theme_from_menu)
        m.aboutToShow.connect(self._refresh_more_theme_action)
        return m

    def _refresh_more_theme_action(self) -> None:
        from design import theme_manager as _theme
        self.act_theme.setText(
            "切换深色主题" if _theme.current() == _theme.LIGHT else "切换浅色主题")

    def _toggle_theme_from_menu(self) -> None:
        from design import theme_manager as _theme
        _theme.toggle(QApplication.instance())

    # ---- W237 追加第 3 条：⋯ 悬停弹开/离开收起 ----
    def _show_more_on_hover(self) -> None:
        if not self.btn_more.isEnabled() or self._more_menu.isVisible():
            return
        self._more_menu.popup(
            self.btn_more.mapToGlobal(QPoint(0, self.btn_more.height())))

    def _hide_more_if_outside(self) -> None:
        """延时到点：光标仍在按钮/菜单/已展开子菜单内就不收。"""
        m = self._more_menu
        if not m.isVisible():
            return
        pos = QCursor.pos()
        if self.btn_more.rect().contains(self.btn_more.mapFromGlobal(pos)):
            return
        if m.rect().contains(m.mapFromGlobal(pos)):
            return
        for act in m.actions():
            sub = act.menu()
            if sub is not None and sub.isVisible() \
                    and sub.rect().contains(sub.mapFromGlobal(pos)):
                return
        m.hide()

    def _save_as(self, default_name: Optional[str] = None) -> None:
        """另存为：文件对话框 → _save_as_to。

        default_name=None：默认名带 _converted（⋯菜单口径）；
        给定 default_name：默认存到源目录且用该文件名（右键「图片另存为」，
        红线仍由 _save_as_to 兜底——选中原文件名时改写 _converted 不覆盖）。
        """
        if not self.canvas.has_image():
            return
        from PySide6.QtWidgets import QFileDialog
        base = os.path.basename(self.path) if self.path else "image.png"
        root, ext = os.path.splitext(base)
        if not ext:
            ext = ".png"
        if default_name:
            initial = (os.path.join(os.path.dirname(self.path), default_name)
                       if self.path else default_name)
        else:
            initial = f"{root}_converted{ext}"
        dst, _ = QFileDialog.getSaveFileName(
            self, "另存为", initial,
            "图片 (*.png *.jpg *.jpeg *.webp *.bmp);;所有文件 (*.*)",
        )
        if dst:
            if self._save_as_to(dst) is None:
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.warning(self, "另存为", "写入失败，请检查路径与格式。")

    def _save_as_to(self, dst: str) -> Optional[str]:
        """把当前显示画面（含显示层旋转/翻转）写到 dst。

        红线：dst 与原图同路径时改写为 _converted 名，绝不覆盖原图。
        返回实际写入路径；失败返回 None。
        """
        if not self.canvas.has_image():
            return None
        if self.path and os.path.abspath(dst) == os.path.abspath(self.path):
            r, e = os.path.splitext(self.path)
            dst = f"{r}_converted{e}"
        qimg = self.canvas._transformed()
        if qimg is None or qimg.isNull():
            return None
        if dst.lower().endswith((".jpg", ".jpeg")) and qimg.hasAlphaChannel():
            bg = QImage(qimg.size(), QImage.Format.Format_RGB32)
            bg.fill(QColor("white"))
            p = QPainter(bg)
            p.drawImage(0, 0, qimg)
            p.end()
            qimg = bg
        if not qimg.save(dst):
            return None
        return dst

    # ---- W77 批2：转格式 ----
    def _build_convert_menu(self) -> QMenu:
        """转格式 ▾ 菜单：转为 PDF / Word / Excel + 更多工具。"""
        m = QMenu(self)
        m.addAction("转为 PDF", lambda: self._convert_to("pdf"))
        m.addAction("转为 Word", lambda: self._convert_to("docx"))
        m.addAction("转为 Excel", lambda: self._convert_to("xlsx"))
        m.addSeparator()
        m.addAction("更多工具", self._open_more_tools)
        return m

    def _convert_run(self, kind: str) -> str:
        """执行一次转格式（无对话框，可测）：返回产物路径。

        kind ∈ {"pdf", "docx", "xlsx"}；源=当前打开的源文件（不改源），
        产物名走 core.convert_output_path（不覆盖原图/不覆盖已有文件）。
        """
        import core
        if not self.path or not os.path.exists(self.path):
            raise RuntimeError("没有打开的图片")
        if os.path.splitext(self.path)[1].lower() == ".pdf":
            raise RuntimeError("PDF 源暂不支持转格式")
        ext = {"pdf": ".pdf", "docx": ".docx", "xlsx": ".xlsx"}[kind]
        dst = core.convert_output_path(self.path, ext)
        if kind == "pdf":
            core.images_to_pdf([self.path], dst)
        elif kind == "docx":
            core.images_to_docx([self.path], dst)
        else:
            core.images_to_xlsx([self.path], dst)
        return dst

    def _convert_to(self, kind: str) -> None:
        """转格式（带等待光标与结果框）。"""
        if not self.canvas.has_image():
            return
        from PySide6.QtWidgets import QApplication, QMessageBox
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            dst = self._convert_run(kind)
        except Exception as e:                # noqa: BLE001
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(self, "转格式", f"转换失败：{e}")
            return
        QApplication.restoreOverrideCursor()
        QMessageBox.information(self, "转格式", f"已生成：{dst}")

    def _open_more_tools(self) -> None:
        """更多工具 → 主窗口进入编辑页（W241：不再依赖顶栏分段槽）。"""
        self._float_open_edit()

    def _float_open_batch(self) -> None:
        win = self.window()
        fn = getattr(win, "_open_batch", None) if win is not None else None
        if callable(fn):
            fn()

    def _float_open_edit(self) -> None:
        win = self.window()
        fn = getattr(win, "set_mode", None) if win is not None else None
        if callable(fn):
            fn("edit")

    def _reveal_in_folder(self) -> None:
        """在系统文件管理器中定位当前文件（Windows explorer /select）。"""
        if not self.path or not os.path.exists(self.path):
            return
        if os.name == "nt":
            import subprocess
            subprocess.Popen(f'explorer /select,"{self.path}"')

    # ---- W77 批4：打印 / 复制 / 画布右键菜单 ----
    def _copy_image(self) -> None:
        """复制图片：当前显示画面（含视角旋转/翻转）→ 剪贴板。"""
        if not self.canvas.has_image():
            return
        qimg = self.canvas._transformed()
        if qimg is None or qimg.isNull():
            return
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setImage(qimg)

    def _copy_image_addr(self) -> None:
        """复制图片地址：file:/// 形式的绝对路径（tooltip 已说明）。"""
        if not self.path:
            return
        from PySide6.QtCore import QUrl
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(
            QUrl.fromLocalFile(self.path).toString())

    def _print(self) -> None:
        """打印：QtPrintSupport 打印对话框 → 当前显示画面等比上页。"""
        if not self.canvas.has_image():
            return
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        dlg = QPrintDialog(printer, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            self._print_to(printer)
        except Exception as e:                # noqa: BLE001
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "打印", f"打印失败：{e}")

    def _print_to(self, printer) -> None:
        """把当前显示画面等比画到 printer（打印与「打印到 PDF」共用，可离线测）。"""
        qimg = self.canvas._transformed()
        if qimg is None or qimg.isNull():
            return
        from PySide6.QtPrintSupport import QPrinter
        page = printer.pageRect(QPrinter.Unit.DevicePixel)
        if page.width() <= 0 or page.height() <= 0:
            return
        iw, ih = qimg.width(), qimg.height()
        if iw <= 0 or ih <= 0:
            return
        scale = min(page.width() / iw, page.height() / ih)
        w, h = iw * scale, ih * scale
        x = page.x() + (page.width() - w) / 2.0
        y = page.y() + (page.height() - h) / 2.0
        painter = QPainter(printer)
        try:
            painter.drawImage(QRectF(x, y, w, h), qimg)
        finally:
            painter.end()

    def _build_ctx_menu(self) -> QMenu:
        """画布右键菜单（复刻看图软件截图顺序；每右键现建、状态现算）。"""
        has = self.canvas.has_image()
        has_path = bool(self.path) and os.path.exists(self.path)
        m = QMenu(self)
        a_all = m.addAction("全选文字")
        a_all.setEnabled(False)       # 本地图片无文字层：保留菜单项但禁用
        a_all.setToolTip("本地图片没有可选文字层")
        a_save = m.addAction(
            "图片另存为",
            lambda: self._save_as(os.path.basename(self.path)
                                  if self.path else "image.png"))
        a_copy = m.addAction("复制图片", self._copy_image)
        a_addr = m.addAction("复制图片地址", self._copy_image_addr)
        a_addr.setToolTip("复制图片地址（file:/// 形式的绝对路径）")
        a_print = m.addAction("打印", self._print)
        a_save.setEnabled(has)
        a_copy.setEnabled(has)
        a_print.setEnabled(has)
        a_addr.setEnabled(has_path)
        m.addSeparator()
        a_rot = m.addAction("逆时针旋转", lambda: self.rotate_view(-90))
        a_rot.setEnabled(has)
        m.addSeparator()
        a_folder = m.addAction("打开所在文件夹", self._reveal_in_folder)
        a_folder.setEnabled(has_path)
        m.addSeparator()
        m.addAction("粘贴图片", self.paste_image)   # 1.3.3 ②C
        return m

    # ---- W77 批3：压缩弹窗 ----
    def _show_hint(self, text: str) -> None:
        """非模态提示（W89）：顶部居中显示 3 秒后自动隐藏，不打断操作。"""
        self._hint_lbl.setText(text)
        self._hint_lbl.adjustSize()
        self._hint_lbl.show()
        self._hint_lbl.raise_()
        self._hint_timer.start(3000)

    def _open_compress(self) -> None:
        """压缩钮：有图时开模态压缩弹窗；用户改过的目标值跨重开保留。"""
        if not self.canvas.has_image() or not self.path:
            return
        if os.path.splitext(self.path)[1].lower() == ".pdf":
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "压缩", "PDF 源暂不支持压缩")
            return
        w = int(self.info.get("width") or 0)
        h = int(self.info.get("height") or 0)
        if w <= 0 or h <= 0:
            import core
            w, h = core.read_size(self.path)
        dlg = CompressDialog(self.path, w, h,
                             preset_mb=getattr(self, "_compress_mb_cache", None),
                             parent=self)
        dlg.exec()
        # 关弹窗后记住当前数值：用户手改过的目标值在切换/重开源图时不被覆盖
        # （只有点「智能」才重算，见 CompressDialog.smart_target）。
        self._compress_mb_cache = dlg.spin_mb.value()
        # W89：导出成功 → 看图页非模态提示（对话框已自行关闭）
        exported = (dlg.result or {}).get("exported")
        if exported:
            self._show_hint(f"已导出：{exported}")

    # ---- 粘贴（1.3.3 ②C）----

    def paste_image(self) -> None:
        """Ctrl+V / 菜单「粘贴图片」：把剪贴板里的图片打开到看图窗。

        剪贴板是位图（截图）→ 先落一个临时 PNG 再打开（看图窗按文件读）；
        剪贴板是文件列表 → 直接打开那个文件。
        """
        cb = QApplication.clipboard()
        mime = cb.mimeData() if cb is not None else None
        if mime is not None and mime.hasUrls():
            for url in mime.urls():
                p = url.toLocalFile()
                if p and os.path.exists(p):
                    try:
                        self.open(p)
                        self._show_hint(f"已打开：{os.path.basename(p)}")
                        return
                    except Exception as e:      # noqa: BLE001
                        self._show_hint(f"打开失败：{e}")
                        return
        img = cb.image() if cb is not None else None
        if img is not None and not img.isNull():
            try:
                d = _make_compress_tmp(prefix="nkart_paste_")
                stem = "clipboard_" + time.strftime("%Y%m%d_%H%M%S")
                path = os.path.join(d, stem + ".png")
                if not img.save(path, "PNG"):
                    raise RuntimeError("写入失败")
                self.open(path)
                self._show_hint(f"已粘贴：{stem}.png")
                return
            except Exception as e:          # noqa: BLE001
                self._show_hint(f"粘贴失败：{e}")
                return
        self._show_hint("剪贴板里没有图片")

    # ---- 打开（1.3.3-④：解码移出 UI 线程）----
    def open(self, path: str) -> bool:
        """发起异步打开：立即返回 True，解码/元信息/首帧直方图都在后台线程。

        快速连续打开时靠代际号 ``_load_gen`` 只认最新一次的结果（旧请求
        跑完也丢弃）；同步调用方（测试/脚本）用 ``wait_loaded()`` 等结果。
        """
        path = os.path.abspath(path)
        if os.path.splitext(path)[1].lower() == ".pdf":
            self._load_gen += 1
            self._load_pending = False
            return self.open_pdf(path)
        self._ensure_quit_hook()
        self._load_gen += 1
        gen = self._load_gen
        self._load_pending = True
        th = _OpenThread(gen, path)
        th.loaded.connect(self._on_open_loaded)
        th.failed.connect(self._on_open_failed)
        _LIVE_THREADS.add(th)
        th.finished.connect(lambda t=th: _LIVE_THREADS.discard(t),
                            Qt.ConnectionType.QueuedConnection)
        self._open_threads.append(th)
        while len(self._open_threads) > 8:
            old = self._open_threads.pop(0)
            if old.isFinished():
                old.deleteLater()
        th.start()
        self._wake_dock()
        return True

    def _ensure_quit_hook(self) -> None:
        try:
            _ensure_quit_hook()
        except Exception:                     # noqa: BLE001
            pass

    def wait_loaded(self, timeout_ms: int = 15000) -> bool:
        """等最近一次 ``open()`` 完成（跑事件循环；超时返回 False）。"""
        if not self._load_pending:
            return True
        deadline = time.monotonic() + max(0, timeout_ms) / 1000.0
        app = QApplication.instance()
        while self._load_pending and time.monotonic() < deadline:
            if app is not None:
                app.processEvents()
            time.sleep(0.003)
        return not self._load_pending

    def _on_open_loaded(self, gen: int, path: str, frames, info: dict,
                        q0, hist0) -> None:
        if gen != self._load_gen:
            return                            # 过期结果：被更新的打开请求取代
        self._load_pending = False
        self.path = path
        self.frames = frames
        self.pages = []
        self.frame_index = 0
        self.info = info
        self._pre_qframes = {}
        self._pre_hists = {}
        if isinstance(q0, QImage):
            self._pre_qframes[0] = q0
        if hist0 is not None:
            self._pre_hists[0] = hist0
        self._show_frame(0, keep_view=False)
        self.strip.set_directory(path)
        # W229：四钮收进 ⋯ 菜单后状态改挂 QAction
        self.act_convert.setEnabled(True)
        self.act_convert.setToolTip("转格式：PDF / Word / Excel")
        self.act_compress.setEnabled(True)
        self.act_compress.setToolTip("压缩：目标体积 / 分辨率")
        self.act_print.setEnabled(True)       # 批4：有图即可打印
        self.act_print.setToolTip("打印当前图片")
        self.btn_ocr.setEnabled(True)         # W159：有图即可提取文字
        self.btn_ocr.setToolTip("提取图片中的文字（OCR）")
        self.btn_float_batch.setEnabled(True)
        self.btn_float_edit.setEnabled(True)
        self._refresh_float_icons()
        self.btn_float_edit.setToolTip("编辑当前图片")
        self.fileOpened.emit(path)

    def _on_open_failed(self, gen: int, path: str, msg: str) -> None:
        if gen != self._load_gen:
            return
        self._load_pending = False
        try:
            self._show_hint(f"打开失败：{msg}")
        except Exception:                     # noqa: BLE001
            pass
        self.openFailed.emit(msg)

    def open_pdf(self, path: str) -> bool:
        """PDF 多页：用 QtPdf 渲染每页成 QImage。"""
        try:
            from PySide6.QtPdf import QPdfDocument
            from PySide6.QtGui import QImage as _QImage
        except Exception as e:                # noqa: BLE001
            raise RuntimeError(f"当前 PySide6 没有 QtPdf 模块：{e}") from e
        doc = QPdfDocument(self)
        status = doc.load(path)
        if status != QPdfDocument.Error.None_:   # noqa: N805
            raise RuntimeError(f"PDF 打开失败：{doc.error()}")
        self.path = path
        self.frames = []
        self._pre_qframes = {}
        self._pre_hists = {}
        # W233：PySide6 6.12 的 QPdfDocument 没有 page()（旧写法一开 PDF 就
        # AttributeError）；按每页点尺寸 ×2 渲染成 QImage（A4 → 1190×1684）。
        self.pages = []
        for i in range(doc.pageCount()):
            pts = doc.pagePointSize(i)
            self.pages.append(doc.render(
                i, QSize(max(1, round(pts.width() * 2)),
                         max(1, round(pts.height() * 2)))))
        self.page_index = 0
        self.info = {
            "path": path, "name": os.path.basename(path),
            "size": os.path.getsize(path) if os.path.exists(path) else 0,
            "format": "PDF", "mode": "-",
            "width": 0, "height": 0, "dpi": None, "frames": 1, "exif": {},
            "pages": doc.pageCount(),
            "details": [("页数", str(doc.pageCount()))],
            "color": {"icc": "无", "alpha": False},
            "palette": [],
        }
        self._pdf_doc = doc
        self._show_page(0)
        # W229：四钮收进 ⋯ 菜单后状态改挂 QAction
        self.act_convert.setEnabled(False)
        self.act_convert.setToolTip("PDF 源暂不支持转格式")
        self.act_compress.setEnabled(False)
        self.act_compress.setToolTip("PDF 源暂不支持压缩")
        self.act_print.setEnabled(True)       # 批4：PDF 页也可打印当前页
        self.act_print.setToolTip("打印当前页")
        self.btn_ocr.setEnabled(False)        # W159：PDF 源暂不支持 OCR
        self.btn_ocr.setToolTip("PDF 源暂不支持提取文字")
        self.btn_float_batch.setEnabled(True)
        self.btn_float_edit.setEnabled(False)
        self._refresh_float_icons()
        self.btn_float_edit.setToolTip("PDF 源暂不支持编辑")
        self.fileOpened.emit(path)
        return True

    # ---- 显示 ----
    def _show_frame(self, i: int, *, keep_view: bool = True):
        if not self.frames:
            return
        self.frame_index = i % len(self.frames)
        q = self._pre_qframes.get(self.frame_index)
        if isinstance(q, QImage) and not q.isNull():
            # 首帧由后台线程直接给 QImage，省掉 UI 线程的 tobytes 拷贝
            self.canvas.set_qimage(q, keep_view=keep_view, copy=False)
        else:
            self.canvas.set_image(self.frames[self.frame_index],
                                  keep_view=keep_view)
        self._refresh_info()
        self._sync_fit_ui()                    # W105③：切图后同步适应按钮

    def _show_page(self, i: int):
        if not self.pages:
            return
        self.page_index = i % len(self.pages)
        qimg: QImage = self.pages[self.page_index]
        if isinstance(qimg, QImage):
            self.canvas.set_qimage(qimg)
        self._refresh_info()
        self._sync_fit_ui()

    def _refresh_info(self):
        import numpy as np  # 惰性 import：模块导入不依赖 numpy

        hist = self._pre_hists.get(self.frame_index) if self.frames else None
        arr = None
        if hist is None and self.frames:
            arr = np.asarray(self.frames[self.frame_index])
        self.panel.set_info(self.info, arr, hist=hist)

    def _on_hover(self, x: int, y: int):
        if not self.frames:
            return
        import numpy as np  # 惰性 import：模块导入不依赖 numpy

        arr = np.asarray(self.frames[self.frame_index])
        if 0 <= y < arr.shape[0] and 0 <= x < arr.shape[1]:
            px = arr[y, x]
            self.panel._lines.setText(  # noqa: SLF001
                self.panel._lines.text().split("\n像素：")[0]
                + f"\n像素：({x}, {y}) RGB=({px[0]}, {px[1]}, {px[2]})")

    # ---- 公共动作（给菜单 / 工具栏 / 测试调用）----
    def zoom_in(self):
        from PySide6.QtCore import QPoint as _Q
        self.canvas.zoom_at(1.25, _Q(self.canvas.width() // 2,
                                     self.canvas.height() // 2))

    def zoom_out(self):
        from PySide6.QtCore import QPoint as _Q
        self.canvas.zoom_at(1 / 1.25, _Q(self.canvas.width() // 2,
                                         self.canvas.height() // 2))

    def fit_window(self):
        self.canvas.fit_window()
        self._sync_fit_ui()

    def fit_width(self):
        self.canvas.fit_width()
        self._sync_fit_ui()

    def fit_initial(self):
        """W105③ 首屏适应：长图按宽度铺满，普通图整图适应。"""
        self.canvas.fit_initial()
        self._sync_fit_ui()

    def _sync_fit_ui(self):
        """W105③：长图时工具栏「适应窗口」→「适应宽度」并显示 muted 提示。"""
        try:
            long_img = self.canvas.is_long_image()
            self.btn_fit.setText("适应宽度" if long_img else "适应窗口")
            self.lbl_fit_hint.setVisible(long_img)
        except Exception:                       # noqa: BLE001 测试期半初始化容错
            pass

    def actual_size(self):
        self.canvas.actual_size()
        self._sync_fit_ui()

    def rotate_view(self, angle: int = 90):
        self.canvas.rotate_view(angle)
        self._sync_fit_ui()

    def flip_view(self, horizontal: bool = True):
        self.canvas.flip_view(horizontal)
        self._sync_fit_ui()

    def reset_view(self):
        self.canvas.reset_view()
        self._sync_fit_ui()

    def set_dark(self, dark: bool):
        self.canvas.set_dark(dark)

    def next_frame(self) -> Optional[str]:
        if self.pages:
            self.page_index = (self.page_index + 1) % len(self.pages)
            self._show_page(self.page_index)
            return f"第 {self.page_index + 1}/{len(self.pages)} 页"
        if len(self.frames) > 1:
            self._show_frame(self.frame_index + 1, keep_view=True)
            return f"第 {self.frame_index + 1}/{len(self.frames)} 帧"
        # 单帧：切同目录下一张
        p = self.strip.step(+1)
        if p:
            self.open(p)
            return os.path.basename(p)
        return None

    def prev_frame(self) -> Optional[str]:
        if self.pages:
            self.page_index = (self.page_index - 1) % len(self.pages)
            self._show_page(self.page_index)
            return f"第 {self.page_index + 1}/{len(self.pages)} 页"
        if len(self.frames) > 1:
            self._show_frame(self.frame_index - 1, keep_view=True)
            return f"第 {self.frame_index + 1}/{len(self.frames)} 帧"
        p = self.strip.step(-1)
        if p:
            self.open(p)
            return os.path.basename(p)
        return None

    # ---- W193：Delete 删除当前图片到回收站 ----
    def delete_current(self, *, confirm: bool = True) -> bool:
        """把当前图片移入回收站；删除后跳下一张（末张跳上一张，删空回空态）。

        - 只走 ``recycle_path``（SHFileOperationW + FOF_ALLOWUNDO），绝不永久删；
        - 确认框永远弹（默认口径「删除到回收站？可在回收站恢复」）；
        - 胶片条同步移除该路径；删空时清画布并发 ``fileDeleted(path, "")``。
        """
        from PySide6.QtWidgets import QMessageBox
        path = os.path.abspath(self.path) if self.path else ""
        if not path or not os.path.isfile(path):
            self._show_hint("当前没有可删除的图片")
            return False
        if confirm:
            ret = QMessageBox.question(
                self, "删除到回收站", "删除到回收站？\n可在回收站恢复。",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel)
            if ret != QMessageBox.StandardButton.Yes:
                return False
        if not recycle_path(path):
            self._show_hint("删除失败：无法移入回收站")
            return False
        files = list(getattr(self.strip, "_files", []) or [])
        idx = next((i for i, f in enumerate(files)
                    if os.path.abspath(f) == path), -1)
        if idx < 0:
            idx = 0
            files = [path] + files
        remain = [f for f in files if os.path.abspath(f) != path]
        self.strip.set_files(remain)
        if remain:
            nxt = remain[min(idx, len(remain) - 1)]
            self.open(nxt)
        else:
            nxt = ""
            self._clear_current()
        self.fileDeleted.emit(path, nxt)
        return True

    def _clear_current(self) -> None:
        """W193：删完最后一张后清空画布/路径（由 MediaWindow 切回空态）。"""
        self._load_gen += 1
        self._load_pending = False
        self.path = ""
        self.frames = []
        self.pages = []
        self.frame_index = 0
        self.page_index = 0
        self.info = {}
        self._pre_qframes = {}
        self._pre_hists = {}
        self.canvas.set_image(None)
        try:
            self.panel.set_info({}, None)
        except Exception:                   # noqa: BLE001 — 空信息面板容错
            pass

    # ---- 键盘 ----
    def keyPressEvent(self, event: QKeyEvent) -> None:        # noqa: N802
        k = event.key()
        mod = event.modifiers()
        if k == Qt.Key.Key_Delete:
            self.delete_current()
            event.accept()
            return
        if event.matches(QKeySequence.StandardKey.Paste):
            # 1.3.3 ②C：Ctrl+V 粘贴图片（截图等位图）
            self.paste_image()
            event.accept()
            return
        if k in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            self.prev_frame()
            event.accept()
            return
        if k in (Qt.Key.Key_Right, Qt.Key.Key_Down):
            self.next_frame()
            event.accept()
            return
        if k == Qt.Key.Key_F11:
            self._toggle_fullscreen()
            event.accept()
            return
        if k == Qt.Key.Key_H:
            self._toggle_dock()
            event.accept()
            return
        if k == Qt.Key.Key_0 and mod & Qt.KeyboardModifier.ControlModifier:
            self.actual_size()
            event.accept()
            return
        if k == Qt.Key.Key_0:
            self.actual_size()
            event.accept()
            return
        if k in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom_in()
            event.accept()
            return
        if k in (Qt.Key.Key_Minus, Qt.Key.Key_Underscore):
            self.zoom_out()
            event.accept()
            return
        if k == Qt.Key.Key_F:
            self.fit_window()
            event.accept()
            return
        if k == Qt.Key.Key_W:
            self.fit_width()
            event.accept()
            return
        super().keyPressEvent(event)

    def _toggle_fullscreen(self):
        w = self.window()
        if w.isFullScreen():
            w.showNormal()
        else:
            w.showFullScreen()


# ==========================================================================
# W77 批3：压缩弹窗（复刻参考截图）
# ==========================================================================

# 源文件扩展名 → core.FORMATS 目标键：压缩保持源格式，只在源格式没有
# 对应压缩目标时（ppm/ico 等）落到 jpeg；jxl/jp2 走 ffmpeg 路径（无
# ffmpeg 时 core 会如实报错，不静默换格式）。
_COMP_FMT = {
    ".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".jpe": "jpeg",
    ".jfif": "jpeg", ".webp": "webp", ".avif": "avif", ".bmp": "bmp",
    ".tif": "tiff", ".tiff": "tiff", ".gif": "gif",
    ".jxl": "jxl", ".jp2": "jp2", ".j2k": "jp2",
    ".ppm": "png", ".pgm": "png", ".pbm": "png", ".dib": "bmp",
    ".ico": "png",
}


def _fmt_mb(mb: float) -> str:
    """MB 显示（W89）：1 位小数，整数去尾零——73.0→「73」、9.46→「9.5」。

    参考截图「73MB→9MB」按实际字节 /10^6 换算后走此格式。
    """
    s = f"{mb:.1f}"
    return s[:-2] if s.endswith(".0") else s


# 成功态主按钮「导出」（蓝色主样式；widget 级局部 QSS，随按钮文案一起换）
# W110①：原 #2f6fed/#3f7dff/#8fb1f7 字面量 → theme brand 令牌（hover 用
# brand-hover，禁用态自调深浅，避免浅色主题下浅蓝底白字）。
def _export_qss() -> str:
    return ("QPushButton{background:%s; color:%s; border:none;"
            " border-radius:4px; padding:6px 18px; font-weight:bold;}"
            " QPushButton:hover{background:%s;}"
            " QPushButton:disabled{background:%s; color:%s;}"
            % (_tok("brand"), _tok("ink", "#ffffff"), _tok("brand-hover"),
               _tok("brand-hover"), _tok("ink", "#ffffff")))


def _make_compress_tmp(prefix: str = "nkart_compress_") -> str:
    """W121 B5：可写兜底链建临时目录——系统 TEMP → %LOCALAPPDATA%\\Nkart\\tmp
    → exe 目录（frozen）/ cwd。逐级实建，回退记 warning（不再像旧版
    tempfile.mkdtemp 那样静默落到 exe 目录，只读 Program Files 直接失败）；
    全链失败抛 RuntimeError（消息带各级原因），由 _run 捕获显示。"""
    import logging
    import sys
    import tempfile
    log = logging.getLogger("nkart")
    cands: list[str] = []
    for k in ("TEMP", "TMP"):
        v = os.environ.get(k)
        if v and v not in cands:
            cands.append(v)
    la = os.environ.get("LOCALAPPDATA")
    if la:
        cands.append(os.path.join(la, "Qingshi", "tmp"))
        cands.append(os.path.join(la, "Nkart", "tmp"))  # 旧目录兜底
    if getattr(sys, "frozen", False):
        cands.append(os.path.dirname(os.path.abspath(sys.executable)))
    else:
        cands.append(os.getcwd())
    errs: list[str] = []
    for i, c in enumerate(cands):
        try:
            os.makedirs(c, exist_ok=True)
            d = tempfile.mkdtemp(prefix=prefix, dir=c)
            if i:
                log.warning("压缩临时目录回退到 %s（前序候选不可写：%s）",
                            d, "; ".join(errs))
            return d
        except OSError as e:
            errs.append(f"{c}: {e}")
    raise RuntimeError("无法创建压缩临时目录，已尝试：" + "; ".join(errs))


# W122：全局持有「正在跑的压缩线程」——应用退出时对话框可能先被销毁，
# 没有这层引用，QThread 会在运行中被 Python GC 掉 →
# 「QThread: Destroyed while thread is still running」直接崩。
_LIVE_THREADS: set = set()


def _shutdown_threads(timeout_ms: int = 5000) -> None:
    """应用退出前：取消所有还在跑的压缩线程并等它们收工。

    否则退出那一瞬 QThread 还在运行 → 「QThread: Destroyed while thread is
    still running」直接崩（Windows 上表现为闪退）。
    """
    threads = list(_LIVE_THREADS)
    for th in threads:
        try:
            th.request_cancel()
        except RuntimeError:
            pass
    for th in threads:
        try:
            th.wait(timeout_ms)
        except RuntimeError:
            pass
    _LIVE_THREADS.clear()


_QUIT_HOOKED = False


def _ensure_quit_hook() -> None:
    """把「退出前收线程」挂到 QApplication.aboutToQuit（全局只挂一次）。"""
    global _QUIT_HOOKED
    if _QUIT_HOOKED:
        return
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is None:
            return
        app.aboutToQuit.connect(_shutdown_threads)
        _QUIT_HOOKED = True
    except Exception:            # noqa: BLE001
        pass


class _CompressThread(QThread):
    """压缩后台线程（W122）——把 core.compress_to_size 挪出 UI 线程。

    旧实现（viewer.py 旧 1862/1866 行）靠 on_progress/should_cancel 里调
    ``QApplication.processEvents()`` 硬撑响应：64MP 大图上一次探测编码就要
    好几秒，事件循环在这几秒里根本抽不出来 → Windows 直接把窗口标成
    「未响应」（用户现场：卡在「压缩中…12%」9 分钟）。真正的解法是**别在
    UI 线程里干活**：

    - 压缩全跑在本线程，UI 线程始终可响应（取消钮随时可点、窗口可拖动）；
    - 进度用 Qt 信号回传（跨线程自动走队列连接，槽在 UI 线程执行）；
    - 取消用 ``threading.Event``：UI 线程 set 完立刻对工作线程可见，
      不再依赖 processEvents 抽事件。
    """

    progress = Signal(float, str)
    done = Signal(dict)

    def __init__(self, job, cancel_event: threading.Event, parent=None):
        super().__init__(parent)
        self._job = job
        self._cancel = cancel_event

    def request_cancel(self) -> None:
        """请求中止（UI 线程 → 工作线程）：threading.Event 跨线程立即可见。"""
        self._cancel.set()

    def run(self) -> None:
        """线程体：只碰 core 与临时目录，**不碰任何控件**。"""
        import core
        try:
            res = core.compress_to_size(
                self._job, progress=self.progress.emit,
                should_cancel=self._cancel.is_set)
        except core.Cancelled:
            self.done.emit({"ok": False, "cancelled": True, "dst": None,
                            "dst_size": 0, "message": "已取消，未生成文件"})
            return
        except Exception as e:                # noqa: BLE001
            self.done.emit({"ok": False, "cancelled": False, "dst": None,
                            "dst_size": 0, "message": str(e)})
            return
        self.done.emit({"ok": bool(res.ok), "cancelled": False,
                        "dst": res.dst if res.ok else None,
                        "dst_size": int(res.dst_size), "message": res.message})


class CompressDialog(QDialog):
    """压缩弹窗（W77 批3，W89 按参考截图优化）：目标大小（MB，10^6 字节）
    + 分辨率联动 + 进度/取消 + 成功态导出。

    行1「大小」：数值 + MB 单位下拉 + 「智能」钮（按原图 50% 向下取整到
    0.1MB、下限 0.1MB 写入数值框，tooltip「按原图自动建议」，旁边小字
    显示来源「原图 X MB → 建议 Y MB」）。数值只在点「智能」时重算，
    用户手改过的值跨重开保留（ImageViewer._compress_mb_cache）。

    行2「分辨率」：宽 × 高，锁链钮锁比例联动，初始 = 当前图尺寸；与原图
    相同时不传显式宽高（core 规则 A 下显式尺寸会锁死不许缩，反而压不
    到预算）。

    行3：状态行 + 「压缩…/导出」主钮 + 「取消」。
    - 压缩中：大小/单位/智能/分辨率/锁链全部禁用，主钮禁用，状态行滚动
      显示「压缩中…N%」；取消置标志中止（core 清理 .part/探测目录）。
    - 成功态（不弹 QMessageBox）：状态行绿色「✓ 已成功从 X MB 压缩至
      Y MB」（按实际字节换算），主钮变蓝色「导出」——QFileDialog 选位置
      （默认名走 core.convert_output_path 红线：源目录+<stem>_converted，
      不覆盖原图/已有），确认后把临时文件写到所选路径并关闭弹窗，看图页
      给非模态提示；导出前取消/关闭 → 删除临时文件，不留半成品。
    - 结果先落在系统临时目录（不写源目录），只有「导出」才落盘。
    """

    def __init__(self, src: str, src_w: int, src_h: int,
                 preset_mb: Optional[float] = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("图片压缩")
        self.setModal(True)
        self.src = src
        self.src_w = max(1, int(src_w))
        self.src_h = max(1, int(src_h))
        self._cancelled = False
        self._running = False
        self._cancel_event = threading.Event()   # W122：跨线程取消旗标
        self._thread: Optional[_CompressThread] = None
        self._block_link = False
        self.result: dict = {}
        self._progress_log: list[str] = []
        self._tmp_dir: Optional[str] = None   # W89：压缩结果临时目录（导出才落盘）
        self._tmp_path: Optional[str] = None

        root = QVBoxLayout(self)

        # 行1：大小 [数值] [MB] [智能] + 来源提示
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("大小"))
        self.spin_mb = QDoubleSpinBox()
        self.spin_mb.setRange(0.1, 10240.0)
        self.spin_mb.setDecimals(1)
        self.spin_mb.setSingleStep(0.1)
        self.spin_mb.setKeyboardTracking(False)
        self.spin_mb.setToolTip("目标体积（MB = 10^6 字节）")
        row1.addWidget(self.spin_mb)
        self.combo_unit = QComboBox()          # W89：单位下拉（对齐参考图）
        self.combo_unit.addItem("MB")
        self.combo_unit.setMaximumWidth(72)
        self.combo_unit.setToolTip("体积单位（MB = 10^6 字节）")
        row1.addWidget(self.combo_unit)
        self.btn_smart = QPushButton("智能")
        self.btn_smart.setToolTip("按原图自动建议")
        self.btn_smart.clicked.connect(self.smart_target)
        row1.addWidget(self.btn_smart)
        self.lbl_hint = QLabel("")
        row1.addWidget(self.lbl_hint, 1)
        root.addLayout(row1)

        # 行2：分辨率 宽 × 高（🔒 锁比例联动，初始 = 原图尺寸）
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("分辨率"))
        self.spin_w = QSpinBox()
        self.spin_w.setRange(1, 65535)
        self.spin_w.setKeyboardTracking(False)
        self.spin_w.setToolTip("输出宽度（像素）")
        self.spin_h = QSpinBox()
        self.spin_h.setRange(1, 65535)
        self.spin_h.setKeyboardTracking(False)
        self.spin_h.setToolTip("输出高度（像素）")
        self.btn_lock = QToolButton()
        self.btn_lock.setCheckable(True)
        self.btn_lock.setChecked(True)
        self.btn_lock.setText("\U0001F517")
        self.btn_lock.setToolTip("锁定宽高比例")
        row2.addWidget(self.spin_w)
        row2.addWidget(QLabel("×"))
        row2.addWidget(self.spin_h)
        row2.addWidget(self.btn_lock)
        row2.addWidget(QLabel(f"原图 {self.src_w}×{self.src_h}"))
        row2.addStretch(1)
        root.addLayout(row2)

        # 行3：压缩… / 取消 + 状态行
        row3 = QHBoxLayout()
        self.btn_go = QPushButton("压缩…")
        self.btn_go.clicked.connect(self._on_go)
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.clicked.connect(self._on_cancel)
        self.lbl_progress = QLabel("")
        row3.addWidget(self.btn_go)
        row3.addWidget(self.btn_cancel)
        row3.addWidget(self.lbl_progress, 1)
        root.addLayout(row3)

        # 联动（先接信号再设初值：初值与原图一致，联动结果自洽）
        self.spin_w.valueChanged.connect(self._on_w_changed)
        self.spin_h.valueChanged.connect(self._on_h_changed)
        self.spin_w.setValue(self.src_w)
        self.spin_h.setValue(self.src_h)

        # 目标体积初值：用户上次输入优先，否则按原图给建议
        try:
            self._src_mb = os.path.getsize(src) / 1_000_000.0
        except OSError:
            self._src_mb = 0.0
        if preset_mb and preset_mb > 0:
            self.spin_mb.setValue(min(float(preset_mb), 10240.0))
            self.lbl_hint.setText(f"上次目标 {preset_mb:.1f} MB")
        else:
            self.smart_target()

    # ---- 智能建议 ----
    def smart_target(self) -> None:
        """智能：原图体积的 50%，向下取整到 0.1MB，下限 0.1MB。"""
        sug = math.floor(self._src_mb * 0.5 * 10.0) / 10.0
        sug = max(0.1, sug)
        self.spin_mb.setValue(sug)
        self.lbl_hint.setText(
            f"原图 {self._src_mb:.1f} MB → 建议 {sug:.1f} MB")

    # ---- 分辨率联动 ----
    def _on_w_changed(self, w: int) -> None:
        if self._block_link or not self.btn_lock.isChecked():
            return
        self._block_link = True
        self.spin_h.setValue(
            max(1, int(round(w * self.src_h / float(self.src_w)))))
        self._block_link = False

    def _on_h_changed(self, h: int) -> None:
        if self._block_link or not self.btn_lock.isChecked():
            return
        self._block_link = True
        self.spin_w.setValue(
            max(1, int(round(h * self.src_w / float(self.src_h)))))
        self._block_link = False

    # ---- 执行 ----
    def _target_key(self) -> str:
        ext = os.path.splitext(self.src)[1].lower()
        return _COMP_FMT.get(ext, "jpeg")

    # ---- 执行：拆成「准备 / 压缩 / 收口」三段（W122）----
    def _prepare(self):
        """准备临时目录 + JobSpec（**在 UI 线程跑**：要读控件值）。"""
        import core
        # W89：先压到系统临时目录（不写源目录），「导出」时才落盘；
        # 取消/关闭即删，不留半成品。W121 B5：改走可写兜底链（不再静默
        # 落到 exe 目录）。
        self._cleanup_tmp()
        self._tmp_dir = _make_compress_tmp()
        key = self._target_key()
        dst = os.path.join(self._tmp_dir, f"result{core.format_ext(key)}")
        tw, th = self.spin_w.value(), self.spin_h.value()
        explicit = (tw != self.src_w or th != self.src_h)
        job = core.JobSpec(
            src=self.src, dst=dst, target=key,
            # MB = 10^6（口径与主界面「压到指定大小」一致）
            target_bytes=int(round(self.spin_mb.value() * 1_000_000)),
            target_width=tw if explicit else 0,
            target_height=th if explicit else 0,
            keep_ratio=True, strategy="balanced", quality=92,
        )
        return job

    @staticmethod
    def _compress(job, on_progress, should_cancel) -> dict:
        """跑 core.compress_to_size，返回结果字典（**不碰任何控件**）。

        纯计算 + 临时目录读写，UI 线程与后台线程都能调。
        """
        import core
        try:
            res = core.compress_to_size(job, progress=on_progress,
                                        should_cancel=should_cancel)
        except core.Cancelled:
            return {"ok": False, "cancelled": True, "dst": None,
                    "dst_size": 0, "message": "已取消，未生成文件"}
        except Exception as e:                # noqa: BLE001
            return {"ok": False, "cancelled": False, "dst": None,
                    "dst_size": 0, "message": str(e)}
        return {"ok": bool(res.ok), "cancelled": False,
                "dst": res.dst if res.ok else None,
                "dst_size": int(res.dst_size), "message": res.message}

    def _apply_result(self, result: dict) -> dict:
        """收口：写 self.result + 切成功态/失败态（**只在 UI 线程调**）。"""
        self.result = result
        if result.get("cancelled"):
            self.lbl_progress.setText("已取消（未生成文件）")
            self._cleanup_tmp()
        elif not result.get("ok"):
            self.lbl_progress.setText(f"失败：{result.get('message')}")
            self._cleanup_tmp()
        else:
            self._tmp_path = result.get("dst")
            self._enter_success()             # W89：成功态，不弹 QMessageBox
        return self.result

    def _enter_running(self) -> None:
        """进入「压缩中」态（大小/单位/智能/分辨率/锁链全灰，主钮灰）。"""
        self._running = True
        self.lbl_progress.setStyleSheet("")    # 清成功态绿色
        self.btn_go.setStyleSheet("")          # 清导出态蓝样式
        self.btn_go.setText("压缩…")
        self.btn_go.setEnabled(False)
        self._set_inputs_enabled(False)        # W89：压缩中输入项整体置灰

    def _leave_running(self) -> None:
        """退出「压缩中」态（恢复可编辑；成功态文案随后由 _apply_result 覆盖）。"""
        self._running = False
        self.btn_go.setEnabled(True)
        self.btn_go.setText("压缩…")
        self._set_inputs_enabled(True)

    def _run(self) -> dict:
        """**同步**执行压缩（不弹任何框，可测）：写 self.result 并返回。

        result = {"ok": bool, "cancelled": bool, "dst": str | None,
                  "dst_size": int, "message": str}
        取消 / 失败路径不留半成品（core 清理 .part 与探测目录）。

        W122：这条**同步**路径只给离线测试用（test_gui.py 的 W89 用例直接
        调它断言返回值）；界面上的「压缩…」按钮走 _run_async()——后台线程
        执行，UI 线程不阻塞。
        """
        self._cancel_event.clear()
        self._cancelled = False
        job = self._prepare()

        def on_progress(pct: float, stage: str) -> None:
            text = f"压缩中…{int(pct)}%"
            self._progress_log.append(text)
            # W89：进度上状态行；按钮保持「压缩…」文案并置灰（参考图 A）
            self.lbl_progress.setText(text)
            from PySide6.QtWidgets import QApplication
            QApplication.processEvents()    # 让「取消」随时可点（仅同步路径）

        def should_cancel() -> bool:
            from PySide6.QtWidgets import QApplication
            QApplication.processEvents()    # 搜索循环里也能响应取消
            return self._cancel_event.is_set()

        self._enter_running()
        try:
            result = self._compress(job, on_progress, should_cancel)
        finally:
            self._leave_running()
        return self._apply_result(result)

    # ---- W122：后台线程路径（界面真走的这条路）----
    def _run_async(self) -> None:
        """后台线程执行压缩：**立刻返回**，UI 线程不被压缩占住。

        进度/结果都靠信号回传（_on_progress / _on_done 在 UI 线程执行）。
        """
        self._cancel_event.clear()
        self._cancelled = False
        try:
            job = self._prepare()
        except Exception as e:                # noqa: BLE001
            self._apply_result({"ok": False, "cancelled": False, "dst": None,
                                 "dst_size": 0, "message": str(e)})
            return
        self._enter_running()
        self.lbl_progress.setText("压缩中…0%")
        _ensure_quit_hook()                    # W122：退出前收线程，别闪退
        thread = _CompressThread(job, self._cancel_event)
        thread.progress.connect(self._on_progress)
        thread.done.connect(self._on_done)
        thread.finished.connect(self._on_thread_finished)
        self._thread = thread
        _LIVE_THREADS.add(thread)            # W122：防运行中被 GC（见上面说明）
        thread.start()

    def _on_progress(self, pct: float, stage: str) -> None:
        """进度槽（UI 线程）：跨线程信号到达后才更新控件。"""
        try:
            text = f"压缩中…{int(pct)}%"
            self._progress_log.append(text)
            self.lbl_progress.setText(text)
        except RuntimeError:
            pass            # 对话框已被销毁（应用退出中），忽略

    def _on_done(self, result: dict) -> None:
        """结果槽（UI 线程）：收口 + 恢复可编辑。"""
        try:
            self._leave_running()
            self._apply_result(result)
            if not result.get("ok") and not result.get("cancelled"):
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.warning(self, "压缩失败",
                                    result.get("message") or "未知错误")
        except RuntimeError:
            pass            # 对话框已被销毁（应用退出中），忽略

    def _on_thread_finished(self) -> None:
        """线程收尾（UI 线程）：清引用 + 释放 QThread。"""
        try:
            thread = self._thread
            self._thread = None
        except RuntimeError:
            thread = None
        if thread is not None:
            _LIVE_THREADS.discard(thread)
            thread.deleteLater()

    # ---- 按钮 ----
    def _on_go(self) -> None:
        if self._running:
            return
        if self.result.get("ok") and self._tmp_path:
            self._export()                   # 成功态：主钮 =「导出」
            return
        self._run_async()                    # W122：后台线程跑，UI 不阻塞

    def _enter_success(self) -> None:
        """成功态（W89）：绿色成功行按实际字节换算 + 主钮变「导出」。"""
        res_mb = self.result["dst_size"] / 1_000_000.0
        self.lbl_progress.setStyleSheet(
            "color:%s; font-weight:bold;" % _tok("success-fg", "#3fb950"))
        self.lbl_progress.setText(
            f"✓ 已成功从 {_fmt_mb(self._src_mb)}MB 压缩至 "
            f"{_fmt_mb(res_mb)}MB")
        self.btn_go.setText("导出")
        self.btn_go.setEnabled(True)
        self.btn_go.setStyleSheet(_export_qss())

    def _export(self) -> None:
        """导出（W89）：QFileDialog 选位置（默认名走 convert_output_path
        红线），把临时结果写到所选路径，成功后关弹窗（看图页给提示）。"""
        import core
        import shutil
        from PySide6.QtWidgets import QFileDialog
        ext = core.format_ext(self._target_key())
        default = core.convert_output_path(self.src, ext)
        chosen, _ = QFileDialog.getSaveFileName(
            self, "导出压缩结果", default, f"图片 (*{ext})")
        if not chosen:
            return                          # 未选：留在成功态，可再点导出/取消
        chosen = os.path.abspath(chosen)
        if os.path.normcase(chosen) == os.path.normcase(
                os.path.abspath(self.src)):
            # 红线：用户选中原图 → 改写 _converted 名，绝不覆盖原图
            chosen = core.convert_output_path(self.src, ext)
        try:
            shutil.copyfile(self._tmp_path, chosen)
        except Exception as e:              # noqa: BLE001
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "导出", f"写入失败：{e}")
            return
        self.result["exported"] = chosen
        self._cleanup_tmp()
        self.accept()

    def _cleanup_tmp(self) -> None:
        """删临时压缩结果（W89）：取消/关闭/导出后不留半成品。"""
        if self._tmp_dir:
            import shutil
            shutil.rmtree(self._tmp_dir, ignore_errors=True)
        self._tmp_dir = None
        self._tmp_path = None

    def _set_inputs_enabled(self, on: bool) -> None:
        """压缩中输入项整体置灰（W89 参考图 A）：大小/单位/智能/分辨率/锁链。"""
        for w in (self.spin_mb, self.combo_unit, self.btn_smart,
                  self.spin_w, self.spin_h, self.btn_lock):
            w.setEnabled(on)

    def done(self, result) -> None:         # noqa: A003
        # 关闭/取消/导出完成统一收口：未导出的临时结果一律删除
        if not self.result.get("exported"):
            self._cleanup_tmp()
        super().done(result)

    def _on_cancel(self) -> None:
        if self._running:
            self._cancelled = True          # 下一个取消点中止，不留半成品
            self._cancel_event.set()        # W122：跨线程立即生效
            self.lbl_progress.setText("正在取消…")
            return
        self.reject()

    def reject(self) -> None:
        """运行中按 Esc：先请求中止，不直接关。

        W122：压缩已挪到后台线程，直接关会让临时目录被删掉、工作线程写
        失败（还可能撞上「QThread: Destroyed while thread is still
        running」）。所以运行中只请求取消，等它收工再关。
        """
        if self._running:
            self._cancelled = True
            self._cancel_event.set()
            self.lbl_progress.setText("正在取消…")
            return
        super().reject()

    def closeEvent(self, event) -> None:    # noqa: N802
        # 运行中点 ×：先请求中止，不直接关（避免半途弹框挂在已关窗口上）
        if self._running:
            self._cancelled = True
            self._cancel_event.set()        # W122：跨线程立即生效
            self.lbl_progress.setText("正在取消…")
            event.ignore()
            return
        if not self.result.get("exported"):
            self._cleanup_tmp()             # W89：关闭即删临时结果，不留半成品
        super().closeEvent(event)
