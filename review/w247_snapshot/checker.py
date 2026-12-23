# -*- coding: utf-8 -*-
"""
主图体检（#W215 / #W216）——纯函数检测核（无 Qt、零新依赖）。

依据 design\\主图检测-实施规划-2026-12-22.md §7：
  ① 纯白底判定：边缘采样带（宽 max(4px, min(w,h)*2%)）+ 容差带
     （r,g,b >= 248 且通道差 <= 3）；近白占比 >=98% PASS / 95-98% WARN / <95% FAIL；
     透明图先合白底再判（与 core.py:827 _flatten_alpha 同口径）。
  ② 最长边两档：>=1000 / >=1600 三态（阈值可配，默认亚马逊口径）；
     >10000 另报 WARN（亚马逊硬上限）。
  ③ 宽高比：目标比从预设 ratio 字段读（1:1 / 3:4 / 4:3 / 750:352…），
     abs(实际比/目标比 - 1) <= 0.01 判 PASS。
  ④ 文字检出（B 档慢检，默认关）：RapidOCR 引擎单例复用
     （viewer._ocr_detect → _ocr_extract._engine），score>=0.5 且框面积>=0.1%
     才计入「检出文字 N 处」，只报数量不拦截、不做水印语义。

所有 check 函数只读源文件，绝不改写/覆盖原图。
"""
from __future__ import annotations

import math
from typing import Any, Callable, Optional

import numpy as np
from PIL import Image

# ---- 阈值常量（§7.1 口径） ----
WHITE_MIN = 248            # r,g,b 均 >= 248 视为近白
CHANNEL_DIFF_MAX = 3       # 通道间最大差 <= 3（偏灰偏色不算纯白）
WHITE_PASS = 0.98          # 近白占比 >= 98% PASS
WHITE_WARN = 0.95          # 95-98% WARN，<95% FAIL
BAND_MIN = 4               # 边缘采样带最小宽度（px）
BAND_FRAC = 0.02           # 边缘采样带宽 = min(w,h) * 2%
WHITE_PROXY_MAX = 512      # 白底判定在最长边 512 的代理图上做（速度）
LONG_EDGE_MIN = 1000       # 缩放下限硬门槛
LONG_EDGE_BEST = 1600      # 推荐（亚马逊最优）
LONG_EDGE_MAX = 10000      # 硬上限
RATIO_TOL = 0.01           # 宽高比容差 1%
TEXT_SCORE_MIN = 0.5       # OCR 置信度下限
TEXT_AREA_MIN = 0.001      # 文字框面积占图 >= 0.1% 才计

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"
_ICON = {PASS: "✓", WARN: "⚠", FAIL: "✗"}


def icon(verdict: str) -> str:
    """把 PASS/WARN/FAIL 映射为结果表徽章字符。"""
    return _ICON.get(verdict, "·")


def merge_verdicts(verdicts) -> str:
    """多检测项合并：任一 FAIL → FAIL；否则任一 WARN → WARN；全 PASS → PASS。"""
    vs = list(verdicts)
    if FAIL in vs:
        return FAIL
    if WARN in vs:
        return WARN
    return PASS


def _flatten_white(im: Image.Image) -> Image.Image:
    """与 core.py:827 _flatten_alpha 同口径：带 alpha 的图合到白底。"""
    if im.mode in ("RGBA", "LA", "PA"):
        rgba = im.convert("RGBA")
        base = Image.new("RGB", im.size, (255, 255, 255))
        base.paste(rgba, mask=rgba.split()[-1])
        return base
    if im.mode == "P":
        if "transparency" in im.info:
            rgba = im.convert("RGBA")
            base = Image.new("RGB", im.size, (255, 255, 255))
            base.paste(rgba, mask=rgba.split()[-1])
            return base
        return im.convert("RGB")
    if im.mode != "RGB":
        return im.convert("RGB")
    return im


