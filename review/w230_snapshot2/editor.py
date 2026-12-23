# -*- coding: utf-8 -*-
"""
编辑引擎（第 2 阶段 W6）——**纯逻辑，无 Qt 依赖**。

设计原则
--------
1. **输入/输出都是** ``PIL.Image.Image`` 或 ``numpy.ndarray``（HWC, uint8），
   所以 ``test.py`` 可以直接单元测试，不需要起界面。
2. **无损编辑**：编辑记录是 ``undo.Op`` 操作栈（见 ``undo.py``），
   不是位图快照。预览在**代理图**上重放，导出时用**全分辨率**重放同一份参数。
3. **大图策略**：超过 ``PROXY_THRESHOLD``（5000 万像素）的图，预览用降采样代理
   （不超过 ``PROXY_MAX``，1200 万像素），所有实时预览都发生在代理图上，
   导出才碰原图——30000×20000 这种量级不会因为每次拖滑杆就解码全图。

不引入任何新依赖（cv2 / scikit-image / rembg 都不可用），只用 Pillow + numpy。
"""
from __future__ import annotations

import math
import os
from typing import Iterable, Optional, Sequence, Union

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from undo import Op, UndoStack, replay

__all__ = [
    "Editor", "apply_op", "load_image", "make_proxy", "to_pil", "to_ndarray",
    "PROXY_THRESHOLD", "PROXY_MAX", "OP_LABELS",
]

#: 超过这个像素数就用代理图预览（Chief #W6 第 4 条）
PROXY_THRESHOLD = 50_000_000
#: 代理图的像素上限（12MP 足够 1080p~4K 预览，内存约 36MB）
PROXY_MAX = 12_000_000

ImageSource = Union[str, Image.Image, "np.ndarray"]  # noqa: F821（前向引用，惰性求值）


# ==========================================================================
# 基础转换
# ==========================================================================

def to_pil(img: ImageSource) -> Image.Image:
    """把路径 / ndarray 统一成 PIL Image（不改变像素值）。"""
    if isinstance(img, Image.Image):
        return img
    if isinstance(img, str):
        return load_image(img)
    import numpy as np  # 惰性 import：PIL/str 快路径不依赖 numpy

    if isinstance(img, np.ndarray):
        arr = img
        if arr.dtype != np.uint8:
            arr = np.clip(arr, 0, 255).astype(np.uint8)
        if arr.ndim == 2:
            return Image.fromarray(arr, mode="L")
        if arr.shape[2] == 4:
            return Image.fromarray(arr, mode="RGBA")
        return Image.fromarray(arr[:, :, :3], mode="RGB")
    raise TypeError(f"不支持的图像类型：{type(img).__name__}")


def to_ndarray(img: ImageSource) -> np.ndarray:
    """统一成 HWC uint8 ndarray（灰度图升为 HWC×1）。"""
    import numpy as np  # 惰性 import：模块导入不依赖 numpy

    im = to_pil(img)
    arr = np.asarray(im)
    if arr.ndim == 2:
        arr = arr[:, :, None]
    return arr


def load_image(path: str) -> Image.Image:
    """
    打开图片。JPEG 走 ``draft()`` 低内存快解（大图不炸内存），
    其余格式 Pillow 没有分块解码能力（不引新依赖的前提下），如实全量解码。
    """
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    im = Image.open(path)
    ext = os.path.splitext(path)[1].lower()
    if ext in (".jpg", ".jpeg", ".jpe", ".jfif"):
        try:
            im.draft("RGB", (4096, 4096))     # 只解到够预览的分辨率
        except Exception:                     # noqa: BLE001 — draft 失败就正常解
            pass
    im.load()
    return im


def make_proxy(im: Image.Image) -> tuple[Image.Image, bool]:
    """
    生成预览用代理图，返回 ``(代理图, 是否做了降采样)``。

    - ≤ 5000 万像素：原样返回（不做任何降采样）；
    - 超过 5000 万像素：等比缩到 ≤ 1200 万像素。
    """
    w, h = im.size
    px = w * h
    if px <= PROXY_THRESHOLD:
        return im, False
    scale = math.sqrt(PROXY_MAX / float(px))
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    return im.resize((nw, nh), Image.LANCZOS), True


