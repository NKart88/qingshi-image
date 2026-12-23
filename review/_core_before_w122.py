# -*- coding: utf-8 -*-
"""
图像转换与压缩核心引擎
======================

设计要点
--------
1. **超大像素图片友好**：Pillow 一次性 ``Image.open().convert()`` 会把整张图塞进
   内存（20000x20000 RGB ≈ 1.2 GB），普通机器直接 OOM。本引擎采用
   **分块流式**（strip / tile）策略：把解码后的图像按横向条带切分，逐条写入
   编码器内存，极大降低峰值内存占用。

2. **不依赖单个编解码器的像素上限**：Pillow 默认有 ``DecompressionBombWarning``
   （像素数 > 89M 即警告，> 178M 即抛错）。这里显式关闭限制并自行做保护，
   因为用户明确要求支持超大像素图片。

3. **两套后端**：
   - Pillow：PNG / JPEG / WebP / AVIF / BMP / TIFF / GIF（全部经 Pillow 插件）
   - ffmpeg：JPEG XL (JXL) / JPEG 2000 (JP2) —— Pillow 不支持，由 ffmpeg 兜底

4. **全程可取消**：每个条带边界检查取消标志。

5. **进度回调**：``progress(percent, stage)``，percent 为 0-100 浮点数。
"""

from __future__ import annotations

import io
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import zipfile
from dataclasses import dataclass, field
from typing import Callable, Optional

# Pillow 延迟导入，便于在无 Pillow 环境给出清晰提示
Image = None
HAS_PILLOW = False


def _ensure_pillow():
    global Image, HAS_PILLOW
    if Image is not None:
        return
    from PIL import Image as _Image, ImageFile, JpegImagePlugin, PngImagePlugin  # noqa: F401
    # PDF 插件默认不会被自动注册，必须显式导入才能保存 PDF
    try:
        import PIL.PdfImagePlugin  # noqa: F401
    except Exception:
        pass
    Image = _Image
    # 大图 PNG 一次写更多块，降低 I/O 次数
    ImageFile.MAXBLOCK = 8 * 1024 * 1024
    ImageFile.LOAD_TRUNCATED_IMAGES = False
    HAS_PILLOW = True


# --------------------------------------------------------------------------
# 能力探测
# --------------------------------------------------------------------------

# 目标格式定义：ext / Pillow 格式名 / 是否支持 alpha / 默认编码参数
FORMATS = {
    "png": {
        "label": "PNG",
        "ext": ".png",
        "pillow": "PNG",
        "alpha": True,
        "lossless": True,
        "mime": "image/png",
        "desc": "无损·透明",
    },
    "jpeg": {
        "label": "JPEG",
        "ext": ".jpg",
        "pillow": "JPEG",
        "alpha": False,
        "lossless": False,
        "mime": "image/jpeg",
        "desc": "有损·兼容最好",
    },
    "webp": {
        "label": "WebP",
        "ext": ".webp",
        "pillow": "WEBP",
        "alpha": True,
        "lossless": False,
        "mime": "image/webp",
        # WebP 编码器硬限制：单边不得超过 16383 像素
        "max_dim": 16383,
        "desc": "有损·网页优化",
    },
    "avif": {
        "label": "AVIF",
        "ext": ".avif",
        "pillow": "AVIF",
        "alpha": True,
        "lossless": False,
        "mime": "image/avif",
        "desc": "有损·压缩率最高",
    },
    "bmp": {
        "label": "BMP",
        "ext": ".bmp",
        "pillow": "BMP",
        "alpha": False,
        "lossless": True,
        "mime": "image/bmp",
        "desc": "无损·未压缩",
    },
    "tiff": {
        "label": "TIFF",
        "ext": ".tif",
        "pillow": "TIFF",
        "alpha": True,
        "lossless": True,
        "mime": "image/tiff",
        "desc": "无损·印刷归档",
    },
    "gif": {
        "label": "GIF",
        "ext": ".gif",
        "pillow": "GIF",
        "alpha": False,
        "lossless": True,
        "mime": "image/gif",
        "max_dim": 65535,
        "desc": "无损·动画",
    },
    "jxl": {
        "label": "JPEG XL",
        "ext": ".jxl",
        "pillow": None,
        "alpha": True,
        "lossless": False,
        "mime": "image/jxl",
        "ffmpeg_only": True,
        "desc": "有损/无损·新一代",
    },
    "jp2": {
        "label": "JPEG 2000",
        "ext": ".jp2",
        "pillow": None,
        "alpha": False,
        "lossless": False,
        "mime": "image/jp2",
        "ffmpeg_only": True,
        "desc": "有损·专业归档",
    },
    "pdf": {
        "label": "PDF",
        "ext": ".pdf",
        "pillow": "PDF",
        "alpha": False,
        "lossless": False,
        "mime": "application/pdf",
        "desc": "文档·多图合并",
        # PDF 是容器格式：一张图 → 一个文件；多张图 → 合并成一个多页 PDF
        "is_document": True,
    },
}

# 仅由 ffmpeg 处理的格式
FFMPEG_FORMATS = {"jxl", "jp2"}


def format_label(key: str, with_desc: bool = True) -> str:
    """格式显示名；with_desc=True 时附带类型说明，如「JPEG（有损·兼容最好）」。"""
    spec = FORMATS.get(key)
    if not spec:
        return key
    label = spec["label"]
    if with_desc and spec.get("desc"):
        return f"{label}（{spec['desc']}）"
    return label


def format_desc(key: str) -> str:
    """格式类型说明，如「有损·兼容最好」。"""
    spec = FORMATS.get(key)
    return (spec or {}).get("desc", "")


def format_ext(key: str) -> str:
    """输出文件扩展名（含点），如 '.jpg'。"""
    spec = FORMATS.get(key)
    return (spec or {}).get("ext", "")

INPUT_EXTS = (
    ".png", ".jpg", ".jpeg", ".webp", ".avif", ".bmp", ".tif", ".tiff",
    ".gif", ".jxl", ".jp2", ".j2k", ".ppm", ".pgm", ".pbm", ".dib", ".ico",
)

_FFMPEG_CACHE: dict = {"done": False, "path": None}


def find_ffmpeg() -> Optional[str]:
    """在 PATH 与 winget 常见安装位置中查找 ffmpeg.exe（结果缓存）。"""
    if _FFMPEG_CACHE["done"]:
        return _FFMPEG_CACHE["path"]
    found: Optional[str] = None
    p = shutil.which("ffmpeg")
    if p:
        found = p
    else:
        base = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages")
        if os.path.isdir(base):
            for root, dirs, files in os.walk(base):
                if "ffmpeg.exe" in files and os.path.basename(root) == "bin":
                    found = os.path.join(root, "ffmpeg.exe")
                    break
                dirs[:] = [d for d in dirs if len(d) < 80]
    _FFMPEG_CACHE["done"] = True
    _FFMPEG_CACHE["path"] = found
    return found


@dataclass
class Capability:
    """运行时能力快照。"""
    has_pillow: bool = False
    pillow_version: str = ""
    formats: dict = field(default_factory=dict)   # 格式键 -> 是否可用
    ffmpeg: Optional[str] = None
    max_pixels_allowed: int = 0

    def to_dict(self):
        return {
            "has_pillow": self.has_pillow,
            "pillow_version": self.pillow_version,
            "formats": dict(self.formats),
            "ffmpeg": self.ffmpeg or "",
        }


def probe() -> Capability:
    """探测当前环境支持的格式。"""
    cap = Capability()
    try:
        _ensure_pillow()
        import PIL
        cap.has_pillow = True
        cap.pillow_version = PIL.__version__
        cap.max_pixels_allowed = Image.MAX_IMAGE_PIXELS or 0
    except Exception:
        cap.has_pillow = False
        cap.formats = {k: False for k in FORMATS}
        cap.ffmpeg = find_ffmpeg()
        return cap

    ff = find_ffmpeg()
    cap.ffmpeg = ff

    for key, spec in FORMATS.items():
        if spec.get("ffmpeg_only"):
            cap.formats[key] = bool(ff)
            continue
        ok = False
        try:
            Image.init()
            ok = spec["pillow"] in Image.SAVE or spec["pillow"] in Image.OPEN
            # WebP / AVIF 在部分 Pillow 构建里需要额外插件
            if key == "webp":
                ok = ok and "WEBP" in Image.SAVE
            if key == "avif":
                ok = ok and "AVIF" in Image.SAVE
        except Exception:
            ok = False
        cap.formats[key] = ok
    return cap


# --------------------------------------------------------------------------
# 任务与结果模型
# --------------------------------------------------------------------------

class Cancelled(Exception):
    """用户取消。"""


@dataclass
class JobSpec:
    """单个文件的处理任务描述。"""
    src: str
    dst: str
    target: str                       # FORMATS 键
    quality: int = 92                # 0-100
    lossless: bool = False           # 仅对支持无损的格式有意义
    max_edge: int = 0                # >0 时按最长边等比缩放
    keep_metadata: bool = False      # 保留 EXIF 等元数据
    overwrite: bool = False           # 默认不覆盖：同名时自动加序号（见 _unique_path）
    background: Optional[str] = None  # JPEG 背景填充色（PNG->JPEG 时用）
    target_bytes: int = 0            # >0 时压缩到该体积（字节）；0 = 不限制
    # ---- 目标体积模式下的尺寸与画质策略 ----
    target_width: int = 0            # 指定输出宽度；0 = 自动
    target_height: int = 0           # 指定输出高度；0 = 自动
    keep_ratio: bool = True          # True=等比缩放（按长边贴合），False=拉伸填满
    quality_floor: int = 0           # 画质下限；算法不会低于此值，宁可缩尺寸
    strategy: str = "balanced"       # 'quality' 画质优先 / 'balanced' 平衡 / 'size' 尺寸优先
    max_quality: bool = False        # True=最高画质：画质锁死在 100，超标时只缩小像素
    # ---- PDF 专用 ----
    pdf_page_size: str = "auto"      # 'auto'/'a4'/'a5'/'a3'/'letter'/'legal'/'photo'/'square'
    pdf_page_mode: str = "fit"       # 'fit' 保持比例留白 / 'exact' 铺满页面
    # ---- 裁剪 / 旋转 / 镜像 / 翻转 ----
    rotate: int = 0                  # 旋转角度：0/90/180/270（顺时针）
    flip_h: bool = False             # 水平镜像（左右翻转）
    flip_v: bool = False             # 垂直镜像（上下翻转）
    # 裁剪框（像素，作用于源图原尺寸）：
    #   crop_left/crop_top = 距左上角的偏移
    #   crop_right/crop_bottom = 距右下角的偏移（None 表示到边）
    #   全部为 0/None 表示不裁剪
    crop_left: int = 0
    crop_top: int = 0
    crop_right: int = 0
    crop_bottom: int = 0
    # ---- 切图（B，#W5）----
    split_count: int = 0             # 0=不切；>=2 时切成 N 块
    split_axis: str = "auto"         # auto=沿长边 / "w"=左右分 / "h"=上下分
    split_overlap: int = 0           # 重叠像素，按**统一缩放后**的输出画布计
    # ---- 比例适配（N2，presets 第 3 阶段）----
    fit_mode: str = ""               # edge=四边像素外延 / blur=模糊背景 / crop=智能裁切
    #                                  '' = 关闭（不改动源图）；只补比例不做拉伸
    # ---- W50：结果提示的「原图」口径（fit 物化换 src 后仍用用户源图；0=未换）----
    note_src_w: int = 0
    note_src_h: int = 0
    # ---- W50/U2：非预设路径是否已确认允许放大（N3 弹窗选「仍然放大」时置 True）----
    allow_enlarge: bool = False

    def to_dict(self):
        return dict(self.__dict__)


@dataclass
class Result:
    ok: bool
    src: str
    dst: str = ""
    src_size: int = 0
    dst_size: int = 0
    width: int = 0
    height: int = 0
    message: str = ""
    elapsed: float = 0.0
    backend: str = ""
    outputs: list = field(default_factory=list)   # 切图时：每块一条 Result 的 dict

    @property
    def saved(self) -> int:
        """节省的字节数（负数表示变大）。"""
        return self.src_size - self.dst_size

    @property
    def ratio(self) -> float:
        """压缩后体积占原体积的比例。"""
        if not self.src_size:
            return 1.0
        return self.dst_size / self.src_size

    def to_dict(self):
        d = dict(self.__dict__)
        d.pop("outputs", None)      # 避免嵌套 Result 无法序列化
        d["saved"] = self.saved
        d["ratio"] = self.ratio
        return d


ProgressFn = Callable[[float, str], None]
CancelFn = Callable[[], bool]


def _check_cancel(should_cancel: Optional[CancelFn]):
    if should_cancel and should_cancel():
        raise Cancelled()


def _report(progress: Optional[ProgressFn], pct: float, stage: str = ""):
    if progress:
        progress(max(0.0, min(100.0, pct)), stage)


# --------------------------------------------------------------------------
# 尺寸与元数据
# --------------------------------------------------------------------------

def read_size(path: str) -> tuple[int, int]:
    """读取图片尺寸而不解码像素（对超大图极快）。"""
    _ensure_pillow()
    with Image.open(path) as im:
        return im.size


def read_meta(path: str) -> dict:
    """读取基本信息：尺寸、模式、格式、EXIF（若有）。"""
    _ensure_pillow()
    info = {}
    with Image.open(path) as im:
        info["width"], info["height"] = im.size
        info["mode"] = im.mode
        info["format"] = im.format
        exif = None
        try:
            exif = im.getexif()
        except Exception:
            exif = None
        if exif:
            try:
                info["exif"] = dict(exif)
            except Exception:
                info["exif"] = {}
        else:
            info["exif"] = {}
    return info


def _target_size(w: int, h: int, max_edge: int) -> tuple[int, int]:
    """按最长边等比缩放。"""
    if not max_edge or max_edge <= 0:
        return w, h
    longest = max(w, h)
    if longest <= max_edge:
        return w, h
    scale = max_edge / float(longest)
    return max(1, round(w * scale)), max(1, round(h * scale))


# --------------------------------------------------------------------------
# 规则 A 的单一入口（P0#5，Chief #W27）
# 目标体积路径与普通转换路径都必须走这里，绝不各写一遍判定——
# 「两条路径各写一套然后慢慢分叉」正是 19×16 那类 bug 的来源。
# --------------------------------------------------------------------------

def explicit_dims(job: JobSpec) -> tuple[int, int]:
    """用户显式指定的输出宽高（0 = 没指定）。"""
    return (int(getattr(job, "target_width", 0) or 0),
            int(getattr(job, "target_height", 0) or 0))


def has_explicit_size(job: JobSpec) -> bool:
    """规则 A 的判据：有没有显式指定宽高。"""
    tw, th = explicit_dims(job)
    return tw > 0 or th > 0