def white_share(im: Image.Image) -> float:
    """边缘采样带上「近白像素」占比（0.0~1.0）。纯函数，不改源图。"""
    rgb = _flatten_white(im)
    if rgb.width > WHITE_PROXY_MAX or rgb.height > WHITE_PROXY_MAX:
        copy = rgb.copy()
        copy.thumbnail((WHITE_PROXY_MAX, WHITE_PROXY_MAX), Image.LANCZOS)
        rgb = copy
    w, h = rgb.size
    band = max(BAND_MIN, int(min(w, h) * BAND_FRAC))
    band = min(band, w // 2, h // 2)
    arr = np.asarray(rgb, dtype=np.uint8)
    mask = np.zeros((h, w), dtype=bool)
    mask[:band, :] = True
    mask[-band:, :] = True
    mask[:, :band] = True
    mask[:, -band:] = True
    px = arr[mask]
    if px.size == 0:
        return 0.0
    r = px[:, 0].astype(np.int16)
    g = px[:, 1].astype(np.int16)
    b = px[:, 2].astype(np.int16)
    near = (r >= WHITE_MIN) & (g >= WHITE_MIN) & (b >= WHITE_MIN)
    diff = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
    near &= diff <= CHANNEL_DIFF_MAX
    return float(near.mean())


def check_white(im: Image.Image) -> dict:
    """纯白底判定：返回 {kind, status, value(占比), icon, reason}。"""
    share = white_share(im)
    if share >= WHITE_PASS:
        status = PASS
        reason = f"边缘近白占比 {share:.1%}（≥98%）"
    elif share >= WHITE_WARN:
        status = WARN
        reason = f"背景疑似浅灰/渐变底：边缘近白占比 {share:.1%}（95%-98%）"
    else:
        status = FAIL
        reason = f"背景非纯白或商品出血到边缘：边缘近白占比 {share:.1%}（<95%）"
    return {"kind": "white", "status": status, "value": share,
            "icon": icon(status), "reason": reason}


def check_long_edge(w: int, h: int, min_edge: int = LONG_EDGE_MIN,
                    best_edge: int = LONG_EDGE_BEST,
                    max_edge: int = LONG_EDGE_MAX) -> dict:
    """最长边两档：<min FAIL / min..best WARN / >=best PASS / >max WARN。"""
    long_edge = max(int(w), int(h))
    if long_edge < min_edge:
        status = FAIL
        reason = f"最长边 {long_edge}px 不足 {min_edge}px"
    elif long_edge < best_edge:
        status = WARN
        reason = f"最长边 {long_edge}px 达标（≥{min_edge}）但未达 {best_edge}px，无法启用缩放"
    elif long_edge > max_edge:
        status = WARN
        reason = f"最长边 {long_edge}px 超过上限 {max_edge}px"
    else:
        status = PASS
        reason = f"最长边 {long_edge}px（≥{best_edge}）"
    return {"kind": "long_edge", "status": status, "value": long_edge,
            "icon": icon(status), "reason": reason}


def _ratio_tuple(ratio: str) -> tuple[int, int]:
    r = (ratio or "").strip()
    if not r:
        return 0, 0
    try:
        a, b = r.split(":")
        aw, bh = int(a), int(b)
        if aw <= 0 or bh <= 0:
            return 0, 0
        return aw, bh
    except (ValueError, AttributeError):
        return 0, 0


def check_ratio(w: int, h: int, ratio: str = "1:1") -> dict:
    """宽高比检查：abs(实际比/目标比 - 1) <= 1% 判 PASS。"""
    tw, th = _ratio_tuple(ratio)
    if not tw or not th or h <= 0:
        return {"kind": "ratio", "status": PASS, "value": 0.0,
                "icon": icon(PASS), "reason": "未指定目标比例，跳过"}
    target = tw / float(th)
    actual = w / float(h)
    rel = abs(actual - target) / target
    if rel <= RATIO_TOL:
        status = PASS
        reason = f"宽高比 {w}:{h} 符合目标 {ratio}"
    else:
        status = FAIL
        reason = f"宽高比不符：实际 {w}:{h}（{w}×{h}），目标 {ratio}"
    return {"kind": "ratio", "status": status, "value": rel,
            "icon": icon(status), "reason": reason}


def _box_area(box) -> float:
    """四点多边形（RapidOCR 框）面积。"""
    try:
        pts = [(float(p[0]), float(p[1])) for p in box]
    except Exception:
        return 0.0
    area = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        area += x1 * y2 - x2 * y1
    return abs(area) / 2.0


def check_text(path: str, ocr: Optional[Callable[[str], Any]] = None) -> dict:
    """B 档文字/水印检出（只报数量）。默认懒加载 viewer._ocr_detect（RapidOCR 单例）。"""
    if ocr is None:
        from viewer import _ocr_detect as ocr  # 延迟 import：纯函数层不拉 Qt
    try:
        items = ocr(path) or []
    except Exception as exc:  # noqa: BLE001 —— OCR 失败只标记，不拖垮体检
        return {"kind": "text", "status": WARN, "value": 0,
                "icon": icon(WARN), "reason": f"文字检出失败：{exc}", "items": []}
    with Image.open(path) as im:
        iw, ih = im.size
    total = float(iw * ih) or 1.0
    hits = []
    for it in items:
        try:
            box, text, score = it[0], str(it[1] or ""), float(it[2])
        except Exception:
            continue
        if score < TEXT_SCORE_MIN:
            continue
        if (_box_area(box) / total) < TEXT_AREA_MIN:
            continue
        hits.append({"text": text, "score": score})
    n = len(hits)
    status = WARN if n else PASS
    reason = f"检出文字 {n} 处" if n else "未检出文字"
    return {"kind": "text", "status": status, "value": n,
            "icon": icon(status), "reason": reason, "items": hits}


def check_image(path: str, ratio: str = "1:1",
                min_edge: int = LONG_EDGE_MIN,
                best_edge: int = LONG_EDGE_BEST,
                max_edge: int = LONG_EDGE_MAX,
                with_text: bool = False,
                ocr: Optional[Callable[[str], Any]] = None,
                require_white: bool = True,
                text_result: Optional[dict] = None) -> dict:
    """A 档快检（可选叠加 B 档文字结果）。

    返回 {"path","width","height","white","long_edge","ratio","text","verdict",
          "reasons","icons"}；text 为 None 表示未做深度检查。
    """
    with Image.open(path) as im:
        w, h = im.size
        parts = []
        white = check_white(im) if require_white else None
        if white is not None:
            parts.append(white)
        le = check_long_edge(w, h, min_edge, best_edge, max_edge)
        parts.append(le)
        ra = check_ratio(w, h, ratio)
        parts.append(ra)
    text = None
    if text_result is not None:
        text = text_result
        parts.append(text)
    elif with_text:
        text = check_text(path, ocr=ocr)
        parts.append(text)
    verdict = merge_verdicts([p["status"] for p in parts])
    out = {
        "path": path,
        "width": w,
        "height": h,
        "white": white,
        "long_edge": le,
        "ratio": ra,
        "text": text,
        "verdict": verdict,
        "icon": icon(verdict),
        "icons": "".join(p["icon"] for p in parts),
        "reasons": [p["reason"] for p in parts if p["status"] != PASS],
    }
    return out


def report_row(result: dict) -> dict:
    """结果表/CSV 用的平铺字段（最长边/比例/白底/占比(不判)/文字数）。"""
    white = result.get("white") or {}
    le = result.get("long_edge") or {}
    ra = result.get("ratio") or {}
    tx = result.get("text") or {}
    share = white.get("value")
    return {
        "verdict": result.get("verdict", ""),
        "icon": result.get("icon", "·"),
        "reason": "；".join(result.get("reasons") or []) or "通过",
        "long_edge": result.get("long_edge", {}).get("value", 0),
        "long_edge_status": le.get("status", ""),
        "ratio_value": ra.get("value", 0.0),
        "ratio_status": ra.get("status", ""),
        "white_share": f"{(share * 100):.1f}%" if isinstance(share, (int, float)) else "",
        "white_status": white.get("status", ""),
        "text_count": tx.get("value", "") if result.get("text") is not None else "",
    }