def _parse_color(color) -> tuple[int, int, int, int]:
    """'#RRGGBB' / '#RGB' / (r,g,b) / (r,g,b,a) → RGBA。"""
    if isinstance(color, str):
        s = color.strip().lstrip("#")
        if len(s) == 3:
            s = "".join(ch * 2 for ch in s)
        if len(s) == 6:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), 255)
        if len(s) == 8:
            return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16),
                    int(s[6:8], 16))
        raise ValueError(f"无法解析颜色：{color!r}")
    seq = tuple(int(v) for v in color)
    if len(seq) == 3:
        return (seq[0], seq[1], seq[2], 255)
    if len(seq) == 4:
        return seq
    raise ValueError(f"无法解析颜色：{color!r}")


def _as_rgba(im: Image.Image) -> Image.Image:
    return im if im.mode == "RGBA" else im.convert("RGBA")


_FONT_CANDIDATES = [
    "C:/Windows/Fonts/msyh.ttc",       # 微软雅黑
    "C:/Windows/Fonts/msyhbd.ttc",      # 微软雅黑 粗
    "C:/Windows/Fonts/simhei.ttf",      # 黑体
    "C:/Windows/Fonts/simsun.ttc",      # 宋体
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/PingFang.ttc",
]


def load_font(name: Optional[str], size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """
    加载字体：优先用户指定的字体文件/族名，再退到系统里可用的中文字体，
    最后退到 Pillow 默认字体（不支持中文时会画成方框，调用方可见）。
    """
    size = max(1, int(size))
    candidates = []
    if name:
        candidates.append(name)
        for folder in (r"C:\Windows\Fonts", "/usr/share/fonts"):
            candidates.append(os.path.join(folder, name))
    if bold:
        candidates.append(r"C:\Windows\Fonts\msyhbd.ttc")
    candidates.extend(_FONT_CANDIDATES)
    for path in candidates:
        try:
            if os.path.exists(path):
                return ImageFont.truetype(path, size)
        except Exception:                     # noqa: BLE001
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                         # 老版本 Pillow 不接受 size
        return ImageFont.load_default()


# ==========================================================================
# 各类操作的实现（apply_op 是唯一入口）
# ==========================================================================

def apply_op(image: Image.Image, op: Op) -> Image.Image:
    """把一个操作应用到图上，返回新图（不修改入参）。"""
    fn = _OPS.get(op.kind)
    if fn is None:
        raise ValueError(f"未知的编辑操作：{op.kind}")
    return fn(image, op.params)


# ---- 几何 ----

def _op_crop(im: Image.Image, p: dict) -> Image.Image:
    """box = (left, top, right, bottom) 绝对像素坐标，右/下为开区间。"""
    left, top, right, bottom = (int(p["left"]), int(p["top"]),
                                int(p["right"]), int(p["bottom"]))
    w, h = im.size
    left = max(0, min(w - 1, left))
    top = max(0, min(h - 1, top))
    right = max(left + 1, min(w, right))
    bottom = max(top + 1, min(h, bottom))
    return im.crop((left, top, right, bottom))


def _op_rotate90(im: Image.Image, p: dict) -> Image.Image:
    angle = int(p.get("angle", 90)) % 360
    if angle == 0:
        return im.copy()
    # PIL 的 ROTATE_* 是逆时针；顺时针 90° = ROTATE_270
    return im.rotate(-angle, expand=True)


def _op_rotate(im: Image.Image, p: dict) -> Image.Image:
    """任意角度（顺时针为正），expand=True 并用透明/白色补角。"""
    angle = float(p.get("angle", 0))
    if not angle:
        return im.copy()
    fill = p.get("fill")
    if fill is None:
        fill = (0, 0, 0, 0) if im.mode == "RGBA" else (255, 255, 255)
    else:
        fill = _parse_color(fill)
    return im.rotate(-angle, expand=True, resample=Image.BICUBIC,
                     fillcolor=fill)


def _op_flip_h(im: Image.Image, p: dict) -> Image.Image:
    return im.transpose(Image.FLIP_LEFT_RIGHT)


def _op_flip_v(im: Image.Image, p: dict) -> Image.Image:
    return im.transpose(Image.FLIP_TOP_BOTTOM)


# ---- 调色（全部以 0 为中心，范围 -100..100，0 = 不动）----

def _factor(v: float) -> float:
    """-100..100 → 0..2（0=全无，100=两倍）。"""
    return max(0.0, 1.0 + float(v) / 100.0)


def _op_adjust(im: Image.Image, p: dict) -> Image.Image:
    out = im
    rgb = out.convert("RGB")

    b = float(p.get("brightness", 0) or 0)
    if b:
        rgb = ImageEnhance.Brightness(rgb).enhance(_factor(b))
    c = float(p.get("contrast", 0) or 0)
    if c:
        rgb = ImageEnhance.Contrast(rgb).enhance(_factor(c))
    s = float(p.get("saturation", 0) or 0)
    if s:
        rgb = ImageEnhance.Color(rgb).enhance(_factor(s))

    temp = float(p.get("temperature", 0) or 0)
    tint = float(p.get("tint", 0) or 0)
    hi = float(p.get("highlights", 0) or 0)
    sh = float(p.get("shadows", 0) or 0)
    if temp or tint or hi or sh:
        import numpy as np  # 惰性 import：仅色温/色调/高光阴影分支需要

        arr = np.asarray(rgb).astype(np.float32)
        if temp:                       # 正=偏暖（红↑蓝↓），负=偏冷
            k = temp / 200.0
            arr[:, :, 0] *= (1.0 + k)
            arr[:, :, 2] *= (1.0 - k)
        if tint:                       # 正=偏品红/绿？这里正=偏绿，负=偏品红
            k = tint / 200.0
            arr[:, :, 1] *= (1.0 + k)
            arr[:, :, 0] *= (1.0 - k * 0.5)
            arr[:, :, 2] *= (1.0 - k * 0.5)
        if hi or sh:
            lum = (arr[:, :, 0] * 0.299 + arr[:, :, 1] * 0.587
                   + arr[:, :, 2] * 0.114) / 255.0
            if hi:
                m = np.clip((lum - 0.5) * 2.0, 0.0, 1.0)[:, :, None]
                if hi > 0:
                    arr += (hi / 100.0) * m * (255.0 - arr)
                else:
                    arr += (hi / 100.0) * m * arr
            if sh:
                m = np.clip((0.5 - lum) * 2.0, 0.0, 1.0)[:, :, None]
                if sh > 0:
                    arr += (sh / 100.0) * m * (255.0 - arr)
                else:
                    arr += (sh / 100.0) * m * arr
        rgb = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")

    sharp = float(p.get("sharpness", 0) or 0)
    if sharp:
        if sharp > 0:
            rgb = rgb.filter(ImageFilter.UnsharpMask(
                radius=2, percent=int(sharp * 3), threshold=3))
        else:
            rgb = ImageEnhance.Sharpness(rgb).enhance(_factor(sharp))

    if im.mode == "RGBA":
        alpha = im.getchannel("A")
        out = rgb.convert("RGBA")
        out.putalpha(alpha)
    elif im.mode == "L":
        out = rgb.convert("L")
    else:
        out = rgb
    return out


# ---- 画笔类（沿轨迹盖章）----

def _stamp(size: int, hardness: float) -> np.ndarray:
    """生成 0..1 的圆形印章，hardness(0..1) 控制边缘羽化程度。"""
    import numpy as np  # 惰性 import：模块导入不依赖 numpy

    size = max(2, int(size))
    r = size / 2.0
    y, x = np.ogrid[:size, :size]
    d = np.sqrt((x - r + 0.5) ** 2 + (y - r + 0.5) ** 2) / r
    d = np.clip(d, 0.0, 1.0)
    hard = float(np.clip(hardness, 0.0, 1.0))
    # hard=1 → 硬边（1 内全 1）；hard=0 → 高斯样羽化
    a = np.clip((1.0 - d) / max(1e-6, 1.0 - hard), 0.0, 1.0) if hard < 1.0 \
        else (d < 1.0).astype(np.float32)
    return a.astype(np.float32)


def _stroke_points(p: dict) -> list[tuple[float, float]]:
    pts = p.get("points") or []
    return [(float(a), float(b)) for a, b in pts]


def _stroke_mask(shape_hw: tuple[int, int], p: dict) -> np.ndarray:
    """沿点轨迹盖章，返回与图同尺寸的 0..1 掩码（只在包围盒内计算）。"""
    import numpy as np  # 惰性 import：模块导入不依赖 numpy

    h, w = shape_hw
    pts = _stroke_points(p)
    if not pts:
        return np.zeros((h, w), np.float32)
    radius = max(1.0, float(p.get("size", 12)) / 2.0)
    hardness = float(p.get("hardness", 0.5))
    xs = [q[0] for q in pts]
    ys = [q[1] for q in pts]
    x0 = int(max(0, math.floor(min(xs) - radius - 2)))
    y0 = int(max(0, math.floor(min(ys) - radius - 2)))
    x1 = int(min(w, math.ceil(max(xs) + radius + 3)))
    y1 = int(min(h, math.ceil(max(ys) + radius + 3)))
    if x1 <= x0 or y1 <= y0:
        return np.zeros((h, w), np.float32)

    bw, bh = x1 - x0, y1 - y0
    stamp_n = max(2, int(math.ceil(radius * 2)) + 1)
    stamp = _stamp(stamp_n, hardness)
    acc = np.zeros((bh, bw), np.float32)

    # 点之间按半距补点，保证连续不掉段
    dense: list[tuple[float, float]] = [pts[0]]
    for i in range(1, len(pts)):
        ax, ay = pts[i - 1]
        bx, by = pts[i]
        dist = math.hypot(bx - ax, by - ay)
        step = max(1.0, radius * 0.5)
        n = int(dist // step)
        for k in range(1, n + 1):
            t = k / (n + 1)
            dense.append((ax + (bx - ax) * t, ay + (by - ay) * t))
        dense.append((bx, by))

    half = stamp_n // 2
    for (px, py) in dense:
        cx = int(round(px - x0))
        cy = int(round(py - y0))
        sx0 = cx - half
        sy0 = cy - half
        dx0 = max(0, -sx0)
        dy0 = max(0, -sy0)
        sx1 = min(bw, sx0 + stamp_n)
        sy1 = min(bh, sy0 + stamp_n)
        if sx1 <= sx0 + dx0 or sy1 <= sy0 + dy0:
            continue
        piece = stamp[dy0:dy0 + (sy1 - sy0), dx0:dx0 + (sx1 - sx0)]
        region = acc[sy0:sy1, sx0:sx1]
        np.maximum(region, piece, out=region)

    mask = np.zeros((h, w), np.float32)
    mask[y0:y1, x0:x1] = acc
    return mask


def _op_brush(im: Image.Image, p: dict) -> Image.Image:
    """画笔 / 橡皮擦（erase=True）。"""
    import numpy as np  # 惰性 import：模块导入不依赖 numpy

    arr = np.asarray(_as_rgba(im)).astype(np.float32)
    h, w = arr.shape[:2]
    mask = _stroke_mask((h, w), p)
    if not mask.any():
        return im.copy()
    opacity = float(np.clip(p.get("opacity", 1.0), 0.0, 1.0))
    a = (mask * opacity)[:, :, None]

    if p.get("erase"):
        # 有透明通道就擦透明；没有就当白底擦（与界面提示一致）
        if im.mode in ("RGBA", "LA", "P"):
            rgba = arr.copy()
            rgba[:, :, 3] *= (1.0 - a[:, :, 0])
            return Image.fromarray(np.clip(rgba, 0, 255).astype(np.uint8), "RGBA")
        color = np.array(_parse_color(p.get("color", "#FFFFFF"))[:3],
                         np.float32)
    else:
        color = np.array(_parse_color(p.get("color", "#000000"))[:3], np.float32)

    arr[:, :, :3] = arr[:, :, :3] * (1.0 - a) + color[None, None, :] * a
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    if im.mode != "RGBA":
        return out.convert(im.mode)
    return out


def _op_mosaic(im: Image.Image, p: dict) -> Image.Image:
    """马赛克：沿轨迹把区域像素化（块大小 = size）。"""
    import numpy as np  # 惰性 import：模块导入不依赖 numpy

    arr = np.asarray(_as_rgba(im)).copy()
    h, w = arr.shape[:2]
    mask = _stroke_mask((h, w), p)
    if not mask.any():
        return im.copy()
    block = max(2, int(p.get("size", 12)))
    ys, xs = np.nonzero(mask > 0.02)
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    sub = Image.fromarray(arr[y0:y1, x0:x1])
    bw = max(1, (x1 - x0) // block)
    bh = max(1, (y1 - y0) // block)
    small = sub.resize((bw, bh), Image.BOX)
    big = small.resize((x1 - x0, y1 - y0), Image.NEAREST)
    big_arr = np.asarray(big).astype(np.float32)
    m = mask[y0:y1, x0:x1][:, :, None]
    region = arr[y0:y1, x0:x1].astype(np.float32)
    arr[y0:y1, x0:x1] = np.clip(region * (1 - m) + big_arr * m, 0, 255)
    out = Image.fromarray(arr.astype(np.uint8), "RGBA")
    return out if im.mode == "RGBA" else out.convert(im.mode)


def _op_blur_brush(im: Image.Image, p: dict) -> Image.Image:
    """模糊涂抹：沿轨迹局部高斯模糊（画笔式打码）。"""
    import numpy as np  # 惰性 import：模块导入不依赖 numpy

    arr = np.asarray(_as_rgba(im)).copy()
    h, w = arr.shape[:2]
    mask = _stroke_mask((h, w), p)
    if not mask.any():
        return im.copy()
    radius = max(1.0, float(p.get("radius", p.get("size", 12) / 4.0)))
    blurred = np.asarray(im.convert("RGBA").filter(
        ImageFilter.GaussianBlur(radius=radius))).astype(np.float32)
    m = mask[:, :, None]
    arr = np.clip(arr.astype(np.float32) * (1 - m) + blurred * m, 0, 255)
    out = Image.fromarray(arr.astype(np.uint8), "RGBA")
    return out if im.mode == "RGBA" else out.convert(im.mode)


# ---- 文字 / 形状 ----

def _op_text(im: Image.Image, p: dict) -> Image.Image:
    out = _as_rgba(im).copy()
    draw = ImageDraw.Draw(out)
    font = load_font(p.get("font"), int(p.get("size", 32)),
                     bool(p.get("bold", False)))
    color = _parse_color(p.get("color", "#FFFFFF"))
    anchor = p.get("anchor", "lt")          # 左上 / 中心等，由界面给
    x = float(p.get("x", 0))
    y = float(p.get("y", 0))
    text = str(p.get("text", ""))
    stroke_w = int(p.get("stroke_width", 0) or 0)
    stroke_c = _parse_color(p.get("stroke_color", "#000000"))
    align = p.get("align", "left")
    kwargs = {}
    if stroke_w > 0:
        kwargs["stroke_width"] = stroke_w
        kwargs["stroke_fill"] = stroke_c
    if "\n" in text:
        draw.multiline_text((x, y), text, font=font, fill=color,
                            anchor=anchor, align=align, **kwargs)
    else:
        draw.text((x, y), text, font=font, fill=color, anchor=anchor, **kwargs)
    if im.mode != "RGBA":
        return out.convert(im.mode)
    return out


def _op_shape(im: Image.Image, p: dict) -> Image.Image:
    out = _as_rgba(im).copy()
    draw = ImageDraw.Draw(out)
    kind = str(p.get("kind", "rect"))
    x0, y0 = float(p.get("x0", 0)), float(p.get("y0", 0))
    x1, y1 = float(p.get("x1", 0)), float(p.get("y1", 0))
    width = max(1, int(p.get("width", 3)))
    color = _parse_color(p.get("color", "#FF0000"))
    fill = p.get("fill")
    fill_c = _parse_color(fill) if fill else None
    box = [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]

    if kind == "rect":
        draw.rectangle(box, outline=color, fill=fill_c, width=width)
    elif kind == "ellipse":
        draw.ellipse(box, outline=color, fill=fill_c, width=width)
    elif kind == "line":
        draw.line([x0, y0, x1, y1], fill=color, width=width)
    elif kind == "arrow":
        draw.line([x0, y0, x1, y1], fill=color, width=width)
        ang = math.atan2(y1 - y0, x1 - x0)
        head = max(6.0, width * 4.0)
        for sign in (+1, -1):
            a = ang + sign * math.radians(24)
            draw.line([x1, y1,
                       x1 - head * math.cos(a), y1 - head * math.sin(a)],
                      fill=color, width=width)
    else:
        raise ValueError(f"未知形状：{kind}")
    if im.mode != "RGBA":
        return out.convert(im.mode)
    return out


def _op_resize(im: Image.Image, p: dict) -> Image.Image:
    w = int(p.get("width", 0))
    h = int(p.get("height", 0))
    if w <= 0 and h <= 0:
        return im.copy()
    if w <= 0:
        w = max(1, round(im.width * (h / im.height)))
    if h <= 0:
        h = max(1, round(im.height * (w / im.width)))
    return im.resize((max(1, w), max(1, h)), Image.LANCZOS)


def _op_canvas(im: Image.Image, p: dict) -> Image.Image:
    """画布扩展/裁剪：新尺寸 + 颜色 + 对齐锚点（c/lt/…）。"""
    w = int(p.get("width", im.width))
    h = int(p.get("height", im.height))
    color = _parse_color(p.get("color", "#FFFFFF"))
    anchor = str(p.get("anchor", "c"))
    canvas = Image.new("RGBA", (max(1, w), max(1, h)), color)
    dx = dy = 0
    if "l" in anchor:
        dx = 0
    elif "r" in anchor:
        dx = max(0, w - im.width)
    else:
        dx = max(0, (w - im.width) // 2)
    if "t" in anchor:
        dy = 0
    elif "b" in anchor:
        dy = max(0, h - im.height)
    else:
        dy = max(0, (h - im.height) // 2)
    canvas.alpha_composite(_as_rgba(im), (dx, dy))
    if im.mode == "RGBA":
        return canvas
    return canvas.convert(im.mode)


def _op_filter(im: Image.Image, p: dict) -> Image.Image:
    name = str(p.get("name", ""))
    radius = float(p.get("radius", 4))
    if name == "gaussian_blur":
        return im.filter(ImageFilter.GaussianBlur(radius=radius))
    if name == "sharpen":
        return im.filter(ImageFilter.UnsharpMask(
            radius=radius, percent=int(p.get("percent", 150)), threshold=3))
    if name == "denoise":                     # 中值滤波，去椒盐噪点
        k = max(3, int(p.get("size", 3)) | 1)
        return im.filter(ImageFilter.MedianFilter(size=k))
    if name in ("auto_contrast", "auto_wb"):
        rgb = im.convert("RGB")
        if name == "auto_contrast":
            from PIL import ImageOps
            rgb = ImageOps.autocontrast(rgb, cutoff=int(p.get("cutoff", 1)))
        else:                                  # 灰度世界白平衡
            import numpy as np  # 惰性 import：模块导入不依赖 numpy

            # W63 P1：rgb 是 PIL Image，没有 .astype —— 必须先 np.asarray
            arr = np.asarray(rgb).astype(np.float32)
            mean = arr.reshape(-1, 3).mean(axis=0) + 1e-6
            gray = mean.mean()
            arr *= (gray / mean)[None, None, :]
            rgb = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
        if im.mode == "RGBA":
            out = rgb.convert("RGBA")
            out.putalpha(im.getchannel("A"))
            return out
        return rgb.convert(im.mode) if im.mode != "RGB" else rgb
    raise ValueError(f"未知滤镜：{name}")


_OPS = {
    "crop": _op_crop,
    "rotate90": _op_rotate90,
    "rotate": _op_rotate,
    "flip_h": _op_flip_h,
    "flip_v": _op_flip_v,
    "adjust": _op_adjust,
    "brush": _op_brush,
    "mosaic": _op_mosaic,
    "blur_brush": _op_blur_brush,
    "text": _op_text,
    "shape": _op_shape,
    "resize": _op_resize,
    "canvas": _op_canvas,
    "filter": _op_filter,
}


# ==========================================================================
# 会话：原图 + 操作栈 + 代理图
# ==========================================================================

class Editor:
    """
    编辑会话：持有**原图**与**操作栈**，预览走代理，导出才合成全分辨率。

    用法::

        ed = Editor("big.png")
        ed.apply("crop", left=10, top=10, right=900, bottom=700)
        ed.apply("adjust", brightness=20, contrast=10)
        preview = ed.preview()          # ndarray，给界面显示
        ed.save("out.jpg", quality=95)  # 全分辨率重放后落盘
        ed.undo()                       # 「已撤销：调色」
    """

    def __init__(self, source: ImageSource, *, keep_proxy: bool = True):
        if isinstance(source, str):
            self.path = source
            full = load_image(source)
        else:
            self.path = ""
            full = to_pil(source)
        self.full = full
        self.stack = UndoStack(limit=100)
        self._proxy: Optional[Image.Image] = None
        self._proxy_dirty = True
        if keep_proxy:
            self._proxy, _ = make_proxy(full)
        else:
            self._proxy = full

    # ---- 属性 ----
    @property
    def size(self) -> tuple[int, int]:
        """原图（全分辨率）尺寸。"""
        return self.full.size

    @property
    def preview_size(self) -> tuple[int, int]:
        return self._proxy.size

    @property
    def is_proxied(self) -> bool:
        return self._proxy is not self.full

    @property
    def can_undo(self) -> bool:
        return self.stack.can_undo

    @property
    def can_redo(self) -> bool:
        return self.stack.can_redo

    @property
    def history(self) -> list[str]:
        return self.stack.undo_labels

    # ---- 操作 ----
    def apply(self, op_kind: str, label: str = "", **params) -> str:
        """记录一步操作并返回中文提示（如「裁剪」）。

        形参 ``op_kind`` 不能叫 ``kind``：形状操作的参数里就有 ``kind=``，
        撞名会让 ``apply("shape", kind="rect", ...)`` 报 multiple values。
        """
        op = Op(kind=op_kind, params=params, label=label)
        apply_op(self._proxy, op)          # 立刻校验参数是否可用
        self.stack.push(op)
        self._proxy_dirty = True
        return op.label

    def undo(self) -> Optional[str]:
        msg, _ = self.stack.undo()
        if msg:
            self._proxy_dirty = True
        return msg

    def redo(self) -> Optional[str]:
        msg, _ = self.stack.redo()
        if msg:
            self._proxy_dirty = True
        return msg

    def clear_history(self) -> None:
        self.stack.clear()

    # ---- 渲染 ----
    def _render_on(self, base: Image.Image) -> Image.Image:
        return replay(base, self.stack.ops, apply_op)

    def preview(self) -> np.ndarray:
        """代理图上重放全部操作 → HWC uint8，给界面实时显示。"""
        if self._proxy_dirty or self._proxy is None:
            self._proxy = make_proxy(self.full)[0] if self._proxy is None \
                else self._proxy
            self._proxy_dirty = False
        out = self._render_on(self._proxy)
        return to_ndarray(out)

    def render(self) -> Image.Image:
        """全分辨率重放（保存/导出用）。"""
        return self._render_on(self.full)

    # ---- 保存 ----
    def save(self, path: str, *, quality: int = 95, optimize: bool = True,
             **kwargs) -> dict:
        """
        全分辨率重放后保存。格式按扩展名推断，PNG/JPG/WebP 都支持；
        返回 ``{path, size, width, height, format}``。
        """
        img = self.render()
        ext = os.path.splitext(path)[1].lower()
        fmt = {"jpg": "JPEG", ".jpeg": "JPEG", ".jfif": "JPEG"}.get(
            ext.lstrip("."), None)
        if fmt is None:
            fmt = Image.registered_extensions().get(ext, "PNG").upper() \
                if ext else "PNG"
        fmt = {"JPG": "JPEG"}.get(fmt, fmt)

        save_kw = dict(kwargs)
        if fmt in ("JPEG", "WEBP", "AVIF"):
            if img.mode in ("RGBA", "LA", "P") and fmt == "JPEG":
                img = img.convert("RGB")     # JPEG 不吃透明
            save_kw.setdefault("quality", int(quality))
            save_kw.setdefault("optimize", bool(optimize))
        elif fmt == "PNG":
            save_kw.setdefault("optimize", True)

        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        img.save(path, format=fmt, **save_kw)
        return {
            "path": path,
            "size": os.path.getsize(path),
            "width": img.width,
            "height": img.height,
            "format": fmt,
        }

    def close(self) -> None:
        self.full.close()
        self._proxy = None