def resolve_explicit_size(base_w: int, base_h: int, job: JobSpec) -> tuple[int, int]:
    """
    「显式宽高 → 输出尺寸」的**唯一**实现。

    - ``keep_ratio=True``：按长边贴合、保持 base 的比例（只给一边时按比例推另一边）；
    - ``keep_ratio=False``：直接用指定宽高（拉伸填满）；
    - 没有显式尺寸时返回 ``(0, 0)``，由调用方按 ``max_edge`` / 原图尺寸处理。
    """
    tw, th = explicit_dims(job)
    if tw <= 0 and th <= 0:
        return 0, 0
    if tw > 0 and th > 0:
        # 宽高都填了：
        # - keep_ratio 勾选 → 按原图比例**贴合进**指定框，不许拉伸；
        # - keep_ratio 不勾 → 就输出这个尺寸（规则 A：显式尺寸必锁，
        #   与 strategy / max_quality / quality_floor 全部无关），
        #   画面按指定尺寸拉伸，由 size_notes 明示。
        # 区分标准（Chief #W28 ①）：违反用户输入才算违规，执行用户勾选的
        # 规则不算——规则 A 的锁尺寸管的是算法不许为压体积偷缩像素，
        # 用户自己勾的「保持长宽比例」是他的选择，输出贴合就是执行他的规则。
        if getattr(job, "keep_ratio", True):
            # W50/U2：非预设（fit_mode=''）且未经 N3 弹窗确认放大时，
            # 目标超过原图 → 不放大，按源尺寸输出（保持原比例）。
            # 用户在 N3 选「仍然放大」时 app 会置 JobSpec.allow_enlarge=True 放行；
            # 预设路径 fit_mode 恒非空，不会进这条 clamp。
            if (not getattr(job, "fit_mode", "")) \
                    and not getattr(job, "allow_enlarge", False) \
                    and (tw > base_w or th > base_h):
                return base_w, base_h
            if base_w * th >= base_h * tw:
                # 指定框比原图更「扁」→ 宽贴边，高按原比例推
                return tw, max(1, round(tw * base_h / base_w))
            return max(1, round(th * base_w / base_h)), th
        return tw, th
    if getattr(job, "keep_ratio", True):
        # 只填一边 → 另一边按原图比例推算（此时「保持比例」起作用）
        if tw > 0:
            return tw, max(1, round(base_h * (tw / float(base_w))))
        return max(1, round(base_w * (th / float(base_h)))), th
    # 只填一边 + 不保持比例 → 另一边保持原尺寸（拉伸填满）
    return (tw if tw > 0 else base_w), (th if th > 0 else base_h)


def resolve_output_size(base_w: int, base_h: int,
                        job: JobSpec) -> tuple[int, int, bool]:
    """
    普通转换路径的输出尺寸决策，返回 ``(out_w, out_h, max_edge_ignored)``。

    优先级（规则 A）：**显式宽高 > max_edge**。用户给了精确尺寸时，
    「限制最长边」这种"帮我缩到上限"的约束就该让位，因此作废并提示
    （``max_edge_ignored=True`` 由调用方写进 message）。
    """
    if has_explicit_size(job):
        out_w, out_h = resolve_explicit_size(base_w, base_h, job)
        return out_w, out_h, bool(job.max_edge)
    out_w, out_h = _target_size(base_w, base_h, job.max_edge)
    return out_w, out_h, False


def size_notes(src_w: int, src_h: int, out_w: int, out_h: int,
               max_edge_ignored: bool = False,
               job: Optional[JobSpec] = None) -> str:
    """
    普通转换路径的结果提示，分号分隔（无内容时返回空串）：

    - C.2：输出比（变换后的）源图大 → 必须警告，**不许静默放大**；
    - 显式尺寸与「限制最长边」同时生效 → 说明 max_edge 本次作废；
    - 宽高都指定且与原图比例不同 → 明示画面会按指定尺寸拉伸；
    - keep_ratio 勾选且贴合改变了尺寸 → 明示按比例贴合（不许静默）。
    """
    notes = []
    if out_w > src_w or out_h > src_h:
        notes.append(f"⚠ 放大输出：原图 {src_w}×{src_h} → {out_w}×{out_h}"
                     f"（插值放大，画质会下降）")
    if max_edge_ignored:
        notes.append("已按指定输出分辨率输出，「限制最长边」本次不生效")
    if job is not None and src_w > 0 and src_h > 0 and out_h > 0:
        tw, th = explicit_dims(job)
        if tw > 0 and th > 0:
            src_ratio = src_w / float(src_h)
            out_ratio = out_w / float(out_h)
            # fit_mode 开启时尺寸差是补边/裁切适配出来的，不是拉伸，不许标「拉伸」
            # （W50：「原图」口径改回用户源图后，补边用例比例必然不同，不加这条
            #  会误报「画面按指定尺寸拉伸」）。
            if abs(out_ratio - src_ratio) > 0.01 * src_ratio \
                    and not getattr(job, "fit_mode", ""):
                notes.append(f"⚠ 指定尺寸 {out_w}×{out_h} 与原图比例不同，"
                             f"画面按指定尺寸拉伸")
            elif (getattr(job, "keep_ratio", True)
                  and (out_w, out_h) != (tw, th)):
                # 勾了保持比例，贴合确实改变了尺寸 → 必须明示，不许静默
                notes.append(f"⚠ 已按比例贴合为 {out_w}×{out_h}"
                             f"（请求 {tw}×{th}，保持长宽比例）")
    return "；".join(notes)


def _note_src_dims(job: Optional[JobSpec], cur_w: int, cur_h: int) -> tuple[int, int]:
    """结果提示里的「原图」尺寸。

    fit 物化（_materialize_fit）会把 job.src 换成临时 PNG，但 C.2 警告的
    比较基准必须仍是**用户选的源图**：否则「目标＝源图等比放大」这类补边
    物化后 out 不大于临时图，「⚠ 放大输出」就静默丢了（W50/s4 scale 实测）。
    note_src_w/h 为 0（未物化）时沿用当前 src 尺寸，行为与旧版一致。
    """
    if job is None:
        return cur_w, cur_h
    nw = int(getattr(job, "note_src_w", 0) or 0)
    nh = int(getattr(job, "note_src_h", 0) or 0)
    return (nw, nh) if nw > 0 and nh > 0 else (cur_w, cur_h)


# --------------------------------------------------------------------------
# 裁剪 / 旋转 / 镜像 / 翻转
# --------------------------------------------------------------------------

#: 旋转角度合法集合（顺时针）
ROTATE_ANGLES = (0, 90, 180, 270)


def normalize_rotation(deg: int) -> int:
    """把任意角度规整到 0/90/180/270（就近吸附）。"""
    try:
        d = int(deg) % 360
    except (TypeError, ValueError):
        return 0
    # 就近吸附到最近的 90 度；用环形距离处理 359° → 0° 这类跨零情况
    def ring(c: int) -> int:
        diff = abs(d - c)
        return min(diff, 360 - diff)
    return min(ROTATE_ANGLES, key=lambda c: (ring(c), -c))


def has_transform(job: JobSpec) -> bool:
    """判断任务是否包含任何几何变换。"""
    if normalize_rotation(getattr(job, "rotate", 0)):
        return True
    if getattr(job, "flip_h", False) or getattr(job, "flip_v", False):
        return True
    # 裁剪：任一边界非 0 即视为需要裁剪（合法与否在 _crop_box 中校验）
    return bool(
        getattr(job, "crop_left", 0) or getattr(job, "crop_top", 0)
        or getattr(job, "crop_right", 0) or getattr(job, "crop_bottom", 0)
    )


def _crop_box(left: int, top: int, right: int, bottom: int,
              src_w: int, src_h: int) -> tuple[int, int, int, int]:
    """
    计算裁剪框 ``(x0, y0, x1, y1)``（右开区间）。

    - ``left/top`` 是距左上角的偏移
    - ``right/bottom`` 是距右下角的偏移（0 表示到边）
    返回 ``None`` 表示不裁剪；非法参数会抛 ``ValueError``。
    """
    left = max(0, int(left or 0))
    top = max(0, int(top or 0))
    right = max(0, int(right or 0))
    bottom = max(0, int(bottom or 0))

    if left == 0 and top == 0 and right == 0 and bottom == 0:
        return None

    x0 = left
    y0 = top
    x1 = src_w - right
    y1 = src_h - bottom

    if x1 <= x0 or y1 <= y0:
        raise ValueError(
            f"裁剪区域无效：{src_w}×{src_h} 的图裁掉 左{left}/上{top}/"
            f"右{right}/下{bottom} 后没有剩余像素")
    return x0, y0, x1, y1


def apply_transform(im, job: JobSpec):
    """
    对图像依次应用：裁剪 → 旋转 → 水平/垂直镜像。

    返回变换后的**新** Image 对象（原对象由调用方负责关闭）。
    """
    _ensure_pillow()
    src_w, src_h = im.size

    # ---- 1) 裁剪 ----
    box = _crop_box(getattr(job, "crop_left", 0), getattr(job, "crop_top", 0),
                    getattr(job, "crop_right", 0), getattr(job, "crop_bottom", 0),
                    src_w, src_h)
    if box:
        im = im.crop(box)

    # ---- 2) 旋转（顺时针）----
    angle = normalize_rotation(getattr(job, "rotate", 0))
    if angle:
        im = im.rotate(-angle, expand=True)

    # ---- 3) 镜像 / 翻转 ----
    if getattr(job, "flip_h", False):
        im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if getattr(job, "flip_v", False):
        im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)

    return im


def transform_size(src_w: int, src_h: int, job: JobSpec) -> tuple[int, int]:
    """
    仅计算变换后的尺寸（不解码像素），用于预估输出大小。
    """
    box = _crop_box(getattr(job, "crop_left", 0), getattr(job, "crop_top", 0),
                    getattr(job, "crop_right", 0), getattr(job, "crop_bottom", 0),
                    src_w, src_h)
    if box:
        src_w = box[2] - box[0]
        src_h = box[3] - box[1]
    angle = normalize_rotation(getattr(job, "rotate", 0))
    if angle in (90, 270):
        src_w, src_h = src_h, src_w
    return src_w, src_h


def _clamp_to_format_limit(w: int, h: int, spec: dict) -> tuple[int, int]:
    """
    部分格式的编码器有硬性像素上限（例如 WebP 单边 16383）。
    超过上限时等比缩小到刚好落在限制内，避免编码器直接报错。
    """
    limit = spec.get("max_dim")
    if not limit:
        return w, h
    longest = max(w, h)
    if longest <= limit:
        return w, h
    scale = limit / float(longest)
    return max(1, min(limit, round(w * scale))), max(1, min(limit, round(h * scale)))


