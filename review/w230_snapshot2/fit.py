# -*- coding: utf-8 -*-
"""
智能比例适配（N2，#W14）——纯逻辑，无 Qt，只用 PIL / numpy。

硬规则（#W14 二·N2）：
- 目标比例与源图不同时三种模式三选一，**默认不拉伸**；
- 代码里不得走「resize 到非等比」的路径（除非用户显式点高级自定义
  且二次确认——该开关在 app 层，本模块不提供拉伸实现）；
- 补边/裁切后仍是等比缩放，不产生变形。

三种模式：
    edge  补边（边缘色扩展）：取源图四边像素颜色向外延伸
    blur  补边（模糊背景）：源图放大模糊后铺满，主体居中叠加
    crop  智能裁切：按边缘能量居中偏移裁切，保住主体
"""
from __future__ import annotations

from PIL import Image, ImageFilter

MODES = ("edge", "blur", "crop")

MODE_NAMES = {
    "edge": "补边（边缘延伸）",
    "blur": "补边（模糊背景）",
    "crop": "智能裁切",
}


def ratio_close(w1: int, h1: int, w2: int, h2: int, tol: float = 0.01) -> bool:
    """两个宽高比是否一致（相对误差 ≤ tol）。"""
    if not (w1 and h1 and w2 and h2):
        return True
    return abs((w1 / h1) / (w2 / h2) - 1.0) <= tol


def needs_fit(src_w: int, src_h: int, target_w: int, target_h: int) -> bool:
    """比例不同才需要适配；没给目标尺寸也不需要。

    W50/F2：整数叉乘精确判定，不再走 1% 容差（1501×1500→1500×1500 这类
    平台硬比例尺寸差必须触发适配，否则产物不是精确目标尺寸会被平台拒收）。
    """
    if target_w <= 0 or target_h <= 0 or src_w <= 0 or src_h <= 0:
        return False
    return src_w * target_h != target_w * src_h


def _canvas_contain(src_w: int, src_h: int, target_w: int, target_h: int) -> tuple[int, int]:
    """
    与目标同比例、且能完整容纳源图的最小画布（补边模式用）。
    只增不减：源图整张放进去，一个像素都不裁。
    """
    tr = target_w / target_h
    if src_w / src_h < tr:
        # 源图更「瘦」→ 宽度补足
        cw = int(round(src_h * tr))
        ch = src_h
        if cw < src_w:
            cw = src_w
            ch = int(round(cw / tr))
    else:
        # 源图更「扁」→ 高度补足
        ch = int(round(src_w / tr))
        cw = src_w
        if ch < src_h:
            ch = src_h
            cw = int(round(ch * tr))
    # 圆整后仍可能差 1px 比例，按目标比例再对齐一次（保证画布比例精确）
    if abs(cw / ch - tr) > 0.001:
        if cw / ch < tr:
            cw = int(round(ch * tr))
        else:
            ch = int(round(cw / tr))
    # W50/F8：等比放大目标时源图目标比例盒可能小于目标尺寸，
    # 画布按目标比例放大到不小于目标（补边只增不减，源图像素不裁不缩）。
    if cw < target_w or ch < target_h:
        k = max(target_w / cw, target_h / ch)
        cw = max(target_w, int(round(cw * k)))
        ch = max(target_h, int(round(ch * k)))
    return max(1, cw), max(1, ch)


def _replicate(im: Image.Image, size: tuple[int, int]) -> Image.Image:
    """把整图（1×N 或 N×1 的边）最近邻拉伸到 size——纯复制，无插值过渡。"""
    if size[0] <= 0 or size[1] <= 0:
        return None
    return im.resize(size, Image.NEAREST)