def _pick_strip(out_w: int) -> int:
    """
    选择条带高度，使单条带的像素量控制在约 16M 像素以内（约 48 MB RGB），
    既能显著降低峰值内存，又不会因条带过小而让编码器效率下降。
    """
    target_pixels = 16 * 1024 * 1024
    rows = max(1, target_pixels // max(1, out_w))
    return min(rows, 8192)


# --------------------------------------------------------------------------
# Pillow 后端
# --------------------------------------------------------------------------

def _open_source(src: str):
    """
    打开源图并关闭像素炸弹限制（用户明确要求支持超大像素图片）。
    返回 Image 对象（调用方负责 close）。
    """
    _ensure_pillow()
    Image.MAX_IMAGE_PIXELS = None
    return Image.open(src)


def _save_kwargs(job: JobSpec, spec: dict) -> dict:
    """根据目标格式与质量生成 Pillow save 参数。"""
    key = job.target
    kw: dict = {}

    if key == "jpeg":
        kw.update(quality=max(1, min(100, job.quality)),
                  optimize=True,
                  progressive=True)
        # 高质量时用 4:4:4 色度采样，避免彩边；中等质量用 4:2:0 兼顾体积
        kw.update(subsampling=0 if job.quality >= 95 else 2)
    elif key == "webp":
        kw.update(quality=max(1, min(100, job.quality)),
                  method=4)
        if job.lossless:
            kw.update(lossless=True)
    elif key == "avif":
        # Pillow 的 AVIF 编码器用 quality 参数；质量映射到 0-100
        kw.update(quality=max(1, min(100, job.quality)))
        if job.lossless:
            kw.update(lossless=True)
    elif key == "png":
        # PNG 无损；compress_level 决定速度与体积的权衡
        kw.update(compress_level=9)
    elif key == "tiff":
        kw.update(compression="tiff_lzw")
    elif key == "gif":
        pass
    elif key == "bmp":
        pass
    return kw


def _flatten_alpha(im, job: JobSpec):
    """把带 alpha 的图像合成为 RGB，背景色可配置。"""
    if im.mode in ("RGBA", "LA", "PA"):
        bg = job.background or "#FFFFFF"
        from PIL import ImageColor
        color = ImageColor.getrgb(bg)
        base = Image.new("RGB", im.size, color)
        rgba = im.convert("RGBA")
        base.paste(rgba, mask=rgba.split()[-1])
        return base
    if im.mode != "RGB":
        return im.convert("RGB")
    return im


def _iter_strips(im, strip_rows: int):
    """
    逐条带产出图像块。
    通过 crop 触发惰性解码，配合 tile 解码时内存占用可控。
    """
    w, h = im.size
    y = 0
    while y < h:
        y1 = min(h, y + strip_rows)
        yield im.crop((0, y, w, y1))
        y = y1


def _encode_whole(job: JobSpec, spec: dict, out_w: int, out_h: int, needs_alpha: bool,
                  progress: Optional[ProgressFn], should_cancel: Optional[CancelFn]):
    """小图走整图路径：简单且编码器质量最优。"""
    _check_cancel(should_cancel)
    with _open_source(job.src) as im:
        if needs_alpha:
            if im.mode not in ("RGBA", "LA", "PA"):
                im = im.convert("RGBA")
        else:
            im = _flatten_alpha(im, job)
        _check_cancel(should_cancel)

        if (out_w, out_h) != im.size:
            im = im.resize((out_w, out_h), Image.LANCZOS)
        _check_cancel(should_cancel)

        if job.keep_metadata:
            try:
                exif = im.getexif()
                if exif:
                    return im.save(job.dst, format=spec["pillow"], exif=exif, **_save_kwargs(job, spec))
            except Exception:
                pass
        return im.save(job.dst, format=spec["pillow"], **_save_kwargs(job, spec))


def _encode_stream(job: JobSpec, spec: dict, out_w: int, out_h: int, needs_alpha: bool,
                   progress: Optional[ProgressFn], should_cancel: Optional[CancelFn]):
    """
    大图路径：Pillow 的编码器均为整图编码，因此采用
    **分块解码 + 逐块缩放 + 整图编码** 的组合：
    - 源图按条带解码，避免 RGBA 全量驻留导致的峰值翻倍
    - 目标尺寸缩放在条带级别完成，避免一次性持有原始大图
    最终编码仍需完整目标帧（这是格式本身的要求，非实现缺陷）。
    """
    _check_cancel(should_cancel)
    with _open_source(job.src) as im:
        src_w, src_h = im.size
        need_resize = (out_w, out_h) != (src_w, src_h)

        if not need_resize:
            # 无需缩放：直接整图编码（此时条带策略不适用，编码器要求完整帧）
            _report(progress, 40, "编码中")
            if needs_alpha:
                if im.mode not in ("RGBA", "LA", "PA"):
                    im = im.convert("RGBA")
            else:
                im = _flatten_alpha(im, job)
            _check_cancel(should_cancel)
            im.save(job.dst, format=spec["pillow"], **_save_kwargs(job, spec))
            return

        # 需要缩放：按条带取出 → 缩放 → 拼入目标画布，峰值内存为 目标帧 + 一条带
        strip_rows = _pick_strip(src_w)
        canvas = Image.new("RGBA" if needs_alpha else "RGB", (out_w, out_h))
        scale_x = out_w / float(src_w)
        scale_y = out_h / float(src_h)
        y = 0
        while y < src_h:
            _check_cancel(should_cancel)
            y1 = min(src_h, y + strip_rows)
            band = im.crop((0, y, src_w, y1))
            band = band.resize((out_w, max(1, round((y1 - y) * scale_y))), Image.LANCZOS)
            if needs_alpha and band.mode != "RGBA":
                band = band.convert("RGBA")
            elif not needs_alpha and band.mode != "RGB":
                band = band.convert("RGB")
            canvas.paste(band, (0, round(y * scale_y)))
            y = y1
            _report(progress, 10 + 30.0 * y / src_h, "缩放中")

        _report(progress, 50, "编码中")
        if not needs_alpha:
            canvas = _flatten_alpha(canvas, job)
        _check_cancel(should_cancel)
        canvas.save(job.dst, format=spec["pillow"], **_save_kwargs(job, spec))
        canvas.close()


def _encode_transformed(job: JobSpec, spec: dict, out_w: int, out_h: int,
                        needs_alpha: bool, progress: Optional[ProgressFn],
                        should_cancel: Optional[CancelFn]):
    """
    带几何变换（裁剪 / 旋转 / 镜像 / 翻转）的编码路径。

    顺序：解码 → 裁剪 → 旋转 → 镜像 → 缩放 → 编码。
    ``out_w/out_h`` 是**变换后**再缩放的目标尺寸（由 run_pillow 依据
    ``transform_size`` 计算），因此这里的 resize 目标与实际尺寸一致。
    """
    _check_cancel(should_cancel)
    _report(progress, 20, "变换中")
    with _open_source(job.src) as im:
        im = apply_transform(im, job)
        try:
            _check_cancel(should_cancel)
            # apply_transform 已按裁剪/旋转/镜像改变尺寸；再做等比缩放到 out_w×out_h
            if (out_w, out_h) != im.size:
                _report(progress, 45, "缩放中")
                im = im.resize((out_w, out_h), Image.LANCZOS)

            if needs_alpha:
                if im.mode not in ("RGBA", "LA", "PA"):
                    im = im.convert("RGBA")
            else:
                im = _flatten_alpha(im, job)

            _report(progress, 60, "编码中")
            if job.keep_metadata:
                try:
                    exif = im.getexif()
                    if exif:
                        return im.save(job.dst, format=spec["pillow"], exif=exif,
                                       **_save_kwargs(job, spec))
                except Exception:
                    pass
            return im.save(job.dst, format=spec["pillow"], **_save_kwargs(job, spec))
        finally:
            try:
                im.close()
            except Exception:
                pass


def _encode_gif(job: JobSpec, spec: dict, out_w: int, out_h: int,
                progress: Optional[ProgressFn], should_cancel: Optional[CancelFn]):
    """GIF：保留动画帧（取首帧做尺寸缩放比例）。"""
    _ensure_pillow()
    with _open_source(job.src) as im:
        frames = []
        total = getattr(im, "n_frames", 1)
        for i in range(total):
            _check_cancel(should_cancel)
            im.seek(i)
            frame = im.convert("RGBA") if im.mode in ("RGBA", "P", "LA", "PA") else im.copy()
            # 每一帧都应用同一组几何变换（裁剪/旋转/镜像）
            if has_transform(job):
                frame = apply_transform(frame, job)
            if (out_w, out_h) != frame.size:
                frame = frame.resize((out_w, out_h), Image.LANCZOS)
            frames.append(frame)
            _report(progress, 10 + 70.0 * (i + 1) / total, f"帧 {i + 1}/{total}")
        if not frames:
            frames = [im.convert("RGBA")]
        frames[0].save(job.dst, format="GIF", save_all=True,
                       append_images=frames[1:], duration=100, loop=0)
        return len(frames)


def _part_path(dst: str) -> str:
    """
    A2（#W5 P0）：临时文件名必须带**任务唯一**后缀。
    所有任务共用 ``dst + ".part"`` 时会互踩：race_test2.py 实测 5 轮里
    2 轮三块静默合并成一个文件（丢块）、2 轮 PermissionError、1 轮全失败。
    pid + 线程 id 足够区分同进程并发任务。
    """
    return f"{dst}.{os.getpid()}.{threading.get_ident()}.part"


def run_pillow(job: JobSpec, progress: Optional[ProgressFn] = None,
               should_cancel: Optional[CancelFn] = None) -> Result:
    """使用 Pillow 后端执行一个转换/压缩任务。"""
    _ensure_pillow()
    spec = FORMATS[job.target]
    if spec.get("ffmpeg_only"):
        raise RuntimeError(f"格式 {spec['label']} 需要 ffmpeg 后端")

    if spec.get("is_document"):
        # PDF：单图 → 单页 PDF
        return images_to_pdf(
            [job.src], job.dst, progress, should_cancel,
            quality=job.quality, background=job.background or "#FFFFFF",
            page_size=getattr(job, "pdf_page_size", "auto"),
            page_mode=getattr(job, "pdf_page_mode", "fit"),
            max_edge=job.max_edge, keep_metadata=job.keep_metadata,
            rotate=getattr(job, "rotate", 0),
            flip_h=getattr(job, "flip_h", False),
            flip_v=getattr(job, "flip_v", False),
            crop_left=getattr(job, "crop_left", 0),
            crop_top=getattr(job, "crop_top", 0),
            crop_right=getattr(job, "crop_right", 0),
            crop_bottom=getattr(job, "crop_bottom", 0),
            target_width=int(getattr(job, "target_width", 0) or 0),
            target_height=int(getattr(job, "target_height", 0) or 0),
        )

    src_size = os.path.getsize(job.src)
    _report(progress, 3, "读取尺寸")
    src_w, src_h = read_size(job.src)

    # 几何变换会改变尺寸，先算出变换后的尺寸再决定缩放
    t_w, t_h = transform_size(src_w, src_h, job)
    # 规则 A（P0#5）：显式宽高在普通转换路径同样生效且**锁死**，
    # 与目标体积路径共用 resolve_explicit_size，不另写一套判定；
    # 与「限制最长边」同时生效时 max_edge 作废（见 resolve_output_size）。
    out_w, out_h, max_edge_ignored = resolve_output_size(t_w, t_h, job)
    out_w, out_h = _clamp_to_format_limit(out_w, out_h, spec)
    needs_alpha = spec["alpha"]
    _report(progress, 12, "解码")
    _check_cancel(should_cancel)

    tmp_dst = _part_path(job.dst)
    real_job = job
    try:
        real_job = JobSpec(**{**job.to_dict(), "dst": tmp_dst})
    except Exception:
        real_job = job

    try:
        if job.target == "gif":
            _encode_gif(real_job, spec, out_w, out_h, progress, should_cancel)
        elif has_transform(job):
            _encode_transformed(real_job, spec, out_w, out_h, needs_alpha,
                                 progress, should_cancel)
        elif out_w * out_h > 40 * 1024 * 1024:
            _encode_stream(real_job, spec, out_w, out_h, needs_alpha, progress, should_cancel)
        else:
            _encode_whole(real_job, spec, out_w, out_h, needs_alpha, progress, should_cancel)

        produced = os.path.exists(tmp_dst)
        if produced:
            if os.path.exists(job.dst) and not job.overwrite:
                os.remove(tmp_dst)
                raise FileExistsError(f"目标已存在：{job.dst}")
            os.replace(tmp_dst, job.dst)
    except Exception:
        if os.path.exists(tmp_dst):
            try:
                os.remove(tmp_dst)
            except OSError:
                pass
        raise

    # A3（#W5 P0）：产物必须真的存在且非 0 字节，否则如实返回失败。
    # 旧代码在 .part 被并发任务清掉后照样返回 ok / dst_size=0 ——
    # 界面显示「完成」却没有文件（race_test2.py 实测单次复现）。
    if not produced:
        return Result(ok=False, src=job.src, dst=job.dst, src_size=src_size,
                      dst_size=0, width=out_w, height=out_h,
                      message=(f"编码未生成输出文件（{tmp_dst} 不存在），"
                               "可能被并发任务清理，请重试"),
                      backend="Pillow")
    if not os.path.exists(job.dst) or os.path.getsize(job.dst) <= 0:
        return Result(ok=False, src=job.src, dst=job.dst, src_size=src_size,
                      dst_size=0, width=out_w, height=out_h,
                      message=f"输出文件缺失或为空（{job.dst}），请重试",
                      backend="Pillow")

    dst_size = os.path.getsize(job.dst)
    _report(progress, 100, "完成")
    # C.2：普通转换路径放大必须明示（以前这条路是完全静默的）
    return Result(ok=True, src=job.src, dst=job.dst, src_size=src_size,
                  dst_size=dst_size, width=out_w, height=out_h,
                  message=size_notes(*_note_src_dims(job, t_w, t_h),
                                     out_w, out_h,
                                     max_edge_ignored, job),
                  backend="Pillow")


# --------------------------------------------------------------------------
# ffmpeg 后端（JXL / JP2）
# --------------------------------------------------------------------------

def _ffmpeg_filters(job: JobSpec, src_w: int, src_h: int,
                    out_w: int, out_h: int) -> list:
    """
    构造 ffmpeg 滤镜链：裁剪 → 旋转 → 镜像/翻转 → 缩放。

    ``src_w`` / ``src_h`` 必须是**原始**（未变换）尺寸，裁剪框按它计算；
    ``out_w`` / ``out_h`` 是最终输出尺寸，与原尺寸不同时追加 lanczos 缩放。
    """
    crop = _crop_box(getattr(job, "crop_left", 0), getattr(job, "crop_top", 0),
                     getattr(job, "crop_right", 0), getattr(job, "crop_bottom", 0),
                     src_w, src_h)
    angle = normalize_rotation(getattr(job, "rotate", 0))
    flip_h = bool(getattr(job, "flip_h", False))
    flip_v = bool(getattr(job, "flip_v", False))

    t_w, t_h = transform_size(src_w, src_h, job)
    filters = []
    if crop:
        filters.append(f"crop={crop[2] - crop[0]}:{crop[3] - crop[1]}:{crop[0]}:{crop[1]}")
    if angle:
        # ffmpeg 的 transpose=1 = 顺时针 90°
        rot_map = {90: "transpose=1", 180: "transpose=1,transpose=1",
                   270: "transpose=2"}
        filters.append(rot_map.get(angle, "transpose=1"))
    if flip_h:
        filters.append("hflip")
    if flip_v:
        filters.append("vflip")
    if (out_w, out_h) != (t_w, t_h):
        filters.append(f"scale={out_w}:{out_h}:flags=lanczos")
    return filters


def _ffmpeg_encode(exe: str, src: str, dst: str, target: str, quality: int,
                   lossless: bool, filters: list,
                   should_cancel: Optional[CancelFn] = None,
                   progress: Optional[ProgressFn] = None) -> None:
    """
    调用 ffmpeg 把 ``src`` 编码成 ``dst``（普通转换与目标体积压缩共用）。

    ``quality`` 为 1–100；``lossless`` 仅对 JPEG XL 有效。
    编码失败、未生成文件、被取消都会抛异常，且会回收子进程。
    """
    if target == "jxl":
        codec = ["-c:v", "libjxl", "-q:v", str(max(1, min(100, int(quality))))]
        if lossless:
            codec = ["-c:v", "libjxl", "-lossless", "1"]
    else:  # jp2
        codec = ["-c:v", "libopenjpeg", "-q:v", str(max(1, min(100, int(quality))))]

    cmd = [exe, "-y", "-i", src]
    if filters:
        cmd += ["-vf", ",".join(filters)]
    cmd += codec + ["-f", "image2", dst]

    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    # Windows 匿名管道的缓冲很小，而 ffmpeg 会持续往 stderr 打日志：
    # 不边写边读会把管道写满，ffmpeg 卡在写日志上永久挂起
    # （实测：不读时 45s 内不出结果，读了 12~15s 就完成）。
    err_lines: list = []

    def _drain():
        try:
            for line in proc.stderr:
                err_lines.append(line)
                if len(err_lines) > 500:      # 只保留尾部，避免长日志吃内存
                    del err_lines[:250]
        except (OSError, ValueError):
            pass

    drainer = threading.Thread(target=_drain, daemon=True)
    drainer.start()
    try:
        # ffmpeg 没有直接的进度回调接口，用轮询近似
        while proc.poll() is None:
            _check_cancel(should_cancel)
            _report(progress, 50, "ffmpeg 编码中")
            try:
                proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                pass
    except BaseException:
        # 取消/异常时不要留下孤儿 ffmpeg 进程
        try:
            proc.kill()
        except OSError:
            pass
        raise
    drainer.join(timeout=2.0)
    if proc.returncode != 0:
        # Windows 上 ffmpeg 的 -13 这类负错误码会以无符号 32 位返回，转成有符号更易读
        rc = proc.returncode
        if isinstance(rc, int) and rc > 0x7FFFFFFF:
            rc -= 0x100000000
        # A4（#W5 P1）：ffmpeg 正常结束时 stderr 尾部有无害警告
        # （"Use a pattern such as %03d … to write a single image."），
        # 直接截尾会把真正的错误行顶掉。只保留含关键字的行；
        # 一条关键字都没有时才退回尾部，绝不显示空错误。
        raw = b"".join(err_lines).decode("utf-8", "ignore")
        keep = [ln for ln in raw.splitlines()
                if any(k in ln for k in ("rror", "Permission", "failed",
                                         "Could not", "Invalid"))]
        err = ("\n".join(keep))[-800:] if keep else raw[-800:]
        raise RuntimeError(f"ffmpeg 编码失败（exit {rc}）：{err}")
    if not os.path.exists(dst):
        raise RuntimeError("ffmpeg 未生成输出文件")


def run_ffmpeg(job: JobSpec, progress: Optional[ProgressFn] = None,
               should_cancel: Optional[CancelFn] = None,
               exe: Optional[str] = None) -> Result:
    """使用 ffmpeg 处理 Pillow 不支持的格式（JPEG XL / JPEG 2000）。"""
    exe = exe or find_ffmpeg()
    if not exe:
        raise RuntimeError("未找到 ffmpeg，无法处理 JPEG XL / JPEG 2000")

    spec = FORMATS[job.target]
    src_size = os.path.getsize(job.src)
    src_w, src_h = read_size(job.src)

    t_w, t_h = transform_size(src_w, src_h, job)
    # 规则 A（P0#5）：与 Pillow 路径共用同一套显式尺寸决策
    out_w, out_h, max_edge_ignored = resolve_output_size(t_w, t_h, job)
    out_w, out_h = _clamp_to_format_limit(out_w, out_h, spec)

    _report(progress, 10, "ffmpeg 编码")

    tmp_dst = _part_path(job.dst)
    # 滤镜链：裁剪 → 旋转 → 镜像/翻转 → 缩放
    filters = _ffmpeg_filters(job, src_w, src_h, out_w, out_h)
    try:
        _ffmpeg_encode(exe, job.src, tmp_dst, job.target, job.quality,
                       job.lossless, filters, should_cancel, progress)

        produced = os.path.exists(tmp_dst)
        if produced:
            if os.path.exists(job.dst) and not job.overwrite:
                os.remove(tmp_dst)
                raise FileExistsError(f"目标已存在：{job.dst}")
            os.replace(tmp_dst, job.dst)
    except BaseException:
        # A2②（#W5 P0）：异常 / 取消时**只清自己的** .part（唯一后缀），
        # 不能碰别的任务的临时文件，也不要留下半成品。
        if os.path.exists(tmp_dst):
            try:
                os.remove(tmp_dst)
            except OSError:
                pass
        raise

    # A2④ / A3：替换后校验产物真的存在且非 0 字节
    if not produced:
        raise RuntimeError(f"ffmpeg 未生成输出文件（{tmp_dst} 不存在）")
    if not os.path.exists(job.dst) or os.path.getsize(job.dst) <= 0:
        return Result(ok=False, src=job.src, dst=job.dst, src_size=src_size,
                      dst_size=0, width=out_w, height=out_h,
                      message=f"输出文件缺失或为空（{job.dst}），请重试",
                      backend="ffmpeg")

    dst_size = os.path.getsize(job.dst)
    _report(progress, 100, "完成")
    return Result(ok=True, src=job.src, dst=job.dst, src_size=src_size,
                  dst_size=dst_size, width=out_w, height=out_h,
                  message=size_notes(*_note_src_dims(job, t_w, t_h),
                                     out_w, out_h,
                                     max_edge_ignored, job),
                  backend="ffmpeg")


# --------------------------------------------------------------------------
# 目标体积压缩（"压到指定 MB"）
# --------------------------------------------------------------------------

def _encode_probe(job: JobSpec, spec: dict, out_w: int, out_h: int,
                  needs_alpha: bool, quality: int, tmp_path: str,
                  should_cancel: Optional[CancelFn] = None) -> int:
    """
    用给定质量/尺寸编码到临时文件，返回实际字节数。
    供二分搜索与尺寸搜索使用。若任务含几何变换，探测时同样应用变换。
    """
    if spec.get("ffmpeg_only"):
        # JPEG XL / JPEG 2000：Pillow 编不了，交给 ffmpeg 探测一次
        exe = find_ffmpeg()
        if not exe:
            raise RuntimeError("未找到 ffmpeg，无法压缩该格式到目标体积")
        raw_w, raw_h = read_size(job.src)
        filters = _ffmpeg_filters(job, raw_w, raw_h, out_w, out_h)
        _ffmpeg_encode(exe, job.src, tmp_path, job.target, quality, False,
                       filters, should_cancel)
        return os.path.getsize(tmp_path) if os.path.exists(tmp_path) else 0

    probe_job = JobSpec(**{**job.to_dict(), "dst": tmp_path, "quality": quality,
                           "lossless": False})
    if probe_job.target == "gif":
        _encode_gif(probe_job, spec, out_w, out_h, None, None)
    elif has_transform(probe_job):
        _encode_transformed(probe_job, spec, out_w, out_h, needs_alpha, None, None)
    else:
        _encode_whole(probe_job, spec, out_w, out_h, needs_alpha, None, None)
    return os.path.getsize(tmp_path) if os.path.exists(tmp_path) else 0


def make_probe_dir(out_dir: str) -> str:
    """建探测临时目录（W66），返回目录路径，调用方负责回收整目录。

    候选链（逐个试，任一成功即用）：
      ① `out_dir` —— 输出文件同目录。历史原因（A1/#W5 P0）：受限环境
         ffmpeg(libjxl) 写不进系统 %TEMP%（exit -13 / Permission denied），
         所以**仍优先**输出目录，只有它失败才回退；
      ② `%LOCALAPPDATA%\\Nkart\\tmp`（自动 makedirs）—— 输出目录被按进程
         拦截（安全软件拦未签名 exe 写 Downloads，WinError 5）时的兜底；
      ③ `tempfile.gettempdir()` —— 系统 TEMP 兜底。
    全部失败才抛 RuntimeError，文案写清每个目录各失败在哪、怎么处理。
    """
    prefix = f"imagetool_size_{os.getpid()}_{threading.get_ident()}_"
    fb_dir = os.path.join(
        os.environ.get("LOCALAPPDATA") or tempfile.gettempdir(),
        "Nkart", "tmp")
    errors: list = []
    for cand in (out_dir, fb_dir, tempfile.gettempdir()):
        try:
            if cand == fb_dir:
                os.makedirs(cand, exist_ok=True)
            return tempfile.mkdtemp(prefix=prefix, dir=cand)
        except OSError as exc:
            errors.append(f"{cand}：{exc}")
    raise RuntimeError(
        "无法创建探测临时目录（压到指定大小需要），已尝试：\n  "
        + "\n  ".join(errors)
        + "\n建议：在高级模式更换输出目录，或检查安全软件"
          "（杀毒/管控类）是否拦截了本程序写文件。")


def compress_to_size(job: JobSpec, progress: Optional[ProgressFn] = None,
                     should_cancel: Optional[CancelFn] = None) -> Result:
    """
    把图片压缩到不超过 ``job.target_bytes`` 字节。

    核心思路：**先定尺寸，再定画质**——通过在「尺寸」与「画质」两个维度上做
    联合搜索，在满足体积约束的前提下，优先保住用户指定的画质与分辨率。

    搜索策略由 ``job.strategy`` 决定：

    ==========  ==========================================================
    strategy    行为
    ==========  ==========================================================
    quality     画质优先：先在目标尺寸上二分最高可行画质；画质不够就缩尺寸
    balanced    平衡（默认）：先降画质到 floor，再逐步缩尺寸，最后回头提画质
    size        尺寸优先：先缩到目标体积，再尽量提画质（不放大尺寸）
    ==========  ==========================================================

    ``job.quality_floor`` 是画质下限——算法绝不会低于它，宁可把图片缩小。
    ``job.target_width`` / ``job.target_height`` 是目标分辨率；``keep_ratio``
    为真时按长边贴合等比缩放，否则拉伸填满。

    返回的 Result.message 会说明实际做法与是否真正达标。
    """
    _ensure_pillow()
    spec = FORMATS[job.target]
    if spec.get("is_document"):
        raise RuntimeError(f"{spec['label']} 是文档格式，不支持目标体积压缩")
    if spec.get("ffmpeg_only") and not find_ffmpeg():
        raise RuntimeError(f"未找到 ffmpeg，无法把 {spec['label']} 压缩到目标体积")

    budget = int(job.target_bytes)
    if budget <= 0:
        raise ValueError("target_bytes 必须大于 0")

    src_size = os.path.getsize(job.src)
    raw_w, raw_h = read_size(job.src)      # 原始尺寸（构造 ffmpeg 裁剪滤镜要用）
    src_w, src_h = raw_w, raw_h
    needs_alpha = spec["alpha"]

    # ---- 几何变换：目标尺寸以「变换后」的尺寸为基准 ----
    has_tf = has_transform(job)
    if has_tf:
        src_w, src_h = transform_size(raw_w, raw_h, job)

    strategy = (job.strategy or "balanced").lower()
    if strategy not in ("quality", "balanced", "size"):
        strategy = "balanced"
    q_floor = max(1, min(100, int(job.quality_floor or 0)))
    q_start = max(q_floor, min(100, int(job.quality or 92)))

    # 「最高画质」：画质锁死在上限 100，体积超标时只缩小像素、绝不降画质
    if getattr(job, "max_quality", False):
        q_floor = 100
        q_start = 100
        strategy = "quality"

    # ---- 目标输出尺寸（规则 A 的单一入口，与普通转换路径共用）----
    tw, th = explicit_dims(job)
    if tw <= 0 and th <= 0:
        # 用户没指定尺寸 → 以原图尺寸为上限，等比缩放（受 max_edge 约束）
        base_w, base_h = _target_size(src_w, src_h, job.max_edge)
    else:
        # 显式宽高 → 锁定，按 keep_ratio 贴合或拉伸（见 resolve_explicit_size）
        base_w, base_h = resolve_explicit_size(src_w, src_h, job)
    base_w, base_h = _clamp_to_format_limit(base_w, base_h, spec)

    # ---- 已小于目标 ----
    # 用户明确指定了尺寸时，即使原图更小也要按指定尺寸输出；
    # 原图体积已达标、未指定尺寸、无几何变换，且**源格式与目标格式一致**时，
    # 才可以直接复制——否则直接拷字节会产出内容与扩展名不符的坏文件。
    # 设了最长边限制时也不能跳过（复制不会应用 max_edge）。
    ext = os.path.splitext(job.src)[1].lower()
    same_fmt = (ext == spec["ext"]
                or (ext in (".jpeg", ".jpg") and spec["ext"] == ".jpg"))
    if (src_size <= budget and tw <= 0 and th <= 0 and not has_tf
            and not job.max_edge and same_fmt):
        shutil.copy2(job.src, job.dst)
        _report(progress, 100, "已符合目标")
        return Result(ok=True, src=job.src, dst=job.dst, src_size=src_size,
                      dst_size=src_size, width=src_w, height=src_h,
                      message=f"原图已小于目标体积（{src_size} ≤ {budget}），直接复制",
                      backend="Pillow")

    # A1（#W5 P0）：探测目录优先建在**输出文件同目录**下，不能直接用系统
    # TEMP —— ffmpeg(libjxl) 在受限环境写不进 %TEMP%，报 exit -13 /
    # Permission denied。目录名带 pid+线程 id，避免并发任务互删；
    # finally 里整目录回收。
    # W66：输出目录被按进程拦截（如安全软件拦未签名 exe，WinError 5）时
    # 自动回退到可写位置，不直接把任务打死；回退后探测写入的仍是 probe_path，
    # JXL/libjxl 真实转换路径不变。
    _out_dir = os.path.dirname(os.path.abspath(job.dst)) or "."
    tmp_dir = make_probe_dir(_out_dir)
    probe_path = os.path.join(tmp_dir, "probe.bin")
    probe_cache: dict = {}
    probe_errors: list = []

    def probe_size(w: int, h: int, q: int) -> int:
        key = (int(w), int(h), int(q))
        if key in probe_cache:
            return probe_cache[key]
        try:
            size = _encode_probe(job, spec, w, h, needs_alpha, q, probe_path,
                                 should_cancel)
        except Cancelled:
            raise                      # 用户取消不能被当成"探测失败"
        except Exception as exc:       # 记录首错，最后若一次都没成功则如实报出
            if not probe_errors:
                probe_errors.append(str(exc))
            return 0
        finally:
            if os.path.exists(probe_path):
                try:
                    os.remove(probe_path)
                except OSError:
                    pass
        probe_cache[key] = size
        return size

    # 最小输出边长（**短边口径**，Chief #W11）：短边不小于 16px，且不小于原图
    # 最长边的 1%（这条动态下限同样作用到短边）。4:3 比例下最小合法输出 21×16。
    # 极端预算（例如 1 字节）时宁可如实报「未达标」，也不产出 1×1 这种废图。
    _min_edge = max(16, int(max(base_w, base_h) * 0.01))

    def scaled(w: int, h: int, factor: float) -> tuple[int, int]:
        nw = max(1, int(round(w * factor)))
        nh = max(1, int(round(h * factor)))
        if min(nw, nh) < _min_edge:
            # 触底（Chief #W25）：直接按原比例反算，**只取整一次**。
            # 旧写法是「先缩到 6×5 再按 k 抬到 19×16」——第一次取整就把比例改坏
            # （6/5=1.2 而非 4:3 的 1.333），第二次再抬也救不回来，画面横向压扁 11%。
            # 现在短边锁 _min_edge、长边由 base 比例反算：1200×900 → 16 × (1200/900) = 21。
            if w >= h:
                nh = _min_edge
                nw = int(round(_min_edge * w / float(h)))
            else:
                nw = _min_edge
                nh = int(round(_min_edge * h / float(w)))
            nw = max(_min_edge, nw)              # 极端比例下别把长边算到下限以下
            nh = max(_min_edge, nh)
            while min(nw, nh) < _min_edge:       # 取整后仍差 1px 时补齐
                if nw <= nh:
                    nw += 1
                else:
                    nh += 1
        return nw, nh

    try:
        cur_w, cur_h = base_w, base_h
        best_q, best_size = q_start, 0
        best_w, best_h = cur_w, cur_h
        achieved = False

        def find_best_quality(w: int, h: int, lo: int, hi: int) -> tuple[int, int]:
            """在固定尺寸上二分查找最高可行画质，返回 (quality, size)。"""
            bq, bs = 0, 0
            while lo <= hi:
                _check_cancel(should_cancel)
                mid = (lo + hi) // 2
                size = probe_size(w, h, mid)
                if size and size <= budget:
                    bq, bs = mid, size
                    lo = mid + 1
                else:
                    hi = mid - 1
            return bq, bs

        _report(progress, 8, "测算目标体积")

        # ---- 规则 A/B（Chief #W9 定稿）：判据是「有没有显式指定宽高」 ----
        # A. 显式指定了宽高 → 任何策略都锁尺寸、绝不缩（平台硬要求不可让）：
        #    只能靠降画质逼近预算，最低降到 quality_floor（floor=0 时到格式最低档）；
        #    连下限都装不下也照样产出并标「✗ 超标」，写清目标值/实际值/超出百分比。
        #    唯一例外是 max_quality：它此时也锁尺寸（画质锁 100、不缩像素）。
        # B. 未指定宽高 → 才允许按策略缩尺寸（size/balanced 优先缩，quality 保画质）。
        # quality_floor 不参与尺寸锁定判定，它只约束「画质不得低于此值」。
        explicit_size = has_explicit_size(job)
        raw_floor = int(job.quality_floor or 0)
        lock_size = explicit_size
        # 允许的画质下限：max_quality → 100；floor>0 → floor；否则格式最低档（1）
        allowed_floor = (100 if getattr(job, "max_quality", False)
                         else max(1, raw_floor))

        if lock_size:
            # ---------- 锁尺寸：在指定尺寸上找可行画质，找不到就用下限产出 ----------
            _report(progress, 12, "测算最佳画质")
            hi_q = max(allowed_floor, min(100, q_start))
            bq, bs = find_best_quality(base_w, base_h, allowed_floor, hi_q)
            if bq:
                best_w, best_h, best_q, best_size = base_w, base_h, bq, bs
                achieved = True
            else:
                # 连允许下限都装不下：按指定尺寸 + 下限画质产出（规则 2 的 (i)），
                # 下面的输出段会如实标 ✗ 超标；真编不出来才会走 probe_errors 抛因。
                best_w, best_h, best_q = base_w, base_h, allowed_floor
                best_size = probe_size(base_w, base_h, allowed_floor)
                achieved = False
        elif strategy == "size":
            # ---------- 尺寸优先：先缩尺寸，再提画质 ----------
            # 1) 在当前尺寸找画质下限（floor）对应的体积
            size_at_floor = probe_size(cur_w, cur_h, q_floor)
            # 2) 若超标，按面积比例估算需要的缩放
            if size_at_floor <= 0 or size_at_floor > budget:
                ref = size_at_floor if size_at_floor > 0 else src_size
                factor = max(0.02, (budget / float(ref)) ** 0.5)
                for _ in range(14):
                    _check_cancel(should_cancel)
                    cur_w, cur_h = scaled(base_w, base_h, factor)
                    size_at_floor = probe_size(cur_w, cur_h, q_floor)
                    if size_at_floor and size_at_floor <= budget:
                        break
                    if not size_at_floor:
                        # probe 返回 0 表示这次编码**失败**，不是"体积还大 30%"。
                        # 继续按固定比例盲收缩只会一路塌到最小尺寸，
                        # 这里直接中止缩尺寸搜索，交给 probe_errors 分支
                        # 如实抛出真实原因（或如实报告未达标）。
                        break
                    factor = max(0.01, factor * ((budget / float(size_at_floor)) ** 0.5))
                cur_w, cur_h = scaled(base_w, base_h, factor)
            # 3) 尺寸定下来后，在该尺寸上找最高可行画质
            bq, bs = find_best_quality(cur_w, cur_h, q_floor, 100)
            if bq:
                best_q, best_size = bq, bs
                best_w, best_h = cur_w, cur_h
                achieved = True
            else:
                # 连下限画质都装不下（极端预算）时，绝不能停在初始的
                # 「指定尺寸 + 请求画质」那个最大的文件上假装成功：
                # 缩到当前尺寸、用下限画质如实产出，输出段标 ✗ 超标。
                best_w, best_h = cur_w, cur_h
                best_q = q_floor
                best_size = probe_size(cur_w, cur_h, q_floor)
                achieved = False
        else:
            # ---------- quality / balanced：在尺寸与画质之间联合搜索 ----------
            # 第一步（W60 修② 尺寸预判，size 策略同款估法）：先在全分辨率
            # 探一次画质下限的体积——它同时是第二步缩尺寸的参照。下限装不下
            # 时，全分辨率任何画质都必然超标，直接跳过二分（原先要白烧 4-6 轮
            # 全分辨率大图编码，实测 12-19s/张），拿这次实测直接进缩尺寸循环；
            # 装得下才走原二分找最高可行画质。
            _report(progress, 12, "测算最佳画质")
            # 预判只对显式下限（floor>1）做：floor≤1 的默认态下 floor 必装
            # 得下，预判只会白多 1 探（W62 OBS-2 实测 6→7/7→8）——跳过预判
            # 直接走原二分，回 W60-② 之前的行为。
            size_at_floor = 0
            _skip_probe = q_floor <= 1
            if not _skip_probe:
                size_at_floor = probe_size(base_w, base_h, q_floor)
            if _skip_probe or (size_at_floor and size_at_floor <= budget):
                bq, bs = find_best_quality(base_w, base_h, q_floor, 100)
                if bq:
                    best_q, best_size = bq, bs
                    best_w, best_h = base_w, base_h
                    achieved = True

            # 第二步：若最高画质都超标（或连 floor 都不行），逐步缩尺寸
            if not achieved:
                if _skip_probe:
                    # P2-b 跳过了预判，此处补探 floor 体积做缩尺寸参照，
                    # 与 W60-② 前的旧行为一致（二分失败时 q_floor 必已探过，
                    # probe_cache 挡重复，不新增编码）
                    size_at_floor = probe_size(base_w, base_h, q_floor)
                # ref 复用第一步的预探（同参，probe_cache 也挡重复）；
                # 预探失败（0）才退回源体积估 factor。
                ref = size_at_floor if size_at_floor > 0 else src_size
                factor = max(0.02, (budget / float(ref)) ** 0.5)
                for _ in range(14):
                    _check_cancel(should_cancel)
                    cur_w, cur_h = scaled(base_w, base_h, factor)
                    size_at_floor = probe_size(cur_w, cur_h, q_floor)
                    if size_at_floor and size_at_floor <= budget:
                        best_w, best_h = cur_w, cur_h
                        achieved = True
                        break
                    if not size_at_floor:
                        # probe 返回 0 表示这次编码**失败**，不是"体积还大 30%"。
                        # 继续按固定比例盲收缩只会一路塌到最小尺寸，
                        # 这里直接中止缩尺寸搜索，交给 probe_errors 分支
                        # 如实抛出真实原因（或如实报告未达标）。
                        break
                    factor = max(0.01, factor * ((budget / float(size_at_floor)) ** 0.5))
                else:
                    best_w, best_h = scaled(base_w, base_h, factor)
                if achieved:
                    # 在缩小后的尺寸上重新找最高可行画质
                    bq, bs = find_best_quality(best_w, best_h, q_floor, 100)
                    if bq:
                        best_q, best_size = bq, bs
                    else:
                        best_q = q_floor
                        best_size = size_at_floor
                else:
                    best_w, best_h = scaled(base_w, base_h, factor)
                    best_q = q_floor

            # 第三步（balanced）：缩尺寸之后如果画质还有富余，把尺寸放大回来，
            # 找到「仍然装得下」的最大像素数。
            # 注意：必须从缩小后的 best 尺寸出发往回找；早先这里按 base 尺寸放大，
            # 第一步 1.12 倍就越界 break，整段从未生效过。
            # 用 lo/hi 记录「最后一个装得下的档位」与「第一个装不下的档位」，
            # 这样首档就装不下时也能在 (1.0, 1.12) 之间二分出仍有余量的放大倍数。
            if (strategy == "balanced" and achieved and best_q >= q_floor
                    and (best_w < base_w or best_h < base_h)):
                lo_f, hi_f, grow = 1.0, 1.0, 1.0
                for _ in range(7):
                    _check_cancel(should_cancel)
                    grow *= 1.12
                    pw, ph = scaled(best_w, best_h, grow)
                    edge = pw > base_w or ph > base_h
                    if edge:
                        pw, ph = base_w, base_h   # 越界就按原始尺寸探测
                    sz = probe_size(pw, ph, q_floor)
                    if sz and sz <= budget and not edge:
                        lo_f = grow
                    else:
                        hi_f = grow               # 这一档装不下，作为二分上界
                        break
                else:
                    hi_f = grow                   # 七档都装得下，用最后一档作上界
                # 在 (lo_f, hi_f] 内二分，取能装下的最大尺寸
                big_w, big_h = best_w, best_h
                if hi_f > lo_f:
                    low_f, high_f = lo_f, hi_f
                    for _ in range(6):
                        _check_cancel(should_cancel)
                        mid = (low_f + high_f) / 2.0
                        pw, ph = scaled(best_w, best_h, mid)
                        if pw > base_w or ph > base_h:
                            pw, ph = base_w, base_h
                        sz = probe_size(pw, ph, q_floor)
                        if sz and sz <= budget:
                            low_f, big_w, big_h = mid, pw, ph
                        else:
                            high_f = mid
                if (big_w, big_h) != (best_w, best_h):
                    # 该尺寸下 q_floor 已确认装得下，二分出最高可行画质
                    bq, bs = find_best_quality(big_w, big_h, q_floor, 100)
                    if bq:
                        best_w, best_h = big_w, big_h
                        best_q, best_size = bq, bs

        best_w, best_h = _clamp_to_format_limit(best_w, best_h, spec)

        # 所有探测都失败（例如 ffmpeg 编码报错）时，直接把真实原因抛出去，
        # 不要产出一个"看起来成功、实际超标/损坏"的文件。
        if best_size <= 0 and probe_errors:
            raise RuntimeError(f"压缩失败：{probe_errors[0]}")

        # ---- 输出 ----
        _check_cancel(should_cancel)
        _report(progress, 60, "编码输出")
        tmp_dst = _part_path(job.dst)
        out_job = JobSpec(**{**job.to_dict(), "dst": tmp_dst, "quality": best_q,
                             "lossless": False})
        try:
            if spec.get("ffmpeg_only"):
                # JPEG XL / JPEG 2000：Pillow 编不了，交给 ffmpeg 输出
                exe = find_ffmpeg()
                if not exe:
                    raise RuntimeError("未找到 ffmpeg，无法输出该格式")
                raw0_w, raw0_h = read_size(job.src)
                filters = _ffmpeg_filters(job, raw0_w, raw0_h, best_w, best_h)
                _ffmpeg_encode(exe, job.src, tmp_dst, job.target, best_q, False,
                               filters, should_cancel, progress)
            elif job.target == "gif":
                _encode_gif(out_job, spec, best_w, best_h, progress, should_cancel)
            elif has_transform(out_job):
                _encode_transformed(out_job, spec, best_w, best_h, needs_alpha,
                                    progress, should_cancel)
            elif best_w * best_h > 40 * 1024 * 1024:
                _encode_stream(out_job, spec, best_w, best_h, needs_alpha,
                               progress, should_cancel)
            else:
                _encode_whole(out_job, spec, best_w, best_h, needs_alpha,
                              progress, should_cancel)
            produced = os.path.exists(tmp_dst)
            if produced:
                os.replace(tmp_dst, job.dst)
        except Exception:
            if os.path.exists(tmp_dst):
                try:
                    os.remove(tmp_dst)
                except OSError:
                    pass
            raise

        # A2④ / A3（#W5 P0）：替换后校验产物真的存在且非 0 字节，
        # 不通过就如实返回失败，绝不返回 ok=True 的「假成功」。
        if not produced or not os.path.exists(job.dst) \
                or os.path.getsize(job.dst) <= 0:
            return Result(ok=False, src=job.src, dst=job.dst,
                          src_size=src_size, dst_size=0,
                          width=best_w, height=best_h,
                          message=(f"输出文件缺失或为空（{job.dst}），"
                                   "可能被并发任务清理，请重试"),
                          backend="ffmpeg" if spec.get("ffmpeg_only") else "Pillow")

        dst_size = os.path.getsize(job.dst)

        notes = [f"{best_w}×{best_h}", f"质量 {best_q}"]
        note = "，".join(notes)
        backend = "ffmpeg" if spec.get("ffmpeg_only") else "Pillow"

        if dst_size > budget:
            # 规则 2：必须写清目标值 / 实际值 / 超出百分比，且能被界面判成「超标」
            pct = ((dst_size - budget) * 100.0 / float(budget)) if budget else 0.0
            msg = (f"✗ 超标：未能压到目标 {budget} 字节（实际 {dst_size}，"
                   f"超出 {pct:.1f}%）：{note}")
            if lock_size:
                msg += ("；已按你的指定尺寸与画质下限输出；"
                        "如需达标请不指定输出尺寸，或降低画质下限")
        else:
            msg = f"已压到目标内（{dst_size} ≤ {budget}）：{note}"
        # 只有「未指定宽高」才可能缩尺寸（规则 A：显式尺寸必锁，best 恒等于 base）。
        # 缩了就必须明示，不能只报「已压到目标内」让人以为尺寸没动过。
        if best_w != base_w or best_h != base_h:
            if explicit_size:
                # 规则 A 下不可达；万一将来路径变化也必须如实说，不许静默偏离。
                msg += (f"；⚠ 指定的 {base_w}×{base_h} 未能守住"
                        f"（实际输出 {best_w}×{best_h}）")
            else:
                msg += (f"；⚠ 已缩小像素：{base_w}×{base_h} → {best_w}×{best_h}")

        # 规则 C.2：绝不静默放大——输出比（变换后的）源图大必须警告，
        # 例如指定 800×800 而原图只有 400×400。批前的放大确认对话框属第 3 阶段。
        # 文案与普通转换路径共用 size_notes，别各写一份。
        note = size_notes(*_note_src_dims(job, src_w, src_h),
                          best_w, best_h, False, job)
        if note:
            msg += f"；{note}"

        # W60 修③：勾「最高画质」会把策略强制成画质优先（见上方 max_quality
        # 分支），这里在结果里写明被覆盖，不让用户以为还在按原策略搜索。
        if getattr(job, "max_quality", False):
            _orig = (job.strategy or "balanced").lower()
            if _orig not in ("quality", "balanced", "size"):
                _orig = "balanced"
            if _orig != "quality":
                _lbl = {"quality": "画质优先", "balanced": "平衡",
                        "size": "尺寸优先"}
                msg += (f"；ℹ 已按「最高画质」执行，覆盖原「{_lbl[_orig]}」策略"
                        "（画质锁定 100，超标只缩小像素）")

        _report(progress, 100, "完成")
        return Result(ok=True, src=job.src, dst=job.dst, src_size=src_size,
                      dst_size=dst_size, width=best_w, height=best_h,
                      message=msg, backend=backend)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# --------------------------------------------------------------------------
# PDF 输出（单图转 PDF / 多图合并 PDF）
# --------------------------------------------------------------------------

# PDF 页面尺寸预设：(名称, 宽英寸, 高英寸)
PDF_PAGE_SIZES = {
    "auto":    ("自适应", 0, 0),
    "a4":      ("A4", 8.27, 11.69),
    "a5":      ("A5", 5.83, 8.27),
    "a3":      ("A3", 11.69, 16.54),
    "letter":  ("Letter", 8.5, 11.0),
    "legal":   ("Legal", 8.5, 14.0),
    "photo":   ("照片 4:3", 10.0, 7.5),
    "square":  ("方形", 10.0, 10.0),
}


def _pdf_page_size(job: JobSpec) -> tuple[float, float]:
    """
    解析 PDF 页面尺寸，返回 (宽英寸, 高英寸)；0 表示按图片自适应。

    ``job.pdf_page_size`` 取值：
      auto   - 页面尺寸跟随图片像素尺寸（按 72 DPI 折算）
      a4/a5/a3/letter/legal/photo/square - 固定纸张尺寸
    """
    key = (getattr(job, "pdf_page_size", "") or "auto").lower()
    spec = PDF_PAGE_SIZES.get(key)
    if not spec or key == "auto":
        return 0.0, 0.0
    return float(spec[1]), float(spec[2])


def _pdf_page_mode(job: JobSpec) -> str:
    """页面布局模式：'fit' = 适应页面并保持比例；'exact' = 按页面尺寸铺满。"""
    return getattr(job, "pdf_page_mode", "") or "fit"


def _image_to_pdf_page(job: JobSpec, spec: dict, page_w_in: float, page_h_in: float,
                       progress: Optional[ProgressFn],
                       should_cancel: Optional[CancelFn],
                       notes: Optional[list] = None) -> "Image.Image":
    """
    把一张图片渲染成 PDF 页面用的 RGB 图像。

    - ``page_w_in``/``page_h_in`` 为 0 时：页面尺寸 = 图片像素尺寸 / 72 DPI
    - 否则按页面尺寸铺放：``fit`` 保持比例并留白，``exact`` 拉伸铺满
    - ``notes``：传入列表时，页面渲染若把图片**放大**则追加 C.2 警告
      （绝不静默放大，与 ``size_notes`` 同一文案格式）
    """
    _check_cancel(should_cancel)
    with _open_source(job.src) as im:
        # 先应用几何变换（裁剪 → 旋转 → 镜像/翻转）
        if has_transform(job):
            im = apply_transform(im, job)
        src_w, src_h = im.size
        if page_w_in <= 0 or page_h_in <= 0:
            # 自适应：72 DPI，1 像素 = 1/72 英寸
            page_w_in = max(src_w, 1) / 72.0
            page_h_in = max(src_h, 1) / 72.0

        if page_w_in >= 72.0 * 144 or page_h_in >= 72.0 * 144:
            raise RuntimeError("PDF 页面尺寸超出上限（最大 144 英寸）")

        px_w = max(1, int(round(page_w_in * 72.0)))
        px_h = max(1, int(round(page_h_in * 72.0)))

        mode = _pdf_page_mode(job)
        # 目标位图尺寸
        if mode == "exact":
            draw_w, draw_h = px_w, px_h
        else:
            scale = min(px_w / float(src_w), px_h / float(src_h))
            draw_w = max(1, int(round(src_w * scale)))
            draw_h = max(1, int(round(src_h * scale)))

        # 规则 C.2（W39 (a)）：页面把图片放大了必须明示，不许静默放大
        if notes is not None and (draw_w > src_w or draw_h > src_h):
            notes.append(f"⚠ 放大输出：原图 {src_w}×{src_h} → {draw_w}×{draw_h}"
                         f"（插值放大，画质会下降）")

        _report(progress, 30, "渲染页面")

        # 大图走条带缩放，避免一次性持有完整原图
        if src_w * src_h > 40 * 1024 * 1024:
            _check_cancel(should_cancel)
            strip_rows = _pick_strip(src_w)
            scale_x = draw_w / float(src_w)
            scale_y = draw_h / float(src_h)
            canvas = Image.new("RGB", (px_w, px_h), (255, 255, 255))
            if mode == "exact":
                off_x, off_y = 0, 0
            else:
                off_x = (px_w - draw_w) // 2
                off_y = (px_h - draw_h) // 2
            y = 0
            while y < src_h:
                _check_cancel(should_cancel)
                y1 = min(src_h, y + strip_rows)
                band = im.crop((0, y, src_w, y1))
                band = band.convert("RGB")
                band = band.resize((draw_w, max(1, round((y1 - y) * scale_y))),
                                   Image.LANCZOS)
                canvas.paste(band, (off_x, off_y + round(y * scale_y)))
                y = y1
                _report(progress, 30 + 40.0 * y / src_h, "渲染页面")
            out = canvas
        else:
            src = im.convert("RGBA") if im.mode in ("RGBA", "LA", "PA") else im
            if src.mode == "RGBA":
                src = _flatten_alpha(src, job)
            elif src.mode != "RGB":
                src = src.convert("RGB")
            if (draw_w, draw_h) != src.size:
                src = src.resize((draw_w, draw_h), Image.LANCZOS)
            # 页面画布：fit 与 exact 都必须落在**页面尺寸**上——
            # 以前只有 exact 建画布，fit 直接返回贴合后的图，MediaBox=图尺寸
            # （固定纸张 A4 小图实测 595×595，纸张比例丢失；「四周留白」落空）。
            # 与大图条带路径（上方 canvas + off_x/off_y 居中）行为对齐。
            if (px_w, px_h) != src.size:
                canvas = Image.new("RGB", (px_w, px_h), (255, 255, 255))
                canvas.paste(src, ((px_w - draw_w) // 2, (px_h - draw_h) // 2))
                out = canvas
            else:
                out = src
            # 关键：返回的图像必须脱离 with 块（文件句柄已关闭）。
            # 否则保存 PDF 时 Pillow 会尝试从已关闭的 fp 重新 load()，报 AssertionError。
            out.load()

        return out


def images_to_pdf(sources: list[str], dst: str, progress: Optional[ProgressFn] = None,
                  should_cancel: Optional[CancelFn] = None, *,
                  quality: int = 92, background: str = "#FFFFFF",
                  page_size: str = "auto", page_mode: str = "fit",
                  max_edge: int = 0, keep_metadata: bool = False,
                  rotate: int = 0, flip_h: bool = False, flip_v: bool = False,
                  crop_left: int = 0, crop_top: int = 0,
                  crop_right: int = 0, crop_bottom: int = 0,
                  target_width: int = 0, target_height: int = 0) -> Result:
    """
    把多张图片合并成一个多页 PDF。

    - ``sources``：源图片路径列表（按页顺序）
    - ``page_size``：``PDF_PAGE_SIZES`` 的键；``auto`` 表示页面跟随图片
    - ``page_mode``：``fit`` 保持比例留白；``exact`` 铺满页面
    - ``quality``：JPEG 编码质量（PDF 内部以 JPEG 流存储图像）
    - 大图会被限制在 ``max_edge``（若 >0），避免 PDF 体积爆炸
    - ``rotate``/``flip_h``/``flip_v``/``crop_*``：应用于每一页的几何变换
    - ``target_width``/``target_height``：**仅 auto 页面**生效——页面像素 =
      指定输出分辨率（÷72 DPI 折算英寸）；固定纸张模式忽略（纸张与 DPI 决定）
    """
    _ensure_pillow()
    if not sources:
        raise ValueError("没有要转换的图片")

    page_w_in, page_h_in = _pdf_page_size_from_key(page_size)
    # W39 (a)：auto 页面接显式尺寸——页面像素 = 指定输出分辨率，1 像素 =
    # 1/72 英寸（与 auto「÷72 DPI」语义一致）。固定纸张（非 auto）忽略。
    _auto_explicit = ((page_size or "auto").lower() == "auto"
                      and (int(target_width) > 0 or int(target_height) > 0))
    total = len(sources)
    tmp_dst = _part_path(dst)
    pages: list = []
    src_size = sum(os.path.getsize(s) for s in sources if os.path.exists(s))
    first_w = first_h = 0
    up_notes: list = []

    try:
        for idx, src in enumerate(sources):
            _check_cancel(should_cancel)
            _report(progress, 5 + 90.0 * idx / total, f"第 {idx + 1}/{total} 页")
            job = JobSpec(
                src=src, dst=tmp_dst, target="pdf", quality=quality,
                background=background, pdf_page_size=page_size,
                pdf_page_mode=page_mode, max_edge=max_edge,
                keep_metadata=keep_metadata,
                rotate=rotate, flip_h=flip_h, flip_v=flip_v,
                crop_left=crop_left, crop_top=crop_top,
                crop_right=crop_right, crop_bottom=crop_bottom,
            )
            pw, ph = page_w_in, page_h_in
            if _auto_explicit:
                tw, th = int(target_width), int(target_height)
                if tw > 0 and th > 0:
                    pw, ph = tw / 72.0, th / 72.0
                else:
                    # 只给一边：按该页源图比例推另一边（与规则 A 单边语义一致）
                    try:
                        with Image.open(src) as _im:
                            sw, sh = _im.size
                    except Exception:
                        sw = sh = 0
                    if sw > 0 and sh > 0:
                        if tw > 0:
                            pw = tw / 72.0
                            ph = max(1, round(sh * tw / float(sw))) / 72.0
                        else:
                            ph = th / 72.0
                            pw = max(1, round(sw * th / float(sh))) / 72.0
            page = _image_to_pdf_page(job, FORMATS["pdf"], pw, ph,
                                      progress, should_cancel, notes=up_notes)
            if idx == 0:
                first_w, first_h = page.size
            pages.append(page)

        _report(progress, 96, "写入 PDF")
        _check_cancel(should_cancel)
        # 注意：Pillow 的 PDF 插件会直接使用传入的 Image 对象，
        # 保存成功后不能再 close（否则 .fp 为空会报 AssertionError）。
        pages[0].save(tmp_dst, format="PDF", save_all=True, append_images=pages[1:],
                      resolution=72.0)
        for p in pages:
            try:
                p.close()
            except Exception:
                pass
        pages = []

        if os.path.exists(tmp_dst):
            os.replace(tmp_dst, dst)
    except Exception:
        for p in pages:
            try:
                p.close()
            except Exception:
                pass
        if os.path.exists(tmp_dst):
            try:
                os.remove(tmp_dst)
            except OSError:
                pass
        raise

    dst_size = os.path.getsize(dst) if os.path.exists(dst) else 0
    _report(progress, 100, "完成")
    msg = f"已生成 {total} 页 PDF"
    if up_notes:
        # 放大警告去重后并入结果提示（C.2：不许静默放大）
        seen = []
        for n in up_notes:
            if n not in seen:
                seen.append(n)
        msg += "；" + "；".join(seen)
    return Result(ok=True, src=sources[0], dst=dst, src_size=src_size,
                  dst_size=dst_size, width=first_w, height=first_h,
                  message=msg, backend="Pillow")


def _pdf_page_size_from_key(key: str) -> tuple[float, float]:
    spec = PDF_PAGE_SIZES.get((key or "auto").lower())
    if not spec or (key or "auto").lower() == "auto":
        return 0.0, 0.0
    return float(spec[1]), float(spec[2])


def pdf_page_count(path: str) -> int:
    """
    统计 PDF 页数。

    Pillow 的 PDF 插件只能读**第一页**（它把多页 PDF 当成静态图），
    所以这里直接解析 PDF 结构里的 ``/Type /Page`` 对象计数。
    """
    if not os.path.exists(path):
        return 0
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return 0
    if not data.startswith(b"%PDF"):
        return 0

    # 1) 优先找 /Type /Pages 的 /Count 属性
    import re
    counts = [int(m) for m in re.findall(rb"/Type\s*/Pages[^>]*?/Count\s+(\d+)", data)]
    counts += [int(m) for m in re.findall(rb"/Count\s+(\d+)[^>]*?/Type\s*/Pages", data)]
    if counts:
        return max(counts)

    # 2) 退回到数 /Type /Page 对象（排除 /Pages）
    n = len(re.findall(rb"/Type\s*/Page(?![sA-Za-z])", data))
    return n


# --------------------------------------------------------------------------
# W77 批2：转格式 —— Word (.docx) / Excel (.xlsx) 真 OOXML（stdlib zipfile+xml）
# --------------------------------------------------------------------------

_OOXML_MAX_DOCX_CX = 5943600      # 6.5in（Letter 8.5in − 左右 1in 页边距）EMU
_OOXML_MAX_XLSX_CX = 4876800      # 8 列 × 64px × 9525 EMU/px
_OOXML_ROW_EMU = 190500           # 默认行高 15pt = 190500 EMU
_OOXML_EMU_PX = 9525              # 96 DPI：1px = 9525 EMU


def convert_output_path(src: str, ext: str) -> str:
    """转格式产物路径：源目录 + stem + 新扩展名。

    红线（与 run_job 同款「不覆盖原图」）：
    - 目标与源同路径（同扩展名，如 pdf→pdf）→ ``_converted``；
    - 目标已存在 → ``_converted`` / ``_converted_2`` … 递增，绝不覆盖。
    """
    root, _ = os.path.splitext(os.path.abspath(src))
    src_abs = os.path.normcase(os.path.abspath(src))
    cand = f"{root}{ext}"
    if os.path.normcase(cand) == src_abs or os.path.exists(cand):
        cand = f"{root}_converted{ext}"
        n = 2
        while os.path.exists(cand):
            cand = f"{root}_converted_{n}{ext}"
            n += 1
    return cand


def _ooxml_image(src: str) -> tuple[bytes, str]:
    """读一张图 → (字节, 内嵌扩展名)。png/jpeg 原样内嵌，其它格式重编码 PNG。"""
    ext = os.path.splitext(src)[1].lower()
    if ext in (".png", ".jpg", ".jpeg"):
        with open(src, "rb") as fh:
            return fh.read(), ("png" if ext == ".png" else "jpeg")
    _ensure_pillow()
    with Image.open(src) as im:
        im.seek(0)                       # GIF/APNG 只嵌第一帧
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA")
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue(), "png"


def _ooxml_emu(w: int, h: int, max_cx: int) -> tuple[int, int]:
    """像素尺寸 → EMU（96 DPI），超过 max_cx 等比缩小。"""
    cx = int(w) * _OOXML_EMU_PX
    cy = int(h) * _OOXML_EMU_PX
    if cx > max_cx > 0:
        cy = cy * max_cx // cx
        cx = max_cx
    return max(cx, 1), max(cy, 1)


_OOXML_PKG_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
    'Target="{target}"/></Relationships>'
)

_DOCX_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Default Extension="png" ContentType="image/png"/>'
    '<Default Extension="jpeg" ContentType="image/jpeg"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
    'wordprocessingml.document.main+xml"/></Types>'
)


def images_to_docx(sources: list[str], dst: str,
                   progress: Optional[ProgressFn] = None,
                   should_cancel: Optional[CancelFn] = None) -> Result:
    """把图片嵌入一个最小可用的 Word (.docx) 文档（stdlib zipfile+xml）。

    - 每张图一个段落、行内绘图（``wp:inline``），等比缩到页宽内
    - 写 ``.part`` 临时文件后 ``os.replace``，失败/取消不留半成品
    - 源文件只读不改
    """
    if not sources:
        raise ValueError("没有要转换的图片")
    total = len(sources)
    tmp = _part_path(dst)
    try:
        media: list[tuple[str, bytes]] = []
        sizes: list[tuple[int, int]] = []
        for i, s in enumerate(sources):
            _check_cancel(should_cancel)
            _report(progress, 5 + 60.0 * i / total, f"读取第 {i + 1}/{total} 张")
            if not os.path.exists(s):
                raise FileNotFoundError(s)
            b, e = _ooxml_image(s)
            media.append((f"word/media/image{i + 1}.{e}", b))
            sizes.append(read_size(s))

        paras = []
        doc_rels = []
        for idx, ((arc, _b), (w, h)) in enumerate(zip(media, sizes), start=1):
            cx, cy = _ooxml_emu(w, h, _OOXML_MAX_DOCX_CX)
            rid = f"rId{idx}"
            name = os.path.basename(arc)
            paras.append(
                '<w:p><w:r><w:drawing>'
                '<wp:inline distT="0" distB="0" distL="0" distR="0">'
                f'<wp:extent cx="{cx}" cy="{cy}"/>'
                '<wp:effectExtent l="0" t="0" r="0" b="0"/>'
                f'<wp:docPr id="{idx}" name="图片 {idx}"/>'
                '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/'
                'drawingml/2006/picture"><pic:pic>'
                f'<pic:nvPicPr><pic:cNvPr id="{idx}" name="图片 {idx}"/>'
                '<pic:cNvPicPr/></pic:nvPicPr>'
                f'<pic:blipFill><a:blip r:embed="{rid}"/>'
                '<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
                f'<pic:spPr><a:xfrm><a:off x="0" y="0"/>'
                f'<a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
                '</pic:pic></a:graphicData></a:graphic></wp:inline>'
                '</w:drawing></w:r></w:p>'
            )
            doc_rels.append(
                f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/'
                f'officeDocument/2006/relationships/image" Target="media/{name}"/>'
            )

        document = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<w:body>' + "".join(paras) +
            '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/>'
            '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" '
            'w:header="720" w:footer="720" w:gutter="0"/></w:sectPr>'
            '</w:body></w:document>'
        )
        rels_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(doc_rels) + "</Relationships>"
        )
        pkg_rels = _OOXML_PKG_RELS.format(target="word/document.xml")

        _report(progress, 90, "写入 DOCX")
        _check_cancel(should_cancel)
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", _DOCX_CONTENT_TYPES)
            z.writestr("_rels/.rels", pkg_rels)
            z.writestr("word/document.xml", document)
            z.writestr("word/_rels/document.xml.rels", rels_xml)
            for arc, b in media:
                z.writestr(arc, b)
        os.replace(tmp, dst)
    except BaseException:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
        raise

    src_size = sum(os.path.getsize(s) for s in sources if os.path.exists(s))
    dst_size = os.path.getsize(dst) if os.path.exists(dst) else 0
    _report(progress, 100, "完成")
    return Result(ok=True, src=sources[0], dst=dst, src_size=src_size,
                  dst_size=dst_size, width=sizes[0][0], height=sizes[0][1],
                  message=f"已生成 Word 文档（内嵌 {total} 张图）", backend="OOXML")


_XLSX_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Default Extension="png" ContentType="image/png"/>'
    '<Default Extension="jpeg" ContentType="image/jpeg"/>'
    '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.'
    'spreadsheetml.sheet.main+xml"/>'
    '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-'
    'officedocument.spreadsheetml.worksheet+xml"/>'
    '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.'
    'spreadsheetml.styles+xml"/>'
    '<Override PartName="/xl/drawings/drawing1.xml" ContentType="application/vnd.openxmlformats-'
    'officedocument.drawing+xml"/></Types>'
)

_XLSX_STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    '</styleSheet>'
)


def images_to_xlsx(sources: list[str], dst: str,
                   progress: Optional[ProgressFn] = None,
                   should_cancel: Optional[CancelFn] = None) -> Result:
    """把图片嵌入一个最小可用的 Excel (.xlsx) 工作簿（stdlib zipfile+xml）。

    - 单工作表「图片」，每张图按行顺次锚定（oneCellAnchor）
    - 写 ``.part`` 临时文件后 ``os.replace``，失败/取消不留半成品
    - 源文件只读不改
    """
    if not sources:
        raise ValueError("没有要转换的图片")
    total = len(sources)
    tmp = _part_path(dst)
    try:
        media: list[tuple[str, bytes]] = []
        sizes: list[tuple[int, int]] = []
        for i, s in enumerate(sources):
            _check_cancel(should_cancel)
            _report(progress, 5 + 60.0 * i / total, f"读取第 {i + 1}/{total} 张")
            if not os.path.exists(s):
                raise FileNotFoundError(s)
            b, e = _ooxml_image(s)
            media.append((f"xl/media/image{i + 1}.{e}", b))
            sizes.append(read_size(s))

        anchors = []
        draw_rels = []
        row = 0
        for idx, ((_arc, _b), (w, h)) in enumerate(zip(media, sizes), start=1):
            cx, cy = _ooxml_emu(w, h, _OOXML_MAX_XLSX_CX)
            rid = f"rId{idx}"
            anchors.append(
                '<xdr:oneCellAnchor><xdr:from><xdr:col>0</xdr:col>'
                '<xdr:colOff>0</xdr:colOff>'
                f'<xdr:row>{row}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>'
                f'<xdr:ext cx="{cx}" cy="{cy}"/>'
                '<xdr:pic><xdr:nvPicPr>'
                f'<xdr:cNvPr id="{idx}" name="图片 {idx}"/>'
                '<xdr:cNvPicPr><a:picLocks noChangeAspect="1"/></xdr:cNvPicPr>'
                '</xdr:nvPicPr>'
                f'<xdr:blipFill><a:blip r:embed="{rid}"/>'
                '<a:stretch><a:fillRect/></a:stretch></xdr:blipFill>'
                f'<xdr:spPr><a:xfrm><a:off x="0" y="0"/>'
                f'<a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr>'
                '</xdr:pic><xdr:clientData/></xdr:oneCellAnchor>'
            )
            draw_rels.append(
                f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/'
                f'officeDocument/2006/relationships/image" '
                f'Target="../media/{os.path.basename(_arc)}"/>'
            )
            row += cy // _OOXML_ROW_EMU + 2

        drawing = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/'
            'spreadsheetDrawing" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            + "".join(anchors) + "</xdr:wsDr>"
        )
        sheet = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheetData/><drawing r:id="rId1"/></worksheet>'
        )
        workbook = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="图片" sheetId="1" state="visible" r:id="rId1"/></sheets>'
            '</workbook>'
        )
        wb_rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/'
            '2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/'
            '2006/relationships/styles" Target="styles.xml"/></Relationships>'
        )
        sheet_rels = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/'
            '2006/relationships/drawing" Target="../drawings/drawing1.xml"/></Relationships>'
        )
        draw_rels_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(draw_rels) + "</Relationships>"
        )
        pkg_rels = _OOXML_PKG_RELS.format(target="xl/workbook.xml")

        _report(progress, 90, "写入 XLSX")
        _check_cancel(should_cancel)
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", _XLSX_CONTENT_TYPES)
            z.writestr("_rels/.rels", pkg_rels)
            z.writestr("xl/workbook.xml", workbook)
            z.writestr("xl/_rels/workbook.xml.rels", wb_rels)
            z.writestr("xl/worksheets/sheet1.xml", sheet)
            z.writestr("xl/worksheets/_rels/sheet1.xml.rels", sheet_rels)
            z.writestr("xl/styles.xml", _XLSX_STYLES)
            z.writestr("xl/drawings/drawing1.xml", drawing)
            z.writestr("xl/drawings/_rels/drawing1.xml.rels", draw_rels_xml)
            for arc, b in media:
                z.writestr(arc, b)
        os.replace(tmp, dst)
    except BaseException:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
        raise

    src_size = sum(os.path.getsize(s) for s in sources if os.path.exists(s))
    dst_size = os.path.getsize(dst) if os.path.exists(dst) else 0
    _report(progress, 100, "完成")
    return Result(ok=True, src=sources[0], dst=dst, src_size=src_size,
                  dst_size=dst_size, width=sizes[0][0], height=sizes[0][1],
                  message=f"已生成 Excel 工作簿（内嵌 {total} 张图）", backend="OOXML")