def fit_edge_color(im: Image.Image, target_w: int, target_h: int) -> Image.Image:
    """
    补边（边缘色扩展）：四边像素颜色向外延伸，源图居中不动、不缩放。
    实现：取最左/最右一列、最上/最下一行做最近邻复制成条，拼四边+四角。
    """
    sw, sh = im.size
    cw, ch = _canvas_contain(sw, sh, target_w, target_h)
    if (cw, ch) == (sw, sh):
        return im
    ox, oy = (cw - sw) // 2, (ch - sh) // 2
    right_w = cw - ox - sw
    bottom_h = ch - oy - sh
    canvas = Image.new(im.mode, (cw, ch))
    canvas.paste(im, (ox, oy))
    # 左右条（含上下角）：1 列 → 整高
    if ox > 0:
        col = im.crop((0, 0, 1, sh))
        canvas.paste(_replicate(col, (ox, sh)), (0, oy))
        if oy > 0:  # W50/A1：零高度角条会得到 None，直接跳过（源图已顶到上边）
            canvas.paste(_replicate(im.crop((0, 0, 1, 1)), (ox, oy)), (0, 0))
        if bottom_h > 0:
            canvas.paste(
                _replicate(im.crop((0, sh - 1, 1, sh)), (ox, bottom_h)),
                (0, oy + sh))
    if right_w > 0:
        col = im.crop((sw - 1, 0, sw, sh))
        canvas.paste(_replicate(col, (right_w, sh)), (ox + sw, oy))
        if oy > 0:  # W50/A1：同左上角，零高度角条跳过
            canvas.paste(
                _replicate(im.crop((sw - 1, 0, sw, 1)), (right_w, oy)),
                (ox + sw, 0))
        if bottom_h > 0:
            canvas.paste(
                _replicate(im.crop((sw - 1, sh - 1, sw, sh)),
                           (right_w, bottom_h)),
                (ox + sw, oy + sh))
    # 上下条（源图宽度范围内；四角已被左右条覆盖）
    if oy > 0:
        row = im.crop((0, 0, sw, 1))
        canvas.paste(_replicate(row, (sw, oy)), (ox, 0))
    if bottom_h > 0:
        row = im.crop((0, sh - 1, sw, sh))
        canvas.paste(_replicate(row, (sw, bottom_h)), (ox, oy + sh))
    return canvas