# --------------------------------------------------------------------------
# 统一入口
# --------------------------------------------------------------------------

def _unique_path(path: str) -> str:
    """
    目标已存在且不允许覆盖时，返回带序号的替代路径：
    ``photo.jpg`` → ``photo(1).jpg`` → ``photo(2).jpg`` …
    """
    if not os.path.exists(path):
        return path
    root, ext = os.path.splitext(path)
    n = 1
    while True:
        cand = f"{root}({n}){ext}"
        if not os.path.exists(cand):
            return cand
        n += 1


def _claim_path(path: str) -> tuple[str, bool]:
    """
    A2③（#W5 P0）：**原子**地占住一个可用输出名，返回 (路径, 是否新建占位)。
    旧实现先 ``os.path.exists`` 再写（TOCTOU）：两个线程会同时看中同一个名字，
    于是互相覆盖 / 丢文件。这里用 ``O_CREAT|O_EXCL`` 真正抢占，
    抢不到就按 photo(1).jpg 递增，直到抢到为止。
    占位文件是 0 字节，成功后被真实产物 ``os.replace`` 掉；失败时调用方负责回收。
    """
    root, ext = os.path.splitext(path)
    n = 0
    while True:
        cand = path if n == 0 else f"{root}({n}){ext}"
        try:
            fd = os.open(cand, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            return cand, True
        except FileExistsError:
            n += 1
        except OSError as exc:
            # 拿不到独占（例如权限/只读）：退回旧的探测式取名，至少不阻塞。
            # W121 B3：这条路径曾静默吞错、把首错掩盖掉——至少记 warning
            # （原 OSError + 路径），排查写入被拒时能看到第一现场。
            fb = _unique_path(path)
            logging.getLogger("nkart").warning(
                "_claim_path 无法独占 %s（退回探测式取名 %s）：%r",
                path, fb, exc)
            return (fb, False)


def _drop_placeholder(path: str, claimed: bool) -> None:
    """只回收**我们建的 0 字节占位**；成功时它已被真实产物替换，不会命中。"""
    if not claimed:
        return
    try:
        if os.path.exists(path) and os.path.getsize(path) == 0:
            os.remove(path)
    except OSError:
        pass


# --------------------------------------------------------------------------
# 切图（B，#W5）：一张大图切成 N 块，**统一缩放**后每块压到 target_bytes 以内
# --------------------------------------------------------------------------
# 为什么是「统一缩放 + 等分」而不是「每块各自压满」：后者三块尺寸不一、无法拼回
# （实测 3366x4328 / 3448x4432 / 3556x4572）；统一缩放后三块同尺寸、可无缝拼接
# （实测 8K 素材 3 等分 → 3350x4308 ×3，8.92/8.53/8.05 MiB，PSNR 52dB）。

def _split_out_boxes(total: int, n: int, overlap: int) -> list[tuple[int, int]]:
    """
    在**输出画布**上把 total 像素分成 n 段（含 overlap 重叠），返回 [(start, end)]。

    - 整数段长保证每块长度**完全一致**（验收要求「三块尺寸相同」）；
      除不尽的尾部余量丢弃，所以「合计 ≈ n × 单块」。
    - 段长与步长都**对齐到 8 像素**：JPEG 按 8×8 分块编码，边界对齐后
      重叠区在两块里落进完全相同的 8×8 块、内容也相同 → 解码后逐像素一致
      （不对齐时同一段内容被切成不同的块，重叠区会差出十几个灰阶）。
    """
    if total <= 0 or n <= 0:
        return [(0, 0)] * max(1, n)

    def _align8(x: int) -> int:
        return (x // 8) * 8 if x >= 8 else x

    if overlap <= 0:
        seg = max(1, _align8(total // n))
        return [(i * seg, (i + 1) * seg) for i in range(n)]

    seg = max(1, _align8((total + (n - 1) * overlap) // n))
    step = seg - overlap
    if step < 1:                      # 重叠过大时至少留 1 像素步长
        step = 1
    boxes = []
    for i in range(n):
        a = i * step
        boxes.append((a, min(total, a + seg)))
    return boxes


def _split_group_paths(dst: str, n: int, k: int) -> list[str]:
    """切图输出路径：``stem_1of3.jpg`` / ``stem(1)_1of3.jpg``（k>0 时整组同后缀）。"""
    root, ext = os.path.splitext(dst)
    suf = "" if k <= 0 else f"({k})"
    return [f"{root}{suf}_{i}of{n}{ext}" for i in range(1, n + 1)]


def _claim_group(paths: list[str]) -> str:
    """
    整组原子占位。返回 'ok'（全部占住）/ 'retry'（有竞争，换一组名字）/
    'free'（拿不到独占，退回旧行为直接用）。
    """
    got: list[str] = []

    def _release():
        for p in got:
            try:
                os.remove(p)
            except OSError:
                pass

    for p in paths:
        try:
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            got.append(p)
        except FileExistsError:
            _release()
            return "retry"
        except OSError:
            _release()
            return "free"
    return "ok"


def _remove_many(paths) -> None:
    for p in paths:
        try:
            if p and os.path.exists(p):
                os.remove(p)
        except OSError:
            pass


def split_to_size(job: JobSpec, progress: Optional[ProgressFn] = None,
                  should_cancel: Optional[CancelFn] = None) -> list[Result]:
    """
    切图：按 ``split_axis`` 把源图等分 ``split_count`` 块，**统一缩放系数 s**
    让每块在固定画质下都 ≤ ``target_bytes``，每块一条 Result。

    - 重叠 ``split_overlap`` 按**统一缩放后的输出画布**像素计；
    - 每块用画布裁出来的**显式尺寸**编码，绝不逐块跑 compress_to_size
      （那会按各自体积缩尺寸，破坏统一尺寸、导致无法拼回）；
    - s 搜索：s=1 先编码各片找最重的一片做参考 → 只在参考片上二分 →
      用真实画布校验全部片，超标就降一档重试（最多 3 次）；
    - 缩到短边 16px 仍超标 → 如实抛「未达标」，不产出废图。
    """
    _ensure_pillow()
    spec = FORMATS.get(job.target)
    if not spec:
        raise ValueError(f"未知的目标格式：{job.target}")
    if spec.get("is_document"):
        raise RuntimeError("切图暂不支持文档格式（PDF）")
    if spec.get("ffmpeg_only"):
        raise RuntimeError(f"切图暂不支持该格式（{spec['label']} 需要 ffmpeg 编码），"
                           "请改用 JPEG / PNG / WebP / TIFF / BMP")
    n = int(job.split_count or 0)
    if n < 2:
        raise ValueError("切图块数必须 >= 2")
    budget = int(job.target_bytes or 0)
    if budget <= 0:
        raise ValueError("切图必须设置「每块目标体积」")
    overlap = max(0, int(job.split_overlap or 0))
    if overlap:
        # 对齐到 8 像素（见 _split_out_boxes）：JPEG 分块对齐后重叠区才逐像素一致
        overlap = (overlap + 7) // 8 * 8
    quality = max(1, min(100, int(job.quality or 92)))

    raw_w, raw_h = read_size(job.src)
    if raw_w * raw_h > 300_000_000:
        raise RuntimeError(
            f"图片过大（{raw_w}×{raw_h} ≈ {raw_w * raw_h / 1e6:.0f} 百万像素），"
            "切图暂不支持这个体量，请先缩小或分批处理")

    out_dir = os.path.dirname(os.path.abspath(job.dst)) or "."
    # 探测/半成品目录也放输出目录旁（A1 同款教训：系统 TEMP 在受限环境写不进去）
    work_dir = tempfile.mkdtemp(prefix=f"imagetool_split_{os.getpid()}_",
                                dir=out_dir)

    try:
        # 这两行也必须在 try 里：取消/进度回调一旦抛错，
        # work_dir 就没人回收，会在输出目录留下 imagetool_split_* 残留。
        _report(progress, 4, "读取图片")
        _check_cancel(should_cancel)
        with _open_source(job.src) as im0:
            base = apply_transform(im0, job) if has_transform(job) else im0
            base.load()
            bw, bh = base.size

            axis = (job.split_axis or "auto").lower()
            if axis not in ("auto", "w", "h"):
                axis = "auto"
            if axis == "auto":
                axis = "w" if bw >= bh else "h"
            total_src = bw if axis == "w" else bh

            q_job = JobSpec(**{**job.to_dict(), "quality": quality,
                               "target_bytes": 0, "split_count": 0})
            save_kw = dict(_save_kwargs(q_job, spec))
            if job.target == "jpeg":
                # 关掉色度 subsampling（4:4:4）：4:2:0 会在 MCU 边缘做填充，
                # 让两块的重叠区解码出差出几十个灰阶（实测噪声图 max diff=32）。
                # 段长已对齐 8 像素，4:4:4 下两块的重叠区落进完整且相同的 8×8 块
                # → 解码后逐像素一致。代价是文件略大，统一缩放会自己把 s 压下来。
                save_kw["subsampling"] = 0

            def canvas_size(s: float) -> tuple[int, int]:
                return (max(1, int(round(bw * s))), max(1, int(round(bh * s))))

            def boxes_at(s: float):
                cw, ch = canvas_size(s)
                total = cw if axis == "w" else ch
                return _split_out_boxes(total, n, overlap), cw, ch

            def piece_from_canvas(canvas_im, boxes, idx):
                a, b = boxes[idx]
                if axis == "w":
                    box = (a, 0, b, canvas_im.size[1])
                else:
                    box = (0, a, canvas_im.size[0], b)
                return canvas_im.crop(box)

            def encode_to(piece, path) -> int:
                img = piece
                try:
                    if not spec.get("alpha"):
                        img = _flatten_alpha(piece, q_job)
                    img.save(path, format=spec["pillow"], **save_kw)
                finally:
                    if img is not piece:
                        try:
                            img.close()
                        except Exception:
                            pass
                return os.path.getsize(path) if os.path.exists(path) else 0

            # ---- ②-1 s=1 先编码各片，找出最重的一片做参考 ----
            _report(progress, 8, "测算每块体积")
            boxes1, cw1, ch1 = boxes_at(1.0)
            sizes1: list[int] = []
            for i in range(n):
                _check_cancel(should_cancel)
                piece = piece_from_canvas(base, boxes1, i)
                p = os.path.join(work_dir, f"ref_{i}{spec['ext']}")
                try:
                    sizes1.append(encode_to(piece, p))
                finally:
                    _remove_many([p])
            ref = max(range(n), key=lambda i: sizes1[i])

            # ---- ②-2 只在参考片上二分 s ----
            lo, hi = 0.0, 1.0
            if sizes1[ref] and sizes1[ref] <= budget:
                s = 1.0
            else:
                probe = os.path.join(work_dir, f"ref_bin{spec['ext']}")
                for _ in range(9):
                    mid = (lo + hi) / 2.0
                    if mid <= 0.001:
                        break
                    _check_cancel(should_cancel)
                    bcw, bch = canvas_size(mid)
                    bboxes, _, _ = boxes_at(mid)
                    if axis == "w":
                        x0 = min(bw, max(0, int(round(bboxes[ref][0] / mid))))
                        x1 = min(bw, max(x0 + 1, int(round(bboxes[ref][1] / mid))))
                        reg = base.crop((x0, 0, x1, bh)).resize(
                            (max(1, bboxes[ref][1] - bboxes[ref][0]), bch),
                            Image.LANCZOS)
                    else:
                        y0 = min(bh, max(0, int(round(bboxes[ref][0] / mid))))
                        y1 = min(bh, max(y0 + 1, int(round(bboxes[ref][1] / mid))))
                        reg = base.crop((0, y0, bw, y1)).resize(
                            (bcw, max(1, bboxes[ref][1] - bboxes[ref][0])),
                            Image.LANCZOS)
                    try:
                        sz = encode_to(reg, probe)
                    finally:
                        _remove_many([probe])
                        try:
                            reg.close()
                        except Exception:
                            pass
                    if sz and sz <= budget:
                        lo = mid
                    else:
                        hi = mid
                s = lo if lo > 0 else 0.001

            # ---- ②-3 用真实画布校验全部片，超标降档（最多 3 次）----
            parts: list[str] = []
            pieces_meta: list[tuple[int, int]] = []
            sizes: list[int] = []
            ok = False
            for attempt in range(4):
                _check_cancel(should_cancel)
                _remove_many(parts)
                parts, pieces_meta, sizes = [], [], []
                cw, ch = canvas_size(s)
                boxes, _, _ = boxes_at(s)
                _report(progress, 20 + 10 * attempt, "统一缩放")
                canvas_im = base if (cw, ch) == (bw, bh) else base.resize(
                    (cw, ch), Image.LANCZOS)
                try:
                    for i in range(n):
                        _check_cancel(should_cancel)
                        piece = piece_from_canvas(canvas_im, boxes, i)
                        part = os.path.join(work_dir, f"piece_{i}{spec['ext']}.part")
                        sz = encode_to(piece, part)
                        parts.append(part)
                        pieces_meta.append(piece.size)
                        sizes.append(sz)
                        _report(progress, 35 + 55.0 * (i + 1) / n,
                                f"编码 {i + 1}/{n}")
                finally:
                    if canvas_im is not base:
                        try:
                            canvas_im.close()
                        except Exception:
                            pass
                min_edge = min(min(w, h) for w, h in pieces_meta) if pieces_meta else 0
                if sizes and all(x <= budget for x in sizes) and min_edge >= 16:
                    ok = True
                    break
                if min_edge < 16:
                    break          # 已到短边下限，再降就是废图
                if attempt == 3:
                    break
                s *= 0.96          # 降一档重试

            if not ok:
                max_sz = max(sizes) if sizes else 0
                min_edge = min((min(w, h) for w, h in pieces_meta), default=0)
                raise RuntimeError(
                    f"切图未达标：有块超过目标 {budget} 字节（实际最大 {max_sz}），"
                    f"已缩到短边 {min_edge}px；如需达标请调低画质或减小目标体积")

            # ---- ④ 整组取名 + 原子占位 ----
            _check_cancel(should_cancel)
            paths: list[str] = []
            if job.overwrite:
                paths = _split_group_paths(job.dst, n, 0)
            else:
                for k in range(0, 500):
                    cand = _split_group_paths(job.dst, n, k)
                    if any(os.path.exists(p) for p in cand):
                        continue
                    st = _claim_group(cand)
                    if st == "ok":
                        paths = cand
                        break
                    if st == "free":
                        paths = cand      # 拿不到独占，退回旧行为
                        break
                if not paths:
                    raise RuntimeError("无法为切图分配输出文件名（目录被占用？）")

            # ---- ⑤ 落盘：全部 .part 原子替换到各自目标 ----
            src_size = os.path.getsize(job.src)
            results: list[Result] = []
            try:
                for i in range(n):
                    _check_cancel(should_cancel)
                    if not os.path.exists(parts[i]) or os.path.getsize(parts[i]) <= 0:
                        raise RuntimeError(f"第 {i + 1} 块没有生成文件，切图中止")
                    os.replace(parts[i], paths[i])
                    w, h = pieces_meta[i]
                    results.append(Result(
                        ok=True, src=job.src, dst=paths[i], src_size=src_size,
                        dst_size=sizes[i], width=w, height=h,
                        message=f"第 {i + 1}/{n} 块 {w}×{h}，{sizes[i]} 字节",
                        backend="Pillow"))
            except BaseException:
                # 失败/取消：回收已落盘的块 + 占位，绝不留半套
                _remove_many(paths)
                raise

            _report(progress, 100, "完成")
            return results
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def _materialize_fit(job: JobSpec) -> str:
    """N2 比例适配（presets 第 3 阶段）：目标比例与源图不同且指定了
    fit_mode 时，把源图预处理成一张等比适配的临时 PNG，返回其路径；
    不需要适配返回 ''。

    为什么物化换 src 而不是在编码器里就地适配：run_pillow / compress_to_size
    / split_to_size 各自 open(source)，逐处接线要改四个编码器；物化一次、
    换一个 job.src，下游完全无感。算法全在 fit.py（纯函数），这里只负责
    读写文件与 EXIF，临时文件由 run_job 的 finally 统一回收。
    """
    if not getattr(job, "fit_mode", ""):
        return ""
    spec = FORMATS.get(job.target)
    if spec and spec.get("is_document"):
        return ""
    tw, th = int(job.target_width or 0), int(job.target_height or 0)
    if tw <= 0 or th <= 0:
        return ""
    _ensure_pillow()
    import fit as fit_mod
    src_w, src_h = read_size(job.src)
    # W50/F8：目标超过原图时不许放大主体——edge/blur 原生补边且画布 growth，
    # crop 模式此场景没有可裁内容，统一走补边（主体保持自然像素尺寸居中）。
    # 等比放大目标（needs_fit=False 但目标超过源尺寸）同样要物化补边。
    pad_needed = tw > src_w or th > src_h
    if not pad_needed and not fit_mod.needs_fit(src_w, src_h, tw, th):
        return ""
    with _open_source(job.src) as im:
        mode = job.fit_mode
        if pad_needed and mode == "crop":
            mode = "edge"
        out = fit_mod.apply_fit(mode, im, tw, th)
        if out is im:
            return ""
        # W50/F2：预设目标尺寸必须**精确等于目标**——画布按比例圆整可能差
        # 1px（1501×1500→1500×1500 出 1500×1499 会被 1:1 平台拒收），
        # 用 LANCZOS 校正到精确目标（画布比例与目标偏差 <0.001，属等比缩放）。
        if out.size != (tw, th):
            out = out.resize((tw, th), Image.LANCZOS)
        exif = None
        if job.keep_metadata:
            try:
                exif = im.getexif()
            except Exception:
                exif = None
        fd, path = tempfile.mkstemp(prefix="_nkfit_", suffix=".png")
        os.close(fd)
        try:
            if exif:
                out.save(path, format="PNG", exif=exif)
            else:
                out.save(path, format="PNG")
        except BaseException:
            try:
                os.remove(path)
            except OSError:
                pass
            raise
    return path


def run_job(job: JobSpec, progress: Optional[ProgressFn] = None,
            should_cancel: Optional[CancelFn] = None) -> Result:
    """执行一个任务，自动选择后端。"""
    spec = FORMATS.get(job.target)
    if not spec:
        raise ValueError(f"未知的目标格式：{job.target}")

    # 规则 C.3：绝不覆盖原图——输出路径与源文件相同就自动改名（W69 A2：
    # 原实现直接 raise，逼用户改设置；「输出到源目录 + 覆盖同名」时最
    # 容易踩到）。挑一个不撞源、不撞现有文件的名字继续输出，overwrite=True
    # 也拦——原图任何时候都不许被写。
    rename_note = ""
    if os.path.normcase(os.path.abspath(job.dst)) == \
            os.path.normcase(os.path.abspath(job.src)):
        _root, _ext = os.path.splitext(job.dst)
        _cand = f"{_root}_converted{_ext}"
        _n = 2
        while os.path.exists(_cand):
            _cand = f"{_root}_converted_{_n}{_ext}"
            _n += 1
        job = JobSpec(**{**job.to_dict(), "dst": _cand})
        rename_note = (f"输出路径与源文件相同，已自动改名 "
                       f"{os.path.basename(_cand)}，不覆盖原图")

    # N2 比例适配：目标比例与源图不同先物化成临时 PNG（fit.py 出算法），
    # 切图 / 压缩到体积 / 普通转换三条路共用这一个入口，任务结束统一回收。
    fit_tmp = _materialize_fit(job)
    if fit_tmp:
        # W50：物化只换「算法输入」；结果提示的「原图」口径仍是用户源图
        # （变换后的），否则补边物化后 ⚠ 放大输出 会静默丢失。
        _ow, _oh = read_size(job.src)
        _nw, _nh = transform_size(_ow, _oh, job)
        job = JobSpec(**{**job.to_dict(), "src": fit_tmp,
                         "note_src_w": _nw, "note_src_h": _nh})

    def _cleanup_fit():
        if fit_tmp:
            try:
                os.remove(fit_tmp)
            except OSError:
                pass

    # 切图（B，#W5）：split_count >= 2 走独立分支，输出命名自己管
    # （每块是 stem_1of3.jpg 这种固定名字，不能靠 _unique_path 逐块去重）。
    if job.split_count and job.split_count >= 2:
        try:
            results = split_to_size(job, progress, should_cancel)
            head = results[0]
            head.outputs = [r.to_dict() for r in results]
            mb = " / ".join(f"{r.dst_size / 1048576:.2f}" for r in results)
            total_bytes = sum(r.dst_size for r in results)
            head.message = (f"已切成 {len(results)} 张：每块 {mb} MB"
                            f"（合计 {total_bytes / 1048576:.2f} MB），"
                            f"尺寸 {head.width}×{head.height}")
            return head
        finally:
            _cleanup_fit()

    # 同名输出的处理：默认（overwrite=False）自动加序号，绝不静默覆盖；
    # 显式允许覆盖时，在结果里写清「已覆盖」，让用户看得见。
    # A2③（#W5 P0）：取名必须**原子占位**（O_CREAT|O_EXCL），旧代码先
    # os.path.exists 再写是 TOCTOU —— 并发同 dst 时两个线程会看中同一个名字，
    # 于是互相覆盖 / 丢文件（race_test2.py 实测）。
    claimed = False
    try:
        note = rename_note
        if job.overwrite:
            if os.path.exists(job.dst):
                note = f"已覆盖同名文件 {os.path.basename(job.dst)}"
        else:
            new_dst, created = _claim_path(job.dst)
            claimed = created
            if new_dst != job.dst:
                _extra = f"已改名 {os.path.basename(new_dst)}，避免覆盖同名文件"
                note = f"{note}；{_extra}" if note else _extra
            # 名字已被我们用 0 字节占位原子占住，交给下游时允许写入这个名字
            job = JobSpec(**{**job.to_dict(), "dst": new_dst, "overwrite": True})

        # PDF 等文档格式没有"体积"概念，目标体积对它无效，按普通转换走
        if job.target_bytes and job.target_bytes > 0 and not spec.get("is_document"):
            result = compress_to_size(job, progress, should_cancel)
        elif spec.get("ffmpeg_only"):
            result = run_ffmpeg(job, progress, should_cancel)
        else:
            result = run_pillow(job, progress, should_cancel)
    except BaseException:
        # 失败/取消：回收我们建的空占位，别在目录里留 0 字节垃圾
        _drop_placeholder(job.dst, claimed)
        raise
    finally:
        # N2 适配临时文件只在处理期间存在，成功/失败/取消都回收
        _cleanup_fit()

    if not result.ok:
        _drop_placeholder(job.dst, claimed)

    if note:
        result.message = f"{result.message}；{note}" if result.message else note
    return result


def default_output_path(src: str, target: str, out_dir: Optional[str] = None) -> str:
    """推导默认输出路径：同目录同主名 + 新扩展名。"""
    stem = os.path.splitext(os.path.basename(src))[0]
    d = out_dir or os.path.dirname(os.path.abspath(src))
    return os.path.join(d, f"{stem}{FORMATS[target]['ext']}")