def fit_blur_bg(im: Image.Image, target_w: int, target_h: int) -> Image.Image:
    """
    补边（模糊背景）：源图等比放大模糊后铺满画布，原图等比缩放居中叠加。
    背景与前景都只走等比缩放，无变形。
    """
    sw, sh = im.size
    cw, ch = _canvas_contain(sw, sh, target_w, target_h)
    if (cw, ch) == (sw, sh):
        return im
    base = im.convert("RGB") if im.mode not in ("RGB", "L") else im
    # 背景：等比放大到铺满画布（cover），再高斯模糊（透明区按不透明处理）
    scale = max(cw / sw, ch / sh)
    bw, bh = max(1, int(round(sw * scale))), max(1, int(round(sh * scale)))
    bg = base.resize((bw, bh), Image.LANCZOS)
    left = (bw - cw) // 2
    top = (bh - ch) // 2
    bg = bg.crop((left, top, left + cw, top + ch))
    bg = bg.filter(ImageFilter.GaussianBlur(radius=max(8, min(cw, ch) // 25)))
    # 前景：保持原模式等比缩放居中（contain，不超出画布）。
    # W50/F8：目标大于原图时画布会 growth，前景保持自然像素尺寸居中（只补边不放大）。
    fg_scale = min(1.0, cw / sw, ch / sh)
    fw, fh = max(1, int(round(sw * fg_scale))), max(1, int(round(sh * fg_scale)))
    fg = im.resize((fw, fh), Image.LANCZOS)
    pos = ((cw - fw) // 2, (ch - fh) // 2)
    if fg.mode == "RGBA" and bg.mode != "RGBA":
        bg = bg.convert("RGBA")
    bg.paste(fg, pos, fg if fg.mode in ("RGBA", "LA") else None)
    return bg


def _energy_crop_offset(im: Image.Image, crop_w: int, crop_h: int) -> tuple[int, int]:
    """
    按边缘能量求裁切窗口偏移：窗口中心尽量对准能量质心，越界则贴边。
    返回 (left, top)。
    """
    import numpy as np  # 惰性 import：仅此函数需要，模块导入不依赖 numpy

    sw, sh = im.size
    g = im.convert("L")
    edges = g.filter(ImageFilter.FIND_EDGES)
    arr = np.asarray(edges, dtype=np.float64)
    max_x = sw - crop_w
    max_y = sh - crop_h
    left = top = 0
    if max_x > 0:
        col_e = arr.sum(axis=0)
        total = col_e.sum()
        if total > 0:
            cx = float((col_e * np.arange(sw)).sum() / total)
            left = int(round(cx - crop_w / 2))
        left = max(0, min(max_x, left))
    if max_y > 0:
        row_e = arr.sum(axis=1)
        total = row_e.sum()
        if total > 0:
            cy = float((row_e * np.arange(sh)).sum() / total)
            top = int(round(cy - crop_h / 2))
        top = max(0, min(max_y, top))
    return left, top


def fit_smart_crop(im: Image.Image, target_w: int, target_h: int) -> Image.Image:
    """
    智能裁切：裁到目标比例，窗口按边缘能量质心偏移保住主体。
    裁切只减不增，绝不缩放（后续由编码路径等比缩放到输出尺寸）。
    """
    sw, sh = im.size
    tr = target_w / target_h
    if sw / sh > tr:
        crop_w = max(1, int(round(sh * tr)))
        crop_h = sh
    else:
        crop_w = sw
        crop_h = max(1, int(round(sw / tr)))
    crop_w = min(crop_w, sw)
    crop_h = min(crop_h, sh)
    left, top = _energy_crop_offset(im, crop_w, crop_h)
    return im.crop((left, top, left + crop_w, top + crop_h))


_FITTERS = {
    "edge": fit_edge_color,
    "blur": fit_blur_bg,
    "crop": fit_smart_crop,
}


def apply_fit(mode: str, im: Image.Image,
              target_w: int, target_h: int) -> Image.Image:
    """
    应用一种适配模式，返回与目标比例一致的图（±1px 圆整）。
    模式未知或不需要适配时原样返回——**绝不**走非等比 resize。
    """
    # W50/F8：目标超过原图时即使等比也要走适配——补边画布会 growth 到目标，
    # 主体保持自然像素尺寸（否则这里直接 return，引擎会把源图整体放大）。
    if mode not in _FITTERS:
        return im
    if not needs_fit(im.width, im.height, target_w, target_h) \
            and not (target_w > im.width or target_h > im.height):
        return im
    out = _FITTERS[mode](im, target_w, target_h)
    # 兜底：任何模式产出后比例仍差 >1%（理论上不会），原样返回而不是拉伸
    if not ratio_close(out.width, out.height, target_w, target_h):
        return im
    return out


def fit_size(src_w: int, src_h: int, target_w: int, target_h: int,
             mode: str) -> tuple[int, int]:
    """
    适配后的「源尺寸」（用于输出尺寸计算）：
    edge/blur → 容纳画布尺寸；crop → 裁切后尺寸；不需要适配 → 原尺寸。
    与 apply_fit 的几何完全一致（同一套几何函数），供 core 在解码前定 out 尺寸。
    """
    if mode not in _FITTERS or not needs_fit(src_w, src_h, target_w, target_h):
        return src_w, src_h
    if mode in ("edge", "blur"):
        return _canvas_contain(src_w, src_h, target_w, target_h)
    tr = target_w / target_h
    if src_w / src_h > tr:
        return max(1, int(round(src_h * tr))), src_h
    return src_w, max(1, int(round(src_w / tr)))


def clamp_no_upscale(src_w: int, src_h: int,
                     target_w: int, target_h: int) -> tuple[int, int, bool]:
    """
    只缩不放判定（N3）：返回 ``(输出宽, 输出高, 是否会放大)``。

    - 目标任一边大于源图 → ``enlarged=True``，默认动作 = 按原尺寸输出
      （返回源图尺寸，不放大）；
    - 否则返回目标尺寸，``enlarged=False``。
    调用方拿到 enlarged=True 时必须弹警告，用户选「仍然放大」才用目标尺寸。
    """
    if target_w <= 0 or target_h <= 0:
        return src_w, src_h, False
    if target_w > src_w or target_h > src_h:
        return src_w, src_h, True
    return target_w, target_h, False
