# -*- coding: utf-8 -*-
"""
轻识图片批量处理器 —— 桌面 GUI
============================

基于 PySide6 (Qt 6) + Pillow 的本地图片格式转换 / 高质量压缩 / PDF 合并工具。

特性
----
- 拖拽 & 按钮添加文件，支持批量队列
- 目标格式：PNG / JPEG / WebP / AVIF / BMP / TIFF / GIF / JPEG XL / JPEG 2000 / PDF
- 质量滑杆（1-100），可选无损模式
- 目标体积模式：先定尺寸再定画质（画质优先 / 平衡 / 尺寸优先三种策略）
- 图片转 PDF：多图自动合并为一个多页 PDF，支持 A4/A5/A3 等页面尺寸
- 可选按最长边缩放（支持任意超大像素尺寸）
- 后台线程执行，界面不卡死，随时可取消
- 逐文件显示 原始体积 → 目标体积、压缩比、耗时
"""

from __future__ import annotations

import os
import csv
import math
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import logging
from logging.handlers import RotatingFileHandler
from dataclasses import dataclass, field

from PySide6.QtCore import (QObject, QRunnable, QThreadPool, Qt, Signal, QTimer,
                            QSettings, QSize, QRect, QRectF, QPointF, QPoint,
                            QEvent, QCoreApplication)
from PySide6.QtGui import (QAction, QColor, QDesktopServices, QFont,
                           QFontDatabase, QIcon, QKeySequence, QPainter,
                           QPainterPath, QPixmap, QLinearGradient, QPen, QBrush,
                           QPolygonF, QShortcut)
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFrame,
    QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QProgressBar, QPushButton, QSizePolicy, QSlider,
    QSpinBox, QStyle, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
    QButtonGroup, QToolButton, QSplitter, QScrollArea, QStackedWidget, QLayout,
    QDialog, QMenu, QInputDialog, QPlainTextEdit,
    QListWidget, QListWidgetItem, QStyledItemDelegate, QAbstractItemView,
)

import core
import presets
import batch_queue

# W148 品牌单一来源：产品名/版本统一取 brand.py；iss 的同名字段手工同步
from brand import PRODUCT_NAME, VERSION

APP_NAME = PRODUCT_NAME
APP_ID = "NkartImageEditor"
APP_VERSION = VERSION


def _icon_path() -> str:
    """定位图标文件（兼容 PyInstaller 打包后的 _MEIPASS 目录）。"""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        for cand in (os.path.join(base, "icon.ico"),
                     os.path.join(base, "icon.png")):
            if os.path.exists(cand):
                return cand
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.join(here, "icon.ico"),
                 os.path.join(here, "icon.png")):
        if os.path.exists(cand):
            return cand
    return ""


def _deviation(message: str) -> bool:
    """「成功但有偏离」判定：已缩小尺寸 / 未能压到目标。

    这两种情况 Result.ok 仍是 True，但必须显式告诉用户（W3 拍板：
    预算不超标是硬约束，指定尺寸是尽量满足、满足不了就明示），
    不能只把话藏在 message / tooltip 里。
    """
    m = message or ""
    return "已缩小" in m or "未能压到目标" in m


def _over_budget(message: str) -> bool:
    """「体积超标」判定（W9 规则 2）：core 在超预算时以「✗ 超标」开头。

    这类结果仍然产出（规则 2 的 (i)：不失败），但必须在结果行一眼看见，
    tooltip 里带目标值 / 实际值 / 超出百分比与那句固定建议。
    """
    return "✗ 超标" in (message or "")


# --------------------------------------------------------------------------
# 1.3.3 ③：完成摘要条 —— 失败原因的人话翻译（纯函数，便于单测）
# --------------------------------------------------------------------------

# 失败原文 → (人话原因, 修复建议)。命中第一条即用；都没命中就取原文首行。
# 原文一个字符都不丢：原始 message 仍完整存进行状态与清单文件。
_REASON_RULES: tuple[tuple[str, str, str], ...] = (
    ("写入被拒绝", "写不进去：文件被系统或安全软件挡住了",
     "把本程序加入杀毒/安全软件信任区，或换一个输出目录"),
    ("拒绝访问", "写不进去：没有这个目录的写入权限",
     "换个输出目录，或给该目录写权限"),
    ("access is denied", "写不进去：没有这个目录的写入权限",
     "换个输出目录，或给该目录写权限"),
    ("permission denied", "写不进去：没有这个目录的写入权限",
     "换个输出目录，或给该目录写权限"),
    ("no space", "磁盘空间不够", "清理磁盘空间后重试"),
    ("磁盘空间", "磁盘空间不够", "清理磁盘空间后重试"),
    ("ffmpeg", "这个格式要用 FFmpeg，本机没找到它",
     "改用 WebP 格式（本机不用 FFmpeg）"),
    ("无损", "无损模式和目标体积互相打架", "关掉「无损模式」再重试"),
    ("未能压到目标", "怎么压都压不到目标体积", "把目标体积调大 1 MB 再试"),
    ("目标体积", "怎么压都压不到目标体积", "把目标体积调大 1 MB 再试"),
    ("cannot identify", "原图打不开（文件损坏或不是图片）", "换一张图，或先修复原图"),
    ("truncated", "原图不完整（文件损坏）", "重新下载或拷贝原图再试"),
    ("broken data stream", "原图损坏", "换一张图，或先修复原图"),
    ("not a tiff", "这张图当前打不开", "换一张图再试"),
    ("unsupported", "这个格式本机处理不了", "换成 PNG / JPEG / WebP 再试"),
)


def _failure_reason_advice(message: str) -> tuple[str, str]:
    """失败原文 → (人话原因, 修复建议)。

    原始 message 一个字都不改；这里只是额外给出一句能照着做的说法。
    """
    m = (message or "").strip()
    low = m.lower()
    for key, reason, advice in _REASON_RULES:
        if key in low:
            return reason, advice
    if not m:
        return "原因不明", "打开「任务详情」看完整原文"
    head = m.splitlines()[0].strip()
    return (head[:120] or "原因不明"), "打开「任务详情」看完整原文"


# 本批强制子目录名形如 {平台}_{条目}_{时间戳}（amazon_main_20261219_131523）。
_BATCH_SUBDIR_RE = re.compile(r"_\d{8}(_\d{6})?$")


def _is_batch_subdir(name: str) -> bool:
    """目录名是否是「平台_条目_时间戳」形式的本批强制子目录。"""
    return bool(_BATCH_SUBDIR_RE.search(name or ""))


# --------------------------------------------------------------------------
# 后台任务
# --------------------------------------------------------------------------

@dataclass
class TaskRow:
    """队列中的一行。"""
    src: str
    target: str
    dst: str = ""
    status: str = "等待中"
    src_size: int = 0
    dst_size: int = 0
    message: str = ""
    elapsed: float = 0.0
    backend: str = ""
    src_label: str = ""     # 源文件格式说明，如「PNG（无损·透明）」
    width: int = 0          # 输出宽度
    height: int = 0         # 输出高度
    progress: float = 0.0   # W14 N4：单任务进度（0-100），状态列里显示
    preset_key: str = ""    # W14 N1：多预设展开行所服务的预设 key
    expanded: bool = False  # W14 N1：多预设追加出来的行（预设组合变更时清掉）
    src_w: int = 0          # W123-⑥：源图宽（批量并发的内存维度估算用）
    src_h: int = 0          # W123-⑥：源图高
    check_result: object = None   # W215 主图体检结果（checker.check_image 返回值）


# ── W215：主图体检慢档（B 档，结果页显式触发）后台任务 ───────────────
class _HealthDeepSignals(QObject):
    """主图体检 B 档（文字检出）线程 → UI 的信号桥。"""
    row_done = Signal(int, object)   # 行号, checker.check_text 结果
    progress = Signal(int, int)      # 已完成, 总数
    finished = Signal(int)           # 实际处理张数


class _HealthDeepTask(QRunnable):
    """W215：逐张跑主图体检 B 档（RapidOCR 单例）；不阻塞 UI。

    结果只写回 check_result，不拦截任何任务（只报数量、不做水印语义）。
    """

    def __init__(self, jobs: list):
        super().__init__()
        self.jobs = list(jobs)
        self.sig = _HealthDeepSignals()
        self.cancelled = False

    def run(self) -> None:
        import checker
        done = 0
        total = len(self.jobs)
        for idx, path in self.jobs:
            if self.cancelled:
                break
            try:
                res = checker.check_text(path)
            except Exception as exc:      # noqa: BLE001 —— OCR 失败不拖垮体检
                res = {"kind": "text", "status": "WARN", "value": 0,
                       "icon": "⚠", "reason": f"文字检出失败：{exc}",
                       "items": []}
            done += 1
            self.sig.row_done.emit(idx, res)
            self.sig.progress.emit(done, total)
        self.sig.finished.emit(done)


# ── W100：锁比例联动 / 原图尺寸提示（纯函数，便于测试） ──────────────
def linked_dim(side: str, value: int, src_w: int, src_h: int) -> int:
    """锁比例联动：side 是被用户编辑的一边（"width"/"height"），
    按原图比例算另一边（四舍五入、≥1）；算不出返回 0（保持现状）。"""
    if value <= 0 or src_w <= 0 or src_h <= 0:
        return 0
    if side == "width":          # 改了宽 → 算高
        v = value * src_h / src_w
    else:                        # 改了高 → 算宽
        v = value * src_w / src_h
    return max(1, int(v + 0.5))


def src_size_text(dims, diff: int = 0) -> str:
    """原图尺寸文案。dims=(w,h) 或 None；diff=另有多少张尺寸不同。"""
    if not dims:
        return "原图 —"
    txt = f"原图 {dims[0]} × {dims[1]}"
    if diff:
        txt += f"（另有 {diff} 张不同尺寸）"
    return txt


def out_size_text(w: int, h: int) -> str:
    """输出尺寸提示文案（0 = 自动）。"""
    if w > 0 and h > 0:
        return f"输出 {w} × {h}"
    if w > 0:
        return f"输出 宽 {w}（高 自动）"
    if h > 0:
        return f"输出 高 {h}（宽 自动）"
    return "输出 自动"


# ── W121 B1/B2：失败任务日志 + 写入被拒可操作提示（纯函数，便于测试） ──
def _is_write_denied(exc: BaseException) -> bool:
    """是否「写入被拒」：PermissionError / WinError 5·13·32·33 / errno 13 /
    文案含 Access is denied·Permission denied·拒绝访问。"""
    if isinstance(exc, PermissionError):
        return True
    if isinstance(exc, OSError):
        if getattr(exc, "winerror", None) in (5, 13, 32, 33):
            return True
        if getattr(exc, "errno", None) == 13:
            return True
    m = str(exc).lower()
    return ("access is denied" in m or "permission denied" in m
            or "拒绝访问" in m)


def _denied_stage(exc: BaseException, fallback_path: str = "") -> tuple[str, str]:
    """写入被拒发生在哪个阶段（目标/临时/重命名）+ 路径。

    filename2（os.replace 的 dst）→「重命名」；filename 含 .part →「临时」；
    否则扫 traceback 内层帧源码行（os.replace / .part）；再不行默认「目标」。
    路径优先 filename2 → filename → fallback_path。
    """
    import linecache
    fn2 = getattr(exc, "filename2", None) or ""
    fn = getattr(exc, "filename", None) or ""
    if fn2:
        return "重命名", str(fn2)
    if ".part" in fn:
        return "临时", fn
    tb = exc.__traceback__
    while tb is not None:
        line = linecache.getline(tb.tb_frame.f_code.co_filename,
                                 tb.tb_lineno)
        if "os.replace" in line:
            return "重命名", fn or fallback_path
        if ".part" in line:
            return "临时", fn or fallback_path
        tb = tb.tb_next
    return "目标", fn or fallback_path


def _write_denied_hint(exc: BaseException, fallback_path: str = "") -> str | None:
    """写入被拒 → 可操作提示（阶段+路径在前，原始错误保留在末尾）；
    不是写入被拒返回 None。"""
    if not _is_write_denied(exc):
        return None
    stage, path = _denied_stage(exc, fallback_path)
    return (f"写入被拒绝（阶段：{stage}，路径：{path}）：可能被安全软件"
            f"（腾讯电脑管家/杀毒）拦截，请把 QingshiImage.exe 加入信任区，"
            f"或暂时退出，或换个输出目录。原始错误："
            f"{type(exc).__name__}: {exc}")


def _failure_detail(src: str, dst: str, exc: BaseException,
                    stage: str = "") -> str:
    """失败任务的用户文案 + nkart.log 记录（W121 B1：界面报过错但日志没记）。

    先记 源/目标/阶段/完整 traceback，再给文案：写入被拒 → 可操作提示，
    否则「类型: 原因」。写拒阶段按 Chief 口径（目标/临时/重命名），
    非写拒用进度回调记到的阶段。
    """
    if _is_write_denied(exc):
        log_stage, _path = _denied_stage(exc, dst or "")
    else:
        log_stage = stage or "-"
    logging.getLogger("nkart").error(
        "任务失败 src=%s dst=%s 阶段=%s\n%s",
        src, dst, log_stage, traceback.format_exc())
    hint = _write_denied_hint(exc, dst or "")
    return hint if hint else f"{type(exc).__name__}: {exc}"


class WorkerSignals(QObject):
    progress = Signal(int, float, str)     # row, percent, stage
    finished = Signal(int, object)         # row, Result
    failed = Signal(int, str)              # row, message
    cancelled = Signal(int)


class Worker(QRunnable):
    """在线程池中执行单个文件的转换任务。"""

    def __init__(self, row_index: int, job: core.JobSpec, cancel_flag):
        super().__init__()
        self.row_index = row_index
        self.job = job
        self.cancel_flag = cancel_flag
        self.signals = WorkerSignals()

    def run(self):
        last_stage = {"s": ""}
        try:
            def prog(pct, stage):
                if stage:
                    last_stage["s"] = stage
                self.signals.progress.emit(self.row_index, pct, stage)

            def should_cancel():
                return self.cancel_flag.is_set()

            result = core.run_job(job=self.job, progress=prog,
                                  should_cancel=should_cancel)
            if not result.ok:
                # W121 B1：失败但没抛异常的（core 返回 ok=False）也记一笔
                logging.getLogger("nkart").error(
                    "任务失败 src=%s dst=%s 阶段=%s message=%s",
                    self.job.src, self.job.dst,
                    last_stage["s"] or "-", result.message)
            self.signals.finished.emit(self.row_index, result)
        except core.Cancelled:
            self.signals.cancelled.emit(self.row_index)
        except Exception as exc:  # noqa: BLE001
            detail = _failure_detail(self.job.src, self.job.dst, exc,
                                     last_stage["s"])
            self.signals.failed.emit(self.row_index, detail)


class PdfMergeWorker(QRunnable):
    """
    把队列里的多张图片合并成一个多页 PDF。

    与普通 Worker 不同：它只处理「第一个」队列行，
    其余行的状态由 UI 层统一标记为「已并入 PDF」。
    """

    def __init__(self, row_index: int, sources: list[str], dst: str,
                 options: dict, cancel_flag):
        super().__init__()
        self.row_index = row_index
        self.sources = sources
        self.dst = dst
        self.options = options
        self.cancel_flag = cancel_flag
        self.signals = WorkerSignals()

    def run(self):
        last_stage = {"s": ""}
        try:
            def prog(pct, stage):
                if stage:
                    last_stage["s"] = stage
                self.signals.progress.emit(self.row_index, pct, stage)

            def should_cancel():
                return self.cancel_flag.is_set()

            result = core.images_to_pdf(self.sources, self.dst, prog, should_cancel,
                                        **self.options)
            if not result.ok:
                # W121 B1：PDF 合并失败同样入日志
                logging.getLogger("nkart").error(
                    "任务失败 src=%s dst=%s 阶段=%s message=%s",
                    self.sources[0] if self.sources else "", self.dst,
                    last_stage["s"] or "-", result.message)
            self.signals.finished.emit(self.row_index, result)
        except core.Cancelled:
            self.signals.cancelled.emit(self.row_index)
        except Exception as exc:  # noqa: BLE001
            detail = _failure_detail(self.sources[0] if self.sources else "",
                                     self.dst, exc, last_stage["s"])
            self.signals.failed.emit(self.row_index, detail)


# --------------------------------------------------------------------------
# UI 辅助
# --------------------------------------------------------------------------

def human_size(n: int) -> str:
    if n <= 0:
        return "—"
    units = ["B", "KB", "MB", "GB"]
    v = float(n)
    i = 0
    while v >= 1024 and i < len(units) - 1:
        v /= 1024.0
        i += 1
    return f"{v:.0f} {units[i]}" if i == 0 else f"{v:.2f} {units[i]}"


def _int_setting(s, key: str, default: int) -> int:
    """
    读一个 int 设置项，坏值回落默认（N-3，Chief #W28 ②）。

    设置文件里只要有一个坏字符（如 crop_left=abc），裸 ``int()`` 会抛
    ValueError 让窗口根本起不来，而界面里没有恢复设置的入口——
    用户自己无法恢复，所以这里吞掉坏值、用默认值，且不弹框（启动路径弹框更烦）。
    """
    try:
        return int(s.value(key, default))
    except Exception:
        return int(default)


# W105⑧c 卡片阴影分档：普通参数卡 sm；hero / 最近展开的那张卡 md（同屏最多一张，
# 由 _claim_md/_release_md 保证）；lg 只给浮层。悬停升 md、离开回落。
_MD_HOLDER = None      # 当前持有 md 档的卡片（QGroupBox #card）


def _card_shadow(gb, tier: str | None = None):
    """按卡片身份决定阴影档：显式 tier > hero/holder 的 md > sm。"""
    from design import theme_manager as _tm
    if tier is None:
        tier = "md" if (gb.property("hero") or gb is _MD_HOLDER) else "sm"
    try:
        _tm.shadow(gb, tier=tier)
    except Exception:  # noqa: BLE001 —— 阴影是锦上添花，失败不拦建窗
        pass


def _claim_md(gb):
    """把 md 档给这张卡，并把上一任持有者降回其本档（同屏最多一张 md）。"""
    global _MD_HOLDER
    if _MD_HOLDER is gb:
        return
    prev, _MD_HOLDER = _MD_HOLDER, gb
    if prev is not None:
        _card_shadow(prev)
    _card_shadow(gb, "md")


def _release_md(gb):
    """这张卡交还 md 档（降回 sm/hero 档）。"""
    global _MD_HOLDER
    if _MD_HOLDER is gb:
        _MD_HOLDER = None
        _card_shadow(gb)


def _token_color(name: str, default: str = "#8b93a7") -> str:
    """当前主题的设计令牌色（design tokens），拿不到时回退 default。"""
    try:
        from design import theme_manager as _tm
        return _tm.modules().COLORS.get(name, default)
    except Exception:  # noqa: BLE001
        return default


# W112 §8 / DESIGN §2.4.1：顶栏品牌标只认官方 logo 资源（禁自绘矢量 N、
# 禁拿 128px 缩略图放大充数——scaled 只降采样）。资源缺失才回退 brand-grad
# 方块（这是 @brand-grad-* 唯一允许出现在界面的地方）。
def _brand_logo_pixmap(size: int) -> QPixmap | None:
    """官方 logo 资源 → 等比缩到 size×size 的 pixmap；没有资源返回 None。

    W112 §1.9：生产必须用 ≥512 官方原图（assets\\brand\\nkart-logo-512.png
    优先，256/128 阶梯次之，logo.png 旧缩略只作最后回退）；scaled 只降采样，
    绝不放大充数。
    """
    import os as _os
    names = (
        _os.path.join("assets", "brand", "nkart-logo-512.png"),
        _os.path.join("assets", "brand", "nkart-logo-256.png"),
        _os.path.join("assets", "brand", "nkart-logo-128.png"),
        "logo.png",
    )
    seen = set()
    for base in (_os.path.dirname(_os.path.abspath(__file__)), _os.getcwd()):
        for name in names:
            p = _os.path.join(base, name)
            if p in seen or not _os.path.exists(p):
                continue
            seen.add(p)
            pix = QPixmap(p)
            if not pix.isNull():
                # 只在比资源大时才缩，缩放一律 Smooth（降采样，不放大充数）
                if pix.width() > size or pix.height() > size:
                    pix = pix.scaled(size, size,
                                    Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
                return pix
    return None


def _brand_logo_fallback(size: int) -> QPixmap:
    """拿不到官方资源时的 brand-grad 方块（DESIGN §2.4.1 允许的唯一回退）。"""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor(_token_color("brand-grad-a", "#6e7cff")))
    grad.setColorAt(1.0, QColor(_token_color("brand-grad-c", "#2f37b4")))
    p.setBrush(grad)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(0, 0, size, size, size * 0.22, size * 0.22)
    p.end()
    return pm


def _tnum(widget) -> None:
    """W112 §6：数值（体积/尺寸/百分比/质量）用等宽数字位 tnum。"""
    try:
        f = widget.font()
        f.setFeature(QFont.Tag("tnum"), 1)
        widget.setFont(f)
    except Exception:  # noqa: BLE001 —— 字体特性是锦上添花，失败不拦建窗
        pass


class _CardShadowFilter(QObject):
    """W105⑧c：卡片悬停升 md，离开回落到本档（hero/展开持有者回 md，其余 sm）。"""

    def eventFilter(self, obj, ev):  # noqa: N802 — Qt 命名
        t = ev.type()
        if t == QEvent.Enter:
            _card_shadow(obj, "md")
        elif t == QEvent.Leave:
            _card_shadow(obj)
        return False


def make_card(title: str) -> tuple[QGroupBox, QVBoxLayout]:
    gb = QGroupBox(title)
    gb.setObjectName("card")
    lay = QVBoxLayout(gb)
    lay.setContentsMargins(14, 14, 14, 14)
    lay.setSpacing(10)
    # W92 §4 + W105⑧c：容器卡片挂柔影，档位由 _card_shadow 按主题/身份定
    # （浅 sm 12/2/8%、深 sm 不用影靠 @line-lo 底边）；悬停升 md。
    # 只挂 make_card 产出的容器卡；表格行/列表行/条形行一律不挂（清单口径）。
    _card_shadow(gb)
    gb.installEventFilter(_CardShadowFilter(gb))
    return gb, lay


def section_title(text: str) -> QLabel:
    """小节标题（带左侧强调竖条）。"""
    lb = QLabel(text)
    lb.setObjectName("sectionTitle")
    return lb


# ---------------- 一键预设 ----------------
# (键, 按钮文字, 悬停说明)：一键把「格式 / 质量 / 体积」配到位。
# 参数取值见 ask_back 回执；说明文字一律写清"代价"，不写术语。
PRESETS: list[tuple[str, str, str]] = [
    ("wechat", "微信上传",
     "JPEG · 单张压到 1 MB 以内：发图不卡、放大看细节略软"),
    ("web", "网页",
     "WebP · 单张压到 500 KB：加载快，手机上画质肉眼够用"),
    ("print", "打印归档",
     "PNG 无损 · 保留全部像素与透明通道：体积最大、后期还能再改"),
    ("maxq", "最高画质",
     "PNG 无损 · 不压体积、不缩放、不丢 EXIF，只把容器换成 PNG（文件通常最大）"),
]

PRESET_NAMES: dict[str, str] = {k: t for k, t, _ in PRESETS}

PRESET_PARAMS: dict[str, dict] = {
    "wechat": {"format": "jpeg", "target_on": True, "target_mb": 1.00,
               "quality": 80, "max_quality": False, "fix_size": False,
               "strategy": "balanced", "qfloor": 70, "metadata": False},
    "web": {"format": "webp", "target_on": True, "target_mb": 0.50,
            "quality": 82, "max_quality": False, "fix_size": False,
            "strategy": "balanced", "qfloor": 75, "metadata": False},
    "print": {"format": "png", "target_on": False, "quality": 95,
              "max_quality": False, "fix_size": False, "metadata": True,
              "lossless": False},
    # W2 ①（Chief 口径）：「最高画质」＝纯换容器——PNG 无损 + 关目标体积 +
    # 开 EXIF + 不缩放。带体积上限会让高清大图被莫名缩像素，与名字矛盾。
    "maxq": {"format": "png", "target_on": False, "quality": 95,
             "max_quality": False, "fix_size": False, "metadata": True,
             "lossless": False},
}


def _preset_tile_summary(key: str) -> str:
    """磁贴上的一行参数摘要（1.3.3 ②B）。

    与 PRESET_PARAMS 同源：格式 · 体积口径 · 质量。磁贴窄，长描述放 tooltip，
    面上只留一行能扫读的摘要。
    """
    p = PRESET_PARAMS.get(key)
    if not p:
        return ""
    fmt = core.format_label(p.get("format", "jpeg"))
    if p.get("target_on"):
        vol = f"≤{float(p.get('target_mb', 1.0)):g} MB"
    else:
        vol = "不压体积"
    q = p.get("quality")
    return f"{fmt} · {vol} · 质量 {q}" if q is not None else f"{fmt} · {vol}"


def _src_has_alpha(path: str) -> bool:
    """源图是否带透明通道（W2 ③：默认目标格式按每张图各自判断）。

    只看通道存在性，不做全图像素扫描；读不开一律按无透明处理（保守走 JPEG）。
    """
    return _src_info(path)[0]


# W123-⑥：源图头信息缓存（透明通道 + 宽高）。只读文件头，不解码像素。
_SRC_INFO_CACHE: dict[str, tuple[bool, int, int]] = {}


def _src_info(path: str) -> tuple[bool, int, int]:
    """源图信息：(是否带透明通道, 宽, 高)。只开文件头，不解码像素。

    带缓存：批量导入时同一路径常被问两次（判透明 + 取宽高），
    缓存后只开一次头（实测 12MP JPEG 开头 ~0.3ms）。
    读不开一律按 (无透明, 0, 0) 处理。
    """
    hit = _SRC_INFO_CACHE.get(path)
    if hit is not None:
        return hit
    alpha, w, h = False, 0, 0
    try:
        from PIL import Image
        with Image.open(path) as im:
            w, h = int(im.size[0]), int(im.size[1])
            if im.mode in ("RGBA", "LA", "PA"):
                alpha = True
            elif im.mode == "P" and "transparency" in im.info:
                alpha = True
    except Exception:
        alpha, w, h = False, 0, 0
    _SRC_INFO_CACHE[path] = (alpha, w, h)
    return (alpha, w, h)


# ---- W123-⑥：批量并发的「内存维度」 -------------------------------------
#
# 旧实现只按 CPU 核数开并发（W122 实测线程池加速比 3.32× 已够用，
# 所以**不上进程池**），但单任务的峰值内存随源图像素数线性增长：
# W122 实测 64MP 图单任务峰值 400~700MB —— 纯按核数并发一批大图
# 会把内存吃穿（卡死/OOM）。这里给并发上限再加一个「内存维度」：
#   可用内存 × 安全系数 ÷ 单任务估算 = 内存能同时扛住的任务数，
# 与核数取小；单张巨图放不下时先跳过它、等其它任务跑完再单独跑。
#
# 借鉴：XnConvert / ImageGlass 这类批处理工具都把「同时打开的文件数」
# 做成可调的内存旋钮；这里不新增控件（避免动几何基线），
# 改成按机器内存与任务大小**自动**定并发。
_MEM_TASK_BASE = 96 * 1024 * 1024    # 每个工作线程的固定开销（解码器 + 缓冲）
_MEM_PER_PIXEL = 6                  # 每像素估算字节（RGB 3B + 编码缓冲 3B）
_MEM_SAFETY = 0.55                  # 只用可用内存的一部分，留给系统/UI/看图
_MEM_DEFAULT_PIXELS = 12_000_000    # 读不出尺寸时按 12MP 估（≈4K）


def _mem_available_bytes() -> int:
    """可用物理内存（字节）；拿不到返回 0（= 不做内存限制）。"""
    try:
        import ctypes

        class _MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong),
                        ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        ms = _MS()
        ms.dwLength = ctypes.sizeof(_MS)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            return int(ms.ullAvailPhys)
    except Exception:
        pass
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    except Exception:
        pass
    try:
        return int(os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"))
    except Exception:
        return 0


def _mem_task_estimate(pixels: int) -> int:
    """单个任务的峰值内存估算（字节）。"""
    px = int(pixels) if pixels and pixels > 0 else _MEM_DEFAULT_PIXELS
    return _MEM_TASK_BASE + px * _MEM_PER_PIXEL



# W80：原裁剪/旋转/镜像示意图控件（含切图切割线预览）整类删除，
# 随「尺寸与裁剪」分类退出；能力保留在 core，看图/编辑路径不受影响。


# ==========================================================================
# 几何锁定层（窗口级 · W29 批1）
#
# 全局 theme（design/theme.qss，由 main() 设为 QApplication 级样式表）负责
# 颜色、字体族、圆角等设计；本层作为「窗口级样式表」只锁
# 尺寸 / 间距 / 字号 / 字重 / 边框宽度 —— 利用「窗口级覆盖全局级」的级联，
# 把 theme 化带来的几何变化逐条压回旧版，使控件几何逐像素一致。
# 颜色一律不写，仅少数例外（各有注释）：禁用态色等。
# 批2/批3 设计重构时逐条放开；放开前先跑 review\w29\measure.py +
# geomdiff.py 复核几何仍为零变化。
# ==========================================================================
_GEOM_LOCK = """
/* 滚动区：theme 未覆盖，防 QSS 默认边框把视口抬高 */
QScrollArea { background: transparent; border: none; }

/* 标题区字号：theme 为 20px，logo/dropIcon/statSub 未覆盖（会掉回 13px），
   基线为 19/26/32/10；title 字重 theme 未设（400），基线 700 */
QLabel#logo { font-size: 26px; }
QLabel#title { font-size: 19px; font-weight: 700; }
QLabel#dropIcon { font-size: 32px; }
QLabel#statValue { font-size: 16px; font-weight: 700; }
QLabel#statSub { font-size: 10px; }

/* 卡片：theme 的 margin-top:12 / padding:12px 14px 会把内容下推内缩；
   font-weight 600 会被卡内子控件继承，改变文字宽度进而改变控件宽度 */
QGroupBox#card { margin-top: 0px; padding: 0px; font-weight: 600; }
QGroupBox#card::title {
    subcontrol-origin: margin; left: 14px; top: 0px;
    padding: 0 6px; font-size: 13px;
}
QGroupBox#subGroup { margin-top: 8px; padding: 0px; font-weight: 600; }
QGroupBox#subGroup::title {
    subcontrol-origin: margin; left: 10px; top: 0px;
    padding: 0 5px; font-size: 11px;
}

/* 统计卡：theme accent 的 border-left:3px 占 2px 宽，min-width 由 92 改 90
   补偿（90+3+1 = 94 = 旧版 92+1+1）；padding 对齐旧版的 0 */
QFrame#statCard { min-width: 90px; padding: 0px; }

/* 按钮：theme min-height:30 / padding:0 12 会改基线高度（普通 31 / primary 34 /
   分段 29），且 primary、分段按钮的字重 theme 未设。
   [tall] = 代码 setMinimumHeight(34) 的两个按钮（btn_start/btn_cancel）——
   QSS 的 min-height 会压过 setMinimumHeight，必须在锁里把 34 写回来 */
QPushButton { padding: 6px 13px; min-height: 0px; }
QPushButton#primary { padding: 8px 16px; min-height: 0px; font-weight: 600; }
/* QSS min-height 是「内容高」：普通按钮 20+12+2=34、primary 16+16+2=34 */
QPushButton[tall="true"] { min-height: 20px; }
/* W193：快速预设 chip 自带两行布局（图标+名 / 说明），锁回 62 高：60 内容 + 2 边框 */
QPushButton[chip="preset"] { padding: 0px; min-height: 60px; max-height: 60px; }
QPushButton#primary[tall="true"] { min-height: 16px; }
/* 视觉层次改版：#cta = 唯一主按钮（开始处理），比 primary 高一档、字号更大；
   #secondary = 次级入口（查看/编辑），几何与 primary 完全一致，只换配色不改尺寸。 */
QPushButton#cta { padding: 8px 20px; min-height: 0px; font-weight: 600; font-size: 15px; }
QPushButton#cta[tall="true"] { min-height: 18px; }   /* 18+16+2=36，比 primary 的 34 高一档 */
QPushButton#secondary { padding: 8px 16px; min-height: 0px; font-weight: 500; }
/* 分段按钮组（顶栏分段统一-2026-12-21 · 用户 18:35 确认）：段几何按规格
   在锁层写回（28 高 / 0 14 内边距 / 无边框）——锁层 :744 的通用 QPushButton
   padding 6px 13px 会把段撑到 34 高。颜色与 500/600 字重仍归全局 theme
   （锁层不写颜色原则；选中实心 @brand 随主题换色）。数值与全局 theme 同值，
   两层一致无级联歧义。 */
QPushButton[seg="true"] { padding: 0 14px; min-height: 28px; border: none; }
QPushButton[seg="true"][compact="true"] { padding: 0 4px; }

/* W197/W199 编辑页 shell：锁层只补回尺寸（工具列 item / 底栏钮 / 方向钮 /
   开关 / 胶囊输入），颜色与字重仍归全局 theme 令牌 */
QListWidget#toolList::item { min-height: 36px; padding: 0px 12px; }
QPushButton#editBtn { padding: 0px 10px; min-height: 0px; max-height: 28px; }
QPushButton#rotBtn { padding: 0px 8px; min-height: 0px; max-height: 30px; }
QPushButton[switch="true"] {
    padding: 0px; min-height: 0px; max-height: 20px;
    min-width: 36px; max-width: 36px;
}
QLineEdit#capsule { padding: 0px 6px; min-height: 0px; max-height: 28px; }
QLabel#panelGroup { padding-top: 4px; }

/* 输入控件：theme min-height:30（基线高 26/27）、focus 边框 2px（聚焦时
   控件长高 2px 的运行时抖动） */
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox { padding: 4px 8px; min-height: 0px; }
QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-width: 1px; }
QPushButton:focus-visible { border-width: 1px; }
QComboBox::drop-down { width: 18px; }
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 14px; }

/* 复选框：theme min-height:24（基线 17）、indicator 16（基线 15，
   右侧文字会右移 1px 连带整行布局变化） */
QCheckBox { min-height: 0px; }
QCheckBox::indicator { width: 15px; height: 15px; }

/* 投放区：代码 setMinimumHeight(104)；QSS min-height 按「内容高」算，边框
   4px，故锁 100px → 外高 104 = 基线（写 104 会变 108） */
QFrame#dropArea { min-height: 100px; }

/* 表格 / 表头：theme item min-height:30（行高 24→38）、表头 font-size 12 +
   padding 6px 8px（表头高 -5px） */
QTableWidget::item, QTreeView::item, QListWidget::item {
    min-height: 0px; padding: 4px 6px;
}
QHeaderView::section { font-size: 13px; padding: 8px 6px; }

/* 进度条：基线固定 height:22px 且文本居中（theme 只有 min-height、无 text-align） */
QProgressBar { height: 22px; text-align: center; }

/* 滚动条：theme 的 handle min-height:32（基线 24），且未锁 add/sub-line
   （基线为 0，不锁会出现箭头按钮） */
QScrollBar::handle:vertical { min-height: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }

/* 禁用态（审查清单 P1-4 的颜色例外）：theme 未覆盖 QGroupBox/QLabel/QSlider，
   Qt 6 默认禁用色偏灰绿，保留旧版统一冷灰 */
QGroupBox:disabled, QLabel:disabled, QSlider:disabled { color: #6b7280; }
QGroupBox:disabled::title { color: #6b7280; }
"""

# W92 §2 双主题锁层分流：深色用上面的 _GEOM_LOCK（旧几何基线零差异）；
# 浅色只保留「与尺寸无关」的兜底行（清单 §2 推荐方案 A），把尺寸压制行全部让给
# theme_light.qss——40px 输入胶囊、卡片留白、圆角、字号直接生效，浅色=新几何基准。
# 浅色锁内容（仅 4 类非尺寸兜底）：
#   1) QScrollArea：theme 未覆盖，防 QSS 默认边框抬高视口（= _GEOM_LOCK L302）；
#   2) 进度条文本居中：两套 theme.qss 都没写 text-align（= L371 的非尺寸半句，
#      height:22px 是尺寸，交给 theme 的 min-height）；
#   3) add-line/sub-line 归零：theme 没锁，不锁会出箭头按钮（= L376）；
#   4) 禁用态冷灰 #6b7280：Qt 6 默认禁用色偏灰绿（= L380-381 的颜色例外）。
# 其余尺寸行（标题字号/卡片/统计卡/按钮/输入/复选/投放区/表格/滚动条）浅色全放开。
_GEOM_LOCK_LIGHT = """
QScrollArea { background: transparent; border: none; }
QProgressBar { text-align: center; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QGroupBox:disabled, QLabel:disabled, QSlider:disabled { color: #6b7280; }
QGroupBox:disabled::title { color: #6b7280; }
"""


class StatCard(QFrame):
    """统计概览小卡片：标题 + 数值 + 说明。

    accent 传 theme 的令牌名（brand/purple/success/orange），由全局 theme 的
    ``QFrame#statCard[accent=...]`` 规则画 3px 左边框。左边框占掉 2px，因此
    内容左/右外边距改为 (10, 9, 12, 9)：3+10 = 1+12 = 13，内容宽与卡片宽
    （min-width 90 + 边框 4 = 94）都与旧版逐像素一致（W29 批1 几何锁定）。
    若将来有不带 accent 的卡片，其内容会比旧版左移 2px —— 加锁层时一并处理。
    """

    def __init__(self, title: str, accent: str = "brand"):
        super().__init__()
        self.setObjectName("statCard")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 9, 12, 9)
        lay.setSpacing(1)
        self.lbl_title = QLabel(title)
        self.lbl_title.setObjectName("statTitle")
        self.lbl_value = QLabel("—")
        self.lbl_value.setObjectName("statValue")
        _tnum(self.lbl_value)            # W112 §6：统计数值等宽
        self.lbl_sub = QLabel("")
        self.lbl_sub.setObjectName("statSub")
        self._accent = accent
        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_value)
        lay.addWidget(self.lbl_sub)
        self.setProperty("accent", accent)

    def set_value(self, value: str, sub: str = ""):
        self.lbl_value.setText(value)
        self.lbl_sub.setText(sub)
        self.lbl_sub.setVisible(bool(sub))


class ClickChip(QLabel):
    """可点的状态胶囊（QLabel + 点击信号）。

    为什么不用 QPushButton：窗口级几何锁定层（_GEOM_LOCK）给所有
    QPushButton 定了 padding/min-height，胶囊样式会被压掉；QLabel 不在
    锁定名单里，theme 的 ``QLabel[chip="ok"|"error"]`` 规则能原样生效。
    """

    clicked = Signal()

    def __init__(self, text: str = "", chip: str = "ok", parent=None):
        super().__init__(text, parent)
        self.setProperty("chip", chip)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(ev)



class VectorIcon(QWidget):
    """
    轻量矢量图标：用 QPainter 直接画，避免 emoji / 字体缺失导致方框。
    """

    def __init__(self, kind: str = "image", size: int = 26, color: str = "#8b93a7",
                 stroke: float = 1.6):
        super().__init__()
        self.kind = kind
        self._size = size
        self._color = QColor(color)
        self._stroke = stroke          # W105⑧b：导航图标 1.6→1.8 可调
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(self._color, self._stroke)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        s = self._size
        k = self.kind

        if k == "image":
            # 画框 + 山峰 + 太阳
            p.drawRoundedRect(2, 3, s - 4, s - 6, 3, 3)
            p.drawEllipse(int(s * 0.66), int(s * 0.20), 3, 3)
            path = [(3, s - 5), (int(s * 0.36), int(s * 0.48)),
                    (int(s * 0.56), int(s * 0.70)), (int(s * 0.72), int(s * 0.55)),
                    (s - 3, s - 5)]
            for i in range(len(path) - 1):
                p.drawLine(int(path[i][0]), int(path[i][1]),
                           int(path[i + 1][0]), int(path[i + 1][1]))
        elif k == "folder":
            p.drawRoundedRect(2, 6, s - 4, s - 10, 2, 2)
            p.drawLine(2, 6, int(s * 0.42), 6)
            p.drawLine(int(s * 0.42), 6, int(s * 0.48), 3)
            p.drawLine(int(s * 0.48), 3, int(s * 0.72), 3)
        elif k == "play":
            p.setBrush(self._color)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPolygon(QPolygonF([QPointF(int(s * 0.32), int(s * 0.20)),
                                      QPointF(int(s * 0.80), s / 2),
                                      QPointF(int(s * 0.32), int(s * 0.80))]))
        elif k == "stop":
            p.setBrush(self._color)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(int(s * 0.30), int(s * 0.30),
                              int(s * 0.40), int(s * 0.40), 2, 2)
        elif k == "plus":
            p.drawLine(s // 2, 4, s // 2, s - 4)
            p.drawLine(4, s // 2, s - 4, s // 2)
        elif k == "sliders":
            # 三条调节滑杆（W71 批2a：② 压缩与格式导航项）
            for i, y in enumerate((int(s * 0.30), int(s * 0.52),
                                   int(s * 0.74))):
                p.drawLine(3, y, s - 3, y)
                kx = int(s * (0.36 + 0.24 * i))
                p.setBrush(self._color)
                p.drawEllipse(QPointF(kx, y), 2.4, 2.4)
                p.setBrush(Qt.BrushStyle.NoBrush)
        elif k == "gear":
            # 齿轮近似：外圈 + 内圈 + 四向辐条（④ 高级 PDF·切图导航项）
            c = s / 2.0
            r_out, r_in = s * 0.34, s * 0.13
            p.drawEllipse(QRectF(c - r_out, c - r_out, r_out * 2,
                                 r_out * 2))
            p.drawEllipse(QRectF(c - r_in, c - r_in, r_in * 2, r_in * 2))
            p.drawLine(int(c), int(c - r_out), int(c), int(c - r_in))
            p.drawLine(int(c), int(c + r_in), int(c), int(c + r_out))
            p.drawLine(int(c - r_out), int(c), int(c - r_in), int(c))
            p.drawLine(int(c + r_in), int(c), int(c + r_out), int(c))
        elif k == "list":
            # 队列三横线（W105⑧a：摘要行前的 16px 队列图标）
            for y in (int(s * 0.30), int(s * 0.52), int(s * 0.74)):
                p.drawLine(int(s * 0.32), y, s - 3, y)
                p.setBrush(self._color)
                p.drawEllipse(QPointF(int(s * 0.16), y), 2.0, 2.0)
                p.setBrush(Qt.BrushStyle.NoBrush)
        elif k == "doc":
            # 文档线性图标（W113①：②页空态引导——页面轮廓 + 三行文字线）
            p.drawRoundedRect(int(s * 0.26), int(s * 0.14),
                              int(s * 0.48), int(s * 0.72), 3, 3)
            for fy in (0.38, 0.52, 0.66):
                p.drawLine(int(s * 0.35), int(s * fy),
                           int(s * 0.65), int(s * fy))
        elif k == "send":
            # W193 批量页快速预设 chip：微信上传（纸飞机）
            p.drawPolygon(QPolygonF([QPointF(s * 0.18, s * 0.48),
                                      QPointF(s * 0.84, s * 0.18),
                                      QPointF(s * 0.60, s * 0.84)]))
            p.drawLine(int(s * 0.42), int(s * 0.58),
                       int(s * 0.84), int(s * 0.18))
        elif k == "globe":
            # W193 快速预设 chip：网页
            p.drawEllipse(QRectF(s * 0.16, s * 0.16, s * 0.68, s * 0.68))
            p.drawLine(int(s * 0.16), int(s * 0.5),
                       int(s * 0.84), int(s * 0.5))
            p.drawEllipse(QRectF(s * 0.34, s * 0.16, s * 0.32, s * 0.68))
        elif k == "printer":
            # W193 快速预设 chip：打印归档
            p.drawRoundedRect(int(s * 0.17), int(s * 0.40),
                              int(s * 0.66), int(s * 0.30), 2, 2)
            p.drawRect(int(s * 0.30), int(s * 0.16),
                       int(s * 0.40), int(s * 0.24))
            p.drawRect(int(s * 0.30), int(s * 0.62),
                       int(s * 0.40), int(s * 0.22))
        elif k == "star":
            # W193 快速预设 chip：最高画质（五角星）
            cx, cy = s * 0.5, s * 0.5
            pts = []
            for i in range(10):
                ang = -math.pi / 2 + i * math.pi / 5
                r = s * 0.36 if i % 2 == 0 else s * 0.15
                pts.append(QPointF(cx + r * math.cos(ang),
                                   cy + r * math.sin(ang)))
            p.drawPolygon(QPolygonF(pts))


class NavDelegate(QStyledItemDelegate):
    """W105⑧b：步骤②左导航行绘制（结构与配色定死，见 design/DESIGN.md）。

    结构：图标20 + 名称 fs-13/600/@fg + 副标 fs-11/@fg-muted；
    选中行 = @brand-soft 底（浅）/ @bg-sel 底（深）+ @brand-ink（浅）/
    @brand-soft（深）文字与图标 + 左侧 2px @brand 竖条；hover 另有行底色；
    禁用 @fg-disabled。颜色全部现取 design tokens——随主题即时生效，
    无 #e6e9ef 之类深色假设字面量（test_tokens 的图标对比度回归把关）。
    """
    _pix: dict = {}

    @classmethod
    def _icon_pixmap(cls, kind: str, color: str, size: int = 20,
                     stroke: float = 1.8) -> QPixmap:
        key = (kind, color, size, stroke)
        pm = cls._pix.get(key)
        if pm is None:
            w = VectorIcon(kind, size, color, stroke)
            pm = QPixmap(w.size())
            pm.fill(Qt.GlobalColor.transparent)
            w.render(pm)
            cls._pix[key] = pm
        return pm

    def paint(self, painter, option, index):  # noqa: N802 — Qt 命名
        from design import theme_manager as _tm
        c = _tm.modules().COLORS
        light = _tm.current() == _tm.LIGHT
        sel = bool(option.state & QStyle.State_Selected)
        en = bool(option.state & QStyle.State_Enabled)
        hover = bool(option.state & QStyle.State_MouseOver) and not sel
        r = option.rect

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # 1) 行底
        if sel:
            bg = c["brand-soft"] if light else c["bg-sel"]
        elif hover:
            bg = c["bg-raise"] if light else c["bg-input-hover"]
        else:
            bg = None
        if bg:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(bg))
            painter.drawRoundedRect(r.adjusted(2, 2, -2, -2), 6, 6)

        # 2) 选中：左侧 2px @brand 竖条（「当前」锚点）
        if sel:
            painter.setBrush(QColor(c["brand"]))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRect(r.x() + 4, r.y() + 7, 2, r.height() - 14)

        # 3) 图标 20 / 描边 1.8：选中品牌色、禁用灰、常态 @fg-2
        if not en:
            ic = c["fg-disabled"]
        elif sel:
            ic = c["brand-ink"] if light else c["brand-soft"]
        else:
            ic = c["fg-2"]
        kind = index.data(Qt.UserRole) or "sliders"
        painter.drawPixmap(r.x() + 12, r.y() + (r.height() - 20) // 2,
                           self._icon_pixmap(kind, ic))

        # 4) 名称 fs-13/600 + 副标 fs-11（选中两行同品牌色，禁用同灰）
        text = index.data(Qt.DisplayRole) or ""
        name, _, sub = text.partition("\n")
        if not en:
            c_name = c_sub = c["fg-disabled"]
        elif sel:
            c_name = c_sub = c["brand-ink"] if light else c["brand-soft"]
        else:
            c_name, c_sub = c["fg"], c["fg-muted"]
        fx = r.x() + 40
        tw = max(20, r.right() - fx - 10)
        f_name = QFont()
        f_name.setPixelSize(13)
        f_name.setWeight(QFont.Weight.DemiBold)
        painter.setFont(f_name)
        painter.setPen(QColor(c_name))
        painter.drawText(fx, r.y() + 9, tw, 18,
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         name)
        if sub:
            f_sub = QFont()
            f_sub.setPixelSize(11)
            painter.setFont(f_sub)
            painter.setPen(QColor(c_sub))
            painter.drawText(fx, r.y() + 27, tw, 16,
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                             sub)
        painter.restore()

    def sizeHint(self, option, index):  # noqa: N802
        return QSize(196, 52)


class DropArea(QFrame):
    """可拖放文件的投放区域。"""
    filesDropped = Signal(list)
    clicked = Signal()   # W193 批量页：点击投放区也打开文件选择

    def __init__(self):
        super().__init__()
        self.setObjectName("dropArea")
        self.setAcceptDrops(True)
        self.setMinimumHeight(104)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setSpacing(4)
        icon = VectorIcon("image", 30, _token_color("fg-2"))
        lay.addWidget(icon, 0, Qt.AlignmentFlag.AlignCenter)
        text = QLabel("把图片拖到这里，或点击下方「添加文件」")
        text.setObjectName("dropText")
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(text)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setProperty("hover", True)
            self.style().unpolish(self)
            self.style().polish(self)

    def mouseReleaseEvent(self, event):
        # W193：点击（非拖动）打开文件选择；拖放走 dropEvent
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def dragLeaveEvent(self, event):
        self.setProperty("hover", False)
        self.style().unpolish(self)
        self.style().polish(self)

    def dropEvent(self, event):
        self.setProperty("hover", False)
        self.style().unpolish(self)
        self.style().polish(self)
        paths = []
        for url in event.mimeData().urls():
            p = url.toLocalFile()
            if p:
                paths.append(p)
        if paths:
            self.filesDropped.emit(paths)


class PresetTile(QFrame):
    """队列空态里的预设磁贴（1.3.3 ②B · 借鉴 Clop）。

    两种交互，都对应设计稿的两条路径：
    · **拖到磁贴上** = 套用该预设参数 + 入队 + 自动开跑——参数已定、无歧义，
      等同 File Converter「参数完整的 profile 直接跑」；
    · **拖到磁贴以外的队列区** = 只入队（还要现场填目标体积，保留开始闸口）。

    点一下磁贴 = 只套用预设参数（不开跑），方便先看参数再决定。
    """

    presetDropped = Signal(str, list)   # (preset_key, paths)
    presetClicked = Signal(str)          # preset_key

    def __init__(self, key: str, title: str, summary: str, parent=None):
        super().__init__(parent)
        self.key = key
        self.setObjectName("presetTile")
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{title}：{summary}\n把文件拖到这张卡上 = 套用这套参数并直接开跑")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(3)
        t = QLabel(title)
        t.setObjectName("presetTileTitle")
        d = QLabel(summary)
        d.setObjectName("presetTileDesc")
        d.setWordWrap(True)
        lay.addWidget(t)
        lay.addWidget(d)

    # ---- 拖放 ----

    def _set_hover(self, on: bool):
        self.setProperty("hover", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self._set_hover(True)

    def dragLeaveEvent(self, event):
        self._set_hover(False)

    def dropEvent(self, event):
        self._set_hover(False)
        paths = []
        for url in event.mimeData().urls():
            p = url.toLocalFile()
            if p:
                paths.append(p)
        if paths:
            self.presetDropped.emit(self.key, paths)

    # ---- 点击 ----

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.presetClicked.emit(self.key)
            event.accept()
            return
        super().mouseReleaseEvent(event)


# --------------------------------------------------------------------------
# 可折叠卡片（W29 批3 空间重排 · 线框「要点1 Accordion」）
#   header = 展开箭头 + 卡片标题 + 当前设置一行摘要；body = 原卡片（QGroupBox）。
#   内层 QGroupBox 的 title 保持不变，量尺 card:标题 的查找与 isAncestorOf 均不受影响。
# --------------------------------------------------------------------------

class CollapsibleCard(QFrame):
    """一张可折叠的卡片：收起后仍能读到「当前设置」一行摘要。"""

    def __init__(self, box: QGroupBox, title: str, summary_fn=None,
                 expanded: bool = True, parent=None):
        super().__init__(parent)
        self.setObjectName("cardFrame")
        self._box = box
        self._summary_fn = summary_fn
        self._title = title

        v = QVBoxLayout(self)
        v.setContentsMargins(6, 4, 6, 6)
        v.setSpacing(2)

        self.btn_toggle = QToolButton()
        self.btn_toggle.setObjectName("cardToggle")
        self.btn_toggle.setCheckable(True)
        self.btn_toggle.setChecked(expanded)
        self.btn_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.btn_toggle.setArrowType(Qt.ArrowType.DownArrow if expanded
                                     else Qt.ArrowType.RightArrow)
        self.btn_toggle.setText(f"{title} · {self._current_summary()}")
        self.btn_toggle.setAutoRaise(True)
        # 卡头单行不换行：文本再长也不许把卡片最小宽度撑出滚动视口（1366×768 会横向溢出）。
        # 显式 minimumWidth 压不住 minimumSizeHint，横向策略 Ignored 才断开「文本→卡片宽→省略预算」的环。
        self.btn_toggle.setMinimumWidth(0)
        _pol = self.btn_toggle.sizePolicy()
        _pol.setHorizontalPolicy(QSizePolicy.Policy.Ignored)
        self.btn_toggle.setSizePolicy(_pol)
        self.btn_toggle.clicked.connect(self._on_toggle)
        v.addWidget(self.btn_toggle)

        box.setParent(self)
        v.addWidget(box, 1)
        box.setVisible(expanded)

    # ---- 状态 ----
    @property
    def card_box(self) -> QGroupBox:
        return self._box

    @property
    def is_expanded(self) -> bool:
        return self.btn_toggle.isChecked()

    def _on_toggle(self, checked: bool):
        self._apply(checked)

    def _apply(self, expanded: bool):
        self.btn_toggle.setChecked(expanded)
        self.btn_toggle.setArrowType(Qt.ArrowType.DownArrow if expanded
                                     else Qt.ArrowType.RightArrow)
        self._box.setVisible(expanded)
        # W105⑧c：展开的那张卡持 md 档（同屏最多一张，_claim_md 会降上一任）
        if expanded:
            _claim_md(self._box)
        else:
            _release_md(self._box)
        self.refresh_summary()

    # ---- 摘要 ----
    def _current_summary(self) -> str:
        if self._summary_fn is None:
            return ""
        try:
            return str(self._summary_fn() or "")
        except Exception:
            return ""

    def refresh_summary(self):
        title = self._title
        summary = self._current_summary()
        full = f"{title} · {summary}" if summary else title
        # 按卡头当前可用宽度省略号截断；全文放 tooltip（悬停仍读得到，不违反「关键说明不只藏 tooltip」：
        # 卡头是摘要，完整参数在卡内控件与平台提示行里）
        # 优先卡自身宽度：resizeEvent 时卡宽已更新，按钮宽度还是上一轮布局的旧值
        avail = self.width() or self.btn_toggle.width()
        if avail > 80:
            fm = self.btn_toggle.fontMetrics()
            # 预算 = 卡宽 − 卡片左右留白(12) − 按钮内边距与箭头(≈44)
            elided = fm.elidedText(full, Qt.ElideMiddle, max(40, avail - 56))
            self.btn_toggle.setToolTip(full)
            self.btn_toggle.setText(elided)
        else:
            self.btn_toggle.setToolTip("")
            self.btn_toggle.setText(full)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # 卡宽变化后重算省略（加宽恢复全文、收窄重新省略）
        self.refresh_summary()


# --------------------------------------------------------------------------
# 主窗口
# --------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self, on_back=None):
        super().__init__()
        self.on_back = on_back
        self._custom_frame = False
        self.setWindowTitle(APP_NAME)
        self.resize(1240, 860)
        self.setMinimumSize(1000, 640)
        self.setAcceptDrops(True)

        # 窗口图标
        _icon_file = _icon_path()
        if _icon_file:
            self.setWindowIcon(QIcon(_icon_file))

        self.rows: list[TaskRow] = []
        self.active_workers: dict[int, Worker] = {}
        self._cancel_flags: dict[int, object] = {}
        self._failed_only = False       # 1.3.3 ③：表格「只看失败行」开关
        self._cancel_requested = False
        self.settings = QSettings(APP_ID, APP_ID)
        self._media_win = None          # 「看图 / 编辑」窗口（懒加载，见 open_editor）
        self._deep_task = None          # W215：结果页「深度检查」后台任务（B 档）
        self._deep_total = 0
        # W123-①：「记住上次设置」默认开（Caesium 式；齿轮菜单里可关）
        self._remember_last = True

        self.cap = core.probe()
        self._build_ui()
        self._apply_style()
        self._restore_settings()
        # W238/W241：主题胶囊/⋯ 切换后统一刷新本窗口（QSS + 卡片阴影 + 顶栏）。
        from design import theme_manager as _theme
        self._unreg_theme = _theme.register(self._on_theme_changed)
        self.destroyed.connect(lambda *_: self._unreg_theme())
        self._back_sc = QShortcut(QKeySequence("Ctrl+Esc"), self)
        self._back_sc.activated.connect(self._back_to_viewer)

    # ---------------- UI 构建 ----------------

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # W238/W241：批量页统一自定义顶栏（返回看图 / 批量处理 / 主题胶囊 /
        # 关于 / 窗控）；页面主体放进 body，保持既有 14/12 内边距与全部内容不动。
        root.addWidget(self._build_topbar())
        body = QWidget()
        root.addWidget(body, 1)
        root = QVBoxLayout(body)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # W71 批1（清单1.2）：顶部步骤条——①添加 ②设置 ③处理
        root.addLayout(self._build_step_bar())

        # W71 批1（清单1.3）：运行三钮先建，由 page2 的开始带挂载
        self._build_run_buttons()

        # W71 批1（清单1.1）：三步向导 QStackedWidget——首屏 = page0。
        # page0 = 步骤①添加（左栏队列）；page1 = 步骤②设置（批2a：左 4 类
        # 导航 + 四类内容页，右栏六卡整卡迁入）；page2 = 步骤③处理
        # （开始带 + 进度，清单1.3/1.5）。
        self.wizard = QStackedWidget()
        # 批2a：向导一变尺寸就把隐藏页同步过来（见 eventFilter）
        self.wizard.installEventFilter(self)

        page0 = QWidget()
        p0 = QVBoxLayout(page0)
        p0.setContentsMargins(0, 0, 0, 0)
        p0.setSpacing(10)

        # 主体：步骤①只保留左侧队列（W71 批2a 起参数侧栏整卡迁入步骤②
        # 的 _build_page_setup；splitter 句柄保留 self.splitter 供旧探针引用）
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(8)

        self.splitter.addWidget(self._build_left_pane())
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setSizes([620, 560])
        p0.addWidget(self.splitter, 1)
        self.wizard.addWidget(page0)

        # page1 步骤②设置（W71 批2a，清单2.1-2.3）：顶部模式条 +
        # 左 4 类导航 + 右四类内容页，右栏六卡整卡迁入对应页
        self.wizard.addWidget(self._build_page_setup())

        # page2 步骤③处理：开始带（清单1.3 三钮）+ 进度（清单1.5）+
        # W71 批3（清单3.1）结果队列——一屏「开始 + 进度 + 结果」
        page2 = QWidget()
        p2 = QVBoxLayout(page2)
        p2.setContentsMargins(0, 0, 0, 0)
        p2.setSpacing(10)
        run_row = QHBoxLayout()
        run_row.setSpacing(8)
        run_row.addStretch(1)
        run_row.addWidget(self.btn_start)
        run_row.addWidget(self.btn_pause)
        run_row.addWidget(self.btn_cancel)
        p2.addLayout(run_row)
        p2.addLayout(self._build_footer())

        # 结果队列：步骤① 队列表的只读副本（不动可操作的原表）
        # W215：新增「主图体检」列（行内 ✓/⚠/✗ 徽章 + 原因串，极简版）
        self.table_result = QTableWidget(0, 8)
        self.table_result.setHorizontalHeaderLabels(
            ["源文件", "源格式", "目标格式", "状态", "原始大小", "输出大小",
             "节省", "主图体检"])
        self.table_result.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers)
        self.table_result.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows)
        self.table_result.verticalHeader().setVisible(False)
        self.table_result.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3, 4, 5, 6, 7):
            self.table_result.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents)
        p2.addWidget(self.table_result, 1)
        # W100：完成行快速查看——双击看缩小后的结果图，右键「查看结果 /
        # 打开所在文件夹」（源文件列的既有「看图/编辑源图」双击入口在
        # 队列表 self.table 上，两者互不影响）
        self.table_result.itemDoubleClicked.connect(self._open_result_row)
        self.table_result.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu)
        self.table_result.customContextMenuRequested.connect(
            self._result_context_menu)

        # 完成态：「节省 X%」+「导出汇总」（清单3.1）
        done_row = QHBoxLayout()
        done_row.setSpacing(8)
        self.lbl_done_summary = QLabel("")
        self.lbl_done_summary.setObjectName("doneSummary")
        done_row.addWidget(self.lbl_done_summary)
        done_row.addStretch(1)
        # W100：快捷打开导出目录（完成至少一张后可用，指向最近成功产物目录）
        self.btn_result_outdir = QPushButton("打开输出目录")
        self.btn_result_outdir.setEnabled(False)
        self.btn_result_outdir.setToolTip(
            "打开最近一次成功产物所在的文件夹（完成至少一张后可用）")
        self.btn_result_outdir.clicked.connect(self._open_output_dir)
        done_row.addWidget(self.btn_result_outdir)
        self.btn_summary_run = QPushButton("导出汇总")
        self.btn_summary_run.setEnabled(False)
        self.btn_summary_run.setToolTip(
            "跑完含平台预设的批次后可用：列出成功 N / 跳过 M / 失败 K 张")
        self.btn_summary_run.clicked.connect(self.show_batch_summary)
        self.btn_summary_run.setVisible(False)
        done_row.addWidget(self.btn_summary_run)
        # W215：主图体检 B 档——显式按钮才跑慢检（避免 1000 张无感等 1 小时）
        self.btn_deep_check = QPushButton("深度检查（含文字检出）")
        self.btn_deep_check.setToolTip(
            "用本地 OCR 逐张检测图片里的文字/水印（只报数量，不拦截）；"
            "每张约 2-7 秒，1000 张约 32-72 分钟，点前会再次确认")
        self.btn_deep_check.setEnabled(False)
        self.btn_deep_check.clicked.connect(self._start_deep_check)
        done_row.addWidget(self.btn_deep_check)
        p2.addLayout(done_row)

        self.wizard.addWidget(page2)

        root.addWidget(self.wizard, 1)

        # W71 批1（清单1.4）：底部「上一步 / 下一步」
        root.addLayout(self._build_action_bar())

        self._goto_page(0)
        self._update_cap_label()
        self._update_stats()

    # ---------------- 顶部标题栏 ----------------

    def _build_topbar(self) -> QWidget:
        """W238/W241：批量页统一顶栏（对齐 方案④ 批量页顶栏）。"""
        from design.theme_switch import ThemeSwitch
        bar = QWidget()
        bar.setObjectName("batchTopBar")
        bar.setFixedHeight(40)
        tb = QHBoxLayout(bar)
        tb.setContentsMargins(10, 3, 0, 3)
        tb.setSpacing(0)

        self.btn_back = QPushButton("‹ 返回看图")
        self.btn_back.setObjectName("batchBack")
        self.btn_back.setFixedHeight(32)
        self.btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back.setToolTip("返回看图 / 编辑（Ctrl+Esc）")
        self.btn_back.clicked.connect(self._back_to_viewer)
        tb.addWidget(self.btn_back)
        tb.addSpacing(10)
        self.lbl_top_title = QLabel("批量处理")
        self.lbl_top_title.setObjectName("batchTopTitle")
        tb.addWidget(self.lbl_top_title)
        tb.addStretch(1)
        self.theme_switch = ThemeSwitch(self)
        tb.addWidget(self.theme_switch)
        tb.addSpacing(8)
        self.btn_about = QPushButton("关于")
        self.btn_about.setObjectName("batchAbout")
        self.btn_about.setFixedHeight(34)
        self.btn_about.setFlat(True)
        self.btn_about.setToolTip("关于 " + APP_NAME)
        self.btn_about.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_about.clicked.connect(self._show_about)
        tb.addWidget(self.btn_about)
        tb.addSpacing(16)
        self.btn_min = QPushButton("─")
        self.btn_max = QPushButton("□")
        self.btn_close = QPushButton("✕")
        for b, name, tip in (
                (self.btn_min, "batchMinBtn", "最小化"),
                (self.btn_max, "batchMaxBtn", "最大化 / 还原"),
                (self.btn_close, "batchCloseBtn", "关闭")):
            b.setObjectName(name)
            b.setFixedSize(46, 32)
            b.setFlat(True)
            b.setToolTip(tip)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            tb.addWidget(b)
        self.btn_min.clicked.connect(self.showMinimized)
        self.btn_max.clicked.connect(self._toggle_max)
        self.btn_close.clicked.connect(self.close)

        # W123-① 齿轮菜单动作保留（功能不丢；入口按定稿不再放顶栏）
        self._gear_menu = QMenu(self)
        self.act_remember = QAction("记住上次设置", self)
        self.act_remember.setCheckable(True)
        self.act_remember.setChecked(True)
        self.act_remember.setToolTip(
            "启动时恢复上次的处理选项；关掉则每次启动都用默认设置")
        self.act_remember.toggled.connect(self._on_remember_toggled)
        self.act_reset = QAction("恢复默认设置", self)
        self.act_reset.setToolTip("把界面恢复成默认设置，并清掉已记住的上次设置")
        self.act_reset.triggered.connect(self._reset_to_defaults)
        self._gear_menu.addAction(self.act_remember)
        self._gear_menu.addSeparator()
        self._gear_menu.addAction(self.act_reset)
        self.act_about = QAction("关于 " + APP_NAME + "…", self)
        self.act_about.setToolTip("版本与联系方式")
        self.act_about.triggered.connect(self._show_about)
        self._gear_menu.addSeparator()
        self._gear_menu.addAction(self.act_about)

        # W71 批3：四统计卡仅为兼容测试保留（不挂布局），_update_stats 照常刷新。
        self.stat_files = StatCard("队列", "brand")
        self.stat_src = StatCard("原大小", "purple")
        self.stat_dst = StatCard("新大小", "success")
        self.stat_saved = StatCard("节省", "orange")
        # 能力状态标签：定稿顶栏不再显示；对象保留供 _update_cap_label 写入。
        self.lbl_cap = QLabel("")
        self.lbl_cap.setObjectName("capLabel")
        self.lbl_cap.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_cap.hide()
        self._style_topbar()
        return bar

    def _style_topbar(self) -> None:
        from design import theme_manager as _tm
        col = _tm.modules().COLORS
        card = col.get("bg-card", "#161a22")
        fg = col.get("fg-strong") or col.get("fg-1") or "#e6e9ef"
        fg2 = col.get("fg-2", "#a0a6b2")
        line = col.get("line", "#2a3140")
        soft = col.get("brand-ghost") or col.get("brand-soft") or "#1a2246"
        bar = self.findChild(QWidget, "batchTopBar")
        if bar is None:
            return
        bar.setStyleSheet("QWidget#batchTopBar{background:%s; border:none;}" % card)
        self.btn_back.setStyleSheet(
            "QPushButton#batchBack{background:%s; color:%s; border:1px solid %s;"
            " border-radius:8px; padding:0 11px; font-size:13px;}"
            "QPushButton#batchBack:hover{background:%s; color:%s; border-color:%s;}"
            "QPushButton#batchBack:pressed{background:%s;}"
            % (col.get("bg-sunken", "#0d1016"), fg2, line, soft, fg, line,
               col.get("bg-sel", "#232a36")))
        self.lbl_top_title.setStyleSheet(
            "QLabel#batchTopTitle{color:%s; font-size:13px; font-weight:600;"
            " background:transparent;}" % fg)
        input_hover = col.get("bg-input-hover", "#232a36")
        self.btn_about.setStyleSheet(
            "QPushButton#batchAbout{background:transparent; color:%s;"
            " border:none; border-radius:8px; padding:0 10px; font-size:13px;}"
            "QPushButton#batchAbout:hover{background:%s; color:%s;}"
            % (fg2, input_hover, fg))
        for b in (self.btn_min, self.btn_max):
            b.setStyleSheet(
                "QPushButton{background:transparent; color:%s; border:none;"
                " font-size:13px;}"
                "QPushButton:hover{background:%s; color:%s;}" % (fg2, soft, fg))
        self.btn_close.setStyleSheet(
            "QPushButton#batchCloseBtn{background:transparent; color:%s;"
            " border:none; font-size:13px;}"
            "QPushButton#batchCloseBtn:hover{background:#e81123; color:#fff;}"
            % fg2)

    # ---------------- W71 批1：步骤条 / 向导切页 / 上一步下一步 ----------------

    def _build_step_bar(self) -> QHBoxLayout:
        """顶部步骤条（W193 批量页高级感）：✓ 完成 / 当前实心 / 连接线进度条。

        state 属性驱动配色（design/theme.qss §11）：当前步 = 胶囊底 + brand 实心
        圆点；完成步 = 绿点 + ✓ + 绿色连接线；未到步 = 灰点。整条居中。
        """
        self.stepBar = QHBoxLayout()
        self.stepBar.setSpacing(0)
        self.step_titles = ("添加文件", "设置参数", "处理与导出")
        self.step_badges: list[QLabel] = []
        self.step_items: list[QFrame] = []
        self.step_dots: list[QLabel] = []
        self.step_conns: list[QFrame] = []
        self.stepBar.addStretch(1)
        for i, title in enumerate(self.step_titles):
            if i:
                conn = QFrame()
                conn.setObjectName("stepConn")
                conn.setFrameShape(QFrame.Shape.NoFrame)
                conn.setFixedSize(64, 2)    # mock：每段连接线 64×2
                conn.setProperty("state", "todo")
                self.stepBar.addWidget(conn, 0, Qt.AlignmentFlag.AlignVCenter)
                self.step_conns.append(conn)
            item = QFrame()
            item.setObjectName("stepItem")
            item.setProperty("state", "todo")
            item.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            h = QHBoxLayout(item)
            h.setContentsMargins(8, 6, 16, 6)
            h.setSpacing(8)
            dot = QLabel(str(i + 1))
            dot.setObjectName("stepDot")
            dot.setProperty("state", "todo")
            dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
            dot.setFixedSize(20, 20)
            h.addWidget(dot)
            lbl = QLabel(title)
            lbl.setObjectName("stepText")
            lbl.setProperty("state", "todo")
            h.addWidget(lbl)
            self.stepBar.addWidget(item, 0, Qt.AlignmentFlag.AlignVCenter)
            self.step_badges.append(lbl)
            self.step_items.append(item)
            self.step_dots.append(dot)
        self.stepBar.addStretch(1)
        return self.stepBar

    def _build_action_bar(self) -> QHBoxLayout:
        """底部「输出位置 + 上一步 / 下一步」（清单1.4；W103⑦ 输出位置搬入）。

        输出位置控件常驻（简单/高级两模式可见可用）；宽窗排一行、窄窗折两行，
        换行由 _update_actionbar_layout 按窗口宽度做；按钮显隐仍归 _goto_page。
        """
        self.actionBar = QHBoxLayout()
        self.actionBar.setSpacing(8)
        # W103⑦：输出位置控件（原步骤②「输出与文件」卡）搬进主窗口底部栏
        self._out_grid = QGridLayout()
        self._out_grid.setContentsMargins(0, 0, 0, 0)
        self._out_grid.setHorizontalSpacing(8)
        self._out_grid.setVerticalSpacing(4)
        self.lbl_outnote = QLabel("重名自动加序号，不覆盖原图")
        self.lbl_outnote.setObjectName("capLabel")
        self.lbl_outnote.setToolTip(
            "输出文件夹；留空 = 输出到源文件所在目录；重名自动加序号，不覆盖原图")
        self._out_grid.addWidget(self.chk_same_dir, 0, 0)
        self._out_grid.addWidget(self.ed_outdir, 0, 1)
        self._out_grid.addWidget(self.btn_outdir, 0, 2)
        self._out_grid.addWidget(self.btn_open_outdir, 0, 3)
        self._out_grid.addWidget(self.lbl_outnote, 0, 4)
        self._out_grid.setColumnStretch(1, 1)
        self.actionBar.addLayout(self._out_grid)
        self.actionBar.addStretch(1)
        # W105⑧d：prev = ghost 次要（描边、透明底），next = 实心 primary；
        # 文案不带「下一步内容」提示（提示用步骤条下 muted 小注承载）。
        self.btn_prev = QPushButton("上一步")
        self.btn_prev.setObjectName("ghost")
        self.btn_prev.setProperty("tall", True)   # 与 btn_next 同高（34）
        self.btn_prev.clicked.connect(self._go_prev)
        self.actionBar.addWidget(self.btn_prev)
        self.btn_next = QPushButton("下一步 →")
        self.btn_next.setObjectName("primary")
        self.btn_next.setProperty("tall", True)
        self.btn_next.clicked.connect(self._go_next)
        self.actionBar.addWidget(self.btn_next)
        return self.actionBar

    def resizeEvent(self, event):
        """W103⑦：窗口宽度跨阈值时底部输出位置控件换行（一行 ↔ 两行）。"""
        super().resizeEvent(event)
        self._update_actionbar_layout()

    def _update_actionbar_layout(self) -> None:
        """底部输出位置控件排布：宽窗一行、窄窗（<1150px）折两行。"""
        grid = getattr(self, "_out_grid", None)
        if grid is None:
            return
        narrow = self.width() < 1150
        if getattr(self, "_out_narrow", None) == narrow:
            return
        self._out_narrow = narrow
        for w in (self.chk_same_dir, self.ed_outdir, self.btn_outdir,
                  self.btn_open_outdir, self.lbl_outnote):
            grid.removeWidget(w)
        if narrow:
            # 窄窗两行：[勾选 + 路径 + 浏览] / [打开输出文件夹 + 说明]
            grid.addWidget(self.chk_same_dir, 0, 0)
            grid.addWidget(self.ed_outdir, 0, 1)
            grid.addWidget(self.btn_outdir, 0, 2)
            grid.addWidget(self.btn_open_outdir, 1, 0, 1, 2)
            grid.addWidget(self.lbl_outnote, 1, 2, 1, 3)
        else:
            grid.addWidget(self.chk_same_dir, 0, 0)
            grid.addWidget(self.ed_outdir, 0, 1)
            grid.addWidget(self.btn_outdir, 0, 2)
            grid.addWidget(self.btn_open_outdir, 0, 3)
            grid.addWidget(self.lbl_outnote, 0, 4)

    def _goto_page(self, idx: int) -> None:
        """切向导页：同步步骤条状态与底部上一步、下一步（清单1.2/1.4）。

        只切换显示，不清空任何参数（清单1.4：切步/切类零重置）。
        """
        idx = max(0, min(idx, self.wizard.count() - 1))
        self.wizard.setCurrentIndex(idx)
        # 步骤条（W193 批量页高级感）：走过的步 = 绿点 + ✓ + 绿连线；当前步 =
        # 胶囊底 + brand 实心圆点；未到步 = 灰点。文字只到「当前步」为止。
        for i, lbl in enumerate(self.step_badges):
            if i < idx:
                state, dot_text = "done", "✓"
            elif i == idx:
                state, dot_text = "current", str(i + 1)
            else:
                state, dot_text = "todo", str(i + 1)
            item = self.step_items[i]
            dot = self.step_dots[i]
            for w in (item, dot, lbl):
                if w.property("state") != state:
                    w.setProperty("state", state)
                    w.style().unpolish(w)
                    w.style().polish(w)
            if lbl.text() != self.step_titles[i]:
                lbl.setText(self.step_titles[i])
            if dot.text() != dot_text:
                dot.setText(dot_text)
        for i, conn in enumerate(self.step_conns):
            state = "done" if i < idx else "todo"
            if conn.property("state") != state:
                conn.setProperty("state", state)
                conn.style().unpolish(conn)
                conn.style().polish(conn)
        # 底部按钮：page0 无「上一步」；page2 无「下一步」（开始带就在本页）
        prev_text = "上一步" if idx > 0 else None
        # W105⑧d：两页 next 文案一致，不再带「下一步内容」提示
        next_text = "下一步 →" if idx < 2 else None
        if prev_text:
            self.btn_prev.setText(prev_text)
            self.btn_prev.show()
        else:
            self.btn_prev.hide()
        if next_text:
            self.btn_next.setText(next_text)
            self.btn_next.show()
        else:
            self.btn_next.hide()

    def _go_prev(self) -> None:
        self._goto_page(self.wizard.currentIndex() - 1)

    def _go_next(self) -> None:
        i = self.wizard.currentIndex()
        if i == 0 and not self.rows:
            # 空态引导唯一（B案 P5）：与投放区同一句话，拦住不放行
            QMessageBox.information(
                self, "先添加图片",
                "先添加图片：把文件拖进上方虚线框，或点「添加文件」")
            return
        if i < self.wizard.count() - 1:
            self._goto_page(i + 1)

    def eventFilter(self, obj, ev):
        # W71 批2a：向导隐藏页与当前页同步尺寸。QStackedWidget 只 resize
        # 当前页，步骤①停留期间 page1（步骤②）收不到尺寸，四个类页滚动区
        # 残留默认尺寸、内容一超就报「超视口」；挂 wizard 自身的 Resize
        # 过滤器可覆盖首帧 show 与后续每次窗口缩放，首次切入步骤②时已按
        # 真实宽度布局好，不闪、无需二次排版。
        if obj is getattr(self, "wizard", None) \
                and ev.type() == QEvent.Type.Resize:
            sz = obj.size()
            for i in range(obj.count()):
                page = obj.widget(i)
                if page is not None and page.size() != sz:
                    page.resize(sz)
                    # 隐藏页 resize 不会自动激活布局（实测 children 仍留
                    # 640×480 默认尺寸），手动 activate 把整页排到位
                    lay = page.layout()
                    if lay is not None:
                        lay.activate()
                    # Qt 对未显示控件抑制 resize 传播：隐藏的 QStackedWidget
                    # 不会给子页发尺寸（实测隐藏 stack 的当前子项停在
                    # 640×480），四个类页滚动区因此残留默认宽度、视口与
                    # 内容错位（F3 判「超视口」）。这里按浅→深把每个
                    # stack 的子页铺满，滚动区随后的队列更新会把视口对齐。
                    stacks = page.findChildren(QStackedWidget)
                    stacks.sort(key=lambda s: self._depth_of(s))
                    for stack in stacks:
                        r = stack.contentsRect().size()
                        for j in range(stack.count()):
                            child = stack.widget(j)
                            if child is not None and child.size() != r:
                                child.resize(r)
                    # 隐藏控件收不到 QResizeEvent（实测），滚动区的视口与
                    # 内容不会跟随新几何，F3 会判「内容超视口」。把
                    # LayoutRequest 直接发到滚动区本体：Qt 源码里
                    # QScrollArea::event → updateScrollBars +
                    # QAbstractScrollArea::event → layoutChildren，这条链
                    # 没有可见性 guard，视口与内容立即对齐到新宽度。
                    for sa in page.findChildren(QScrollArea):
                        QCoreApplication.sendEvent(
                            sa, QEvent(QEvent.Type.LayoutRequest))
        return super().eventFilter(obj, ev)

    @staticmethod
    def _depth_of(w: QWidget) -> int:
        d, p = 0, w.parentWidget()
        while p is not None:
            d += 1
            p = p.parentWidget()
        return d

    # ---------------- 左侧：文件队列 ----------------

    def _build_left_pane(self) -> QWidget:
        pane = QWidget()
        lay = QVBoxLayout(pane)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        # 投放区
        self.drop = DropArea()
        self.drop.filesDropped.connect(self.add_paths)
        lay.addWidget(self.drop)

        # W71 批3（清单3.2）：队列上方内联统计小字——空队列整行隐藏，
        # 顶部不再摆四张常驻空统计卡
        self.lbl_inline_stat = QLabel("")
        self.lbl_inline_stat.setObjectName("inlineStat")
        self.lbl_inline_stat.setVisible(False)
        lay.addWidget(self.lbl_inline_stat)

        # 操作按钮行
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.btn_add = QPushButton("添加文件")
        self.btn_add.setObjectName("primary")
        # 行高锁：横排按钮共用一个格高，行高上限 = 非膨胀项 sizeHint 的 qMin
        # （Qt qMaxExpCalc），普通按钮 30 会把整行压到 30、primary 被裁到 30
        # （基线 34）。显式 setMinimumHeight 会被 QSS polish 覆盖（min-height
        # 是「内容高」：#primary 的 0+padding16+border2=18），与 btn_start 同法
        # 用 tall 属性走锁层 #primary[tall] min-height:16 → 16+16+2=34。
        self.btn_add.setProperty("tall", True)
        self.btn_add.setIcon(self._make_icon("plus"))
        self.btn_add.clicked.connect(self.choose_files)
        self.btn_add_dir = QPushButton("添加文件夹")
        self.btn_add_dir.setIcon(self._make_icon("folder"))
        self.btn_add_dir.clicked.connect(self.choose_dir)
        self.btn_clear = QPushButton("清空")
        self.btn_clear.clicked.connect(self.clear_list)
        self.btn_remove = QPushButton("移除选中")
        self.btn_remove.clicked.connect(self.remove_selected)
        for b in (self.btn_add, self.btn_add_dir):
            btn_row.addWidget(b)
        # 双击行已改为打开「看图 / 编辑」，失败原因展开挪到「任务详情」
        self.btn_detail = QPushButton("任务详情")
        self.btn_detail.setToolTip("展开选中任务的完整失败原因，有把握时给「一键修复」")
        self.btn_detail.clicked.connect(self._show_selected_detail)
        # W14 N4：多预设导出完成后的汇总入口（成功/跳过/失败三段可选中清单）
        self.btn_summary = QPushButton("导出汇总")
        self.btn_summary.setEnabled(False)
        self.btn_summary.setToolTip(
            "跑完含平台预设的批次后可用：列出成功 N / 跳过 M / 失败 K 张及每张的去向或原因")
        self.btn_summary.clicked.connect(self.show_batch_summary)
        # W71 批3（清单3.4）：可见主钮只留「添加文件 / 添加文件夹」+「…」，
        # 清空/移除/任务详情/导出汇总收进溢出菜单（菜单内仍可点）。
        # ⋯（U+22EF）在本机字体里渲染成 tofu，改用 …（U+2026）——
        # 与既有「浏览…」同款，已验证可渲染。
        self.btn_more = QToolButton()
        self.btn_more.setText("…")
        self.btn_more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_more.setToolTip(
            "更多操作：清空 / 移除选中 / 任务详情 / 导出汇总 / 粘贴图片 / 主题切换")
        more_menu = QMenu(self.btn_more)
        for w in (self.btn_clear, self.btn_remove,
                  self.btn_detail, self.btn_summary):
            # PySide6 的 QMenu.addAction 不收 widget：QAction 转发点击
            act = QAction(w.text(), more_menu)
            act.triggered.connect(lambda _c=False, btn=w: btn.click())
            more_menu.addAction(act)
        # 1.3.3 ②C：粘贴图片（与 Ctrl+V 同一条路径）
        self.act_paste = QAction("粘贴图片", more_menu)
        self.act_paste.setToolTip("从剪贴板粘贴图片（Ctrl+V）")
        self.act_paste.triggered.connect(self._paste_from_clipboard)
        more_menu.addAction(self.act_paste)
        # W92 §3：主题切换项（清单口径「主题：浅色/深色」）。
        # 文案在打开菜单时刷新，永远描述「当前主题 + 点击去哪」；触发走
        # _toggle_theme（互切 + 持久化 + 免重启刷新，见该方法注释）。
        more_menu.addSeparator()
        self.act_theme = QAction("", more_menu)
        self.act_theme.setToolTip("浅色 / 深色外观互切：立即生效，并记住你的选择")
        self.act_theme.triggered.connect(self._toggle_theme)
        more_menu.addAction(self.act_theme)
        more_menu.aboutToShow.connect(self._refresh_theme_action)
        self.btn_more.setMenu(more_menu)
        btn_row.addWidget(self.btn_more)
        btn_row.addStretch(1)
        lay.addLayout(btn_row)

        # 1.3.3 ③：批跑完的「完成摘要条」——原地给结论 + 三个动作
        # （打开输出目录 / 导出清单 / 重试失败项）；左下失败胶囊可点＝
        # 表格只留失败行，并给每行一句人话原因 + 一条照着做的建议。
        self.summaryBar = QFrame()
        self.summaryBar.setObjectName("summaryBar")
        self.summaryBar.setVisible(False)
        sb = QVBoxLayout(self.summaryBar)
        sb.setContentsMargins(10, 6, 10, 6)
        sb.setSpacing(6)
        sb_row1 = QHBoxLayout()
        sb_row1.setSpacing(6)
        self.chip_summary = QLabel("完成")
        self.chip_summary.setProperty("chip", "ok")
        self.chip_summary.setToolTip("本批结论")
        self.lbl_summary = QLabel("")
        self.lbl_summary.setObjectName("summaryText")
        sb_row1.addWidget(self.chip_summary)
        sb_row1.addWidget(self.lbl_summary, 1)
        sb.addLayout(sb_row1)
        sb_row2 = QHBoxLayout()
        sb_row2.setSpacing(6)
        self.chip_fail = ClickChip("失败 0 张", "error")
        self.chip_fail.setToolTip("点一下：表格只留失败行，并给每行一条人话原因与建议")
        self.chip_fail.clicked.connect(self._locate_failed)
        sb_row2.addWidget(self.chip_fail)
        self.btn_summary_open = QPushButton("打开输出目录")
        self.btn_summary_open.setToolTip("打开本批产物所在的文件夹")
        self.btn_summary_open.clicked.connect(self._open_batch_outdir)
        self.btn_summary_manifest = QPushButton("导出清单")
        self.btn_summary_manifest.setToolTip(
            "把本批每张图的状态、原因与输出路径写成清单文件，放进输出目录")
        self.btn_summary_manifest.clicked.connect(self._export_manifest)
        self.btn_summary_retry = QPushButton("重试失败项")
        self.btn_summary_retry.setToolTip("只重跑失败的那几张图")
        self.btn_summary_retry.clicked.connect(self._retry_failed)
        for b in (self.btn_summary_open, self.btn_summary_manifest,
                  self.btn_summary_retry):
            sb_row2.addWidget(b)
        sb_row2.addStretch(1)
        sb.addLayout(sb_row2)
        lay.addWidget(self.summaryBar)

        # 队列表格
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["源文件", "源格式", "目标格式", "状态", "原始大小", "输出大小", "节省"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3, 4, 5, 6):
            self.table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        # 失败原因原先只在 tooltip 里，鼠标一移开就没了；
        # 双击行 → 打开「看图 / 编辑」窗口（V1 主入口）；失败原因展开在「任务详情」按钮
        self.table.itemDoubleClicked.connect(self._open_row_editor)
        # 1.3.3 ②C：队列右键「粘贴」（与拖入同一条路径）
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._queue_context_menu)
        # 1.3.3 ②B：队列空时左栏空白区铺预设磁贴——磁贴页与队列表页占同一个
        # 位置（QStackedWidget），队列一有内容就切回表格，布局不跳。
        self.queue_stack = QStackedWidget()
        self.queue_stack.setObjectName("queueStack")
        self.tiles_box = self._build_preset_tiles()
        self.queue_stack.addWidget(self.tiles_box)     # 页 0：空态磁贴
        self.queue_stack.addWidget(self.table)         # 页 1：队列表
        self.queue_stack.setCurrentIndex(0)
        lay.addWidget(self.queue_stack, 1)

        # W29 批3（D9 线框要点3）：左列下方常驻预览区——选中一行就看到
        # 缩略图 + 关键信息 + 动作按钮，不必先弹详情框（就地可见）。
        self.previewFrame = QFrame()
        self.previewFrame.setObjectName("previewFrame")
        pv = QVBoxLayout(self.previewFrame)
        pv.setContentsMargins(10, 8, 10, 8)
        pv.setSpacing(6)
        pv_head = QHBoxLayout()
        lbl_pv_title = QLabel("预览")
        lbl_pv_title.setObjectName("previewTitle")
        pv_head.addWidget(lbl_pv_title)
        pv_head.addStretch(1)
        self.btn_preview_view = QPushButton("查看大图")
        self.btn_preview_edit = QPushButton("编辑")
        self.btn_preview_fix = QPushButton("一键修复")
        self.btn_preview_detail = QPushButton("详情")
        self.btn_preview_view.setToolTip("打开「看图 / 编辑」窗口（与双击队列行等效）")
        self.btn_preview_edit.setToolTip("打开「看图 / 编辑」窗口并直接进编辑页")
        self.btn_preview_fix.setToolTip("对选中行的失败原因给出有把握的修复并执行")
        self.btn_preview_detail.setToolTip("展开选中任务的完整失败原因")
        self.btn_preview_view.clicked.connect(
            lambda: self._preview_open(mode="view"))
        self.btn_preview_edit.clicked.connect(
            lambda: self._preview_open(mode="edit"))
        self.btn_preview_fix.clicked.connect(self._preview_fix)
        self.btn_preview_detail.clicked.connect(self._show_selected_detail)
        # W71 批3（清单3.5）：四个动作钮收进「…」，预览区不再常驻四钮并列；
        # 主入口仍是双击队列行（_open_row_editor）
        # ⋯（U+22EF）在本机字体里是 tofu，改用 …（U+2026）
        self.btn_preview_more = QToolButton()
        self.btn_preview_more.setText("…")
        self.btn_preview_more.setPopupMode(
            QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_preview_more.setToolTip(
            "预览区动作：查看大图 / 编辑 / 一键修复 / 详情（双击队列行是主入口）")
        pv_menu = QMenu(self.btn_preview_more)
        for w in (self.btn_preview_view, self.btn_preview_edit,
                  self.btn_preview_fix, self.btn_preview_detail):
            # PySide6 的 QMenu.addAction 不收 widget：QAction 转发点击
            act = QAction(w.text(), pv_menu)
            act.triggered.connect(lambda _c=False, btn=w: btn.click())
            pv_menu.addAction(act)
        self.btn_preview_more.setMenu(pv_menu)
        pv_head.addWidget(self.btn_preview_more)
        pv.addLayout(pv_head)
        # note③：预览区可收起——处理长队列时把行数还给队列表（默认展开）。
        # 收起后只留标题行（含「展开」钮），随时能恢复，机制不藏。
        self._preview_collapsed = False
        self.preview_body = QWidget()
        self.preview_body.setObjectName("previewBody")
        pv_body = QHBoxLayout(self.preview_body)
        pv_body.setContentsMargins(0, 0, 0, 0)
        pv_body.setSpacing(6)
        self.preview_thumb = QLabel("无预览")
        self.preview_thumb.setFixedSize(132, 99)
        self.preview_thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_thumb.setObjectName("previewThumb")
        pv_body.addWidget(self.preview_thumb)
        self.preview_info = QLabel("在队列里选中一行，这里显示它的预览与关键信息。")
        self.preview_info.setWordWrap(True)
        pv_body.addWidget(self.preview_info, 1)
        pv.addWidget(self.preview_body)
        self.btn_preview_toggle = QPushButton("收起 ▲")
        self.btn_preview_toggle.setObjectName("previewToggle")
        self.btn_preview_toggle.setToolTip(
            "收起预览区只留标题行，把行数还给队列表（展开可恢复）")
        self.btn_preview_toggle.clicked.connect(self._toggle_preview)
        pv_head.addWidget(self.btn_preview_toggle)
        lay.addWidget(self.previewFrame)
        self.table.itemSelectionChanged.connect(self._refresh_preview)
        # W100：选中行变化 → 原图尺寸/输出提示跟着换参考图
        self.table.itemSelectionChanged.connect(self._update_dim_hint)
        self._refresh_preview()
        return pane

    def _build_preset_tiles(self) -> QFrame:
        """1.3.3 ②B：队列空态的预设磁贴区。

        顶部一行引导文案 + 4 张磁贴（微信上传 / 网页 / 打印归档 / 最高画质），
        数据与 PRESETS / PRESET_PARAMS 同源；磁贴是拖放目标，也是可点的预设入口。
        """
        box = QFrame()
        box.setObjectName("presetTiles")
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        hint = QLabel("拖图片 / 文件夹到这里，或拖到上面某个预设快速处理")
        hint.setObjectName("presetTilesHint")
        hint.setWordWrap(True)
        v.addWidget(hint)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.preset_tiles: dict[str, PresetTile] = {}
        for i, (key, title, desc) in enumerate(PRESETS):
            tile = PresetTile(key, title, _preset_tile_summary(key), box)
            tile.setToolTip(f"{title}：{desc}\n把文件拖到这张卡上 = 套用这套参数并直接开跑")
            tile.presetDropped.connect(self._on_preset_tile_dropped)
            tile.presetClicked.connect(self._on_preset_tile_clicked)
            grid.addWidget(tile, i // 2, i % 2)
            self.preset_tiles[key] = tile
        for c in range(2):
            grid.setColumnStretch(c, 1)
        v.addLayout(grid)
        return box

    # ---------------- 1.3.3 ②：拖入即处理 + 预设磁贴 + Ctrl+V ----------------

    def _update_empty_state(self):
        """队列空 → 磁贴页；有内容 → 队列表页（同一个位置，不跳布局）。"""
        stack = getattr(self, "queue_stack", None)
        if stack is None:
            return
        want = 0 if not self.rows else 1
        if stack.currentIndex() != want:
            stack.setCurrentIndex(want)

    def _on_preset_tile_clicked(self, key: str):
        """点磁贴 = 只套用参数（不开跑）。"""
        self._apply_preset(key)
        self.statusBar().showMessage(
            f"已套用预设：{PRESET_NAMES.get(key, key)}"
            "（把文件拖到磁贴上可直接开跑）", 4000)

    def _on_preset_tile_dropped(self, key: str, paths: list):
        """拖到磁贴 = 套用该预设参数 + 入队 + 自动开跑（参数已定，无歧义）。"""
        if not paths:
            return
        self._apply_preset(key)
        added = self.add_paths(paths)
        if not added:
            return
        self.start_all()

    def _focused_preset_tile(self) -> str:
        """当前有焦点的磁贴 key（粘贴时套用它）；没有就空串。"""
        for key, tile in getattr(self, "preset_tiles", {}).items():
            if tile.hasFocus():
                return key
        return ""

    def _clip_paste_dir(self) -> str:
        """粘贴位图的落盘目录。

        用户填了输出目录 → 就落那儿（产物跟着落在同一个地方，不用去临时目录找）；
        没填 → 系统临时目录下的 nkart_clip；临时目录不可写就退到
        %LOCALAPPDATA%\\Nkart\\tmp（与看图窗的临时目录兜底链同思路）。
        """
        try:
            d = (self.ed_outdir.text() or "").strip()
        except Exception:                       # noqa: BLE001
            d = ""
        if d and os.path.isdir(d):
            return d
        cands = [os.path.join(tempfile.gettempdir(), "nkart_clip")]
        la = os.environ.get("LOCALAPPDATA")
        if la:
            cands.append(os.path.join(la, "Qingshi", "tmp"))
            cands.append(os.path.join(la, "Nkart", "tmp"))  # 旧目录兜底
        cands.append(os.path.join(os.path.expanduser("~"), "Qingshi", "tmp"))
        cands.append(os.path.join(os.path.expanduser("~"), "Nkart", "tmp"))
        for c in cands:
            try:
                os.makedirs(c, exist_ok=True)
                probe = os.path.join(c, ".nkart_write_probe")
                with open(probe, "w", encoding="utf-8") as fh:
                    fh.write("1")
                os.remove(probe)
                return c
            except OSError:
                continue
        return tempfile.gettempdir()

    def _save_clipboard_image(self, img) -> str:
        """剪贴板位图没有原始文件名 → 用占位 stem 存成 PNG（clipboard_20260119_1147）。"""
        stem = "clipboard_" + time.strftime("%Y%m%d_%H%M%S")
        d = self._clip_paste_dir()
        try:
            os.makedirs(d, exist_ok=True)
            path = os.path.join(d, stem + ".png")
            if not img.save(path, "PNG"):
                return ""
            return path
        except OSError:
            return ""

    def _paste_from_clipboard(self):
        """Ctrl+V：剪贴板是文件列表走拖文件路径；是位图就存成文件入队。"""
        cb = QApplication.clipboard()
        mime = cb.mimeData() if cb is not None else None
        paths = []
        if mime is not None and mime.hasUrls():
            for url in mime.urls():
                p = url.toLocalFile()
                if p and os.path.exists(p):
                    paths.append(p)
        if paths:
            self.add_paths(paths)
            return
        img = cb.image() if cb is not None else None
        if img is not None and not img.isNull():
            path = self._save_clipboard_image(img)
            if path:
                key = self._focused_preset_tile()
                if key:
                    self._apply_preset(key)
                if self.add_paths([path]):
                    self.statusBar().showMessage(
                        f"已粘贴：{os.path.basename(path)}（已加入队列）", 4000)
                return
        self.statusBar().showMessage("剪贴板里没有图片", 4000)

    def _queue_context_menu(self, pos):
        """队列右键：粘贴 / 移除选中 / 打开所在文件夹 / 在图中打开（1.3.3 ②C、③）。"""
        menu = QMenu(self)
        act_paste = menu.addAction("粘贴")
        act_paste.setToolTip("从剪贴板粘贴图片（Ctrl+V）")
        act_rm = menu.addAction("移除选中")
        # 1.3.3 ③：批跑完找不到产物时，右键直接跳到它所在的文件夹
        row = self.table.rowAt(pos.y())
        r = self.rows[row] if 0 <= row < len(self.rows) else None
        act_folder = menu.addAction("打开所在文件夹")
        act_folder.setToolTip("在资源管理器里打开这一行的图片所在文件夹")
        act_folder.setEnabled(r is not None)
        act_view = menu.addAction("在图中打开")
        act_view.setToolTip("打开这一行的「看图 / 编辑」窗口")
        act_view.setEnabled(r is not None)
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen is act_paste:
            self._paste_from_clipboard()
        elif chosen is act_rm:
            self.remove_selected()
        elif chosen is act_folder and r is not None:
            path = r.dst if (r.dst and os.path.exists(r.dst)) else r.src
            d = os.path.dirname(os.path.abspath(path)) if path else ""
            if d:
                self._open_dir(d)
        elif chosen is act_view and r is not None:
            self.open_editor(r.src)

    # ---------------- 步骤②：左 4 类导航 + 右四类内容页 ----------------

    def _build_page_setup(self) -> QWidget:
        """步骤②设置页（W193 批量页高级感）：左文件队列 + 右参数卡。

        左栏 = 队列摘要头（N 张 · 体积 ·「改图 ›」）+ 投放区 + 队列列表
        （缩略图 + 文件名 + 体积/格式 + 节省% 胶囊）；右栏 = 单滚动区，卡序：
        压缩输出（hero）→ 尺寸与画质 → 快速预设 chips → 平台预设（高级）→
        高级设置 → PDF 页面设置 → 长图分割。旧左导航/分类页（nav、
        catPages）退役，设置项全在右栏一列。
        """
        page = QWidget()
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(10)

        # 顶部：简单/高级模式条（恒在步骤②顶部可见）
        vbox.addWidget(self._build_mode_bar())

        body = QHBoxLayout()
        body.setSpacing(18)

        # ---- 左栏：文件队列 ----
        left_w = QWidget()
        left = QVBoxLayout(left_w)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(8)
        qhead = QHBoxLayout()
        qhead.setContentsMargins(0, 0, 0, 0)
        qhead.setSpacing(6)
        self.lbl_queue_brief = QLabel("")
        self.lbl_queue_brief.setObjectName("queueData")
        _tnum(self.lbl_queue_brief)
        qhead.addWidget(self.lbl_queue_brief)
        qhead.addStretch(1)
        self.btn_queue_action = QPushButton("改图 ›")
        self.btn_queue_action.setObjectName("link")
        self.btn_queue_action.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_queue_action.clicked.connect(lambda: self._goto_page(0))
        qhead.addWidget(self.btn_queue_action)
        left.addLayout(qhead)

        self.setup_drop = DropArea()
        self.setup_drop.setMinimumHeight(84)
        self.setup_drop.filesDropped.connect(self.add_paths)
        self.setup_drop.clicked.connect(self.choose_files)
        _dt = self.setup_drop.findChild(QLabel, "dropText")
        if _dt is not None:
            _dt.setText("把图片拖到这里，或点击这里选择文件")
        left.addWidget(self.setup_drop)

        self.setup_queue = QListWidget()
        self.setup_queue.setObjectName("setupQueue")
        self.setup_queue.setFrameShape(QFrame.Shape.NoFrame)
        self.setup_queue.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setup_queue.setSelectionMode(
            QAbstractItemView.SelectionMode.NoSelection)
        self.setup_queue.setVerticalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setup_queue.setSpacing(4)
        left.addWidget(self.setup_queue)
        self.setup_empty = QLabel("还没有添加图片\n把图片拖到上方，或点一下投放区选择文件")
        self.setup_empty.setObjectName("emptyHint")
        self.setup_empty.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.setup_empty.setWordWrap(True)
        left.addWidget(self.setup_empty)
        left.addStretch(1)
        left_w.setFixedWidth(332)
        body.addWidget(left_w, 0)

        # ---- 右栏：单滚动区（设置项全在一列） ----
        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QFrame.Shape.NoFrame)
        right_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right_inner = QWidget()
        right_inner.setObjectName("sideInner")
        right_lay = QVBoxLayout(right_inner)
        right_lay.setContentsMargins(4, 0, 8, 0)
        right_lay.setSpacing(10)
        right_scroll.setWidget(right_inner)
        self._cat_lays: list[QVBoxLayout] = [right_lay]
        body.addWidget(right_scroll, 1)
        vbox.addLayout(body, 1)

        self._build_right_pane()
        right_lay.addStretch(1)
        return page

    # ---------------- 参数卡片装配（原右栏，W71 批2a 起挂到步骤②四类页） ----

    def _build_right_pane(self) -> None:
        """把参数卡挂进步骤②右栏（W193 批量页高级感：单列，卡序按 mock）。

        卡序：压缩输出（hero）→ 尺寸与画质 → 快速预设 chips → 平台预设
        （仅高级）→ 高级设置（手风琴，默认收起，仅高级）→ PDF 页面设置
        （格式=PDF 时）→ 长图分割（仅高级）。信号联动（模式切换、摘要、
        预设脏标记、格式门禁初值）与旧版一致。
        """
        # 需要在「简单模式」下整块隐藏的控件容器（由 _adv_wrap 收集）
        self._adv_widgets: list[QWidget] = []
        self._adv_cards: list[CollapsibleCard] = []   # W193 简单模式整卡隐去
        lay = self._cat_lays[0]

        self.w_output = self._wrap_card(self._build_card_output(),
                                        "压缩输出", self._summary_output)
        lay.addWidget(self.w_output)
        self.card_dims = self._build_card_dims()
        self.w_dims = self._wrap_card(self.card_dims,
                                      "尺寸与画质", self._summary_dims)
        lay.addWidget(self.w_dims)
        self.w_quick = self._wrap_card(self._build_card_quick(),
                                       "快速预设", self._summary_quick)
        lay.addWidget(self.w_quick)
        self.w_platform = self._wrap_card(self._build_card_platform(),
                                          "平台预设", self._summary_platform)
        lay.addWidget(self.w_platform)
        self._adv_cards.append(self.w_platform)
        self.card_adv = self._build_card_adv()
        self.w_adv = CollapsibleCard(self.card_adv, "高级设置",
                                     self._summary_adv, expanded=False)
        self._cards.append(self.w_adv)
        lay.addWidget(self.w_adv)
        self._adv_cards.append(self.w_adv)
        # W215：校验卡（仅高级模式）——勾选后开始处理前先跑 A 档快检
        self.w_check = self._wrap_card(self._build_card_check(), "校验",
                                       self._summary_check)
        lay.addWidget(self.w_check)
        self._adv_cards.append(self.w_check)
        self.gbox_pdf = self._build_card_pdf()
        self.w_pdf = self._wrap_card(self.gbox_pdf,
                                     "PDF 页面设置", self._summary_pdf)
        lay.addWidget(self.w_pdf)
        # W103⑦：「输出与文件」卡删除——只建控件（挂载点改主窗口底部栏）；
        # 仍先于切图卡构建——切图卡构造时会刷摘要，_summary_outfiles
        # 要读 chk_same_dir/ed_outdir。
        self._build_dir_row()
        self.card_split = self._build_card_split()
        self.w_split = self._wrap_card(self.card_split,
                                       "长图分割", self._summary_split)
        lay.addWidget(self.w_split)
        self._adv_cards.append(self.w_split)

        # 摘要初值 + 出目录手输也刷新摘要
        self._refresh_card_summaries()
        self.ed_outdir.editingFinished.connect(self._refresh_card_summaries)

        # 全部卡片建完后再联动一次：初始即「简单模式」
        self._on_mode_changed()
        # 预设脏标记：等所有被管理的参数控件都建好后才能接信号
        self._connect_preset_dirty()
        # W29 批2：初始就把禁用态原因/标签刷一遍——不依赖用户先动某个开关，
        # 打开窗口每个灰着的控件旁边就已有「为什么」。
        # W2 ③：这是内部同步，不是用户改格式，别把默认标成「动过」。
        self._format_internal = True
        try:
            self._on_format_changed()
        finally:
            self._format_internal = False
        self._on_target_toggled()

    # ---------------- W29 批3：手风琴包装与一行摘要 ----------------

    def _wrap_card(self, box: QGroupBox, title: str, summary_fn) -> CollapsibleCard:
        card = CollapsibleCard(box, title, summary_fn, expanded=True)
        if not hasattr(self, "_cards"):
            self._cards: list[CollapsibleCard] = []
        self._cards.append(card)
        return card

    def _refresh_card_summaries(self):
        """所有已包装卡片刷新 header 上的「当前设置」一行摘要。"""
        for card in getattr(self, "_cards", []):
            card.refresh_summary()
        # W103⑦：原步骤②「输出位置」只读条（lbl_outbar）随输出卡删除，
        # 位置/说明改由底部栏常驻控件承担（见 _build_action_bar）。

    def _summary_check(self) -> str:
        """W215「校验」卡头摘要。"""
        chk = getattr(self, "chk_health", None)
        if chk is None:
            return "未启用"
        return ("已开启 · 最长边/比例/白底" if chk.isChecked() else "未启用")

    def _build_card_check(self) -> QGroupBox:
        """W215「校验」卡：主图体检开关（仅高级模式显示，简单模式整卡隐去）。"""
        card, lay = make_card("校验")
        self.chk_health = QCheckBox("主图体检：最长边 / 宽高比 / 纯白底")
        self.chk_health.setToolTip(
            "勾选后点「开始处理」前先对队列每张图跑 A 档快检（秒级）：\n"
            "· 最长边两档（默认 ≥1000 达标 / ≥1600 推荐，>10000 提醒；"
            "选了平台预设时按其最短边口径）\n"
            "· 宽高比（按所选预设比例，默认 1:1）\n"
            "· 纯白底（边缘采样带，r,g,b≥248 且通道差≤3；"
            "近白 ≥98% 通过 / 95-98% 提醒 / <95% 违规）\n"
            "结果进结果表「主图体检」列与导出清单 CSV；"
            "文字/水印检出是慢档，到结果页点「深度检查（含文字检出）」手动触发")
        self.chk_health.stateChanged.connect(
            lambda _s: self._refresh_card_summaries())
        lay.addWidget(self.chk_health)
        cap = QLabel(
            "体检只报告违规/提醒，不拦截处理；文字/水印检出在结果页"
            "「深度检查（含文字检出）」显式触发（慢档，点前确认预计耗时）")
        cap.setObjectName("capLabel")
        cap.setWordWrap(True)
        lay.addWidget(cap)
        return card

    def _summary_output(self) -> str:
        key = self.cmb_format.currentData()
        spec = core.FORMATS.get(key, {})
        name = str(spec.get("label", key)).split("（")[0]
        bits = [name]
        if self.chk_target_size.isChecked():
            bits.append(f"每张 ≤{self.spin_target_mb.value():g} MB")
        elif not spec.get("is_document"):
            bits.append(f"画质 {self.spin_quality.value()}")
        if self.chk_lossless.isChecked() and self.chk_lossless.isEnabled():
            bits.append("无损")
        return " · ".join(bits)

    def _summary_dims(self) -> str:
        """「尺寸与画质」卡头摘要：目标体积 + 分辨率口径（拆卡新增）。"""
        if self.chk_target_size.isChecked():
            vol = f"压到 {self.spin_target_mb.value():g} MB"
        else:
            vol = "不限体积"
        if self.chk_fix_size.isChecked():
            w = self.spin_width.value() or "自动"
            h = self.spin_height.value() or "自动"
            size = f"{w}×{h}"
        else:
            size = "原尺寸"
        return f"{vol} · {size}"

    def _summary_adv(self) -> str:
        """「高级设置」卡头摘要：策略与画质下限（拆卡新增）。"""
        _names = {"quality": "画质优先", "balanced": "平衡", "size": "尺寸优先"}
        return (f"{_names.get(self.cmb_strategy.currentData(), '平衡')}"
                f" · 下限 {self.spin_qfloor.value()}")

    def _summary_outfiles(self) -> str:
        """① 输出与文件卡的一行摘要（W80：原尺寸卡摘要已随卡删除）。"""
        if self.chk_same_dir.isChecked():
            return "输出到原目录 · 重名自动加序号"
        return self.ed_outdir.text().strip() or "输出到源目录（可选任意目录）"

    def _summary_pdf(self) -> str:
        page = self.cmb_pdf_page.currentText().split("（")[0].strip()
        mode = "适应页面（留白）" if self.cmb_pdf_mode.currentData() == "fit" \
            else "铺满（拉伸到满页）"
        return f"{page} · {mode}"

    def _summary_split(self) -> str:
        if not self.chk_split.isChecked():
            return "未启用"
        axis = self.cmb_split_axis.currentText().split("（")[0].strip()
        return f"{axis} · {self.spin_split_count.value()} 块"

    def _summary_quick(self) -> str:
        """W193「快速预设」卡头摘要：当前点亮的 chip 或默认提示。"""
        for key, name, _tip in PRESETS:
            btn = getattr(self, "preset_buttons", {}).get(key)
            if btn is not None and btn.isChecked():
                return f"已套用：{name}"
        return "点 chip 一键套用常用组合"

    def _build_mode_bar(self) -> QWidget:
        """简单 / 高级模式切换（顶栏分段统一-2026-12-21：升为统一分段控件）。

        结构照规格表⑥：槽底 QWidget#segTrack（@bg-sunken、圆角 9、内边距 3）+
        两段 QPushButton[seg]（高 28 / padding 0 14 / 13px 未选 500 @fg-muted、
        选中实心 @brand 白字 600）。实现口径（Chief ⑤）：QPushButton
        setCheckable + QButtonGroup 互斥、选中走 :checked 伪态、不加
        transition（#W143 瞬切）。
        cmb_mode 保留为**隐藏的真相源**：_simple_mode/currentData 与
        _w2_check（g5）的 cmb_mode.setCurrentIndex(0/1) 直调全走它。信号
        单向无回环：段按钮 clicked → cmb_mode.setCurrentIndex；
        cmb_mode.currentIndexChanged → 段按钮 setChecked。
        """
        bar = QWidget()
        row = QHBoxLayout(bar)
        row.setContentsMargins(6, 0, 8, 0)
        row.setSpacing(8)
        # 真相源（隐藏）：保留 QComboBox API 供既有逻辑与门禁直调。
        # parent 挂到 bar：不进布局（隐藏不占位），但留在窗口控件树里——
        # 无父孤儿会被 findChildren/几何量测整棵漏掉（geomdiff 仅before 项）。
        self.cmb_mode = QComboBox(bar)
        self.cmb_mode.addItem("简单模式", True)
        self.cmb_mode.addItem("高级模式", False)
        self.cmb_mode.setToolTip(
            "简单模式：五项常用「平台预设 / 目标大小 / 目标格式 / 画质 / 开始处理」，"
            "最高画质、无损与输出位置（底部栏）也常驻；高级模式：展开全部（切换不清空已填参数）")
        self.cmb_mode.hide()
        # 分段控件：槽底 + 两段（组内段间无缝，选中块贴合槽底）
        self.seg_track = QWidget()
        self.seg_track.setObjectName("segTrack")
        seg_lay = QHBoxLayout(self.seg_track)
        seg_lay.setContentsMargins(3, 3, 3, 3)
        seg_lay.setSpacing(0)
        self.seg_group = QButtonGroup(self.seg_track)
        self.seg_group.setExclusive(True)
        self.seg_mode: list[QPushButton] = []
        for _i, _label in enumerate(("简单", "高级")):
            _b = QPushButton(_label)
            _b.setProperty("seg", "true")
            _b.setCheckable(True)
            _b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.seg_group.addButton(_b, _i)
            seg_lay.addWidget(_b)
            self.seg_mode.append(_b)
            _b.clicked.connect(
                lambda _checked=False, _idx=_i: self.cmb_mode.setCurrentIndex(_idx))
        self.seg_mode[0].setChecked(True)   # 默认简单模式
        self.cmb_mode.currentIndexChanged.connect(
            lambda _i: self.seg_mode[_i].setChecked(True))
        self.lbl_mode_hint = QLabel(
            "简单模式保留五项常用（含画质与目标大小），最高画质 / 无损与"
            "输出位置（底部栏）常驻；切「高级模式」全部展开")
        self.lbl_mode_hint.setObjectName("capLabel")
        self.lbl_mode_hint.setWordWrap(True)
        row.addWidget(self.seg_track)
        row.addWidget(self.lbl_mode_hint, 1)
        # 卡片尚未创建，这里只接信号；真正联动在 _build_right_pane 末尾做一次
        self.cmb_mode.currentIndexChanged.connect(self._on_mode_changed)
        return bar

    def _simple_mode(self) -> bool:
        return bool(self.cmb_mode.currentData())

    def _update_adv_empty(self) -> None:
        """W113①：②页两条件卡全隐时显示空态引导（简单模式且格式非 PDF）。

        判据与显隐逻辑同源（w_split=非简单模式、w_pdf=格式 PDF），
        不用 isVisible()——父页不在当前类目时它恒为 False。
        """
        if getattr(self, "_adv_empty", None) is None:
            return
        simple = self._simple_mode()
        is_pdf = self.cmb_format.currentData() == "pdf"
        self._adv_empty.setVisible(bool(simple and not is_pdf))

    def _on_mode_changed(self):
        simple = self._simple_mode()
        for w in getattr(self, "_adv_widgets", []):
            w.setVisible(not simple)
        # W193：平台预设 / 高级设置 / 长图分割 三张整卡只在高级模式显示
        for card in getattr(self, "_adv_cards", []):
            card.setVisible(not simple)
        # W103⑦：输出位置控件搬主窗口底部栏后两模式常驻；简单模式
        # ed_outdir 可编辑（D9「简单模式只读输出目录」口径作废）——
        # 启用/禁用仍只由「输出到原目录」勾选走 _gate，不随模式变。
        # W45 批4（Chief C 档）：D9 写明简单模式该可见的行/卡，循环后常驻亮出——
        # 格式行、画质行、无损行三行整行可见（行内 EXIF 已在 _adv_widgets，
        # 上面循环已按 simple 隐去）。W80：「尺寸与裁剪」卡已删。
        for _box_name in ("_fmt_box", "_q_box", "_sw_box"):
            _box = getattr(self, _box_name, None)
            if _box is not None:
                _box.setVisible(True)
        if getattr(self, "gbox_pdf", None) is not None:
            self._update_pdf_state()
        if getattr(self, "card_split", None) is not None:
            self.card_split.setVisible(not simple)
        if getattr(self, "lbl_mode_hint", None) is not None:
            self.lbl_mode_hint.setText(
                "简单模式只留常用项：快速预设、格式、画质、目标大小；"
                "平台预设 / 高级设置 / 长图分割在「高级」里"
                if simple else "已展开全部参数（会记住你的选择）；不覆盖原图仍按默认生效")
        # W29 批3（线框要点1）：切图卡简单模式整卡隐去（W80：原「裁剪与变换」
        # 折叠联动与「尺寸与裁剪」常驻均已随分类删除）。
        if getattr(self, "w_split", None) is not None:
            self.w_split.setVisible(not simple)
        # 接线清单 §1.2 手风琴：高级设置折叠卡随模式开合——模式提示承诺
        # 「切高级模式全部展开」，折叠体不能还关着；切回简单收起（体内
        # 只剩 _adv_wrap 的策略行，简单模式本就整块隐）。
        if getattr(self, "w_adv", None) is not None:
            self.w_adv._apply(not simple)
        self._update_adv_empty()          # W113①：两卡全隐时补空态引导
        self._refresh_card_summaries()

    # ---------------- 一键预设 ----------------

    def _apply_preset(self, key: str):
        """把「格式 / 质量 / 体积」一次性配好，避免新手在四个控件间来回试。"""
        p = dict(PRESET_PARAMS.get(key, {}))
        if not p:
            return
        # 应用过程中的信号不能当成「用户手动改了」——否则刚点的高亮立刻熄灭
        # （_on_target_toggled 还会替用户关无损，那也是信号）。整段都在护栏里做。
        self._applying_preset = True
        try:
            self._apply_preset_params(p)
            # 选中态：走统一独占入口（熄其余 + 点亮目标），见 _set_active_preset
            self._set_active_preset(key)
            self._on_target_toggled()
            self._update_target_hint()
            self._update_strategy_hint()
            self._update_quality_label()
            # 预设会改动一串开关，给一句人话回执，避免「点了没反应」
            if getattr(self, "lbl_target_hint", None) is not None:
                self.lbl_target_hint.setText(
                    f"已套用预设「{PRESET_NAMES.get(key, key)}」· "
                    + (self.lbl_target_hint.text() or ""))
        finally:
            self._applying_preset = False

    def _apply_preset_params(self, p: dict):
        fmt = p.get("format")
        if fmt:
            i = self.cmb_format.findData(fmt)
            if i >= 0 and self.cmb_format.itemData(
                    i, Qt.ItemDataRole.UserRole) is not False:
                self.cmb_format.setCurrentIndex(i)
        if "target_on" in p:
            self.chk_target_size.setChecked(bool(p["target_on"]))
        if "target_mb" in p:
            self.spin_target_mb.setValue(float(p["target_mb"]))
        if "quality" in p:
            self.spin_quality.setValue(int(p["quality"]))
        if "max_quality" in p:
            self.chk_max_quality.setChecked(bool(p["max_quality"]))
        if "fix_size" in p:
            self.chk_fix_size.setChecked(bool(p["fix_size"]))
        if "strategy" in p:
            i = self.cmb_strategy.findData(p["strategy"])
            if i >= 0:
                self.cmb_strategy.setCurrentIndex(i)
        if "qfloor" in p:
            self.spin_qfloor.setValue(int(p["qfloor"]))
        if "lossless" in p:
            self.chk_lossless.setChecked(bool(p["lossless"]))
        if "metadata" in p:
            self.chk_metadata.setChecked(bool(p["metadata"]))

    def _connect_preset_dirty(self):
        """任一被预设管理的参数被手动改动 → 预设高亮熄灭（诚实脏标记）。"""
        for sig in (self.cmb_format.currentIndexChanged,
                    self.chk_target_size.toggled,
                    self.spin_target_mb.valueChanged,
                    self.spin_quality.valueChanged,
                    self.chk_max_quality.toggled,
                    self.chk_fix_size.toggled,
                    self.cmb_strategy.currentIndexChanged,
                    self.spin_qfloor.valueChanged,
                    self.chk_lossless.toggled,
                    self.chk_metadata.toggled):
            sig.connect(self._mark_preset_dirty)

    def _set_active_preset(self, key: str):
        """程序点亮预设的**唯一入口**：熄掉其余全部 + 点亮目标。

        批2 返工 ⑤b：预设选中态是显式独占（不能用 setAutoExclusive，
        见 _build_card_output 处注释），所以程序侧点亮**必须走这里**——
        直接对 preset_buttons 调 setChecked 是约定外写法，会在程序
        setChecked(True) 时出现多灯同亮且不自愈。批 4 重写与 D6 电商
        预设的联动选中一律经此入口，不再直接 setChecked。
        """
        for k, b in self.preset_buttons.items():
            b.setChecked(k == key)
        # W193：快速预设卡头摘要跟着点亮状态刷新
        if getattr(self, "w_quick", None) is not None:
            self.w_quick.refresh_summary()

    def _mark_preset_dirty(self, *args):
        if getattr(self, "_applying_preset", False):
            return
        # 批2 返工 ⑤b：**熄灭所有亮着的**，不是只熄第一盏——
        # 多亮状态（程序 setChecked 越过入口时可能出现）必须能自愈，
        # 否则脏标记停在坏状态、要用户再点一次才恢复。
        lit = False
        for b in self.preset_buttons.values():
            if b.isChecked():
                b.setChecked(False)
                lit = True
        # 批2 返工 ⑤a：灯灭的同时撤掉「已套用预设…」回执——回执留着而灯
        # 灭了，两句话自相矛盾（手动改动才是现在的事实）。
        if lit and getattr(self, "lbl_target_hint", None) is not None:
            self._update_target_hint()
        # W193：熄灭 chip 后卡头摘要回到「默认提示」
        if getattr(self, "w_quick", None) is not None:
            self.w_quick.refresh_summary()

    # ---------------- W123-①：记住上次设置 + 「我的」命名预设 ----------------
    #
    # 借鉴 Caesium（1.3.3 交互方案 ①）：顶栏「⚙」齿轮 = 设置入口，菜单里只有
    # 「☑ 记住上次设置」和「恢复默认设置」——不做重型设置面板，也不偷偷记。
    # 借鉴 File Converter 的命名预设：存「整套参数」、选中即用；但平台内置
    # 规则不可删（电商规格是合规规则），用户自存的才可改可删。
    _MY_PRESETS_KEY = "my_presets"      # 与平台卡的 custom_presets 分开

    def _my_presets(self) -> dict:
        """读「我的预设」：{名称: 参数快照}。"""
        import json
        try:
            raw = self.settings.value(self._MY_PRESETS_KEY, "")
            data = json.loads(raw) if raw else {}
        except Exception:
            data = {}
        return data if isinstance(data, dict) else {}

    def _write_my_presets(self, data: dict):
        import json
        try:
            self.settings.setValue(self._MY_PRESETS_KEY,
                                   json.dumps(data, ensure_ascii=False))
        except Exception:
            pass

    def _current_params(self) -> dict:
        """当前整套处理参数快照（「我的预设」存的就是它）。"""
        idx = self.cmb_format.currentIndex()
        fmt = (self.cmb_format.itemData(idx, Qt.ItemDataRole.UserRole)
               if idx >= 0 else "")
        if fmt is False:
            fmt = ""
        si = self.cmb_strategy.currentIndex()
        strategy = self.cmb_strategy.itemData(si) if si >= 0 else ""
        return {
            "format": fmt or "",
            "target_on": bool(self.chk_target_size.isChecked()),
            "target_mb": float(self.spin_target_mb.value()),
            "quality": int(self.spin_quality.value()),
            "max_quality": bool(self.chk_max_quality.isChecked()),
            "fix_size": bool(self.chk_fix_size.isChecked()),
            "fix_width": int(self.spin_width.value()),
            "fix_height": int(self.spin_height.value()),
            "fix_lock_ratio": bool(self.chk_lock_ratio.isChecked()),
            "strategy": strategy or "",
            "qfloor": int(self.spin_qfloor.value()),
            "lossless": bool(self.chk_lossless.isChecked()),
            "metadata": bool(self.chk_metadata.isChecked()),
            "same_dir": bool(self.chk_same_dir.isChecked()),
            "outdir": self.ed_outdir.text(),
            "pdf_page": self.cmb_pdf_page.currentData() or "",
            "pdf_mode": self.cmb_pdf_mode.currentData() or "",
        }

    def _apply_my_params(self, p: dict):
        """把「我的预设」的整套参数套回界面（联动全部重算）。"""
        self._applying_preset = True
        try:
            self._apply_preset_params(p)
            if "fix_width" in p:
                self.spin_width.setValue(int(p["fix_width"]))
            if "fix_height" in p:
                self.spin_height.setValue(int(p["fix_height"]))
            if "fix_lock_ratio" in p:
                self.chk_lock_ratio.setChecked(bool(p["fix_lock_ratio"]))
            if "same_dir" in p:
                self.chk_same_dir.setChecked(bool(p["same_dir"]))
            if "outdir" in p:
                self.ed_outdir.setText(str(p["outdir"] or ""))
            if "pdf_page" in p:
                i = self.cmb_pdf_page.findData(p["pdf_page"])
                if i >= 0:
                    self.cmb_pdf_page.setCurrentIndex(i)
            if "pdf_mode" in p:
                i = self.cmb_pdf_mode.findData(p["pdf_mode"])
                if i >= 0:
                    self.cmb_pdf_mode.setCurrentIndex(i)
            self._on_target_toggled()
            self._update_pdf_state()
            self._update_target_hint()
            self._update_strategy_hint()
            self._update_quality_label()
            self._refresh_card_summaries()
        finally:
            self._applying_preset = False
        # 自定义预设不占内置预设的灯：全灭（走统一独占入口）
        self._set_active_preset("")

    def _apply_my_preset(self, name: str):
        data = self._my_presets()
        p = data.get(name)
        if not isinstance(p, dict):
            return
        self._apply_my_params(p)
        if getattr(self, "lbl_target_hint", None) is not None:
            self.lbl_target_hint.setText(f"已套用预设「{name}」")

    def _rebuild_my_presets_menu(self):
        """重建「我的 ▾」菜单：每个预设一个子菜单（套用/重命名/覆盖/删除）。"""
        self._my_presets_menu.clear()
        data = self._my_presets()
        if not data:
            act = self._my_presets_menu.addAction("（还没有保存的预设）")
            act.setEnabled(False)
            self.btn_my_presets.setToolTip("点右边的「+」把当前设置存成预设")
            return
        for name in list(data.keys()):
            act = self._my_presets_menu.addAction(name)
            sub = QMenu(name, self._my_presets_menu)
            a = sub.addAction("套用")
            a.triggered.connect(lambda _c=False, n=name: self._apply_my_preset(n))
            a = sub.addAction("重命名…")
            a.triggered.connect(lambda _c=False, n=name: self._rename_my_preset(n))
            a = sub.addAction("覆盖为当前设置")
            a.triggered.connect(
                lambda _c=False, n=name: self._overwrite_my_preset(n))
            a = sub.addAction("删除…")
            a.triggered.connect(lambda _c=False, n=name: self._delete_my_preset(n))
            act.setMenu(sub)
        self.btn_my_presets.setToolTip(f"已保存 {len(data)} 个预设")

    def _save_my_preset(self):
        """「+ 保存当前为预设」：把当前整套参数存成命名预设。"""
        name, ok = QInputDialog.getText(
            self, "保存为预设", "预设名称（≤20 字）：")
        if not ok:
            return
        name = (name or "").strip()
        if not name:
            QMessageBox.warning(self, "名称不能为空", "给这个预设起个名字吧。")
            return
        if len(name) > 20:
            QMessageBox.warning(self, "名称太长", "预设名称不能超过 20 字。")
            return
        data = self._my_presets()
        if name in data:
            ret = QMessageBox.question(
                self, "同名预设", f"「{name}」已经存在，要用当前设置覆盖它吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if ret != QMessageBox.StandardButton.Yes:
                return
        data[name] = self._current_params()
        self._write_my_presets(data)
        self._rebuild_my_presets_menu()
        if getattr(self, "lbl_target_hint", None) is not None:
            self.lbl_target_hint.setText(f"已保存预设「{name}」")

    def _rename_my_preset(self, name: str):
        data = self._my_presets()
        if name not in data:
            return
        new, ok = QInputDialog.getText(
            self, "重命名预设", "新名称（≤20 字）：", text=name)
        if not ok:
            return
        new = (new or "").strip()
        if not new:
            QMessageBox.warning(self, "名称不能为空", "新名字不能是空的。")
            return
        if len(new) > 20:
            QMessageBox.warning(self, "名称太长", "预设名称不能超过 20 字。")
            return
        if new != name and new in data:
            QMessageBox.warning(self, "同名预设", f"「{new}」已经存在。")
            return
        data[new] = data.pop(name)
        self._write_my_presets(data)
        self._rebuild_my_presets_menu()

    def _overwrite_my_preset(self, name: str):
        data = self._my_presets()
        if name not in data:
            return
        data[name] = self._current_params()
        self._write_my_presets(data)
        self._rebuild_my_presets_menu()
        if getattr(self, "lbl_target_hint", None) is not None:
            self.lbl_target_hint.setText(f"已用当前设置覆盖预设「{name}」")

    def _delete_my_preset(self, name: str):
        data = self._my_presets()
        if name not in data:
            return
        ret = QMessageBox.question(
            self, "删除预设", f"删除预设「{name}」？此操作不可撤销。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if ret != QMessageBox.StandardButton.Yes:
            return
        data.pop(name, None)
        self._write_my_presets(data)
        self._rebuild_my_presets_menu()

    def _show_about(self):
        """W148：关于页（品牌单一来源 brand.about_dialog，亮暗皆可）。"""
        from brand import about_dialog
        about_dialog(self).exec()

    def _on_remember_toggled(self, checked: bool):
        """齿轮菜单：☑ 记住上次设置（默认开；关掉则下次启动用默认值）。"""
        self._remember_last = bool(checked)
        self._save_settings()

    def _apply_defaults_to_ui(self):
        """界面回默认（与代码里的初始值一致）。"""
        self._applying_preset = True
        try:
            i = self.cmb_format.findData("jpeg")
            if i >= 0:
                self._format_internal = True
                try:
                    self.cmb_format.setCurrentIndex(i)
                finally:
                    self._format_internal = False
            self._format_touched = False
            self.chk_target_size.setChecked(False)
            self.spin_target_mb.setValue(1.0)
            self.spin_quality.setValue(92)
            self.chk_max_quality.setChecked(False)
            self.chk_fix_size.setChecked(False)
            self.spin_width.setValue(0)
            self.spin_height.setValue(0)
            self.chk_lock_ratio.setChecked(True)
            self.chk_lossless.setChecked(False)
            self.chk_metadata.setChecked(False)
            si = self.cmb_strategy.findData("balanced")
            if si >= 0:
                self.cmb_strategy.setCurrentIndex(si)
            self.spin_qfloor.setValue(70)
            self.chk_same_dir.setChecked(True)
            self.ed_outdir.setText("")
            pi = self.cmb_pdf_page.findData("auto")
            if pi >= 0:
                self.cmb_pdf_page.setCurrentIndex(pi)
            mi = self.cmb_pdf_mode.findData("fit")
            if mi >= 0:
                self.cmb_pdf_mode.setCurrentIndex(mi)
            self._on_target_toggled()
            self._update_pdf_state()
            self._update_target_hint()
            self._update_strategy_hint()
            self._update_quality_label()
            self._refresh_card_summaries()
        finally:
            self._applying_preset = False
        self._set_active_preset("")

    def _reset_to_defaults(self):
        """齿轮菜单：[恢复默认设置]——界面回默认 + 清掉已记住的上次设置。"""
        ret = QMessageBox.question(
            self, "恢复默认设置",
            "把当前界面恢复成默认设置，并清掉已记住的「上次设置」？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if ret != QMessageBox.StandardButton.Yes:
            return
        for key in ("target", "format_touched", "quality", "metadata",
                    "same_dir", "outdir", "target_size_on", "target_mb",
                    "fix_size_on", "fix_width", "fix_height", "fix_lock_ratio",
                    "strategy", "qfloor", "max_quality", "pdf_page", "pdf_mode",
                    "ui_mode", "wizard_page"):
            self.settings.remove(key)
        self._apply_defaults_to_ui()
        self._save_settings()

    def _adv_wrap(self, layout) -> QWidget:
        """把控件行包进容器，供「简单模式」整块隐藏（控件仍在，只是收起）。"""
        box = QWidget()
        box.setLayout(layout)
        self._adv_widgets.append(box)
        return box

    def _build_card_output(self) -> QGroupBox:
        """hero 卡「压缩输出」（接线清单 §1.2 组1 · mock 1:1，用户 18:26 两次点名）。

        原「压缩目标」一堵大卡拆三卡的第一张：本卡留 一键预设 / 目标格式 /
        质量滑杆 / 最高画质 / 无损+EXIF；目标体积与尺寸区拆去
        _build_card_dims、策略与画质下限拆去 _build_card_adv——
        控件、信号、_adv_widgets 显隐逻辑逐字不变，只挪挂载点。
        """
        card, lay = make_card("压缩输出")
        # W105⑧c：一屏的 hero 卡（theme.qss 的 [hero="true"] 发丝线 + md 阴影档）
        card.setProperty("hero", True)
        _card_shadow(card)
        # mock chead chint（接线清单 §1.2 + §1.5⑤ 说明 fs-12/fg-2 = #summary）
        _chint = QLabel("决定成品格式与画质")
        _chint.setObjectName("summary")
        lay.addWidget(_chint)

        # ---- 一键预设已迁到独立「快速预设」卡（W193 批量页高级感） ----

        fmt_row = QHBoxLayout()
        fmt_row.setSpacing(8)
        # 隐藏真相源：cmb_format 保留 QComboBox API（预设 / 平台 / 门禁 / 测试直调）
        self.cmb_format = QComboBox(card)
        # W2 ③：默认目标格式＝JPEG（FORMATS 首项是 PNG，需显式选中 JPEG）。
        # 用户没动过格式时，每张图按「带透明通道→PNG，其余→JPEG」各自判断；
        # 一旦动过（手选/预设/平台），以下拉框为准，不再逐张判断。
        self._format_touched = False
        for key, spec in core.FORMATS.items():
            text = core.format_label(key)
            if not self.cap.formats.get(key, False):
                self.cmb_format.addItem(f"{text}（不可用）", key)
                self.cmb_format.setItemData(self.cmb_format.count() - 1, False,
                                           Qt.ItemDataRole.UserRole)
                continue
            self.cmb_format.addItem(text, key)
        _def_fmt = self.cmb_format.findData("jpeg")
        if _def_fmt >= 0:
            self.cmb_format.setCurrentIndex(_def_fmt)   # 连信号前设置，不算「动过」
        self.cmb_format.currentIndexChanged.connect(self._on_format_changed)
        self.cmb_format.setToolTip("括号内为该格式的类型说明")
        self.cmb_format.setMinimumContentsLength(18)
        self.cmb_format.hide()
        # W193 格式分段（mock 组1）：PNG 无损 / JPEG / WebP 三段 +「更多 ▾」
        self.fmt_seg_track = QWidget()
        self.fmt_seg_track.setObjectName("segTrack")
        self.fmt_seg_track.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground, True)
        _fs_lay = QHBoxLayout(self.fmt_seg_track)
        _fs_lay.setContentsMargins(3, 3, 3, 3)
        _fs_lay.setSpacing(0)
        self.fmt_seg_group = QButtonGroup(self.fmt_seg_track)
        self.fmt_seg_group.setExclusive(True)
        self.fmt_seg_buttons: dict[str, QPushButton] = {}
        for _key, _label in (("png", "PNG 无损"), ("jpeg", "JPEG"),
                             ("webp", "WebP")):
            _b = QPushButton(_label)
            _b.setProperty("seg", "true")
            _b.setCheckable(True)
            _b.setCursor(Qt.CursorShape.PointingHandCursor)
            _b.clicked.connect(
                lambda _c=False, k=_key: self._on_fmt_seg_clicked(k))
            self.fmt_seg_group.addButton(_b)
            _fs_lay.addWidget(_b, 1)
            self.fmt_seg_buttons[_key] = _b
        fmt_row.addWidget(QLabel("格式"))
        fmt_row.addWidget(self.fmt_seg_track, 1)
        self.btn_fmt_more = QToolButton()
        self.btn_fmt_more.setObjectName("fmtMore")
        self.btn_fmt_more.setText("更多 ▾")
        self.btn_fmt_more.setPopupMode(
            QToolButton.ToolButtonPopupMode.InstantPopup)
        self._fmt_more_menu = QMenu(self)
        self.btn_fmt_more.setMenu(self._fmt_more_menu)
        self._rebuild_fmt_more_menu()
        fmt_row.addWidget(self.btn_fmt_more)
        # W45 批4（Chief C 档）：D9 定格式行简单模式常驻——盒子存名，
        # 由 _on_mode_changed 亮出，不随 _adv_widgets 整行隐去。
        self._fmt_box = self._adv_wrap(fmt_row)
        lay.addWidget(self._fmt_box)

        # 质量滑杆
        q_row = QHBoxLayout()
        q_row.setSpacing(8)
        self.sld_quality = QSlider(Qt.Orientation.Horizontal)
        self.sld_quality.setRange(1, 100)
        self.sld_quality.setValue(92)
        self.sld_quality.setEnabled(False)
        self.sld_quality.valueChanged.connect(self._on_quality_changed)
        self.spin_quality = QSpinBox()
        self.spin_quality.setRange(1, 100)
        self.spin_quality.setValue(92)
        self.spin_quality.setEnabled(False)
        self.spin_quality.setFixedWidth(62)
        _tnum(self.spin_quality)          # W112 §6：数值等宽
        self.spin_quality.valueChanged.connect(self.sld_quality.setValue)
        self.sld_quality.valueChanged.connect(self.spin_quality.setValue)
        self.lbl_quality = QLabel("质量 92（高质量）")
        self.lbl_quality.setObjectName("capLabel")
        _tnum(self.lbl_quality)           # W112 §6：「质量 92」里的数值等宽
        # 这里曾是 q_row.addWidget(QLabel("质量"))：静态题头占了位，状态标签
        # lbl_quality 从未被 addWidget，成了**无父孤儿**（parentWidget()=None，
        # 从不进布局、永不显示）——画质状态一直不可见（W32 批2 · Chief ①）。
        # 题头与状态合一：_update_quality_label 每句都以「质量」开头，兼作行首题头。
        q_row.addWidget(self.lbl_quality)
        q_row.addWidget(self.sld_quality, 1)
        q_row.addWidget(self.spin_quality)
        # W45 批4（Chief C 档）：D9 定画质行简单模式常驻（A 组第4项）。
        self._q_box = self._adv_wrap(q_row)
        lay.addWidget(self._q_box)

        # 「不降画质」：简单模式三件套之一，常驻可见
        # （拆卡后归 hero「压缩输出」的画质组，与质量滑杆同卡）
        mq_row = QHBoxLayout()
        mq_row.setSpacing(6)
        # 最高画质（W9 规则 3）：短文案上勾选框，长说明进 tooltip。
        # 「只缩像素」只在**未指定尺寸**时成立；显式指定宽高后不再缩小。
        self.chk_max_quality = QCheckBox("最高画质（不降画质）")
        self.chk_max_quality.setToolTip(
            "画质锁在最高档；未指定尺寸时自动缩小像素达标，指定尺寸后不再缩小")
        self.chk_max_quality.setEnabled(False)
        self.chk_max_quality.stateChanged.connect(self._update_strategy_hint)
        mq_row.addWidget(self.chk_max_quality)
        mq_row.addStretch(1)
        lay.addLayout(mq_row)

        # 附加开关
        sw_row = QHBoxLayout()
        sw_row.setSpacing(14)
        self.chk_lossless = QCheckBox("无损模式")
        self.chk_lossless.setEnabled(False)
        self.chk_lossless.stateChanged.connect(self._on_lossless_changed)
        self.chk_metadata = QCheckBox("保留 EXIF")
        sw_row.addWidget(self.chk_lossless)
        sw_row.addWidget(self.chk_metadata)
        sw_row.addStretch(1)
        # W45 批4：无损行简单模式常驻（三勾选框之一）；行内「保留 EXIF」
        # 按 D9 仍归高级——逐控件挂进 _adv_widgets，随 _on_mode_changed 切。
        self._sw_box = self._adv_wrap(sw_row)
        lay.addWidget(self._sw_box)
        self._adv_widgets.append(self.chk_metadata)
        return card

    def _rebuild_fmt_more_menu(self):
        """W193「更多 ▾」格式菜单：三大常用之外的格式（avi...）。"""
        menu = getattr(self, "_fmt_more_menu", None)
        if menu is None:
            return
        menu.clear()
        for i in range(self.cmb_format.count()):
            key = self.cmb_format.itemData(i)
            if key in ("png", "jpeg", "webp"):
                continue
            act = menu.addAction(self.cmb_format.itemText(i))
            ok = self.cmb_format.itemData(i, Qt.ItemDataRole.UserRole) is not False
            act.setEnabled(ok)
            act.triggered.connect(
                lambda _c=False, idx=i: self.cmb_format.setCurrentIndex(idx))

    def _on_fmt_seg_clicked(self, key: str) -> None:
        """W193 格式分段点击 → 写回隐藏真相源 cmb_format。"""
        i = self.cmb_format.findData(key)
        if i >= 0 and self.cmb_format.itemData(
                i, Qt.ItemDataRole.UserRole) is not False:
            self.cmb_format.setCurrentIndex(i)
        self._sync_format_segments()

    def _sync_format_segments(self):
        """W193 格式分段同步：三大常用高亮；其它格式则在「更多」上显示当前值。"""
        key = self.cmb_format.currentData()
        for k, b in getattr(self, "fmt_seg_buttons", {}).items():
            if b.isChecked() != (k == key):
                b.setChecked(k == key)
        btn = getattr(self, "btn_fmt_more", None)
        if btn is not None:
            if key in ("png", "jpeg", "webp"):
                btn.setText("更多 ▾")
            else:
                label = core.format_label(key).split("（")[0].strip() if key else ""
                btn.setText(f"{label} ▾")

    def _build_card_quick(self) -> QGroupBox:
        """W193 快速预设卡（mock 组4）：四个可选 chip（图标+名称+说明，
        选中 = 品牌环）+「我的 ▾」/ 保存当前为预设。点 chip 走同一套
        _apply_preset；预设高亮仍由 _set_active_preset 独占入口管理。"""
        card, lay = make_card("快速预设")

        # 卡头右侧放「我的 ▾」+「+」，不占芯片一行
        my_row = QHBoxLayout()
        my_row.setSpacing(6)
        my_row.addStretch(1)
        self._my_presets_menu = QMenu(self)
        self.btn_my_presets = QToolButton()
        self.btn_my_presets.setObjectName("myPresetChip")
        self.btn_my_presets.setText("我的 ▾")
        self.btn_my_presets.setPopupMode(
            QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_my_presets.setMenu(self._my_presets_menu)
        my_row.addWidget(self.btn_my_presets)
        self.btn_save_my_preset = QToolButton()
        self.btn_save_my_preset.setObjectName("saveMyPresetBtn")
        self.btn_save_my_preset.setProperty("toolbtn", "true")
        self.btn_save_my_preset.setIcon(self._make_icon("plus", 16))
        self.btn_save_my_preset.setToolTip("把当前整套设置存成命名预设")
        self.btn_save_my_preset.clicked.connect(self._save_my_preset)
        my_row.addWidget(self.btn_save_my_preset)
        lay.addLayout(my_row)
        self._rebuild_my_presets_menu()

        chips = QHBoxLayout()
        chips.setSpacing(8)
        self.preset_buttons: dict[str, QPushButton] = {}
        _icons = {"wechat": "send", "web": "globe",
                  "print": "printer", "maxq": "star"}
        for key, label, tip in PRESETS:
            btn = QPushButton()
            btn.setProperty("chip", "preset")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(tip)
            btn.setFixedHeight(62)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding,
                              QSizePolicy.Policy.Fixed)
            v = QVBoxLayout(btn)
            v.setContentsMargins(10, 8, 10, 8)
            v.setSpacing(2)
            top = QHBoxLayout()
            top.setContentsMargins(0, 0, 0, 0)
            top.setSpacing(6)
            top.addWidget(VectorIcon(_icons.get(key, "star"), 14,
                                     _token_color("fg-2")),
                          0, Qt.AlignmentFlag.AlignVCenter)
            t = QLabel(label)
            t.setObjectName("chipTitle")
            top.addWidget(t)
            top.addStretch(1)
            v.addLayout(top)
            d = QLabel(_preset_tile_summary(key))
            d.setObjectName("chipDesc")
            d.setWordWrap(True)
            v.addWidget(d)
            btn.clicked.connect(lambda _=False, k=key: self._apply_preset(k))
            chips.addWidget(btn, 1)
            self.preset_buttons[key] = btn
        lay.addLayout(chips)
        return card

    def _build_card_dims(self) -> QGroupBox:
        """次级卡「尺寸与画质」（接线清单 §1.2 组2 · mock chint「可选 · 不改则按原尺寸」）。

        从原「压缩目标」卡拆出：目标体积 + 格式门控常驻（简单模式五项
        常用含「目标大小」，D9 用户拍板）；指定分辨率与源图/输出尺寸提示
        仍走 _adv_wrap 随高级模式显隐，逻辑与拆卡前逐字一致。
        """
        card, lay = make_card("尺寸与画质")
        _chint = QLabel("可选 · 不改则按原尺寸")
        _chint.setObjectName("summary")   # §1.5⑤ 说明 fs-12/fg-2
        lay.addWidget(_chint)

        # ---- 目标体积 ----
        size_row = QHBoxLayout()
        size_row.setSpacing(8)
        self.chk_target_size = QCheckBox("压到指定大小")
        self.chk_target_size.setToolTip(
            "自动调整质量与尺寸，把每张图压到指定体积以内")
        self.spin_target_mb = QDoubleSpinBox()
        self.spin_target_mb.setRange(0.01, 2048.0)
        self.spin_target_mb.setDecimals(2)
        self.spin_target_mb.setValue(1.0)
        self.spin_target_mb.setSuffix(" MB")
        self.spin_target_mb.setEnabled(False)
        self.spin_target_mb.setFixedWidth(92)
        _tnum(self.spin_target_mb)        # W112 §6：体积数值等宽
        self.chk_target_size.stateChanged.connect(self._on_target_toggled)
        self.spin_target_mb.setEnabled(self.chk_target_size.isChecked())
        self.lbl_target_hint = QLabel("")
        self.lbl_target_hint.setObjectName("capLabel")
        # 提示文案最长约 45 字，窄面板下必须换行而不是被裁掉（P1-6）
        self.lbl_target_hint.setWordWrap(True)
        self.lbl_target_hint.setMinimumWidth(0)
        size_row.addWidget(self.chk_target_size)
        size_row.addWidget(self.spin_target_mb)
        size_row.addWidget(self.lbl_target_hint, 1)
        lay.addLayout(size_row)

        # ---- 格式能不能压到目标体积：不能就当场说明 + 一键换格式 ----
        # （P0 修复前用户在这里只看到 6 个任务全失败却不知道为什么）
        fix_row = QHBoxLayout()
        fix_row.setSpacing(8)
        self.lbl_fmt_gate = QLabel("")
        self.lbl_fmt_gate.setObjectName("capLabel")
        self.lbl_fmt_gate.setWordWrap(True)
        self.lbl_fmt_gate.setMinimumWidth(0)
        self.btn_switch_fmt = QPushButton("改用 WebP（推荐）")
        self.btn_switch_fmt.setVisible(False)
        self.btn_switch_fmt.clicked.connect(self._switch_to_supported_format)
        fix_row.addWidget(self.lbl_fmt_gate, 1)
        fix_row.addWidget(self.btn_switch_fmt)
        lay.addLayout(fix_row)

        # 指定输出分辨率（高级）
        dim_row = QHBoxLayout()
        dim_row.setSpacing(6)
        self.chk_fix_size = QCheckBox("指定输出分辨率")
        self.chk_fix_size.setToolTip(
            "指定输出像素尺寸：开不开「压到指定大小」都生效，一旦指定就锁死不缩；\n"
            "比原图大时结果里会提示 ⚠ 放大输出（不会静默放大）；\n"
            "与目标体积同时启用且装不下时，先压画质到下限，仍装不下标 ✗ 超标"
            "（不缩小指定尺寸）")
        self.spin_width = QSpinBox()
        self.spin_width.setRange(0, 100000)
        self.spin_width.setSpecialValueText("自动")
        self.spin_width.setValue(0)
        self.spin_width.setEnabled(False)
        self.spin_width.setToolTip("勾选「指定输出分辨率」后可填宽（0 = 自动）")
        _tnum(self.spin_width)           # W112 §6：尺寸数值等宽
        self.spin_height = QSpinBox()
        self.spin_height.setRange(0, 100000)
        self.spin_height.setSpecialValueText("自动")
        self.spin_height.setValue(0)
        self.spin_height.setEnabled(False)
        self.spin_height.setToolTip("勾选「指定输出分辨率」后可填高（0 = 自动）")
        _tnum(self.spin_height)          # W112 §6：尺寸数值等宽
        self.chk_fix_size.stateChanged.connect(self._on_fix_size_toggled)
        # W39 (a)：PDF auto 提示句要随宽高变化改写（否则说错话）
        self.spin_width.valueChanged.connect(self._update_pdf_state)
        self.spin_height.valueChanged.connect(self._update_pdf_state)
        # W100：锁比例——改一边按原图比例联动另一边（防信号回环用 _link_dims_busy）
        self.spin_width.valueChanged.connect(self._on_dim_value_changed)
        self.spin_height.valueChanged.connect(self._on_dim_value_changed)
        self.chk_lock_ratio = QCheckBox("锁定比例")
        self.chk_lock_ratio.setChecked(True)
        self.chk_lock_ratio.setToolTip(
            "按当前选中（或首张）原图的宽高比联动宽/高：\n"
            "改一边自动算另一边；取消勾选则宽高独立、0 = 自动")
        self.chk_lock_ratio.stateChanged.connect(self._on_lock_ratio_toggled)
        dim_row.addWidget(self.chk_fix_size)
        dim_row.addWidget(QLabel("宽"))
        dim_row.addWidget(self.spin_width)
        dim_row.addWidget(QLabel("高"))
        dim_row.addWidget(self.spin_height)
        dim_row.addWidget(self.chk_lock_ratio)
        dim_row.addStretch(1)
        lay.addWidget(self._adv_wrap(dim_row))
        # W100：原图尺寸 + 输出尺寸提示行（参考图 = 当前选中/首张）
        info_row = QHBoxLayout()
        self.lbl_src_size = QLabel("原图 —")
        self.lbl_src_size.setObjectName("capLabel")
        _tnum(self.lbl_src_size)         # W112 §6：尺寸数值等宽
        self.lbl_src_size.setToolTip(
            "当前选中（或队列第一张）源图的像素尺寸；\n"
            "多张尺寸不同时会注明另有多少张不同")
        info_row.addWidget(self.lbl_src_size)
        self.lbl_dim_out = QLabel("")
        self.lbl_dim_out.setObjectName("capLabel")
        _tnum(self.lbl_dim_out)          # W112 §6：输出尺寸数值等宽
        info_row.addWidget(self.lbl_dim_out)
        info_row.addStretch(1)
        lay.addWidget(self._adv_wrap(info_row))

        # W80 历史：锁定长宽比例已随「尺寸与裁剪」分类删除（计划层恒保持比例）。
        return card

    def _build_card_adv(self) -> QGroupBox:
        """高级设置卡（接线清单 §1.2 组3 · mock 手风琴，默认收起）。

        拆自原「压缩目标」卡的策略 / 画质下限；仍走 _adv_wrap——简单
        模式整块收起，高级模式在折叠体内展开（mock 的 acc 默认 collapsed）。
        """
        card, lay = make_card("高级设置")

        # 策略 / 画质下限（高级：简单模式收起，用「平衡（推荐）+ 70」默认值）
        strat_grid = QGridLayout()
        strat_grid.setContentsMargins(0, 0, 0, 0)
        strat_grid.setHorizontalSpacing(6)
        strat_grid.setVerticalSpacing(6)
        self.cmb_strategy = QComboBox()
        self.cmb_strategy.addItem("画质优先（保画质，未指定尺寸时缩尺寸）", "quality")
        self.cmb_strategy.addItem("平衡（推荐，先适度缩尺寸再降画质）", "balanced")
        self.cmb_strategy.addItem("尺寸优先（保分辨率，主要靠降画质）", "size")
        self.cmb_strategy.setCurrentIndex(1)
        self.cmb_strategy.setEnabled(False)
        self.cmb_strategy.currentIndexChanged.connect(self._update_strategy_hint)
        self.spin_qfloor = QSpinBox()
        self.spin_qfloor.setRange(1, 100)
        self.spin_qfloor.setValue(70)
        self.spin_qfloor.setEnabled(False)
        _tnum(self.spin_qfloor)          # W112 §6：画质数值等宽
        self.spin_qfloor.setToolTip(
            "画质下限（不低于此画质，必要时缩尺寸）：画质不会低于这个值；\n"
            "与「指定输出分辨率」同时启用且装不下时，先压到这个画质，\n"
            "仍装不下就标 ✗ 超标（不缩小指定尺寸）")
        self.spin_qfloor.valueChanged.connect(self._update_strategy_hint)
        strat_grid.addWidget(QLabel("策略"), 0, 0)
        strat_grid.addWidget(self.cmb_strategy, 0, 1, 1, 3)
        strat_grid.addWidget(QLabel("画质下限"), 0, 4)
        strat_grid.addWidget(self.spin_qfloor, 0, 5)
        # 关键说明不能只藏 tooltip（界面设计原则 / Chief #W26）：
        # 标签下常驻一行 @fs-11 @fg-muted 小字，不是 hover 才出现。
        lbl_qfloor_cap = QLabel("不低于这个画质；装不下就缩尺寸")
        lbl_qfloor_cap.setObjectName("capLabel")
        lbl_qfloor_cap.setWordWrap(True)
        strat_grid.addWidget(lbl_qfloor_cap, 1, 4, 1, 3)
        strat_grid.setColumnStretch(6, 1)

        strat_col = QVBoxLayout()
        strat_col.setSpacing(6)
        strat_col.addLayout(strat_grid)
        self.lbl_strategy_hint = QLabel("")
        self.lbl_strategy_hint.setObjectName("capLabel")
        self.lbl_strategy_hint.setWordWrap(True)
        strat_col.addWidget(self.lbl_strategy_hint)
        lay.addWidget(self._adv_wrap(strat_col))

        return card

    def _build_card_pdf(self) -> QGroupBox:
        """PDF 页面设置：独立卡片，仅在目标格式为 PDF 时显示（P1-5）。"""
        card, pv = make_card("PDF 页面设置")

        pdf_grid = QGridLayout()
        pdf_grid.setContentsMargins(0, 0, 0, 0)
        pdf_grid.setHorizontalSpacing(6)
        pdf_grid.setVerticalSpacing(6)
        self.cmb_pdf_page = QComboBox()
        for key, spec in core.PDF_PAGE_SIZES.items():
            if key == "auto":
                self.cmb_pdf_page.addItem(f"{spec[0]}（按图片像素）", key)
            else:
                self.cmb_pdf_page.addItem(f"{spec[0]}  {spec[1]}×{spec[2]} 英寸", key)
        self.cmb_pdf_page.setCurrentIndex(0)
        self.cmb_pdf_mode = QComboBox()
        self.cmb_pdf_mode.addItem("适应页面（保持比例，留白）", "fit")
        self.cmb_pdf_mode.addItem("铺满页面（拉伸到满页）", "exact")
        self.cmb_pdf_mode.setCurrentIndex(0)
        self.cmb_pdf_page.currentIndexChanged.connect(self._update_pdf_state)
        self.cmb_pdf_mode.currentIndexChanged.connect(self._update_pdf_state)
        self.lbl_pdf_hint = QLabel("")
        self.lbl_pdf_hint.setObjectName("capLabel")
        self.lbl_pdf_hint.setWordWrap(True)
        pdf_grid.addWidget(QLabel("页面"), 0, 0)
        pdf_grid.addWidget(self.cmb_pdf_page, 0, 1, 1, 3)
        pdf_grid.addWidget(QLabel("排版"), 0, 4)
        pdf_grid.addWidget(self.cmb_pdf_mode, 0, 5)
        pdf_grid.setColumnStretch(3, 1)
        pv.addLayout(pdf_grid)
        pv.addWidget(self.lbl_pdf_hint)
        return card

    def _build_dir_row(self) -> None:
        # W80 删「尺寸与裁剪」卡：本函数只剩①「输出与文件」页要用的
        # 目录行（输出到原目录 / 输出文件夹 / 浏览 / 打开输出文件夹）。
        out_row = QHBoxLayout()
        out_row.setSpacing(8)
        self.chk_same_dir = QCheckBox("输出到原目录")
        self.chk_same_dir.setChecked(True)
        self.ed_outdir = QLineEdit()
        self.ed_outdir.setPlaceholderText("或选择输出文件夹")
        self.ed_outdir.setEnabled(False)
        # 注意方向：勾了「输出到原目录」时自定义目录被忽略 → 必须灰；
        # 原先 stateChanged 直接连 setEnabled，方向是反的（勾上反而可填、
        # 取消反而灰），这里统一走 _gate 取反。
        self.chk_same_dir.stateChanged.connect(
            lambda s: self._gate(
                self.ed_outdir, not s,
                "当前按原目录输出，留空即可；取消「输出到原目录」可选自定义文件夹",
                "输出文件夹；留空 = 输出到源文件所在目录（可选源目录/任意目录）；重名自动加序号，不覆盖原图"))
        self.btn_outdir = QPushButton("浏览…")
        self.btn_outdir.setEnabled(False)
        self.chk_same_dir.stateChanged.connect(
            lambda s: self._gate(
                self.btn_outdir, not s,
                "当前按原目录输出，无需另选文件夹；取消「输出到原目录」可另选",
                "选择输出文件夹"))
        self.btn_outdir.clicked.connect(self.choose_outdir)
        self._gate(self.ed_outdir, not self.chk_same_dir.isChecked(),
                   "当前按原目录输出，留空即可；取消「输出到原目录」可选自定义文件夹",
                   "输出文件夹；留空 = 输出到源文件所在目录（可选源目录/任意目录）；重名自动加序号，不覆盖原图")
        self._gate(self.btn_outdir, not self.chk_same_dir.isChecked(),
                   "当前按原目录输出，无需另选文件夹；取消「输出到原目录」可另选",
                   "选择输出文件夹")
        out_row.addWidget(self.chk_same_dir)
        out_row.addWidget(self.ed_outdir, 1)
        out_row.addWidget(self.btn_outdir)
        # W47：[打开输出文件夹]（D9 待新建项，收掉该 FAIL 行）——两模式常驻，
        # 点亮条件是最近一次成功批次有产物（部分失败批次同样点亮）；与
        # _set_active_preset/门控无交互，点击走 _open_output_dir。
        self.btn_open_outdir = QPushButton("打开输出文件夹")
        self.btn_open_outdir.setEnabled(False)
        self.btn_open_outdir.setToolTip("处理完成后点这里打开导出的图片文件夹")
        self.btn_open_outdir.clicked.connect(self._open_output_dir)
        self._last_outdir = ""
        out_row.addWidget(self.btn_open_outdir)
        # W103⑦：chk_same_dir 不再进 _adv_widgets——输出位置控件搬主窗口
        # 底部栏后两模式常驻可见；简单模式可编辑（D9 只读口径作废）。
        # 控件挂载在 _build_action_bar（底部栏），本函数只建控件与信号。
        self._dir_row = out_row

    # ---------------- 切图（B，#W5） ----------------

    def _build_card_split(self) -> QGroupBox:
        """
        切图：把一张大图切成 N 块，每块单独导出并压到「压到指定大小」的目标体积。

        全部块用**同一个缩放系数**（统一缩放 + 等分），所以块尺寸一致、可无缝拼回；
        每块体积直接复用上面的目标体积输入，不另设一个数。
        """
        card, lay = make_card("长图分割")

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        self.chk_split = QCheckBox("长图分割")
        self.chk_split.setToolTip(
            "把每张图切成 N 块，每块单独导出，\n"
            "并压到「压到指定大小」设的目标体积（每块都 ≤ 目标）。\n"
            "全部块用同一个缩放系数 → 尺寸完全一致、可无缝拼回；\n"
            "输出命名：原名_1of3.jpg、原名_2of3.jpg …\n"
            "注意：JPEG XL / JPEG 2000 / PDF 暂不支持长图分割。")
        self.cmb_split_axis = QComboBox()
        self.cmb_split_axis.addItem("自动（沿长边）", "auto")
        self.cmb_split_axis.addItem("左右分", "w")
        self.cmb_split_axis.addItem("上下分", "h")
        self.cmb_split_axis.setEnabled(False)
        self.cmb_split_axis.setToolTip(
            "自动：沿源图长边切（横图切左右、竖图切上下）\n"
            "左右分：切成竖条；上下分：切成横条")
        self.spin_split_count = QSpinBox()
        self.spin_split_count.setRange(2, 6)
        self.spin_split_count.setValue(3)
        self.spin_split_count.setEnabled(False)
        self.spin_split_count.setSuffix(" 块")
        row1.addWidget(self.chk_split)
        row1.addWidget(QLabel("方向"))
        row1.addWidget(self.cmb_split_axis)
        row1.addWidget(QLabel("块数"))
        row1.addWidget(self.spin_split_count)
        row1.addStretch(1)
        lay.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        self.lbl_split_overlap = QLabel("重叠")
        self.spin_split_overlap = QSpinBox()
        self.spin_split_overlap.setRange(0, 10000)
        self.spin_split_overlap.setValue(0)
        self.spin_split_overlap.setSuffix(" px")
        self.spin_split_overlap.setEnabled(False)
        self.spin_split_overlap.setToolTip(
            "相邻两块重叠的像素数，按**统一缩放后的输出图**计算；\n"
            "会自动向上对齐到 8 的倍数，保证重叠区在两块里\n"
            "落进相同的 8×8 JPEG 块 → 解码后逐像素一致。")
        self.lbl_split_hint = QLabel("每块体积 = 上面的「压到指定大小」目标")
        self.lbl_split_hint.setObjectName("capLabel")
        self.lbl_split_hint.setWordWrap(True)
        row2.addWidget(self.lbl_split_overlap)
        row2.addWidget(self.spin_split_overlap)
        row2.addWidget(self.lbl_split_hint, 1)
        lay.addLayout(row2)

        self.chk_split.stateChanged.connect(self._on_split_toggled)
        self.cmb_split_axis.currentIndexChanged.connect(self._on_split_changed)
        self.spin_split_count.valueChanged.connect(self._on_split_changed)
        self.spin_split_overlap.valueChanged.connect(self._on_split_changed)
        # W5-1：每块体积复用「压到指定大小」的输入，那个输入一变，
        # 提示行必须跟着刷新（否则勾着切图改目标体积时提示还是旧数字）。
        if getattr(self, "spin_target_mb", None) is not None:
            self.spin_target_mb.valueChanged.connect(self._on_split_changed)
        if getattr(self, "chk_target_size", None) is not None:
            self.chk_target_size.toggled.connect(self._on_split_changed)
        # 初始态走一遍：未勾选时把「勾选后可设」的原因写进各控件 tooltip
        self._on_split_toggled(self.chk_split.isChecked())
        return card

    def _on_split_toggled(self, state):
        on = bool(state)
        reason = "勾选上方「长图分割」后可设"
        tips = {
            self.cmb_split_axis: ("自动：沿源图长边切（横图切左右、竖图切上下）\n"
                                  "左右分：切成竖条；上下分：切成横条"),
            self.spin_split_count: "切成几块（2–6 块）",
            self.spin_split_overlap: ("相邻两块重叠的像素数，按**统一缩放后的输出图**计算；\n"
                                      "会自动向上对齐到 8 的倍数，保证重叠区在两块里\n"
                                      "落进相同的 8×8 JPEG 块 → 解码后逐像素一致。"),
            self.lbl_split_overlap: "",
        }
        for w in (self.cmb_split_axis, self.spin_split_count,
                  self.spin_split_overlap, self.lbl_split_overlap):
            # 禁用时写「为什么灰」，可用时恢复原说明（W29 批2）
            self._gate(w, on, reason, tips.get(w, ""))
        # 每块体积复用「压到指定大小」：打开切图时自动勾上，避免用户不知道要设
        if on and getattr(self, "chk_target_size", None) is not None \
                and not self.chk_target_size.isChecked():
            self.chk_target_size.setChecked(True)
        self._on_split_changed()

    def _on_split_changed(self, *args):
        on = bool(getattr(self, "chk_split", None)
                  and self.chk_split.isChecked())
        if getattr(self, "lbl_split_hint", None) is not None:
            if not on:
                txt = "每块体积 = 上面的「压到指定大小」目标"
            elif not self.chk_target_size.isChecked():
                txt = "⚠ 还没设目标体积：长图分割需要「压到指定大小」"
            else:
                txt = (f"每块 ≤ {self._target_bytes():,} 字节；"
                       f"{self.spin_split_count.value()} 块输出 "
                       f"{self.spin_split_count.value()} 个文件")
            self.lbl_split_hint.setText(txt)
        # W80：切图切割线预览随「裁剪与变换」卡的示意图控件一并删除
        self._refresh_card_summaries()

    # ---------------- 步骤③：进度 + 运行控制（W71 批1 移入 page2） ----------------

    def _build_footer(self) -> QHBoxLayout:
        prog_row = QHBoxLayout()
        prog_row.setSpacing(10)

        # W29 批3（线框要点4）：进度条左侧加当前阶段文字，双通道反馈
        self.lbl_stage = QLabel("")
        self.lbl_stage.setObjectName("stageLabel")
        prog_row.addWidget(self.lbl_stage)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(True)
        prog_row.addWidget(self.bar, 1)
        return prog_row

    def _build_run_buttons(self):
        """「开始处理 / 暂停 / 取消」按钮（W71 批1：归步骤③ page2 的开始带）。

        在 _build_ui 里先于三页创建，page2 的开始带 addWidget 挂走
        （Qt 加进新布局会自动脱离旧布局）；步骤①②看不到运行入口。
        """
        self.btn_start = QPushButton("开始处理")
        self.btn_start.setObjectName("cta")   # 视觉层次：全窗口唯一主按钮
        self.btn_start.setIcon(self._make_icon("play"))
        self.btn_start.setMinimumHeight(34)
        self.btn_start.setProperty("tall", True)   # QSS min-height 压过代码，锁层写回34
        self.btn_start.setEnabled(False)
        self.btn_start.clicked.connect(self.start_all)
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.setIcon(self._make_icon("stop"))
        self.btn_cancel.setMinimumHeight(34)
        self.btn_cancel.setProperty("tall", True)
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self.cancel_all)
        # W14 N4：暂停/继续——只拦「取新任务」，正在处理的会跑完
        self.btn_pause = QPushButton("暂停")
        self.btn_pause.setEnabled(False)
        self.btn_pause.setToolTip(
            "暂停后不再取新任务，正在处理的会跑完；点「继续」恢复排队")
        self.btn_pause.clicked.connect(self._toggle_pause)
        self._sync_run_btn_tips()      # 禁态也要说为什么（W29 批2）

    def _make_icon(self, kind: str, size: int = 16, stroke: float = 1.6) -> QIcon:
        """把矢量图标渲染成 QIcon，供 QPushButton / 导航行使用。

        W105⑧b：颜色走主题令牌 @fg-2（原字面量 #e6e9ef 近白，浅色主题下隐形）。
        """
        from design import theme_manager as _tm
        color = _tm.modules().COLORS.get("fg-2", "#8b93a7")
        w = VectorIcon(kind, size, color, stroke)
        pm = QPixmap(w.size())
        pm.fill(Qt.GlobalColor.transparent)
        w.render(pm)
        return QIcon(pm)


    def _refresh_theme_action(self):
        """W92 §3：打开 ⋯ 菜单时刷新主题项文案（描述当前主题 + 点击去向）。

        W107⑨：文案缩短为「切换深色主题 / 切换浅色主题」——去向写在动词里，
        不再带「主题：X（点击切到 Y）」的长括号说明。
        """
        from design import theme_manager as _theme
        now = _theme.current()
        self.act_theme.setText("切换深色主题" if now == "light" else "切换浅色主题")

    def _toggle_theme(self):
        """W92 §3：浅/深互切、持久化（QSettings ui/theme）、免重启刷新。

        刷新分三处，全部按 theme_manager 的当前主题重建：
        1) 全局 QSS——_theme.toggle 内部 apply 重渲染（浅/深两套 tokens）；
        2) 窗口级几何锁——_apply_style 按主题分流（深=旧锁，浅=非尺寸兜底）；
        3) 卡片阴影——按档位重挂（W105⑧c：浅 sm 淡影、深 sm 不挂影靠底边，
           hero/展开持有者回 md）。
        其余缓存色（列表状态橙黄）是语义色、两主题通用，无需重建。
        """
        from design import theme_manager as _theme
        # 互切 + 持久化 + apply；本窗口与看图窗、ThemeSwitch 均通过
        # theme_manager.register 回调各自刷新（W238/W241 统一走这一条路）。
        _theme.toggle(QApplication.instance())

    def _apply_style(self):
        """窗口级「几何锁定层」：颜色/字体族由 main() 装的全局 theme 提供，
        这里只锁尺寸/间距/字号/字重（W29 批1），逐条理由见 _GEOM_LOCK 注释。
        W92：按 theme_manager.current() 分流——深色=旧锁（基线零差异），
        浅色=仅非尺寸兜底的 _GEOM_LOCK_LIGHT（浅色新基准）。"""
        from design import theme_manager as _theme
        if _theme.current() == "light":
            self.setStyleSheet(_GEOM_LOCK_LIGHT)
        else:
            self.setStyleSheet(_GEOM_LOCK)

    # ---------------- 状态与设置 ----------------

    def _update_cap_label(self):
        bits = []
        if self.cap.has_pillow:
            bits.append(f"Pillow {self.cap.pillow_version}")
        else:
            bits.append("⚠ 未安装 Pillow")
        bits.append("ffmpeg 已就绪" if self.cap.ffmpeg else "ffmpeg 未安装（无法导出 JXL/JP2）")
        self.lbl_cap.setText(" ｜ ".join(bits))

    def _restore_settings(self):
        if os.environ.get("NKART_NO_SETTINGS") == "1":
            # 测试 / 截图脚本用 NKART_NO_SETTINGS=1 关掉设置持久化：
            # 否则用例会被本机注册表里上一次运行留下的值带偏，
            # 同一份代码在不同机器上跑出不同结果。
            return
        s = self.settings
        # W123-①：「记住上次设置」开关（齿轮菜单，默认开）。关掉则本次启动
        # 保持代码默认值——不偷偷记；开关本身的取舍是用户行为，不算「上次设置」。
        try:
            remember = bool(s.value("remember_last", True, bool))
        except Exception:
            remember = True
        self._remember_last = remember
        act = getattr(self, "act_remember", None)
        if act is not None:
            act.blockSignals(True)
            act.setChecked(remember)
            act.blockSignals(False)
        if not remember:
            # 不恢复任何上次设置：联动照常算一遍（默认态就是当前事实）
            self._on_target_toggled()
            self._update_pdf_state()
            self._set_active_preset("")
            return
        # 设置结构版本：v1 存过与界面代码默认不一致的遗留值（审查清单 P1-3，
        # 例如磁盘上的 strategy=quality 覆盖了代码默认的「平衡（推荐）」）。
        # 读到旧版本时策略/画质下限/最高画质一律用代码默认值；
        # 本次保存会写入 settings_version=2，之后正常读写。
        try:
            ver = int(s.value("settings_version", 1))
        except Exception:
            ver = 1
        legacy = ver < 2
        # W2 ③：只有「用户真的动过格式」才恢复旧选择；老版本没有
        # format_touched 键，一律按没动过处理（默认改按每张图的透明通道判断）。
        self._format_touched = bool(s.value("format_touched", False, bool))
        if self._format_touched:
            target = s.value("target")
            if target:
                i = self.cmb_format.findData(target)
                if i >= 0:
                    self._format_internal = True
                    try:
                        self.cmb_format.setCurrentIndex(i)
                    finally:
                        self._format_internal = False
        q = s.value("quality", 92)
        try:
            self.spin_quality.setValue(int(q))
        except Exception:
            pass
        self.chk_metadata.setChecked(s.value("metadata", False, bool))
        self.chk_same_dir.setChecked(s.value("same_dir", True, bool))
        outdir = s.value("outdir", "", str)
        if outdir:
            self.ed_outdir.setText(outdir)
            self.chk_same_dir.setChecked(False)
        try:
            self.spin_target_mb.setValue(float(s.value("target_mb", 1.0)))
        except Exception:
            pass
        self.chk_target_size.setChecked(s.value("target_size_on", False, bool))
        self.chk_fix_size.setChecked(s.value("fix_size_on", False, bool))
        self.spin_width.setValue(_int_setting(s, "fix_width", 0))
        self.spin_height.setValue(_int_setting(s, "fix_height", 0))
        # W100：锁比例默认开（此时队列必空，联动不会改写上面恢复的数值）
        self.chk_lock_ratio.setChecked(
            s.value("fix_lock_ratio", True, bool))
        si = self.cmb_strategy.findData(s.value("strategy", "balanced")) if not legacy else -1
        if si >= 0:
            self.cmb_strategy.setCurrentIndex(si)
        if not legacy:
            self.spin_qfloor.setValue(_int_setting(s, "qfloor", 70))
            self.chk_max_quality.setChecked(s.value("max_quality", False, bool))
        pi = self.cmb_pdf_page.findData(s.value("pdf_page", "auto"))
        if pi >= 0:
            self.cmb_pdf_page.setCurrentIndex(pi)
        mi = self.cmb_pdf_mode.findData(s.value("pdf_mode", "fit"))
        if mi >= 0:
            self.cmb_pdf_mode.setCurrentIndex(mi)
        # W237 追加第 6 条（用户 00:07）：批量页每次打开都默认「简单」，
        # 不再恢复上次保存的 ui_mode（旧版会把上次的「高级」带回来）。
        self.cmb_mode.setCurrentIndex(0)
        self._on_target_toggled()
        self._update_pdf_state()
        # W123-①：恢复出来的参数不点亮任何内置预设（灯亮 = 「当前就是这个预设」，
        # 恢复值未必是）——走统一独占入口全灭。
        self._set_active_preset("")
        # 页签停留：记住上次停在哪一步（只记前两步：停在「处理」页
        # 空跑没有意义，队列还是空的）
        try:
            wp = int(s.value("wizard_page", 0))
        except Exception:
            wp = 0
        if 0 <= wp <= 1:
            self._goto_page(wp)

    def _save_settings(self):
        if os.environ.get("NKART_NO_SETTINGS") == "1":
            return                      # 与 _restore_settings 成对，见其注释
        s = self.settings
        s.setValue("settings_version", 2)
        # W237 追加第 6 条：模式不再持久化（每次打开都是「简单」）。
        s.setValue("target", self.cmb_format.currentData())
        s.setValue("format_touched", self._format_touched)
        s.setValue("quality", self.spin_quality.value())
        s.setValue("metadata", self.chk_metadata.isChecked())
        s.setValue("same_dir", self.chk_same_dir.isChecked())
        s.setValue("outdir", self.ed_outdir.text())
        s.setValue("target_size_on", self.chk_target_size.isChecked())
        s.setValue("target_mb", self.spin_target_mb.value())
        s.setValue("fix_size_on", self.chk_fix_size.isChecked())
        s.setValue("fix_width", self.spin_width.value())
        s.setValue("fix_height", self.spin_height.value())
        s.setValue("fix_lock_ratio", self.chk_lock_ratio.isChecked())
        s.setValue("strategy", self.cmb_strategy.currentData())
        s.setValue("qfloor", self.spin_qfloor.value())
        s.setValue("max_quality", self.chk_max_quality.isChecked())
        s.setValue("pdf_page", self.cmb_pdf_page.currentData())
        s.setValue("pdf_mode", self.cmb_pdf_mode.currentData())
        # W123-①：记住上次设置开关本身 + 页签停留
        s.setValue("remember_last", bool(self._remember_last))
        s.setValue("wizard_page", int(self.wizard.currentIndex()))

    def _on_format_changed(self):
        # W2 ③：格式被改过（手选/预设/平台）→ 不再走「每张图各自判断」的默认。
        # 内部同步（建 UI 初始刷一遍、设置恢复）用 _format_internal 隔离：
        # 那是把状态放回去，不是用户的新决定。
        if not getattr(self, "_format_internal", False):
            self._format_touched = True
        key = self.cmb_format.currentData()
        spec = core.FORMATS.get(key, {})
        lossy = not spec.get("lossless", False)
        is_doc = bool(spec.get("is_document", False))
        self.sld_quality.setEnabled(lossy and not is_doc)
        self.spin_quality.setEnabled(lossy and not is_doc)
        self._sync_quality_tip()
        self.chk_lossless.setEnabled(
            key in ("webp", "avif", "jxl")
            and not self.chk_target_size.isChecked())
        self._sync_lossless_tip()
        self._sync_target_mb_tip()
        self._update_quality_label()
        self._update_target_hint()
        self._update_strategy_hint()
        self._update_pdf_state()
        self._sync_format_gate()
        self._sync_format_segments()      # W193：格式分段同步
        self._refresh_card_summaries()
        # W2 ③：已入队行的「目标格式」列跟着换——结果表的格式列必须说实话
        if self.rows and not getattr(self, "_format_internal", False):
            for r in self.rows:
                r.target = key
            self._refresh_table()

    def _update_pdf_state(self):
        """PDF 是容器格式：多张图合并成一个多页 PDF，参数区随之切换。"""
        key = self.cmb_format.currentData()
        spec = core.FORMATS.get(key, {})
        is_pdf = key == "pdf"
        self.gbox_pdf.setEnabled(is_pdf)
        # 非 PDF 时整块隐藏而不是只置灰（审查清单 P1-5）；
        # 【W50·A8/D9 裁定：格式=PDF 时「条件出现」——简单模式也显示】
        self.gbox_pdf.setVisible(is_pdf)
        # W29 批3：手风琴头与内层卡片同隐显（否则收起态点开是空盒子）
        if getattr(self, "w_pdf", None) is not None:
            self.w_pdf.setVisible(is_pdf)
        self._update_adv_empty()          # W113①：两卡全隐时补空态引导
        if is_pdf:
            page = self.cmb_pdf_page.currentData()
            mode = self.cmb_pdf_mode.currentData()
            tw = self.spin_width.value() if self.chk_fix_size.isChecked() else 0
            th = self.spin_height.value() if self.chk_fix_size.isChecked() else 0
            if page == "auto":
                if tw > 0 or th > 0:
                    # W39 (a)：auto 页面接显式尺寸，提示跟着改写（不说错话）
                    dims = (f"{tw}×{th}" if (tw > 0 and th > 0)
                            else (f"宽 {tw}" if tw > 0 else f"高 {th}"))
                    size_txt = f"自适应：页面 = 指定输出分辨率 {dims} ÷ 72 DPI"
                else:
                    size_txt = "自适应：页面尺寸 = 图片像素 ÷ 72 DPI（1 像素 = 1/72 英寸）"
            else:
                p = core.PDF_PAGE_SIZES.get(page)
                size_txt = f"页面 {p[0]}（{p[1]}×{p[2]} 英寸）"
                # W39 (a)：固定纸张 → 常驻提示（不是 tooltip）
                size_txt += "；固定纸张模式下输出尺寸由纸张与 DPI 决定，指定分辨率不生效"
            if mode == "exact":
                mode_txt = "铺满：图片拉伸到整页（不留边）"
            else:
                mode_txt = "适应：保持原比例居中，四周留白"
            self.lbl_pdf_hint.setText(
                f"{size_txt}　|　{mode_txt}　|　"
                "队列中多张图片会按顺序合并成一个多页 PDF。")
        else:
            self.lbl_pdf_hint.setText("")
        self._refresh_card_summaries()

    # W80：原「裁剪 / 旋转 / 镜像 / 翻转」函数段（角度采集、变换重置、
    # 变换采集、提示刷新、参考尺寸）随「尺寸与裁剪」分类删除；能力保留在 core。

    def _sync_strategy_controls(self):
        """策略 / 画质下限 / 最高画质的可用状态。

        Qt 的父控件 setEnabled(True) **不会**恢复子控件自己的显式禁用，
        所以这里必须逐个设置（否则策略下拉永远是灰的，选不了）。
        """
        key = self.cmb_format.currentData()
        spec = core.FORMATS.get(key, {})
        avail = bool(self.chk_target_size.isChecked()) and not spec.get("is_document")
        max_q = bool(self.chk_max_quality.isChecked())
        self.chk_max_quality.setEnabled(avail)
        self.cmb_strategy.setEnabled(avail and not max_q)
        self.spin_qfloor.setEnabled(avail and not max_q)
        # 禁用原因常驻到 tooltip（W29 批2）：可用时恢复各自的说明，
        # 不可用时「原因在前、原说明在后」，hover 一次两样都能看到。
        mq_normal = ("画质锁在最高档；未指定尺寸时自动缩小像素达标，"
                     "指定尺寸后不再缩小")
        qf_normal = ("画质下限（不低于此画质，必要时缩尺寸）：画质不会低于这个值；\n"
                     "与「指定输出分辨率」同时启用且装不下时，先压到这个画质，\n"
                     "仍装不下就标 ✗ 超标（不缩小指定尺寸）")
        if avail:
            mq_tip = mq_normal
        elif not self.chk_target_size.isEnabled():
            mq_tip = "「压到指定大小」在当前格式下不可用，最高画质随之不可用\n" + mq_normal
        else:
            mq_tip = "勾选「压到指定大小」后可用\n" + mq_normal
        self.chk_max_quality.setToolTip(mq_tip)
        if avail and not max_q:
            self.cmb_strategy.setToolTip("")
            self.spin_qfloor.setToolTip(qf_normal)
        elif not avail:
            why = ("「压到指定大小」在当前格式下不可用，压缩策略随之不可用"
                   if not self.chk_target_size.isEnabled()
                   else "勾选「压到指定大小」后可选压缩策略与画质下限")
            self.cmb_strategy.setToolTip(why)
            self.spin_qfloor.setToolTip(why + "\n" + qf_normal)
        else:
            self.cmb_strategy.setToolTip("已选「最高画质」：策略让位、暂不可改")
            self.spin_qfloor.setToolTip(
                "已选「最高画质」：画质下限让位、暂不可改\n" + qf_normal)

    def _on_target_toggled(self):
        """启用目标体积时，质量滑杆交给算法自动接管。"""
        on = self.chk_target_size.isChecked()
        # 无损模式与目标体积互斥：目标体积要自动调画质，无损没有质量参数。
        # 直接替用户关掉并在提示里说明，而不是留一个灰着却仍勾着的框。
        if on and self.chk_lossless.isChecked():
            self.chk_lossless.setChecked(False)
            self._lossless_off_by_target = True
        elif not on:
            self._lossless_off_by_target = False
        self.spin_target_mb.setEnabled(on)
        self._sync_target_mb_tip()
        key = self.cmb_format.currentData()
        spec = core.FORMATS.get(key, {})
        lossy = not spec.get("lossless", False)
        is_doc = bool(spec.get("is_document", False))
        self.sld_quality.setEnabled(lossy and not on and not is_doc)
        self.spin_quality.setEnabled(lossy and not on and not is_doc)
        self._sync_quality_tip()
        self.chk_lossless.setEnabled(key in ("webp", "avif", "jxl") and not on)
        self._sync_lossless_tip()
        # 宽/高只跟「指定输出分辨率」挂钩（W29 批2），但这里仍刷新一次
        # 提示文案，让目标体积的开关能立刻反映到宽高提示上。
        self._on_fix_size_toggled()
        self._update_quality_label()
        self._update_target_hint()
        self._update_strategy_hint()
        self._sync_format_gate()
        self._refresh_card_summaries()

    def _on_fix_size_toggled(self):
        """「指定输出分辨率」勾选状态联动。"""
        # W29 批2：宽/高只跟「指定输出分辨率」本身挂钩——以前还要求
        # 「压到指定大小」同时勾着才可填，与 tooltip「开不开都生效」
        # 和 W28 规则 A（指定了就守住尺寸）自相矛盾，且与「先勾尺寸、
        # 再关目标体积则输入框保持可改」的既有行为不一致。
        on = self.chk_fix_size.isChecked()
        self.spin_width.setEnabled(on)
        self.spin_height.setEnabled(on)
        tip = "0 = 自动（按原图尺寸输出）" if on else None
        for sp, name in ((self.spin_width, "宽"), (self.spin_height, "高")):
            sp.setToolTip(tip or f"勾选「指定输出分辨率」后可填{name}（0 = 自动）")
        self._update_pdf_state()
        self._update_target_hint()
        self._update_strategy_hint()
        # W100：勾上时按锁比例补全 0（自动）一侧并刷新尺寸提示
        self._sync_lock_dims()
        self._update_dim_hint()

    # ---- W100：锁比例联动 / 原图尺寸提示 ----
    def _on_lock_ratio_toggled(self):
        """「锁定比例」勾选联动：开则把 0（自动）一侧按原图比例补齐。"""
        self._sync_lock_dims()
        self._update_dim_hint()
        self._update_pdf_state()

    def _on_dim_value_changed(self, _value=None):
        """宽/高被编辑：锁比例时按原图比例联动另一边（_link_dims_busy 防回环）。"""
        if getattr(self, "_link_dims_busy", False):
            return
        if (self.chk_fix_size.isChecked() and self.chk_lock_ratio.isChecked()
                and self.sender() in (self.spin_width, self.spin_height)):
            dims = self._ref_dims()
            if dims:
                self._link_dims_busy = True
                try:
                    if self.sender() is self.spin_width:
                        other = linked_dim("width", self.spin_width.value(),
                                           dims[0], dims[1])
                        if other and other != self.spin_height.value():
                            self.spin_height.setValue(other)
                    else:
                        other = linked_dim("height", self.spin_height.value(),
                                           dims[0], dims[1])
                        if other and other != self.spin_width.value():
                            self.spin_width.setValue(other)
                finally:
                    self._link_dims_busy = False
        self._update_dim_hint()

    def _sync_lock_dims(self):
        """锁比例开启且有参考尺寸时，把 0（自动）一侧补齐——两框都给具体值。"""
        if not (getattr(self, "chk_lock_ratio", None) is not None
                and self.chk_lock_ratio.isChecked()
                and self.chk_fix_size.isChecked()):
            return
        dims = self._ref_dims()
        if not dims:
            return
        w, h = self.spin_width.value(), self.spin_height.value()
        if w > 0 and h > 0:
            return
        if w == 0 and h == 0:
            nw, nh = dims[0], dims[1]
        elif w == 0:
            nw, nh = linked_dim("height", h, dims[0], dims[1]), h
        else:
            nw, nh = w, linked_dim("width", w, dims[0], dims[1])
        if (nw, nh) == (w, h):
            return
        self._link_dims_busy = True
        try:
            self.spin_width.setValue(nw)
            self.spin_height.setValue(nh)
        finally:
            self._link_dims_busy = False
        self._update_pdf_state()

    def _ref_row(self) -> int:
        """参考行 = 当前选中行，否则队列第一张；空队列返回 -1。"""
        rows = getattr(self, "rows", None) or []
        if not rows:
            return -1
        row = self.table.currentRow() if getattr(self, "table", None) else -1
        if not (0 <= row < len(rows)):
            row = 0
        return row

    def _dims_of(self, path: str):
        """源图像素尺寸 (w,h)，读不到返回 None（QImageReader 不进像素解码，快）。"""
        if not path:
            return None
        cache = getattr(self, "_dim_cache", None)
        if cache is None:
            cache = self._dim_cache = {}
        if path in cache:
            return cache[path]
        dims = None
        try:
            from PySide6.QtGui import QImageReader
            r = QImageReader(path)
            sz = r.size()
            if sz.isValid() and sz.width() > 0 and sz.height() > 0:
                dims = (sz.width(), sz.height())
        except Exception:
            dims = None
        cache[path] = dims
        return dims

    def _ref_dims(self):
        row = self._ref_row()
        if row < 0:
            return None
        return self._dims_of(self.rows[row].src)

    def _scan_dims(self):
        """扫全队列：参考尺寸、尺寸不同的张数、宽高比不同的张数。"""
        dims = self._ref_dims()
        diff_size = diff_ratio = 0
        if dims:
            sw, sh = dims
            for r in (getattr(self, "rows", None) or []):
                d = self._dims_of(r.src)
                if not d or d == dims:
                    continue
                diff_size += 1
                # 宽高比比较用交叉相乘，避免浮点误差
                if d[0] * sh != sw * d[1]:
                    diff_ratio += 1
        return dims, diff_size, diff_ratio

    def _update_dim_hint(self):
        """「原图 W × H」与「输出 W × H」提示（队列/选中/参数变化时刷新）。"""
        if not hasattr(self, "lbl_src_size"):
            return
        dims, diff_size, diff_ratio = self._scan_dims()
        self.lbl_src_size.setText(src_size_text(dims, diff_size))
        out = ""
        if self.chk_fix_size.isChecked():
            out = out_size_text(self.spin_width.value(),
                                self.spin_height.value())
            if (self.chk_lock_ratio.isChecked() and dims and diff_ratio):
                out += "；队列比例不一，各图按自身比例贴合指定框（不拉伸）"
        self.lbl_dim_out.setText(out)
        self.lbl_dim_out.setVisible(bool(out))

    def _sync_target_mb_tip(self):
        """「压到指定大小」目标体积输入框：禁用时说清为什么（W29 批2）。"""
        if self.spin_target_mb.isEnabled():
            self.spin_target_mb.setToolTip("每张图的目标体积上限")
        elif not self.chk_target_size.isEnabled():
            # 格式门控关掉了勾选框，原因已由 lbl_fmt_gate 常驻显示
            self.spin_target_mb.setToolTip(
                "「压到指定大小」在当前格式下不可用（见上方 ⚠ 说明）")
        else:
            self.spin_target_mb.setToolTip(
                "勾选左侧「压到指定大小」后可设置每张图的目标体积上限")

    def _sync_lossless_tip(self):
        """「无损模式」勾选框：可用/禁用各自的理由（W29 批2）。"""
        key = self.cmb_format.currentData()
        spec = core.FORMATS.get(key, {})
        if key in ("webp", "avif", "jxl"):
            if self.chk_target_size.isChecked():
                tip = ("勾了「压到指定大小」时不能开无损：目标体积要自动调画质，"
                       "无损没有画质参数")
            else:
                tip = "无损输出：体积更大，但像素与透明通道一个不丢"
        elif spec.get("is_document"):
            tip = "文档格式没有无损开关"
        elif spec.get("lossless"):
            tip = f"{spec['label']} 本身就是无损格式，无需此项"
        elif self.chk_target_size.isChecked():
            # W29 批2 返工 ②：JPEG+目标体积已勾（S2/S4/S5）时此刻的根因是
            # 「目标体积」——两句都真，但用户此刻能动的是目标体积开关，且要与
            # WebP/AVIF+目标体积给出**同一句**（同一状态、同一说法，不是被
            # 格式那句盖住）。关掉目标体积后这里自然回落到格式那句。
            tip = ("勾了「压到指定大小」时不能开无损：目标体积要自动调画质，"
                   "无损没有画质参数")
        else:
            tip = "当前格式不支持无损输出，要无损可改用 PNG / WebP / AVIF"
        self.chk_lossless.setToolTip(tip)

    def _sync_quality_tip(self):
        """画质滑杆/输入框的禁用原因——**一处统一算**，两个 setEnabled 调用点
        （_on_format_changed / _on_target_toggled）都只调它，不各写各的，
        避免「同一控件在不同状态下 tooltip 说错话」（W32 批2 验收口径）。

        三个互不相同的根因（程序员按控件聚合的 [5]）：
          · 格式本身无损（PNG）      → S1
          · 文档格式（PDF）          → S3
          · 勾了「压到指定大小」      → S2/S4/S5
        另有「无损模式固定画质」一条，保证勾无损时也有对应说法。
        """
        if self.sld_quality.isEnabled():
            tip = "画质越高越清晰、文件越大"
        else:
            key = self.cmb_format.currentData()
            spec = core.FORMATS.get(key, {})
            if spec.get("is_document"):
                tip = "PDF 是文档格式，没有画质参数"
            elif spec.get("lossless") and key not in ("webp", "avif", "jxl"):
                tip = f"{spec['label']} 本身无损，没有画质参数"
            elif self.chk_target_size.isChecked():
                tip = ("已勾「压到指定大小」，画质交给算法自动调"
                       "（按目标体积试出最优值）")
            elif self.chk_lossless.isChecked() and self.chk_lossless.isEnabled():
                tip = "无损模式下画质固定，不可调"
            else:
                tip = "当前格式不支持画质调节"
        self.sld_quality.setToolTip(tip)
        self.spin_quality.setToolTip(tip)

    @staticmethod
    def _gate(widget, state, reason: str, normal: str = ""):
        """勾选框开关一个子控件：禁用时把「为什么灰」写进 tooltip（W29 批2）。"""
        on = bool(state)
        widget.setEnabled(on)
        widget.setToolTip(normal if on else reason)

    def _update_strategy_hint(self):
        """说明当前策略会怎么取舍画质与尺寸。"""
        self._sync_strategy_controls()
        if not self.chk_target_size.isChecked():
            # W29 批2：禁用时不留空白——说清「为什么灰、怎么才能改」
            if not self.chk_target_size.isEnabled():
                text = ("「压到指定大小」在当前格式下不可用（见上方 ⚠），"
                        "压缩策略与画质下限随之不可用")
            elif self.chk_fix_size.isChecked():
                text = ("已指定输出尺寸：输出按指定宽高来；"
                        "压缩策略与画质下限只在「压到指定大小」下可调")
            else:
                text = "勾选「压到指定大小」后可选压缩策略与画质下限"
            self.lbl_strategy_hint.setText(text)
            return
        fixed = self.chk_fix_size.isChecked()
        w = self.spin_width.value()
        h = self.spin_height.value()
        if fixed:
            # 指定了分辨率 → core 规则 A：任何策略都锁尺寸、绝不缩（与策略 /
            # 画质下限 / 最高画质无关），装不下时守住尺寸、压画质到下限并标 ✗ 超标。
            if self.chk_max_quality.isChecked():
                base = "最高画质：画质锁在最高档、绝不降低；指定尺寸守住不动，"
            else:
                base = "守住指定尺寸：装不下时只把画质压到下限（不缩小指定尺寸），"
            base += "仍装不下就按指定尺寸产出并标 ✗ 超标。"
            base += f" 输出 {w or '自动'}×{h or '自动'}，保持原图长宽比。"
        else:
            if self.chk_max_quality.isChecked():
                base = "最高画质：画质锁在最高档、绝不降低；体积装不下就按比例缩小像素。"
            else:
                strat = self.cmb_strategy.currentData()
                floor = self.spin_qfloor.value()
                if strat == "quality":
                    base = "画质优先：先在目标分辨率下找最高画质，画质不够就等比缩小。"
                elif strat == "size":
                    base = "尺寸优先：先缩到目标体积能装下，再尽量把画质提回去。"
                else:
                    base = "平衡：先降画质、必要时缩尺寸，再用画质余量把尺寸补到最大。"
                base += f" 画质下限 {floor}，低于此值改为缩小尺寸。"
        # 最高画质与策略/画质下限互斥：灰着的那两个控件为什么不能改，写在这里
        if self.chk_max_quality.isChecked():
            base += "（压缩策略与画质下限已让位，暂不可改）"
        self.lbl_strategy_hint.setText(base)

    def _update_target_hint(self):
        """目标体积模式下给出提示：当前格式能不能压、质量滑杆会被自动接管。"""
        key = self.cmb_format.currentData()
        spec = core.FORMATS.get(key, {})
        if not self.chk_target_size.isChecked():
            self.lbl_target_hint.setText("")
            return
        if spec.get("is_document"):
            text = "⚠ 文档格式不支持目标体积压缩"
        elif spec.get("ffmpeg_only"):
            if core.find_ffmpeg():
                text = (f"自动调质量+尺寸，确保不超标"
                        f"（{spec['label']} 走 ffmpeg 编码）")
            else:
                text = f"⚠ 未找到 ffmpeg，{spec['label']} 无法输出"
        elif spec.get("lossless") and key not in ("webp", "avif", "jxl"):
            text = "⚠ 无损格式只能靠缩放尺寸来达标"
        else:
            text = "自动调质量+尺寸，确保不超标"
        # 无损刚被自动关掉时必须说出来，否则用户会以为无损仍然生效
        if getattr(self, "_lossless_off_by_target", False) \
                and not self.chk_lossless.isChecked():
            text = "已自动关闭无损模式（目标体积需调画质） · " + text
        # 同时勾了「指定输出分辨率」：提前说清装不下会怎么处理，别等跑完才看到。
        # 不能因为前面已有「⚠ …」就跳过——无损格式那句警告和这句预警并不互斥。
        if self.chk_fix_size.isChecked() and self._format_gate()[0]:
            text += " · 指定尺寸装不下时先压画质到下限，仍装不下标 ✗ 超标"
        self.lbl_target_hint.setText(text)

    # ---------------- 格式能不能压 / 开跑前预检 / 失败详情 ----------------

    def _format_gate(self) -> tuple[bool, str]:
        """当前格式能不能做「压到指定大小」；返回 (可用, 不能用时的原因)。"""
        key = self.cmb_format.currentData()
        spec = core.FORMATS.get(key, {})
        if spec.get("is_document"):
            return False, (f"{spec['label']} 是文档格式：多张图会合并成一个文件，"
                           "没法按单张体积压缩")
        if spec.get("ffmpeg_only") and not core.find_ffmpeg():
            return False, (f"本机没找到 ffmpeg，{spec['label']} 导不出也压不了；"
                           "改用 WebP / AVIF 效果最接近")
        return True, ""

    def _sync_format_gate(self):
        """格式不支持目标体积时：禁用勾选框 + 说清原因 + 给一键换格式按钮。

        末尾**无条件**重算策略提示（W29 批2 返工 ③）：调用方常常先算提示、
        后跑本门控（_on_format_changed / _on_target_toggled 都是），提示会按
        「勾选框还开着」算错；从门控外切回来时又会残留「不可用（见上方 ⚠）」。
        提示与策略控件的 tooltip 只能以门控跑完后的状态为准。
        """
        ok, reason = self._format_gate()
        if ok:
            self.chk_target_size.setEnabled(True)
            self.chk_target_size.setToolTip(
                "自动调整质量与尺寸，把每张图压到指定体积以内")
            self.lbl_fmt_gate.setText("")
            self.btn_switch_fmt.setVisible(False)
            self._sync_target_mb_tip()
            self._update_strategy_hint()
            return
        if self.chk_target_size.isChecked():
            # 先静默取消，避免「勾着却什么都没发生」
            self.chk_target_size.blockSignals(True)
            self.chk_target_size.setChecked(False)
            self.chk_target_size.blockSignals(False)
            self.spin_target_mb.setEnabled(False)
            self._update_quality_label()
            self._update_target_hint()
            self._sync_strategy_controls()
        self.chk_target_size.setEnabled(False)
        # 返工 ④：勾选框自己灰着时，tooltip 不能还是启用态那句答非所问的
        # 说明（真正的原因在相邻 ⚠ 标签，hover 也要给同一件事的答案）。
        self.chk_target_size.setToolTip(reason)
        self.lbl_fmt_gate.setText(f"⚠ {reason}")
        self.btn_switch_fmt.setVisible(True)
        self._sync_target_mb_tip()
        self._update_strategy_hint()

    def _switch_to_supported_format(self):
        """一键修复：换到当前环境真正支持目标体积压缩的格式。"""
        for key in ("webp", "avif", "jpeg", "png"):
            if not self.cap.formats.get(key, False):
                continue
            spec = core.FORMATS.get(key, {})
            if spec.get("ffmpeg_only") and not core.find_ffmpeg():
                continue
            i = self.cmb_format.findData(key)
            if i >= 0:
                self.cmb_format.setCurrentIndex(i)
                return True
        return False

    def _preflight(self) -> list[str]:
        """开跑前把「注定白跑」的配置一次性查出来（清单第 2 条：前置拦截）。"""
        problems: list[str] = []
        if not self.rows:
            return problems
        target = self.cmb_format.currentData()
        if not self.cap.formats.get(target, False):
            problems.append(f"当前环境不支持导出 {core.format_label(target)}，请换格式。")
        if self.chk_target_size.isChecked():
            ok, reason = self._format_gate()
            if not ok:
                problems.append("勾了「压到指定大小」：" + reason)
            if self.chk_lossless.isChecked():
                problems.append(
                    "「压到指定大小」与「无损模式」不能同时用：无损没有画质参数，"
                    "体积超标时无从取舍。请二选一。")
            if not self.spin_target_mb.isEnabled():
                problems.append("「压到指定大小」当前不可用，请看下方说明。")
        try:
            out_dir = self._out_dir_for(self.rows[0].src)
            os.makedirs(out_dir, exist_ok=True)
            # W66：不看 os.access（对「按进程拦截」无效——ACL 可写但 exe 仍
            # WinError 5），改用与 core 完全同一条候选链实建一次探测临时目录，
            # 能建出来就放行（运行时 core 同样能回退）；全链失败才是硬失败。
            probe = core.make_probe_dir(out_dir)
            shutil.rmtree(probe, ignore_errors=True)
        except Exception as exc:
            problems.append(f"输出目录不可用：{exc}")
        # W80：原「裁剪量大于原图」预检随四边裁剪输入一并删除（UI 已无裁剪）
        return problems

    def _fix_suggestion(self, message: str):
        """按失败原因给出可一键执行的修复动作；没有把握就返回 None。"""
        m = (message or "").lower()
        if "ffmpeg" in m:
            return "一键修复：改用 WebP", self._switch_to_supported_format
        if "无损" in m:
            return "一键修复：关闭无损模式", lambda: self.chk_lossless.setChecked(False)
        if "未能压到目标" in m or "目标体积" in m:
            def _bigger():
                self.chk_target_size.setChecked(True)
                self.spin_target_mb.setValue(
                    min(2048.0, self.spin_target_mb.value() + 1.0))
            return "一键修复：目标体积调大 1 MB", _bigger
        # W80：原「目标已存在 → 勾覆盖同名文件」分支已删——覆盖勾选框
        # 随「尺寸与裁剪」删除，且 core 现按 _claim_path 自动改名产出，
        # 同名冲突不再发生（等价行为由 G4「默认不覆盖下源图永不被覆盖」
        # 断言覆盖）。
        if "access is denied" in m or "permission" in m or "被拒绝" in m:
            return None
        if "磁盘空间" in m or "no space" in m:
            return None
        return None

    def _show_row_detail(self, row: int):
        """展开这条任务的完整原因（原先只藏在 tooltip 里；入口是「任务详情」按钮）。"""
        if row >= len(self.rows):
            return
        r = self.rows[row]
        dlg = QMessageBox(self)
        dlg.setWindowTitle("任务详情")
        dlg.setText(f"{os.path.basename(r.src)}\n状态：{r.status}")
        detail = (r.message or "").strip()
        if not detail:
            detail = "（这条任务没有更多细节）"
        dlg.setDetailedText(detail)
        btn = None
        sug = self._fix_suggestion(r.message or "") if r.status == "失败" else None
        if sug:
            btn = dlg.addButton(sug[0], QMessageBox.ButtonRole.AcceptRole)
        dlg.addButton(QMessageBox.StandardButton.Close)
        dlg.exec()
        if btn is not None and dlg.clickedButton() is btn:
            sug[1]()

    # ---------------- 「看图 / 编辑」入口（V1 主入口：双击队列行） ----------------

    def _open_row_editor(self, item):
        """双击队列行 → 打开该行源图的「看图 / 编辑」窗口。"""
        row = item.row()
        if row >= len(self.rows):
            return
        self.open_editor(self.rows[row].src)

    def _open_from_header(self):
        """顶部「查看 / 编辑」第二入口：选中行 → 队列首行 → 文件选择框。"""
        if 0 <= self.table.currentRow() < len(self.rows):
            path = self.rows[self.table.currentRow()].src
        elif self.rows:
            path = self.rows[0].src
        else:
            exts = " ".join(f"*{e}" for e in core.INPUT_EXTS)
            path, _ = QFileDialog.getOpenFileName(
                self, "打开图片", "", f"图片文件（{exts}）;;所有文件 (*.*)")
            if not path:
                return
        self.open_editor(path)

    def _back_to_viewer(self):
        """W238/W241：批量页顶栏「‹ 返回看图」——回到看图/编辑窗（离开前态）。"""
        cb = getattr(self, "on_back", None)
        if callable(cb):
            cb()
            return
        mw = self._media_win
        if mw is not None:
            self.hide()
            mw.show()
            mw.raise_()
            mw.activateWindow()
            # W238：显式恢复批量前状态（不依赖 WindowActivate：媒体窗一直可见，
            # 重新 show() 不会触发 showEvent，offscreen/失焦回切时也必须恢复）
            restore = getattr(mw, "_restore_after_batch", None)
            if callable(restore):
                restore()

    def _toggle_max(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    # ---------------- W238/W241：批量页自定义顶栏（同 MediaWindow） ----------------

    def _custom_frame_enabled(self) -> bool:
        try:
            v = QSettings("NkartImageEditor", "NkartImageEditor").value(
                "viewer/custom_titlebar", True)
            return str(v).lower() not in ("0", "false", "no", "off", "")
        except Exception:                       # noqa: BLE001
            return True

    def _apply_custom_frame(self) -> None:
        if self._custom_frame or sys.platform != "win32":
            return
        if not self._custom_frame_enabled():
            return
        if QApplication.platformName() in ("offscreen", "minimal"):
            return
        try:
            import title_frame
            from design import theme_manager as _tm
            col = _tm.modules().COLORS
            bg = col.get("bg-card") or col.get("bg-base") or "#161a22"
            ok = title_frame.enable(int(self.winId()), bg,
                                    _tm.current() != _tm.LIGHT)
            self._custom_frame = bool(ok)
        except Exception:                       # noqa: BLE001
            self._custom_frame = False

    def _hit_test(self, pt) -> int:
        import title_frame
        rects = []
        for b in (self.btn_back, self.theme_switch, self.btn_min,
                  self.btn_max, self.btn_close, self.btn_about):
            if not b.isVisible():
                continue
            p = b.mapTo(self, QPoint(0, 0))
            rects.append((p.x(), p.y(), b.width(), b.height()))
        return title_frame.hit_test_rect(
            pt.x(), pt.y(), self.width(), self.height(),
            self.isMaximized(), rects)

    def nativeEvent(self, eventType, message):   # noqa: N802
        if sys.platform == "win32" and self._custom_frame \
                and bytes(eventType) == b"windows_generic_MSG":
            try:
                import ctypes.wintypes as wt
                import title_frame
                msg = wt.MSG.from_address(int(message))
                if msg.message == title_frame.WM_NCCALCSIZE and msg.wParam:
                    if title_frame.nccalc_maximized(int(self.winId()),
                                                    msg.lParam):
                        return True, 0
                elif msg.message == title_frame.WM_NCHITTEST:
                    x, y = title_frame.client_point(int(self.winId()), msg.lParam)
                    return True, self._hit_test(QPoint(x, y))
            except Exception:                   # noqa: BLE001
                pass
        return super().nativeEvent(eventType, message)

    def showEvent(self, ev) -> None:            # noqa: N802
        super().showEvent(ev)
        self._apply_custom_frame()

    def changeEvent(self, e) -> None:           # noqa: N802
        if e.type() == QEvent.Type.WindowStateChange:
            self.btn_max.setText("❐" if self.isMaximized() else "□")
        super().changeEvent(e)

    def _on_theme_changed(self) -> None:
        try:
            self._apply_style()
            for gb in self.findChildren(QGroupBox):
                if gb.objectName() == "card":
                    _card_shadow(gb)
            qi = getattr(self, "_queue_icon", None)
            if qi is not None:
                qi._color = QColor(_token_color("fg-2"))
                qi.update()
            self._style_topbar()
            if self._custom_frame and sys.platform == "win32":
                import title_frame
                from design import theme_manager as _tm
                col = _tm.modules().COLORS
                title_frame.set_colors(
                    int(self.winId()),
                    col.get("bg-card") or col.get("bg-base") or "#161a22",
                    _tm.current() != _tm.LIGHT)
        except Exception:                       # noqa: BLE001
            pass

    def open_editor(self, path: str, mode: str = "view"):
        """打开（或复用）「看图 / 编辑」窗口并加载 path。

        mode：'view' 看图页 / 'edit' 编辑页（W29 批3 预览区两个入口分流）。
        """
        if not path or not os.path.exists(path):
            self.statusBar().showMessage(f"文件不存在，无法打开：{path}", 5000)
            return
        if self._media_win is None or not self._media_win.isVisible():
            from editor_ui import MediaWindow
            # W105④③：看图窗里的「批量处理…」→ 前置已有的批量窗
            self._media_win = MediaWindow(
                path, on_batch=lambda: (self.show(), self.raise_(),
                                        self.activateWindow()))
            self._media_win.destroyed.connect(
                lambda *_: setattr(self, "_media_win", None))
            self._media_win.show()
        else:
            self._media_win.open(path)
        if hasattr(self._media_win, "set_mode"):
            self._media_win.set_mode(mode)
        self._media_win.raise_()
        self._media_win.activateWindow()

    def _show_selected_detail(self):
        """「任务详情」按钮：展开当前选中行的完整失败原因。"""
        row = self.table.currentRow()
        if not (0 <= row < len(self.rows)):
            self.statusBar().showMessage("请先在队列里选中一行", 3000)
            return
        self._show_row_detail(row)

    # ---------------- 左列预览区（W29 批3） ----------------

    def _toggle_preview(self):
        """note③：收起/展开预览区——收起后队列表拿回被吃掉的行数。"""
        self._preview_collapsed = not self._preview_collapsed
        self.preview_body.setVisible(not self._preview_collapsed)
        if self._preview_collapsed:
            self.btn_preview_toggle.setText("展开 ▼")
            self.btn_preview_toggle.setToolTip(
                "展开预览区，显示选中行的缩略图与关键信息")
        else:
            self.btn_preview_toggle.setText("收起 ▲")
            self.btn_preview_toggle.setToolTip(
                "收起预览区只留标题行，把行数还给队列表（展开可恢复）")

    def _refresh_preview(self):
        """选中行变化 → 刷新预览缩略图与关键信息（就地可见，不弹框）。"""
        row = self.table.currentRow()
        has = 0 <= row < len(self.rows)
        # W71 批3（清单3.3）：无选中行整块收起预览区，选中一行才展开
        self.previewFrame.setVisible(has)
        for b in (self.btn_preview_view, self.btn_preview_edit,
                  self.btn_preview_fix, self.btn_preview_detail):
            b.setEnabled(has)
        if not has:
            self.preview_thumb.setPixmap(QPixmap())
            self.preview_thumb.setText("无预览")
            self.preview_info.setText(
                "在队列里选中一行，这里显示它的预览与关键信息。")
            return
        r = self.rows[row]
        # 缩略图：直接从源文件加载，等比缩进 132×99
        pm = QPixmap(r.src)
        if pm.isNull():
            self.preview_thumb.setPixmap(QPixmap())
            self.preview_thumb.setText("无法预览")
        else:
            self.preview_thumb.setText("")
            self.preview_thumb.setPixmap(pm.scaled(
                self.preview_thumb.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        # 关键信息：状态 / 尺寸 / 大小 / 耗时 / 失败原因（一个字不省）
        bits = [f"<b>{os.path.basename(r.src or '')}</b>",
                f"状态：{r.status}"]
        if r.width and r.height:
            bits.append(f"尺寸：{r.width}×{r.height} 像素")
        if r.src_size:
            bits.append(f"原始：{r.src_size:,} 字节")
        if r.dst_size:
            bits.append(f"输出：{r.dst_size:,} 字节")
        if r.elapsed:
            bits.append(f"耗时：{r.elapsed:.2f} 秒")
        if r.backend:
            bits.append(f"后端：{r.backend}")
        msg = (r.message or "").strip()
        if msg:
            bits.append(f"详情：{msg}")
        self.preview_info.setText("<br/>".join(bits))
        # 一键修复只对失败行有意义
        self.btn_preview_fix.setEnabled(
            has and r.status == "失败" and bool(msg))

    def _preview_open(self, mode: str = "view"):
        """预览区「查看大图 / 编辑」：打开选中行的「看图 / 编辑」窗口。"""
        row = self.table.currentRow()
        if not (0 <= row < len(self.rows)):
            self.statusBar().showMessage("请先在队列里选中一行", 3000)
            return
        self.open_editor(self.rows[row].src, mode=mode)

    def _preview_fix(self):
        """预览区「一键修复」：复用 _fix_suggestion 的修复动作。"""
        row = self.table.currentRow()
        if not (0 <= row < len(self.rows)):
            return
        r = self.rows[row]
        sug = self._fix_suggestion(r.message or "") if r.status == "失败" else None
        if sug:
            sug[1]()
        else:
            self.statusBar().showMessage("这条任务没有可一键修复的原因", 3000)

    def _target_bytes(self) -> int:
        """读取「压到指定大小」的目标字节数；未启用则返回 0。"""
        if not self.chk_target_size.isChecked():
            return 0
        mb = self.spin_target_mb.value()
        # 【W50·A2：MB 一律 10^6（#W18 硬口径），与 presets.MB 同源】
        return max(1, int(round(mb * 1000 * 1000)))

    def _on_quality_changed(self, val):
        self._update_quality_label()
        self._refresh_card_summaries()

    def _on_lossless_changed(self):
        # 目标体积模式开着时不允许回到无损（互斥），并说明原因。
        if self.chk_lossless.isChecked() and self.chk_target_size.isChecked():
            self.chk_lossless.setChecked(False)
            self._lossless_off_by_target = True
            self._update_target_hint()
            self._update_quality_label()
            self._refresh_card_summaries()
            return
        if self.chk_lossless.isChecked():
            self._lossless_off_by_target = False
            self._update_quality_label()
        self._refresh_card_summaries()

    def _update_quality_label(self):
        q = self.spin_quality.value()
        key = self.cmb_format.currentData()
        spec = core.FORMATS.get(key, {})
        # 禁用原因按「为什么灰」逐条常驻在标签上（W29 批2）：
        # 文档格式 → 无损格式 → 目标体积接管 → 无损模式 → 正常显示
        if spec.get("is_document"):
            self.lbl_quality.setText("质量 —（文档格式无画质参数）")
            return
        if spec.get("lossless") and key not in ("webp", "avif", "jxl"):
            self.lbl_quality.setText(
                f"质量 —（{spec['label']}本身无损，无画质参数）")
            return
        if self.chk_target_size.isChecked():
            mb = self.spin_target_mb.value()
            self.lbl_quality.setText(f"质量 自动（目标 {mb:g} MB）")
            return
        if self.chk_lossless.isChecked() and self.chk_lossless.isEnabled():
            self.lbl_quality.setText("质量 —（无损模式）")
            return
        tag = "极高" if q >= 95 else "高" if q >= 85 else "中" if q >= 70 else "低"
        self.lbl_quality.setText(f"质量 {q}（{tag}）")

    # ---------------- 文件增删 ----------------

    def choose_files(self):
        exts = " ".join(f"*{e}" for e in core.INPUT_EXTS)
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择图片", "", f"图片文件 ({exts});;所有文件 (*)")
        if files:
            self.add_paths(files)

    def choose_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if d:
            self.add_paths([d])

    def choose_outdir(self):
        d = QFileDialog.getExistingDirectory(self, "选择输出文件夹")
        if d:
            self.ed_outdir.setText(d)
            self._refresh_card_summaries()

    def _collect_images(self, path: str) -> list[str]:
        if os.path.isfile(path):
            if os.path.splitext(path)[1].lower() in core.INPUT_EXTS:
                return [path]
            return []
        if os.path.isdir(path):
            out = []
            for root, dirs, files in os.walk(path):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for f in files:
                    if os.path.splitext(f)[1].lower() in core.INPUT_EXTS:
                        out.append(os.path.join(root, f))
            return out
        return []

    def _src_label(self, path: str) -> str:
        """源文件的格式说明，如「PNG（无损·透明）」；读不出时按扩展名推断。"""
        ext = os.path.splitext(path)[1].lower()
        # 先按扩展名找已知格式
        for key, spec in core.FORMATS.items():
            if spec["ext"] == ext:
                return core.format_label(key)
        # jpeg 的扩展名有 .jpg/.jpeg 两种
        alias = {".jpg": "jpeg", ".jpeg": "jpeg", ".tif": "tiff", ".tiff": "tiff",
                 ".j2k": "jp2", ".dib": "bmp", ".ico": "png"}
        key = alias.get(ext)
        if key:
            return core.format_label(key)
        # 退而求其次：直接问 Pillow 源文件格式
        try:
            from PIL import Image
            with Image.open(path) as im:
                fmt = (im.format or "").upper()
                for k, spec in core.FORMATS.items():
                    if (spec.get("pillow") or "").upper() == fmt:
                        return core.format_label(k)
                return fmt or "—"
        except Exception:
            return ext.lstrip(".").upper() or "—"

    def _default_target_for(self, path: str) -> str:
        """这张图的目标格式（W2 ③）。

        用户动过格式 → 跟下拉框；没动过 → 带透明通道走 PNG，其余走 JPEG。
        混合队列各按各的判，不搞全队列一刀切。
        """
        if getattr(self, "_format_touched", False):
            return self.cmb_format.currentData()
        return "png" if _src_has_alpha(path) else "jpeg"

    def add_paths(self, paths):
        """把路径加进队列（拖入 / 添加文件 / 粘贴共用这一条路径）。

        返回实际新增张数；反馈走瞬时 toast（状态栏），不弹模态——
        1.3.3 ②A：拖入只入队，保留「开始处理」闸口。
        """
        existing = {r.src for r in self.rows}
        added = 0
        for p in paths:
            for img in self._collect_images(p):
                if img in existing:
                    continue
                existing.add(img)
                try:
                    size = os.path.getsize(img)
                except OSError:
                    size = 0
                self.rows.append(TaskRow(src=img, target=self._default_target_for(img),
                                        src_size=size,
                                        src_label=self._src_label(img)))
                # W123-⑥：记下源图宽高（批量并发的内存维度估算用；读头不解码）
                _alpha, sw, sh = _src_info(img)
                self.rows[-1].src_w = sw
                self.rows[-1].src_h = sh
                added += 1
        self._refresh_table()
        self.btn_start.setEnabled(bool(self.rows) and not self.active_workers)
        self._sync_run_btn_tips()
        if added:
            self.statusBar().showMessage(
                f"已添加 {added} 个文件（文件夹递归去重后）", 4000)
        else:
            self.statusBar().showMessage("没有发现可处理的图片（已去重）", 4000)
        return added

    def clear_list(self):
        if self.active_workers:
            QMessageBox.information(self, "正在处理", "请先取消当前任务再清空列表。")
            return
        self.rows.clear()
        self._refresh_table()
        self.bar.setValue(0)
        self._update_stats()
        self.btn_start.setEnabled(False)
        self._sync_run_btn_tips()
        # 1.3.3 ③：清空后没有失败可看了，收掉摘要条与失败过滤
        self._set_failed_filter(False)
        self.summaryBar.setVisible(False)

    def remove_selected(self):
        if self.active_workers:
            return
        sel = {i.row() for i in self.table.selectedIndexes()}
        if not sel:
            return
        self.rows = [r for i, r in enumerate(self.rows) if i not in sel]
        self._refresh_table()
        self.btn_start.setEnabled(bool(self.rows))
        self._sync_run_btn_tips()

    def _refresh_setup_queue(self):
        """W193 步骤②左栏文件队列：缩略图 + 文件名 + 体积/格式 + 节省%胶囊。

        行控件按队列长度增量复用；只在长度变化时重建。空队列显示空态提示。
        """
        lw = getattr(self, "setup_queue", None)
        if lw is None:
            return
        rows = self.rows
        widgets = getattr(self, "_sq_widgets", [])
        if len(widgets) != len(rows):
            lw.clear()
            widgets = []
            for _ in rows:
                item = QListWidgetItem(lw)
                w = QFrame()
                w.setObjectName("setupQueueRow")
                w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
                h = QHBoxLayout(w)
                h.setContentsMargins(8, 6, 8, 6)
                h.setSpacing(8)
                th = QLabel()
                th.setObjectName("sqThumb")
                th.setFixedSize(38, 38)
                th.setAlignment(Qt.AlignmentFlag.AlignCenter)
                h.addWidget(th)
                col = QVBoxLayout()
                col.setContentsMargins(0, 0, 0, 0)
                col.setSpacing(1)
                nm = QLabel()
                nm.setObjectName("sqName")
                mt = QLabel()
                mt.setObjectName("sqMeta")
                col.addWidget(nm)
                col.addWidget(mt)
                h.addLayout(col, 1)
                chip = QLabel()
                chip.setProperty("chip", "wait")
                h.addWidget(chip, 0, Qt.AlignmentFlag.AlignVCenter)
                item.setSizeHint(QSize(0, 56))
                lw.setItemWidget(item, w)
                widgets.append((w, th, nm, mt, chip))
            self._sq_widgets = widgets
        for i, r in enumerate(rows):
            _w, th, nm, mt, chip = widgets[i]
            nm.setText(os.path.basename(r.src))
            nm.setToolTip(r.src)
            fmt = (core.format_label(r.target).split("（")[0].strip()
                   if r.target else "自动")
            meta = f"{fmt} · {human_size(r.src_size)}"
            if r.dst_size and r.status == "完成":
                meta += f" → {human_size(r.dst_size)}"
            mt.setText(meta)
            th.setPixmap(self._sq_thumb(r.src))
            status = r.status
            if status == "完成":
                if r.src_size and r.dst_size and r.src_size > r.dst_size:
                    text = f"{(1 - r.dst_size / r.src_size) * 100:.0f}%"
                    cc = "ok"
                else:
                    text, cc = "完成", "ok"
            elif status in ("失败",):
                text, cc = "失败", "error"
            elif status in ("已跳过",):
                text, cc = "跳过", "warn"
            elif status in ("处理中", "合并中"):
                text, cc = "处理中", "run"
            elif status == "已取消":
                text, cc = "取消", "wait"
            else:
                text, cc = "等待", "wait"
            if chip.text() != text:
                chip.setText(text)
            self._set_chip(chip, cc)
        empty = getattr(self, "setup_empty", None)
        if empty is not None:
            empty.setVisible(not rows)
        lw.setVisible(bool(rows))

    def _sq_thumb(self, path: str) -> QPixmap:
        """W193 队列缩略图（38×38 圆角）；非图片 / 读取失败画扩展名占位。"""
        try:
            key = (path, os.path.getmtime(path))
        except OSError:
            key = (path, 0)
        cache = getattr(self, "_sq_thumbs", None)
        if cache is None:
            self._sq_thumbs = cache = {}
        if len(cache) > 500:
            cache.clear()
        if key in cache:
            return cache[key]
        pm = QPixmap(path)
        if pm.isNull():
            out = QPixmap(38, 38)
            out.fill(Qt.GlobalColor.transparent)
            p = QPainter(out)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(_token_color("bg-sunken", "#eceef3")))
            p.drawRoundedRect(0, 0, 38, 38, 8, 8)
            p.setPen(QColor(_token_color("fg-muted", "#6b7488")))
            f = p.font()
            f.setPixelSize(10)
            p.setFont(f)
            ext = os.path.splitext(path)[1].lstrip(".").upper()[:3] or "FILE"
            p.drawText(QRect(0, 0, 38, 38), Qt.AlignmentFlag.AlignCenter, ext)
            p.end()
        else:
            scaled = pm.scaled(
                38, 38, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation)
            out = QPixmap(38, 38)
            out.fill(Qt.GlobalColor.transparent)
            p = QPainter(out)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(0, 0, 38, 38), 8, 8)
            p.setClipPath(clip)
            p.drawPixmap((38 - scaled.width()) // 2,
                         (38 - scaled.height()) // 2, scaled)
            p.end()
        cache[key] = out
        return out

    def _update_stats(self):
        """刷新顶部的统计概览卡片。"""
        # 口径统一走 _stat_totals()（单一真源），别在这里另算一遍
        t = self._stat_totals()
        n = t["n"]
        done = t["done"]
        failed = t["failed"]
        src_total = t["src_total"]
        dst_total = t["dst_total"]
        # 成功但有偏离的张数（已缩小 / 未压到目标）——汇总区也要看得见
        dev = t["dev"]

        cap = f"{done} 已完成" if n else "尚未添加"
        if failed:
            cap = f"{done} 完成 · {failed} 失败"
        if dev:
            cap = f"{cap} · {dev} 张需注意"
        self.stat_files.set_value(str(n), cap)
        self.stat_src.set_value(human_size(src_total) if src_total else "—",
                                "队列源文件合计")
        self.stat_dst.set_value(human_size(dst_total) if dst_total else "—",
                                "已产出" if dst_total else "等待处理")
        if src_total and dst_total:
            pct = (1 - dst_total / src_total) * 100
            self.stat_saved.set_value(f"{pct:.1f}%",
                                      f"省 {human_size(src_total - dst_total)}")
        else:
            self.stat_saved.set_value("—", "等待处理")

        # W71 批3（清单3.2）：步骤① 队列上方内联小字，空队列整行隐藏
        if n:
            txt = f"{n} 张"
            if src_total:
                txt += f" · 源 {human_size(src_total)}"
            if src_total and dst_total:
                txt += f" · 节省 {pct:.1f}%"
            else:
                txt += " · 节省 —"
            self.lbl_inline_stat.setText(txt)
            self.lbl_inline_stat.setVisible(True)
        else:
            self.lbl_inline_stat.setVisible(False)

        # 1.3.3 ③：完成摘要条跟着统计一起刷新（批跑完原地给结论）
        self._update_summary_bar()

        # W71 批3（清单3.6③）→ W105⑧a：数据段普通文本，动作段唯一链接
        brief = getattr(self, "lbl_queue_brief", None)
        if brief is not None:
            act = getattr(self, "btn_queue_action", None)
            if n:
                src_bit = (f" · 源 {human_size(src_total)}"
                           if src_total else "")
                brief.setText(f"{n} 张{src_bit} ·")
                if act is not None:
                    act.setText("改图 ›")
            else:
                brief.setText("还没添加图片 ·")
                if act is not None:
                    act.setText("去添加 ›")

        # W193：步骤②左栏文件队列跟着队列变化刷新
        self._refresh_setup_queue()

        # W71 批3（清单3.1）：步骤③ 结果队列只读副本 + 完成态
        # （构建期 right_pane 先于 page2，此时结果表尚未创建）
        if not hasattr(self, "table_result"):
            return
        self.table_result.setRowCount(n)
        for i, r in enumerate(self.rows):
            self.table_result.setItem(
                i, 0, QTableWidgetItem(os.path.basename(r.src)))
            self.table_result.setItem(
                i, 1, QTableWidgetItem(r.src_label or "—"))
            self.table_result.setItem(
                i, 2, QTableWidgetItem(core.format_label(r.target)))
            self.table_result.setItem(i, 3, QTableWidgetItem(r.status))
            # W100：状态格带提示——完成行双击看结果/右键开目录，失败行写原因
            if r.status == "完成" and r.dst and not core.FORMATS.get(
                    r.target, {}).get("is_document"):
                self.table_result.item(i, 3).setToolTip(
                    "双击查看缩小后的图片；右键可打开所在文件夹")
            elif r.status == "失败" and r.message:
                self.table_result.item(i, 3).setToolTip(r.message)
            self.table_result.setItem(
                i, 4, QTableWidgetItem(human_size(r.src_size)))
            self.table_result.setItem(
                i, 5, QTableWidgetItem(human_size(r.dst_size)
                                       if r.dst_size else "—"))
            if r.src_size and r.dst_size and r.status == "完成":
                rpct = (1 - r.dst_size / r.src_size) * 100
                self.table_result.setItem(
                    i, 6, QTableWidgetItem(f"{rpct:.0f}%"))
            else:
                self.table_result.setItem(i, 6, QTableWidgetItem("—"))
            # W215：主图体检列（未勾选/未跑显示「—」）
            self.table_result.setItem(
                i, 7, self._check_item(getattr(r, "check_result", None)))
        finished = n > 0 and (done + failed) == n
        if getattr(self, "btn_deep_check", None) is not None:
            settled = sum(1 for r in self.rows
                          if r.status in ("完成", "失败", "已跳过", "已取消"))
            self.btn_deep_check.setEnabled(
                bool(n) and settled == n and not self.active_workers
                and getattr(self, "_deep_task", None) is None)
        if finished and src_total and dst_total:
            self.lbl_done_summary.setText(
                f"完成 {done} 张 · 失败 {failed} 张 · 节省 "
                f"{(1 - dst_total / src_total) * 100:.1f}%"
                f"（省 {human_size(src_total - dst_total)}）")
        elif finished:
            self.lbl_done_summary.setText(
                f"完成 {done} 张 · 失败 {failed} 张")
        else:
            self.lbl_done_summary.setText("")
        self.btn_summary_run.setVisible(finished)
        self.btn_summary_run.setEnabled(self.btn_summary.isEnabled())

    # ---------------- 1.3.3 ③：完成摘要条 ----------------

    def _stat_totals(self) -> dict:
        """统计口径单一真源。

        顶部统计卡 / 队列上方内联小字 / 结果表 / ③ 完成摘要条都从这里取数，
        免得同一个「完成数」在两处各算一遍、彼此打架。
        """
        rows = self.rows
        done = sum(1 for r in rows if r.status == "完成")
        failed = sum(1 for r in rows if r.status == "失败")
        skipped = sum(1 for r in rows if r.status == "已跳过")
        src_total = sum(r.src_size for r in rows)
        dst_total = sum(r.dst_size for r in rows if r.status == "完成")
        # 成功但有偏离的张数（已缩小 / 未压到目标）
        dev = sum(1 for r in rows
                  if r.status == "完成" and _deviation(r.message))
        # 产出比源还大的张数（要看得见，别让用户以为「越大越好」）
        enlarged = sum(1 for r in rows
                       if r.status == "完成" and r.src_size > 0
                       and r.dst_size > r.src_size)
        return {"n": len(rows), "done": done, "failed": failed,
                "skipped": skipped, "src_total": src_total,
                "dst_total": dst_total, "dev": dev, "enlarged": enlarged}

    def _set_chip(self, label: QLabel, chip: str):
        """换胶囊颜色（QLabel 的动态属性变了要重新 polish 才生效）。"""
        if label.property("chip") == chip:
            return
        label.setProperty("chip", chip)
        label.style().unpolish(label)
        label.style().polish(label)
        label.update()

    def _update_summary_bar(self):
        """刷新 ③ 完成摘要条：批跑完原地给结论 + 三个动作。

        只在「这一批全部落定（完成/失败/跳过）」时出现；中途不抢位置。
        """
        bar = getattr(self, "summaryBar", None)
        if bar is None:
            return
        t = self._stat_totals()
        n, done, failed = t["n"], t["done"], t["failed"]
        settled = done + failed + t["skipped"]
        if not n or settled < n or self.active_workers:
            bar.setVisible(False)
            return
        if failed:
            self._set_chip(self.chip_summary, "error")
            self.chip_summary.setText("有失败")
        else:
            self._set_chip(self.chip_summary, "ok")
            self.chip_summary.setText("完成")
        bits = [f"成功 {done} 张"]
        if t["skipped"]:
            bits.append(f"跳过 {t['skipped']} 张")
        if t["src_total"] and t["dst_total"]:
            pct = (1 - t["dst_total"] / t["src_total"]) * 100
            bits.append(f"源 {human_size(t['src_total'])} → "
                        f"{human_size(t['dst_total'])}（省 {pct:.0f}%）")
        elif t["src_total"]:
            bits.append(f"源 {human_size(t['src_total'])}")
        if t["enlarged"]:
            bits.append(f"已放大 {t['enlarged']} 张")
        if t["dev"]:
            bits.append(f"{t['dev']} 张需注意")
        self.lbl_summary.setText(" · ".join(bits))
        # 失败胶囊（可点＝只看失败行）；没有失败就不占位置
        self.chip_fail.setVisible(failed > 0)
        self.chip_fail.setText(f"失败 {failed} 张")
        self.btn_summary_retry.setEnabled(failed > 0)
        bar.setVisible(True)

    def _batch_out_target(self) -> tuple[str, str]:
        """本批产物在哪儿 → (根目录, 要高亮的子目录名)。

        - 产物分散在多个目录 → 取公共父目录（用户从那儿自己挑）；
        - 根目录名是「平台_条目_时间戳」形式的本批强制子目录 → 打开它的上一级
          并在资源管理器里高亮它（D7 批次目录口径）；
        - 本批还没产出 → 退回设置里的输出目录。
        """
        dirs: list[str] = []
        for r in self.rows:
            if r.status == "完成" and r.dst:
                d = os.path.dirname(os.path.abspath(r.dst))
                if d and d not in dirs:
                    dirs.append(d)
        if not dirs:
            d = self.ed_outdir.text().strip()
            return (d, "") if d else ("", "")
        if len(dirs) == 1:
            root = dirs[0]
        else:
            try:
                root = os.path.commonpath(dirs)
            except ValueError:      # 跨盘符时 commonpath 报错，退回第一个
                root = dirs[0]
        root = root.rstrip("\\/")
        base = os.path.basename(root)
        if base and _is_batch_subdir(base):
            return os.path.dirname(root), base
        return root, ""

    def _open_batch_outdir(self):
        """摘要条上的「打开输出目录」：定位到批次目录时顺便高亮它。"""
        root, sub = self._batch_out_target()
        if not root:
            self.statusBar().showMessage("还没有输出目录：先在右边设置一个", 4000)
            return
        target = os.path.join(root, sub) if sub else root
        if not os.path.isdir(target):
            self._open_dir(root)
            return
        if sub and sys.platform.startswith("win"):
            try:
                subprocess.Popen(["explorer.exe", f"/select,{target}"])
                return
            except Exception:      # noqa: BLE001 —— explorer 拉不起来就退回普通打开
                pass
        self._open_dir(target)

    def _export_manifest(self):
        """把本批每张图的状态、原因与输出路径写成清单文件，放进输出目录。"""
        root, sub = self._batch_out_target()
        if not root:
            self.statusBar().showMessage("还没有输出目录：先在右边设置一个", 4000)
            return
        outdir = os.path.join(root, sub) if sub else root
        if not os.path.isdir(outdir):
            outdir = root
        path = os.path.join(
            outdir, f"nkart_manifest_{time.strftime('%Y%m%d_%H%M%S')}.csv")
        try:
            import checker
            with open(path, "w", encoding="utf-8-sig", newline="") as fh:
                w = csv.writer(fh)
                # W215：体检 5 列（最长边/比例/白底/占比(不判)/文字数）+ 结论列
                w.writerow(["源文件", "源路径", "状态", "失败原因", "输出路径",
                            "源大小", "输出大小", "体检结论", "最长边",
                            "比例", "白底", "占比(不判)", "文字数"])
                for r in self.rows:
                    reason = ""
                    if r.status == "失败":
                        # 清单里给「人话原因 + 原始信息」：人话好懂，
                        # 原始信息留着以后好查（一个字都不丢）
                        raw = (r.message or "").strip()
                        reason = _failure_reason_advice(r.message)[0]
                        if raw:
                            reason = f"{reason}｜原始：{raw[:300]}"
                    chk = getattr(r, "check_result", None)
                    if chk:
                        crow = checker.report_row(chk)
                        icon = chk.get("icon", "·")
                        if chk.get("verdict") == "PASS":
                            concl = f"{icon}通过"
                        else:
                            _rs = chk.get("reasons") or []
                            concl = f"{icon}" + (
                                "；".join(_rs) if _rs
                                else str(chk.get("verdict", "")))
                        edge_txt = (f"{crow['long_edge']} "
                                    f"({crow['long_edge_status']})")
                        ratio_txt = crow["ratio_status"] or "—"
                        white_txt = crow["white_status"] or "—"
                        share_txt = crow["white_share"] or "—"
                        text_txt = (str(crow["text_count"])
                                    if crow.get("text_count") != "" else "未检")
                    else:
                        concl, edge_txt, ratio_txt = "未体检", "—", "—"
                        white_txt, share_txt, text_txt = "—", "—", "—"
                    w.writerow([os.path.basename(r.src or ""), r.src or "",
                                r.status, reason, r.dst or "",
                                human_size(r.src_size),
                                human_size(r.dst_size) if r.dst_size else "",
                                concl, edge_txt, ratio_txt, white_txt,
                                share_txt, text_txt])
        except OSError as exc:
            QMessageBox.warning(self, "导出清单失败", f"写不进 {path}：\n{exc}")
            return
        self.statusBar().showMessage(f"清单已导出：{path}", 8000)

    def _retry_failed(self):
        """只重跑失败的那几张（已完成的原样不动）。"""
        if self.active_workers:
            QMessageBox.information(
                self, "正在处理", "请先等当前任务跑完或点「取消」，再重试失败项。")
            return
        q = getattr(self, "_queue", None)
        if q is None:
            self.statusBar().showMessage("这批还没跑过，没有可重试的失败项", 4000)
            return
        n = 0
        for i, r in enumerate(self.rows):
            if r.status != "失败":
                continue
            task = q.task_for_row(i)
            if task is None:
                continue
            task.state = batch_queue.WAITING
            task.attempts = 0        # 给它一份完整的重试额度
            task.error = ""
            task.finished_at = 0
            r.status = "排队中"
            r.message = ""
            r.progress = 0.0
            r.dst_size = 0
            n += 1
        if not n:
            self.statusBar().showMessage("没有可重试的失败项", 4000)
            return
        q.resume()
        self._cancel_requested = False
        self._set_failed_filter(False)
        self._refresh_table()
        self.statusBar().showMessage(f"重试 {n} 张失败图…", 4000)
        self._pump_queue()

    def _locate_failed(self):
        """失败胶囊＝「只看失败行」：过滤表格 + 选中第一条 + 状态栏给原因。

        再点一次恢复显示全部行。
        """
        if self._failed_only:
            self._set_failed_filter(False)
            self.statusBar().showMessage("已显示全部行", 3000)
            return
        failed = [i for i, r in enumerate(self.rows) if r.status == "失败"]
        if not failed:
            self.statusBar().showMessage("本批没有失败项", 3000)
            return
        self._set_failed_filter(True)
        self.table.selectRow(failed[0])
        r = self.rows[failed[0]]
        reason, advice = _failure_reason_advice(r.message)
        self.statusBar().showMessage(
            f"只看失败行（{len(failed)} 张）——{os.path.basename(r.src)}："
            f"{reason}。建议：{advice}", 0)

    def _set_failed_filter(self, on: bool):
        """表格「只看失败行」开关。"""
        self._failed_only = bool(on)
        self._apply_failed_filter()

    def _apply_failed_filter(self):
        """按 _failed_only 隐藏非失败行（表格重建后要重刷一次）。"""
        if not getattr(self, "_failed_only", False):
            # 关掉过滤时要把之前藏起来的行放回来（表格重建后行数也变了）
            for i in range(self.table.rowCount()):
                self.table.setRowHidden(i, False)
            return
        for i, r in enumerate(self.rows):
            if i < self.table.rowCount():
                self.table.setRowHidden(i, r.status != "失败")

    def _refresh_table(self):
        self.table.setRowCount(len(self.rows))
        self._update_empty_state()          # 1.3.3 ②B：空队列显示预设磁贴
        for i, r in enumerate(self.rows):
            self.table.setItem(i, 0, QTableWidgetItem(os.path.basename(r.src)))
            if r.dst:
                self.table.item(i, 0).setToolTip(r.dst)
            # 源格式
            self.table.setItem(i, 1, QTableWidgetItem(r.src_label or "—"))
            if r.src_label:
                self.table.item(i, 1).setToolTip(r.src_label)
            # 目标格式（带类型说明）
            self.table.setItem(i, 2, QTableWidgetItem(
                core.format_label(r.target)))
            desc = core.format_desc(r.target)
            if desc:
                self.table.item(i, 2).setToolTip(
                    f"{core.FORMATS.get(r.target, {}).get('label', r.target)}"
                    f" — {desc}")
            self.table.setItem(i, 4, QTableWidgetItem(human_size(r.src_size)))
            # 状态 / 输出大小 / 节省 三列带 tooltip（失败原因、是否达标），
            # 和处理过程中的 _update_row 共用一套逻辑，
            # 否则整表重建（加图、清空）后失败提示会被冲掉
            self._update_row(i)
        self.btn_start.setEnabled(bool(self.rows) and not self.active_workers)
        self._sync_run_btn_tips()
        self._update_stats()
        # W100：队列增删/重建后刷新「原图 W × H」提示
        self._update_dim_hint()
        # 1.3.3 ③：表格重建后，「只看失败行」的隐藏态要重新刷一次
        self._apply_failed_filter()

    def _saved_text(self, r: TaskRow) -> str:
        if not r.dst_size or not r.src_size:
            return "—"
        saved = r.src_size - r.dst_size
        pct = (1 - r.dst_size / r.src_size) * 100
        if saved > 0:
            return f"↓ {human_size(saved)} ({pct:.0f}%)"
        return f"↑ {human_size(-saved)}"

    # ---------------- 执行 ----------------

    def _out_dir_for(self, src: str) -> str:
        if self.chk_same_dir.isChecked():
            return os.path.dirname(os.path.abspath(src))
        d = self.ed_outdir.text().strip()
        return d or os.path.dirname(os.path.abspath(src))

    def _open_output_dir(self):
        """W47：在资源管理器打开最近一次成功批次的输出目录。"""
        d = getattr(self, "_last_outdir", "")
        if not d:
            return
        self._open_dir(d)

    # ---- W100：③结果表快速查看 / 打开所在文件夹 ----
    def _open_dir(self, d: str):
        """在资源管理器打开目录 d（W47 打开输出目录与行右键共用）。"""
        if not os.path.isdir(d):
            QMessageBox.information(
                self, "打开输出文件夹", f"输出文件夹不存在：\n{d}")
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(d)):
            QMessageBox.warning(
                self, "打开输出文件夹", f"打不开这个文件夹：\n{d}")

    def _result_row_viewable(self, r: TaskRow):
        """该行输出能否在「看图 / 编辑」窗口打开 → (可以, 说清为什么)。"""
        if r.status not in ("完成", "已并入 PDF"):
            return False, "这一行还没有产出"
        if not r.dst:
            return False, "没有输出文件记录"
        if core.FORMATS.get(r.target, {}).get("is_document"):
            return False, "PDF 不能在看图窗口打开"
        if not os.path.exists(r.dst):
            return False, f"输出文件不存在：{r.dst}"
        return True, ""

    def _open_result_row(self, item):
        """W100：双击③结果表行 → 打开该行输出图（看图页）。"""
        row = item.row() if hasattr(item, "row") else int(item)
        if not (0 <= row < len(self.rows)):
            return
        ok, why = self._result_row_viewable(self.rows[row])
        if not ok:
            self.statusBar().showMessage(why, 5000)
            logging.warning("W100 查看结果跳过（%s）：%s",
                            self.rows[row].src, why)
            return
        self.open_editor(self.rows[row].dst, "view")

    def _result_context_menu(self, pos):
        """W100：③结果表右键——查看结果 / 打开所在文件夹（不可用则置灰）。"""
        row = self.table_result.indexAt(pos).row()
        r = self.rows[row] if 0 <= row < len(self.rows) else None
        ok = bool(r) and self._result_row_viewable(r)[0]
        d = os.path.dirname(r.dst) if (r and r.dst) else ""
        can_dir = bool(d) and os.path.isdir(d)
        menu = QMenu(self)
        act_view = menu.addAction("查看结果（看图）")
        act_view.setEnabled(ok)
        act_dir = menu.addAction("打开所在文件夹")
        act_dir.setEnabled(can_dir)
        chosen = menu.exec(self.table_result.viewport().mapToGlobal(pos))
        if chosen is act_view and ok:
            self._open_result_row(row)
        elif chosen is act_dir and can_dir:
            self._open_dir(d)

    def _sync_run_btn_tips(self):
        """开始 / 取消按钮的 tooltip 跟着状态走（W29 批2：灰着也要说为什么）。"""
        if self.active_workers:
            self.btn_start.setToolTip("正在处理中…等本批跑完再开始下一批")
            if getattr(self, "_cancel_requested", False):
                self.btn_cancel.setToolTip("已请求取消：等在跑的收尾，已完成的保留")
            else:
                self.btn_cancel.setToolTip(
                    "取消本批：已处理完的照常保留，正在跑的会在安全点停下")
        elif self.rows:
            self.btn_start.setToolTip("开始处理队列里的全部图片")
            self.btn_cancel.setToolTip("当前没有正在处理的任务")
        else:
            self.btn_start.setToolTip(
                "先添加图片：把文件拖进上方虚线框，或点「添加文件」")
            self.btn_cancel.setToolTip("当前没有正在处理的任务")

    # ---------------- W14 第3阶段：平台预设 / 比例适配 / 队列容错 ----------------

    def _build_card_platform(self) -> QGroupBox:
        """W14 N1/N2/N4：平台预设 + 比例适配 + 失败重试（常驻卡，不进高级折叠）。"""
        box = QGroupBox()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(6)

        row1 = QHBoxLayout()
        self.btn_platform = QToolButton()
        self.btn_platform.setText("选择预设 ▾")
        self.btn_platform.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_platform.setMinimumHeight(30)
        self._custom = {}
        self._preset_keys = []
        self._platform_menu = QMenu(self.btn_platform)
        self.btn_platform.setMenu(self._platform_menu)
        self._rebuild_platform_menu()
        row1.addWidget(self.btn_platform)
        row1.addStretch(1)
        lay.addLayout(row1)

        self.lbl_platform_hint = QLabel("未选择：按当前界面配置导出")
        self.lbl_platform_hint.setWordWrap(True)
        lay.addWidget(self.lbl_platform_hint)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("比例适配"))
        self.cmb_fit_mode = QComboBox()
        self.cmb_fit_mode.addItem("四边延伸（边缘像素外扩）", "edge")
        self.cmb_fit_mode.addItem("模糊背景（放大模糊铺底）", "blur")
        self.cmb_fit_mode.addItem("智能裁切（保住主体）", "crop")
        self.cmb_fit_mode.setEnabled(False)
        self.cmb_fit_mode.setToolTip(
            "选择平台预设后可用：目标比例与原图不同时怎么补——只补比例，不拉伸")
        row2.addWidget(self.cmb_fit_mode, 1)
        # W45 批4：比例适配按 D9 归高级（Chief「其余高级项」点名）——
        # 整行入 _adv_widgets，简单模式隐去，行内标签随行一起走。
        lay.addWidget(self._adv_wrap(row2))

        self.chk_retry = QCheckBox("失败自动重试 1 次")
        self.chk_retry.setChecked(True)
        self.chk_retry.setToolTip(
            "普通失败自动重试 1 次，仍失败就标「失败」继续下一张；损坏文件不重试，直接跳过并在汇总里列出")
        lay.addWidget(self.chk_retry)
        return box

    def _summary_platform(self) -> str:
        """平台预设卡的折叠摘要行。"""
        keys = getattr(self, "_preset_keys", [])
        if not keys:
            return "未选择（按当前界面配置）"
        fit = self.cmb_fit_mode.currentData() if self.cmb_fit_mode.isEnabled() else ""
        fit_name = {"edge": "四边延伸", "blur": "模糊背景", "crop": "智能裁切"}.get(fit, "")
        if len(keys) == 1:
            p = presets.params_for(keys[0], self._custom)
            bits = [f"{p.get('platform')} {p.get('scene')}",
                    f"{p['width']}×{p['height']}",
                    (p.get("format") or "").upper()]
            if p.get("max_bytes"):
                bits.append(f"≤{human_size(p['max_bytes'])}")
            if fit_name:
                bits.append(fit_name)
            return " · ".join(bits)
        return f"已选 {len(keys)} 个预设（多平台导出）" + (f" · {fit_name}" if fit_name else "")

    def _rebuild_platform_menu(self):
        """按 GROUP_ORDER 重建预设菜单（含自定义组与通用项）。"""
        import json
        try:
            raw = self.settings.value("custom_presets", "")
            self._custom = json.loads(raw) if raw else {}
        except Exception:
            self._custom = {}
        self._platform_menu.clear()
        checked = list(getattr(self, "_preset_keys", []))
        for gname, keys_g in presets.grouped(self._custom).items():
            if not keys_g:          # 空组（如无条目时的「通用」）不显示
                continue
            head = self._platform_menu.addAction(f"【{gname}】")
            head.setEnabled(False)
            for key in keys_g:
                try:
                    p = presets.params_for(key, self._custom)
                except Exception:
                    continue
                fmt = (p.get("format") or "").upper() or "跟随当前"
                bits = [p.get("scene") or gname, f"{p['width']}×{p['height']}", fmt]
                if p.get("max_bytes"):
                    bits.append(f"≤{human_size(p['max_bytes'])}")
                act = self._platform_menu.addAction(" · ".join(bits))
                act.setCheckable(True)
                act.setData(key)
                tip = p.get("tip") or ""
                if p.get("source"):
                    tip += f"\n出处：{p['source']}"
                if p.get("updated"):
                    tip += f"（{p['updated']}）"
                act.setToolTip(tip)
                act.triggered.connect(lambda _c=False, k=key: self._on_platform_action(k))
            self._platform_menu.addSeparator()
        gen = self._platform_menu.addAction("不套用平台规范（按当前界面配置）")
        gen.setCheckable(True)
        gen.setData("")
        gen.triggered.connect(lambda _c=False: self._on_platform_action(""))
        self._platform_menu.addSeparator()
        save = self._platform_menu.addAction("保存当前配置为自定义预设…")
        save.triggered.connect(self._save_custom_preset)
        clr = self._platform_menu.addAction("清除自定义预设")
        clr.triggered.connect(self._clear_custom_presets)
        # 恢复勾选态（重建后）
        for a in self._platform_menu.actions():
            if a.isCheckable() and a.data() and a.data() in checked:
                a.setChecked(True)

    def _on_platform_action(self, key: str):
        """菜单勾选变化：预设可多选，通用项与预设互斥。"""
        acts = [a for a in self._platform_menu.actions() if a.isCheckable()]
        if not key:
            for a in acts:
                if a.data():
                    a.setChecked(False)
        else:
            for a in acts:
                if not a.data():
                    a.setChecked(False)
        self._preset_keys = sorted(
            a.data() for a in acts if a.data() and a.isChecked())
        self._on_platform_changed()

    def _on_platform_changed(self):
        """预设选择变化：自动填参 + 提示行 + 适配开关（N1）。"""
        keys = self._preset_keys
        self.btn_platform.setText(f"预设（{len(keys)}）▾" if keys else "选择预设 ▾")
        if not keys:
            self.lbl_platform_hint.setText("未选择：按当前界面配置导出")
            self.lbl_platform_hint.setToolTip("")
            self.cmb_fit_mode.setEnabled(False)
            self.cmb_fit_mode.setToolTip(
                "选择平台预设后可用：目标比例与原图不同时怎么补——只补比例，不拉伸")
            return
        self._loading_preset = True
        try:
            self._apply_platform_params(presets.params_for(keys[-1], self._custom))
        finally:
            self._loading_preset = False
        if len(keys) == 1:
            p = presets.params_for(keys[0], self._custom)
            bits = [p.get("platform"), p.get("scene"),
                    f"{p['width']}×{p['height']}", (p.get("format") or "").upper()]
            if p.get("max_bytes"):
                bits.append(f"≤{human_size(p['max_bytes'])}")
            if p.get("min_edge"):
                bits.append(f"源图最短边建议 ≥{p['min_edge']}")
            self.lbl_platform_hint.setText(
                " · ".join(str(b) for b in bits if b))
            tip = p.get("tip") or ""
            if p.get("source"):
                tip += f"\n出处：{p['source']}"
            self.lbl_platform_hint.setToolTip(tip)
        else:
            self.lbl_platform_hint.setText(
                f"已选 {len(keys)} 个预设（多平台导出，文件名带预设后缀）")
            self.lbl_platform_hint.setToolTip("\n".join(
                f"• {presets.params_for(k, self._custom).get('tip') or k}"
                for k in keys))
        needs = any(presets.params_for(k, self._custom).get("fit_needed")
                    for k in keys)
        self.cmb_fit_mode.setEnabled(needs)
        self.cmb_fit_mode.setToolTip(
            "目标比例与原图不同时按此补边/裁切——只补比例，不拉伸"
            if needs else "所选预设比例与源图一致，无需补比例")

    def _apply_platform_params(self, p: dict):
        """把预设参数填进界面（用户仍可手改）。"""
        fmt = p.get("format")
        if fmt:
            idx = self.cmb_format.findData(fmt)
            if idx >= 0:
                self.cmb_format.setCurrentIndex(idx)
        # 【W50·A2：MB 口径一律 10^6（#W18 硬口径），与 presets MB 同源】
        mb = (p.get("max_bytes") or 0) / (1000 * 1000)
        if mb:
            self.chk_target_size.setChecked(True)
            self.spin_target_mb.setValue(max(1, round(mb)))
        else:
            # 【W50·M2：预设没有目标体积 → 复位勾选，不沿用上一预设的 5.0MB】
            self.chk_target_size.setChecked(False)
        if p.get("width") and p.get("height"):
            self.chk_fix_size.setChecked(True)
            # W100：预设要的是精确值，写入时屏蔽锁比例联动改写另一边
            self.spin_width.blockSignals(True)
            self.spin_height.blockSignals(True)
            try:
                self.spin_width.setValue(int(p["width"]))
                self.spin_height.setValue(int(p["height"]))
            finally:
                self.spin_width.blockSignals(False)
                self.spin_height.blockSignals(False)
        # W80：透明填充恒为白 #FFFFFF、锁比例恒开，原透明色输入与锁比例
        # 勾选的回填随「尺寸与裁剪」删除。
        if p.get("fit_needed"):
            self.cmb_fit_mode.setCurrentIndex(0)

    def _preset_active(self) -> bool:
        return bool(getattr(self, "_preset_keys", []))

    def _save_custom_preset(self):
        """把当前界面配置存成「自定义」组里的一条预设。"""
        import json
        if not self.chk_fix_size.isChecked():
            QMessageBox.information(
                self, "先勾选固定尺寸",
                "自定义预设要记录目标宽高，请先勾选「固定尺寸」再保存。")
            return
        name, ok = QInputDialog.getText(
            self, "保存自定义预设", "预设名称（显示在菜单里）：",
            text="我的预设")
        if not ok or not name.strip():
            return
        key = "custom_" + "".join(
            c for c in name.strip() if c.isalnum() or c in "-_")[:24]
        if not key.strip("custom_"):
            key = f"custom_{len(self._custom) + 1}"
        data = {
            "key": key, "platform": "自定义", "scene": name.strip(),
            "width": int(self.spin_width.value()),
            "height": int(self.spin_height.value()),
            "format": self.cmb_format.currentData() or "",
            "max_bytes": int(self._target_bytes() or 0),
            "min_edge": 0,
            # W80：透明填充恒为白 #FFFFFF，原透明色输入随卡删除
            "white_bg": True,
            "fit_needed": True,
            "tip": "自定义预设（来自当前界面配置，平台规则请以官方文档为准）",
            "source": "", "updated": "",
        }
        errs = []
        if data["width"] <= 0 or data["height"] <= 0:
            errs.append("目标宽高必须为正（先勾选固定尺寸并填好宽高）")
        if data["max_bytes"] < 0:
            errs.append("体积上限不能为负")
        if errs:
            QMessageBox.warning(self, "预设不合法", "\n".join(errs))
            return
        self._custom[key] = data
        try:
            self.settings.setValue(
                "custom_presets",
                json.dumps(self._custom, ensure_ascii=False))
        except Exception:
            pass
        if key not in self._preset_keys:
            self._preset_keys.append(key)
        self._rebuild_platform_menu()
        self._on_platform_changed()

    def _clear_custom_presets(self):
        import json
        self._custom = {}
        try:
            self.settings.setValue("custom_presets", "")
        except Exception:
            pass
        self._preset_keys = [k for k in self._preset_keys
                             if not k.startswith("custom_")]
        self._rebuild_platform_menu()
        self._on_platform_changed()

    # ---- W14 N1/N2：批计划（多预设展开 + 只缩不放） ----

    def _preset_overrides(self, key: str, fit_mode: str) -> dict:
        p = presets.params_for(key, self._custom)
        o = {}
        if p.get("format"):
            o["target"] = p["format"]
        if p.get("width") and p.get("height"):
            o["target_width"] = int(p["width"])
            o["target_height"] = int(p["height"])
        if p.get("max_bytes"):
            o["target_bytes"] = int(p["max_bytes"])
        if p.get("white_bg"):
            o["background"] = "#FFFFFF"
        o["keep_ratio"] = True          # N3：预设下默认不拉伸
        if fit_mode:
            o["fit_mode"] = fit_mode
        return o

    def _n3_enlarged(self, combos, fit_mode: str) -> dict:
        """只缩不放（N3）：目标任一边大于源图即会放大。

        返回 {(row, key): (sw, sh, pw, ph)}；适配动作 = 按原尺寸输出。
        """
        import fit as fit_mod
        out = {}
        for (i, k) in combos:
            r = self.rows[i]
            if k:
                p = presets.params_for(k, self._custom)
                pw = int(p.get("width") or 0)
                ph = int(p.get("height") or 0)
            else:
                # 【W50·N3/U2：手动链路（非预设）目标来自界面固定尺寸，
                # 没勾固定尺寸 = 不拦，和预设分支同一把尺】
                pw = self.spin_width.value() if self.chk_fix_size.isChecked() else 0
                ph = self.spin_height.value() if self.chk_fix_size.isChecked() else 0
            if not pw or not ph:
                continue
            try:
                sw, sh = core.read_size(r.src)
            except Exception:
                continue
            _w, _h, enlarged = fit_mod.clamp_no_upscale(sw, sh, pw, ph)
            if enlarged:
                out[(i, k)] = (sw, sh, pw, ph)
        return out

    def _ask_enlarge(self, enlarged: dict) -> str:
        """N3 拦截：一次弹窗决定整批。返回 adapt / scale / cancel。"""
        lines = []
        for idx, ((i, k), (sw, sh, pw, ph)) in enumerate(enlarged.items()):
            if idx >= 6:
                lines.append(f"… 另有 {len(enlarged) - 6} 张同样会放大")
                break
            name = os.path.basename(self.rows[i].src or '')
            tag = f"（{k}）" if k else ""
            lines.append(f"• {name}{tag}：原图 {sw}×{sh}，目标 {pw}×{ph}")
        ret = QMessageBox.question(
            self, "目标大于原图",
            "以下任务的目标尺寸大于原图，放大不会增加真实细节：\n\n"
            "风险提示：强行把 800×800 拉伸到 1440×1440 会导致文字和 LOGO 发虚，"
            "不建议这样做。\n\n"
            + "\n".join(lines)
            + "\n\n选「是」＝按原尺寸/适配尺寸输出（推荐，不放大）\n"
              "选「否」＝仍然放大（结果行标 ⚠ 放大输出）\n"
              "选「取消」＝这批先不跑",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Yes)
        if ret == QMessageBox.StandardButton.Yes:
            return "adapt"
        if ret == QMessageBox.StandardButton.No:
            return "scale"
        return "cancel"

    # ---- W215 主图体检：A 档快检（开始前）+ B 档深度检查（结果页显式触发） ----

    def _health_spec(self, key: str, over: dict) -> dict:
        """从当前预设/手动参数推体检口径：ratio / min_edge / best_edge / 白底。"""
        p = presets.params_for(key, self._custom) if key else {}
        min_edge = int(p.get("min_edge") or 0)
        if min_edge <= 0:
            min_edge = 1000
        best_edge = max(1600, min_edge)
        ratio = str(p.get("ratio") or "")
        if not ratio:
            tw = int(over.get("target_width") or 0)
            th = int(over.get("target_height") or 0)
            if tw and th and tw == th:
                ratio = "1:1"
        white = bool(p.get("white_bg")) if key else True
        return {"ratio": ratio, "min_edge": min_edge,
                "best_edge": best_edge, "require_white": white}

    @staticmethod
    def _check_brief(res) -> str:
        """结果表「主图体检」列极简文案：通过 / 首条原因串。"""
        if not res:
            return ""
        if res.get("verdict") == "PASS":
            return "通过"
        rs = res.get("reasons") or []
        return rs[0] if rs else str(res.get("verdict") or "")

    def _check_item(self, res):
        """结果表「主图体检」单元格：✓/⚠/✗ 行内徽章 + 原因串 + 完整提示。"""
        if not res:
            return QTableWidgetItem("—")
        item = QTableWidgetItem(
            f"{res.get('icon', '·')} {self._check_brief(res)}".strip())
        # W215：✓/⚠/✗ 徽章字形在默认 UI 字族里常缺字（实测雅黑缺 ✗），
        # 明确把 Segoe UI Symbol 放首位，中文仍按字族列表回退到雅黑。
        _vf = QFont(item.font())
        _vf.setFamilies(["Segoe UI Symbol", "Segoe UI",
                         "Microsoft YaHei UI", "Microsoft YaHei"])
        item.setFont(_vf)
        reasons = res.get("reasons") or []
        item.setToolTip("；".join(reasons) if reasons else "主图体检通过")
        v = res.get("verdict")
        if v == "FAIL":
            item.setForeground(QColor(_token_color("danger")))
        elif v == "WARN":
            item.setForeground(QColor(_token_color("warning")))
        return item

    def _update_result_check_cell(self, row: int) -> None:
        """只刷新结果表「主图体检」一格（深度检查逐张回写时不重建整表）。"""
        tbl = getattr(self, "table_result", None)
        if tbl is None or row < 0 or row >= tbl.rowCount() \
                or row >= len(self.rows):
            return
        tbl.setItem(row, 7, self._check_item(self.rows[row].check_result))

    def _run_health_prepass(self, entries) -> None:
        """W215：勾选「主图体检」后、开始处理前，全量跑 A 档快检。"""
        chk = getattr(self, "chk_health", None)
        on = bool(chk is not None and chk.isChecked())
        for r in self.rows:
            r.check_result = None
        if not on:
            return
        import checker
        for i, key, over in entries:
            r = self.rows[i]
            if not r.src or not os.path.exists(r.src):
                continue
            spec = self._health_spec(key, over)
            try:
                res = checker.check_image(
                    r.src, ratio=spec["ratio"],
                    min_edge=spec["min_edge"], best_edge=spec["best_edge"],
                    require_white=spec["require_white"])
            except Exception as exc:   # noqa: BLE001 —— 体检失败不拦处理
                res = {"path": r.src, "verdict": "WARN", "icon": "⚠",
                       "icons": "⚠", "white": None,
                       "long_edge": {"status": "PASS", "value": 0},
                       "ratio": {"status": "PASS", "value": 0.0},
                       "text": None, "reasons": [f"体检失败：{exc}"]}
            r.check_result = res

    def _start_deep_check(self):
        """W215：结果页「深度检查（含文字检出）」——先预估确认，再后台慢检。"""
        if getattr(self, "_deep_task", None) is not None:
            QMessageBox.information(
                self, "正在深度检查", "深度检查还在跑，先等它结束。")
            return
        jobs = [(i, r.src) for i, r in enumerate(self.rows)
                if r.src and os.path.exists(r.src)]
        if not jobs:
            self.statusBar().showMessage("没有可体检的图片", 4000)
            return
        n = len(jobs)
        if n <= 3:
            est = f"约 {max(1, n * 2)}-{max(1, n * 7)} 秒"
        else:
            # 规划 §7 口径：中小图 1.9-2.6s、大图上限 6.5s → 1000 张 32-72 分钟
            lo = max(1, int(round(n * 1.9 / 60.0)))
            hi = max(lo + 1, int(round(n * 4.3 / 60.0)))
            est = f"约 {lo}-{hi} 分钟"
        ret = QMessageBox.question(
            self, "深度检查（含文字检出）",
            f"将用本地 OCR 逐张检测文字/水印，只报检出数量、不拦截任务。\n\n"
            f"共 {n} 张，单张约 2-7 秒，预计耗时{est}。\n"
            f"期间窗口保持打开即可，进度在状态栏显示。\n\n是否开始？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if ret != QMessageBox.StandardButton.Yes:
            return
        task = _HealthDeepTask(jobs)
        task.sig.row_done.connect(self._on_deep_row_done)
        task.sig.progress.connect(self._on_deep_progress)
        task.sig.finished.connect(self._on_deep_finished)
        self._deep_task = task
        self._deep_total = n
        self.btn_deep_check.setEnabled(False)
        if getattr(self, "lbl_stage", None) is not None:
            self.lbl_stage.setText(f"深度检查中… 0/{n}")
        QThreadPool.globalInstance().start(task)

    def _merge_text_result(self, r, text_res) -> None:
        """把 B 档文字结果并进该行的 check_result（保留 A 档三项）。"""
        import checker
        base = r.check_result or {"path": r.src, "white": None,
                                  "long_edge": {"status": "PASS", "value": 0},
                                  "ratio": {"status": "PASS", "value": 0.0}}
        merged = dict(base)
        merged["text"] = text_res
        parts = [p for p in (merged.get("white"), merged.get("long_edge"),
                             merged.get("ratio"), text_res) if p]
        merged["verdict"] = checker.merge_verdicts(
            [p.get("status") for p in parts])
        merged["icon"] = checker.icon(merged["verdict"])
        merged["icons"] = "".join(p.get("icon", "") for p in parts)
        merged["reasons"] = [p.get("reason") for p in parts
                             if p.get("status") != "PASS" and p.get("reason")]
        r.check_result = merged
        return merged

    def _on_deep_row_done(self, row: int, text_res) -> None:
        if not (0 <= row < len(self.rows)):
            return
        r = self.rows[row]
        merged = self._merge_text_result(r, text_res)
        q = getattr(self, "_queue", None)
        t = q.task_for_row(row) if q is not None else None
        if t is not None:
            t.check_result = merged
        self._update_result_check_cell(row)

    def _on_deep_progress(self, done: int, total: int) -> None:
        self.statusBar().showMessage(f"深度检查中… {done}/{total}")

    def _on_deep_finished(self, done: int) -> None:
        self._deep_task = None
        self.btn_deep_check.setEnabled(bool(self.rows))
        if getattr(self, "lbl_stage", None) is not None:
            self.lbl_stage.setText(f"深度检查完成（{done} 张）")
        self.statusBar().showMessage(f"深度检查完成：{done} 张", 8000)

    def _build_batch_plan(self):
        """把当前行展开成 (row, preset_key, overrides) 计划。

        返回 (entries, aborted)；aborted=True 表示用户在 N3 警告里选了取消。
        """
        keys = list(self._preset_keys)
        # 【W50·M1：重跑先清——多预设追加的行每次重建。否则同预设重跑时
        # 旧行仍在、j==1 分支再建新行 → 行 2→3、产物 2→5 累积】
        for i in reversed([i for i, r in enumerate(self.rows) if r.expanded]):
            del self.rows[i]
        self._last_plan_keys = list(keys)
        if self.rows:
            self._refresh_table()
        if not keys:
            # 【W50·N3/U2：手动链路（非预设）同样过只缩不放拦截——
            # 修：非预设 1200×900→2000×2000 直接放大、弹窗没调到】
            combos0 = [(i, "") for i in range(len(self.rows))]
            enlarged0 = self._n3_enlarged(combos0, "")
            if enlarged0:
                choice = self._ask_enlarge(enlarged0)
                if choice == "cancel":
                    return [], True
                if choice == "adapt":
                    out = []
                    for i in range(len(self.rows)):
                        ov = {}
                        if (i, "") in enlarged0:
                            sw, sh, _pw, _ph = enlarged0[(i, "")]
                            ov["target_width"], ov["target_height"] = sw, sh
                        out.append((i, "", ov))
                    return out, False
                if choice == "scale":
                    # 【W50·N3：选「否」＝仍然放大——手动链路 fit_mode 为空，
                    # core 的只缩不放 clamp 会拦，必须带 allow_enlarge=True 放行】
                    out = []
                    for i in range(len(self.rows)):
                        ov = ({"allow_enlarge": True}
                              if (i, "") in enlarged0 else {})
                        out.append((i, "", ov))
                    return out, False
            return [(i, "", {}) for i in range(len(self.rows))], False

        combos = []
        for i, r in enumerate(self.rows):
            if r.expanded:
                combos.append((i, r.preset_key))
            else:
                for k in (keys if len(keys) > 1 else keys[:1]):
                    combos.append((i, k))

        fit_mode = (self.cmb_fit_mode.currentData()
                    if self.cmb_fit_mode.isEnabled() else "")
        # N3 只缩不放：先全量算，一次弹窗（不许逐张弹）
        enlarged = self._n3_enlarged(combos, fit_mode)
        adapt = {}
        scale_ok = False
        if enlarged:
            choice = self._ask_enlarge(enlarged)
            if choice == "cancel":
                return [], True
            if choice == "adapt":
                adapt = enlarged
            elif choice == "scale":
                # 【W50·N3：选「否」＝仍然放大——fit_mode 为空的预设会被
                # core 的只缩不放 clamp 拦下，带 allow_enlarge=True 放行】
                scale_ok = True

        # 单预设：每行一个条目；多预设：原行给第一个预设，其余追加新行
        single = len(keys) == 1
        entries = []
        if single:
            over0 = self._preset_overrides(keys[0], fit_mode)
            for (i, k) in combos:
                o = dict(over0)
                if (i, k) in adapt:
                    o["target_width"], o["target_height"] = \
                        adapt[(i, k)][0], adapt[(i, k)][1]
                if scale_ok and (i, k) in enlarged:
                    o["allow_enlarge"] = True
                entries.append((i, k, o))
            return entries, False

        for (i, k) in combos:
            r = self.rows[i]
            o = self._preset_overrides(k, fit_mode)
            if (i, k) in adapt:
                o["target_width"], o["target_height"] = \
                    adapt[(i, k)][0], adapt[(i, k)][1]
            if scale_ok and (i, k) in enlarged:
                o["allow_enlarge"] = True
            if r.expanded:
                entries.append((i, k, o))
                continue
            j = keys.index(k)
            if j == 0:
                entries.append((i, k, o))
            else:
                nr = TaskRow(src=r.src, target=o.get("target", r.target),
                             status="等待中", src_size=r.src_size,
                             src_label=r.src_label, preset_key=k, expanded=True,
                             src_w=r.src_w, src_h=r.src_h)
                self.rows.append(nr)
                entries.append((len(self.rows) - 1, k, o))
        return entries, False

    # ---- W14 N4：队列调度 ----

    # ---- W123-⑥：批量并发的「内存维度」 ---------------------------------

    def _mem_need(self, row: int) -> int:
        """某行任务的峰值内存估算（字节）。读不到尺寸时按默认像素数估。"""
        try:
            r = self.rows[row]
        except Exception:
            return _mem_task_estimate(0)
        px = int(r.src_w or 0) * int(r.src_h or 0)
        return _mem_task_estimate(px)

    def _mem_budget(self) -> int:
        """本轮可用的内存预算（字节）；读不到可用内存时返回 0（= 不限制）。"""
        avail = _mem_available_bytes()
        if avail <= 0:
            return 0
        return int(avail * _MEM_SAFETY)

    def _mem_reserved(self) -> int:
        """已在跑任务占用的内存估算合计（字节）。"""
        total = 0
        for row in list(self.active_workers.keys()):
            total += self._mem_need(row)
        return total

    def _pump_queue(self):
        """从队列取任务填满线程池（暂停/取消时不再取新任务）。

        W123-⑥：并发上限除了 CPU 核数，还要过一道**内存维度**闸——
        单任务峰值内存随源图像素数线性增长（W122 实测 64MP 图单任务峰值
        400~700MB），一批大图同时开会把内存吃穿（卡死 / OOM）。
        这里按「可用内存 × 安全系数」做准入：内存放不下的这一轮先跳过，
        等其它任务跑完再单独跑它（不丢任务、不卡队列、不新增控件）。
        """
        q = getattr(self, "_queue", None)
        if q is None or getattr(self, "_cancel_requested", False):
            return
        pool = QThreadPool.globalInstance()
        limit = max(1, pool.maxThreadCount())
        mem_budget = self._mem_budget()
        reserved = self._mem_reserved()
        skip: set[int] = set()
        started = False
        while len(self.active_workers) < limit:
            task = q.claim_next(set(self.active_workers), skip)
            if task is None:
                break
            need = self._mem_need(task.row)
            if mem_budget > 0 and need > 0:
                if need > mem_budget:
                    # 单张巨图就超预算 → 只能「独占」跑：等其它任务全跑完
                    if reserved > 0:
                        q.release(task)
                        skip.add(task.row)
                        continue
                elif reserved + need > mem_budget:
                    # 内存不够同时开 → 这轮先跳过它，能开得下的先开
                    q.release(task)
                    skip.add(task.row)
                    continue
            reserved += need
            job = self._jobs.get(task.row) if hasattr(self, "_jobs") else None
            if job is None:
                q.mark_failed(task, "内部错误：缺少任务参数")
                continue
            r = self.rows[task.row]
            flag = _CancelFlag()
            self._cancel_flags[task.row] = flag
            worker = Worker(task.row, job, flag)
            worker.signals.progress.connect(self._on_progress)
            worker.signals.finished.connect(self._on_finished)
            worker.signals.failed.connect(self._on_failed)
            worker.signals.cancelled.connect(self._on_cancelled)
            self.active_workers[task.row] = worker
            r.status = "处理中"
            r.progress = 0.0
            pool.start(worker)
            started = True
        if started:
            self._refresh_table()

    def _toggle_pause(self):
        """W14 N4：暂停/继续——只拦「取新任务」，正在处理的会跑完。"""
        q = getattr(self, "_queue", None)
        if q is None:
            return
        if q.paused:
            q.resume()
            self.btn_pause.setText("暂停")
            if getattr(self, "lbl_stage", None) is not None:
                self.lbl_stage.setText("继续处理…")
            self._pump_queue()
        else:
            q.pause()
            self.btn_pause.setText("继续")
            if getattr(self, "lbl_stage", None) is not None:
                self.lbl_stage.setText(
                    "已暂停（正在处理的会跑完，点「继续」恢复排队）")

    def _on_batch_end(self):
        """W14 N4：批次真正结束（无活动任务且队列无等待任务）。"""
        self.btn_pause.setEnabled(False)
        self.btn_pause.setText("暂停")
        q = getattr(self, "_queue", None)
        if q is not None:
            q.resume()      # 复位暂停标志，下一批从干净状态开始
        has_preset = any(t.preset_key for t in q.tasks) if q is not None else False
        self.btn_summary.setEnabled(has_preset)
        if has_preset:
            self._maybe_show_batch_summary()

    def _maybe_show_batch_summary(self):
        dlg = getattr(self, "_summary_dlg", None)
        if dlg is not None:
            try:
                if dlg.isVisible():
                    return
                dlg.deleteLater()
            except Exception:
                pass
        self.show_batch_summary()

    def show_batch_summary(self):
        """W14 N4：成功/跳过/失败三段清单（非模态，可选中复制）。"""
        q = getattr(self, "_queue", None)
        if q is None or not q.tasks:
            return
        s = q.summary()
        dlg = QDialog(self)
        dlg.setWindowTitle("导出汇总")
        self._summary_dlg = dlg
        v = QVBoxLayout(dlg)
        head = (f"成功 {len(s.done)} 张 / 跳过 {len(s.skipped)} 张"
                f" / 失败 {len(s.failed)} 张")
        if s.cancelled:
            head += f" / 已取消 {len(s.cancelled)} 张"
        if s.retried:
            head += f"（其中 {s.retried} 张重试过）"
        v.addWidget(QLabel(head))
        lines = []
        if s.done:
            lines.append("【成功】")
            lines += [f"{os.path.basename(src)} → "
                      f"{os.path.basename(dst or '')}"
                      for src, dst in s.done]
            lines.append("")
        if s.skipped:
            lines.append("【跳过】")
            lines += [f"{os.path.basename(src)}：{reason or '已跳过'}"
                      for src, reason in s.skipped]
            lines.append("")
        if s.failed:
            lines.append("【失败】")
            lines += [f"{os.path.basename(src)}：{reason or '失败'}"
                      for src, reason in s.failed]
        txt = QPlainTextEdit("\n".join(lines) or "（本批没有可列出的任务）")
        txt.setReadOnly(True)
        v.addWidget(txt, 1)
        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(dlg.accept)
        v.addWidget(btn_close, alignment=Qt.AlignmentFlag.AlignRight)
        dlg.resize(560, 420)
        dlg.show()

    def start_all(self):
        if not self.rows:
            return
        # 【W50·Q1：运行中（含暂停）一律拦截——否则暂停里点开始会用
        # 新队列（tasks=6、paused=False）整批重建，旧任务互踩。
        # paused 单独判：暂停中活动任务恰好全部跑完时 finished 会变 True，
        # 但批次仍在暂停态，重建=把 6 行重跑一遍（Q1 rec 拦的就是这个）】
        q0 = getattr(self, "_queue", None)
        # BatchQueue.finished 是 @property（batch_queue.py:210），不能加括号调用
        if self.active_workers or (q0 is not None and (q0.paused or not q0.finished)):
            QMessageBox.information(
                self, "正在处理",
                "当前批次还在处理中（含暂停）——先等它跑完或点「取消」，再开始新一批。")
            return
        self._save_settings()
        target = self.cmb_format.currentData()
        problems = self._preflight()
        if problems:
            QMessageBox.warning(
                self, "先调整这几项",
                "这些配置会让任务白跑一轮，先改掉再开始：\n\n"
                + "\n".join(f"• {p}" for p in problems))
            return

        self.btn_start.setEnabled(False)
        self.btn_cancel.setEnabled(True)
        self._cancel_requested = False
        self._sync_run_btn_tips()
        self.bar.setValue(0)
        # 1.3.3 ③：开新一批 → 收掉上一批的摘要条与失败过滤
        self._set_failed_filter(False)
        self.summaryBar.setVisible(False)
        if getattr(self, "lbl_stage", None) is not None:
            self.lbl_stage.setText("准备中…")
        self._update_stats()
        # W60 修①：批心跳复位并起表——大图探测期（find_best_quality 全分辨率
        # q100 探针 12-19s/张）没有进度事件，进度条整段卡死（Chief 点名
        # 首批大图前 1-3 分钟恒 0%）；心跳只在事件断流 >3s 时呼吸。
        self._hb_base = 0
        self._hb_last = time.time()
        self._hb_phase = 0
        if getattr(self, "_hb_timer", None) is None:
            self._hb_timer = QTimer(self)
            self._hb_timer.setInterval(500)
            self._hb_timer.timeout.connect(self._hb_tick)
        self._hb_timer.start()

        pool = QThreadPool.globalInstance()
        self._done = 0
        self._fail_msgs = []          # 本批失败原因（批末汇总用）
        # P0（Chief #W27 ②）：_fail_count 以前**从来没初始化过**，
        # 第一次失败就在 _on_failed 里 AttributeError，导致该行不刷新、
        # 批末汇总也不出现——单张失败看起来像「整批卡住」。
        self._fail_count = 0
        # W14 N4：本批队列（PDF 路径也建空队列，回调统一走 task_for_row）
        self._queue = batch_queue.BatchQueue(
            max_attempts=2 if self.chk_retry.isChecked() else 1,
            retry_enabled=self.chk_retry.isChecked())
        self._jobs = {}

        # ---- 容器格式（PDF）：多张图合并成一个多页 PDF ----
        if core.FORMATS.get(target, {}).get("is_document", False):
            self._total = len(self.rows)
            self._src_total = sum(r.src_size for r in self.rows)
            self._dst_total = 0
            self._start_document_merge(pool, target)
            self._refresh_table()
            return

        # W14 N1：把行展开成「预设计划」（多预设时一行变多行）
        entries, aborted = self._build_batch_plan()
        if aborted:
            self.btn_start.setEnabled(bool(self.rows))
            self.btn_cancel.setEnabled(False)
            self.btn_pause.setEnabled(False)
            self._sync_run_btn_tips()
            if getattr(self, "lbl_stage", None) is not None:
                self.lbl_stage.setText("")
            return
        self._total = max(1, len(entries))
        self._src_total = sum(self.rows[i].src_size for i, _k, _o in entries)
        self._dst_total = 0
        # W215：勾选「主图体检」→ 处理前先全量跑 A 档快检（秒级），
        # 结果挂在 TaskRow.check_result（结果表「主图体检」列 + 导出清单）
        self._run_health_prepass(entries)
        self.btn_pause.setEnabled(True)
        self.btn_pause.setText("暂停")
        # 【W54·G4 整批语义】整批输入源按 (目录, stem) 归一收集——不分目录、
        # 不分扩展名；本批任何产物命中即改名/跳过。另记已认领的产物路径，
        # 产物之间互撞加序号，绝不静默互相覆盖。
        src_keys = {(os.path.normcase(os.path.abspath(os.path.dirname(rr.src))),
                     os.path.splitext(os.path.basename(rr.src))[0])
                    for rr in self.rows if rr.src}
        claimed_products = set()

        for i, key, over in entries:
            r = self.rows[i]
            # W2 ③：预设计划给的 target 优先；没有时按每张图的透明通道定
            # （动过格式=_default_target_for 内部会退回下拉框，等价旧行为）。
            target_i = over.get("target")
            if target_i is None:
                target_i = self._default_target_for(r.src)
            r.target = target_i
            r.status = "排队中"
            r.dst_size = 0
            r.message = ""
            r.progress = 0.0
            r.preset_key = key
            # 源文件已经不在了：记为「已跳过」，不发起一个注定失败的任务
            if not os.path.exists(r.src):
                r.status = "已跳过"
                r.message = "源文件不存在（已跳过）"
                self._done += 1
                self._update_row(i)
                continue
            # 【W69 A1】预设导出不再强制进「原目录\_输出\预设名」——与普通
            # 导出一样写到用户选的输出目录（默认原目录）；「绝不覆盖原图」
            # 由下面的改名逻辑兜底（A2），不再靠跳过行解决。
            out_dir = self._out_dir_for(r.src)
            os.makedirs(out_dir, exist_ok=True)
            dst = core.default_output_path(r.src, target_i, out_dir)
            # 多预设：文件名带预设后缀（原名_amazon_main_2000.jpg）
            if key and len(self._preset_keys) > 1:
                stem = os.path.splitext(os.path.basename(r.src))[0]
                dst = os.path.join(
                    out_dir, f"{stem}_{key}{core.format_ext(target_i)}")
            # 【W54·G4 红线：批量导出绝不覆盖任何原图】dst 与整批任一输入源
            # 文件同位置同名（(目录,stem) 命中，不分扩展名、不分目录）→
            # 改名 _converted。（W51 §1：旧实现只在 out_dir==本行源目录
            # 时查，跨目录把产物写到批内另一源上。）
            dst_dir_key = os.path.normcase(os.path.abspath(out_dir))
            dst_stem = os.path.splitext(os.path.basename(dst))[0]
            if (dst_dir_key, dst_stem) in src_keys:
                stem = os.path.splitext(os.path.basename(r.src))[0]
                dst = os.path.join(
                    out_dir, f"{stem}_converted{core.format_ext(target_i)}")
                dst_stem = os.path.splitext(os.path.basename(dst))[0]
            # 【W69 A2】仍撞源（如批内源文件本身叫 x_converted）、或与本批
            # 已认领产物互撞（同批两行产出同一路径，如 c.png+c.jpg 都转成
            # c_converted.jpg）→ 继续加序号 _2/_3…（再撞也一并避开），
            # 绝不跳过这一行、绝不静默覆盖已生成产物、绝不覆盖原图。
            # （W51 §2：旧实现两行都改名同一文件，丢一张。）
            if ((dst_dir_key, dst_stem) in src_keys
                    or (dst_dir_key, dst_stem) in claimed_products):
                n = 2
                ext = os.path.splitext(dst)[1]
                while True:
                    cand2 = os.path.join(out_dir, f"{dst_stem}_{n}{ext}")
                    cand2_key = (dst_dir_key,
                                 os.path.splitext(os.path.basename(cand2))[0])
                    if (cand2_key not in src_keys
                            and cand2_key not in claimed_products):
                        dst = cand2
                        dst_stem = cand2_key[1]
                        break
                    n += 1
            claimed_products.add((dst_dir_key, dst_stem))
            r.dst = dst

            kw = dict(
                src=r.src, dst=dst, target=target_i,
                quality=self.spin_quality.value(),
                lossless=self.chk_lossless.isChecked(),
                # W80：UI 删除后计划层默认——不限长边、不覆盖、白底、
                # 恒保持比例、无变换（能力仍在 core，见 JobSpec 默认）
                max_edge=0,
                keep_metadata=self.chk_metadata.isChecked(),
                overwrite=False,
                background="#FFFFFF",
                target_bytes=self._target_bytes(),
                target_width=self.spin_width.value() if self.chk_fix_size.isChecked() else 0,
                target_height=self.spin_height.value() if self.chk_fix_size.isChecked() else 0,
                keep_ratio=True,
                quality_floor=self.spin_qfloor.value(),
                strategy=self.cmb_strategy.currentData(),
                max_quality=self.chk_max_quality.isChecked(),
                split_count=self.spin_split_count.value()
                if self.chk_split.isChecked() else 0,
                split_axis=self.cmb_split_axis.currentData() or "auto",
                split_overlap=self.spin_split_overlap.value()
                if self.chk_split.isChecked() else 0,
            )
            kw.update(over)
            job = core.JobSpec(**kw)
            self._jobs[i] = job
            self._queue.add(batch_queue.Task(
                row=i, src=r.src, dst=dst, preset_key=key,
                check_result=getattr(r, "check_result", None)))

        self._pump_queue()
        self._refresh_table()
        # W14：条目全被跳过（源不存在/守卫拦下）时没有任何回调会来收口，
        # 这里手动判批末，否则「取消」一直亮着、暂停一直可用
        if not self.active_workers and not self._queue.waiting_count:
            self._show_failure_summary()
            self._on_batch_end()
            self._update_summary()

    def cancel_all(self):
        for flag in self._cancel_flags.values():
            flag.set()
        self.btn_cancel.setEnabled(False)
        self._cancel_requested = True
        # W14 N4：排队中的任务全部标取消，行状态同步
        # （否则批末汇总把它们算成永远没跑完的行）
        q = getattr(self, "_queue", None)
        if q is not None:
            for task in list(q.tasks):
                if task.state == batch_queue.WAITING:
                    q.mark_cancelled(task)
                    r = self.rows[task.row]
                    if r.status in ("排队中", "等待中"):
                        r.status = "已取消"
                        self._done += 1
                        self._update_row(task.row)
        self.btn_pause.setEnabled(False)
        self.btn_pause.setText("暂停")
        self._sync_run_btn_tips()
        if getattr(self, "lbl_stage", None) is not None:
            self.lbl_stage.setText("已取消")
        # 暂停中取消：没有在跑的任务，_on_cancelled 不会来，手动收口
        if not self.active_workers:
            self._show_failure_summary()
            self._on_batch_end()
            self._update_summary()

    def _start_document_merge(self, pool, target: str):
        """
        PDF 路径：把队列中所有图片按顺序合并成一个多页 PDF。

        只有第一个队列行承载输出结果，其余行标记为「已并入 PDF」。
        """
        sources = [r.src for r in self.rows]
        if not sources:
            return

        # 输出目录：以第一张图所在目录为基准
        out_dir = self._out_dir_for(sources[0])
        os.makedirs(out_dir, exist_ok=True)
        stem = os.path.splitext(os.path.basename(sources[0]))[0]
        dst = os.path.join(out_dir, f"{stem}.pdf")
        # 避免与源同名（源本身是 pdf 的极端情况）
        if os.path.abspath(dst) == os.path.abspath(sources[0]):
            dst = os.path.join(out_dir, f"{stem}_merged.pdf")
        # 已存在同名 PDF 时加序号
        n = 1
        base, ext = os.path.splitext(dst)
        while os.path.exists(dst):
            dst = f"{base}({n}){ext}"
            n += 1

        for i, r in enumerate(self.rows):
            r.target = target
            r.dst = dst if i == 0 else ""
            r.dst_size = 0
            r.message = ""
            r.status = "合并中" if i == 0 else "已并入 PDF"
            if i > 0:
                r.width = 0
                r.height = 0

        options = {
            "quality": self.spin_quality.value(),
            # W80：白底恒定、不限长边、无变换（随「尺寸与裁剪」删除）
            "background": "#FFFFFF",
            "page_size": self.cmb_pdf_page.currentData(),
            "page_mode": self.cmb_pdf_mode.currentData(),
            "max_edge": 0,
            "keep_metadata": self.chk_metadata.isChecked(),
            # W39 (a)：auto 页面接显式尺寸（固定纸张由 core 忽略）
            "target_width": self.spin_width.value() if self.chk_fix_size.isChecked() else 0,
            "target_height": self.spin_height.value() if self.chk_fix_size.isChecked() else 0,
        }

        flag = _CancelFlag()
        self._cancel_flags[0] = flag
        worker = PdfMergeWorker(0, sources, dst, options, flag)
        worker.signals.progress.connect(self._on_progress)
        worker.signals.finished.connect(self._on_finished)
        worker.signals.failed.connect(self._on_failed)
        worker.signals.cancelled.connect(self._on_cancelled)
        self.active_workers[0] = worker
        pool.start(worker)

    def _on_progress(self, row: int, pct: float, stage: str):
        # 单文件进度映射到总进度条
        base = self._done
        total_pct = ((base + pct / 100.0) / max(1, self._total)) * 100
        self.bar.setValue(int(total_pct))
        # W60 修①：记最近真实进度，供批心跳判断「事件是否断流」
        self._hb_base = int(total_pct)
        self._hb_last = time.time()
        self.rows[row].status = stage or "处理中"
        # W14 N4：进度同步到行与队列任务（状态列里显示百分比）
        self.rows[row].progress = pct
        q = getattr(self, "_queue", None)
        task = q.task_for_row(row) if q is not None else None
        if task is not None:
            task.progress = pct
            task.stage = stage or ""
        self._update_row(row)
        # W29 批3（线框要点4）：阶段文字 = 文件 + 阶段名（双通道反馈）
        if getattr(self, "lbl_stage", None) is not None:
            name = os.path.basename(self.rows[row].src or "")
            self.lbl_stage.setText(f"{name}：{stage or '处理中'}"
                                   f"（{self._done + 1}/{self._total}）")

    def _hb_tick(self):
        """W60 修①：批心跳（500ms）——进度事件断流 >3s 时让进度条呼吸，
        批末自动停表。只动进度条、不改状态列/阶段文案（真实事件为准）。"""
        q = getattr(self, "_queue", None)
        if not self.active_workers and (q is None or q.waiting_count == 0):
            # 批已收口：停表（条的归位由 _update_summary 批末分支负责，
            # 这里不写值——避免覆盖批末刚定格的 100%）
            self._hb_timer.stop()
            return
        if time.time() - getattr(self, "_hb_last", 0.0) <= 3.0:
            return  # 真实事件刚来过，不打扰
        if q is not None and q.paused:
            # W63 P2-a：暂停中不做呼吸（暂停只拦取新任务、批未完，不等于卡死）。
            # 条归位到最近真实值并保持静止；恢复后事件或断流会继续接管。
            base = max(0, min(99, getattr(self, "_hb_base", 0)))
            if self.bar.value() != base:
                self.bar.setValue(base)
            return
        # 断流：围绕最近真实值 ±3% 呼吸（封顶 99，不触碰批末 100%）
        self._hb_phase = (getattr(self, "_hb_phase", 0) + 1) % 6
        delta = (0, 3, 6, 3, 0, -3)[self._hb_phase]
        base = getattr(self, "_hb_base", 0)
        self.bar.setValue(max(0, min(99, base + delta)))

    def _on_finished(self, row: int, result: core.Result):
        r = self.rows[row]
        r.status = "完成"
        r.dst_size = result.dst_size
        r.src_size = result.src_size or r.src_size
        r.message = result.message
        r.elapsed = result.elapsed
        r.backend = result.backend
        r.width = result.width
        r.height = result.height
        self._done += 1
        self._dst_total += result.dst_size
        self.active_workers.pop(row, None)
        # W14 N4：任务完成记账（队列 + 耗时）
        q = getattr(self, "_queue", None)
        if q is not None:
            task = q.task_for_row(row)
            if task is not None:
                q.mark_done(task, dst=result.dst, elapsed=result.elapsed)
        # W47：记最近成功产物目录，点亮「打开输出文件夹」——有产物即可
        # （部分失败批次同样能打开），未跑过批次保持禁用。
        _d = os.path.dirname(result.dst or r.dst or "")
        if _d:
            self._last_outdir = _d
            self.btn_open_outdir.setEnabled(True)
            self.btn_open_outdir.setToolTip(_d)
            # W100：③结果汇总区的「打开输出目录」同步点亮
            if hasattr(self, "btn_result_outdir"):
                self.btn_result_outdir.setEnabled(True)
                self.btn_result_outdir.setToolTip(f"打开：{_d}")
        # PDF 合并：把其余行的状态同步为「已并入 PDF」
        if core.FORMATS.get(self.cmb_format.currentData(), {}).get("is_document", False):
            for i, other in enumerate(self.rows):
                if i != row and other.status in ("合并中", "已并入 PDF", "排队中"):
                    other.status = "已并入 PDF"
                    other.dst = result.dst
                    self._update_row(i)
        self._update_row(row)
        self._update_summary()
        # 批末汇总不能只挂在「最后一个事件恰好是失败」上：
        # 失败常常发生在中间，最后一个完成的是成功行，那样失败明细就永远不显示、
        # _fail_count 也不会复位（会跨批累积）。三个回调统一在批末收口。
        if not self.active_workers and (q is None or q.waiting_count == 0):
            self._show_failure_summary()
            self._on_batch_end()
        else:
            self._pump_queue()

    def _on_failed(self, row: int, message: str):
        r = self.rows[row]
        self.active_workers.pop(row, None)
        # W14 N4：让队列决定处置——重试 / 损坏跳过 / 真失败
        q = getattr(self, "_queue", None)
        task = q.task_for_row(row) if q is not None else None
        disposition = q.mark_failed(task, message) \
            if task is not None else "failed"
        if disposition == "retried":
            # 重新排队，不计入 _done/_fail：批还没结束
            r.status = "排队中"
            r.message = f"失败自动重试：{message}"
            r.progress = 0.0
            self._update_row(row)
            self._pump_queue()
            return
        r.status = "已跳过" if disposition == "skipped" else "失败"
        if disposition == "skipped":
            r.message = f"源文件损坏，已跳过：{message}"
        else:
            r.message = message
            # 汇总里要「文件名 + 失败原因」，光有原因认不出是哪张图
            self._fail_msgs.append(
                f"{os.path.basename(r.src or '')}: {message}")
            self._fail_count += 1
        self._done += 1
        self._update_row(row)
        self._update_summary()
        # 本批最后一个任务也结束了：把失败原因汇总给用户看
        # （不弹模态框，写到状态栏 + tooltip，原因一个字不省）
        if not self.active_workers and (q is None or q.waiting_count == 0):
            self._show_failure_summary()
            if getattr(self, "lbl_stage", None) is not None:
                self.lbl_stage.setText("")
            self._on_batch_end()
        else:
            self._pump_queue()

    def _show_failure_summary(self):
        """
        把本批失败原因去重后列给用户。

        **不弹模态错误框**（Chief #W27 ②）：模态框会打断正在看结果的用户。
        原因逐条写进状态栏（常驻显示）与它的 tooltip，行内 tooltip 仍保留原文，
        失败原因一个字都不省，也不再包一层「处理失败」。
        """
        msgs = []
        for m in self._fail_msgs:
            m = " ".join((m or "").split())
            if m and m not in msgs:
                msgs.append(m)
        count, total = self._fail_count, len(self._fail_msgs)
        self._fail_msgs = []
        self._fail_count = 0
        if not total:
            return
        ok = sum(1 for r in self.rows if r.status == "完成")
        skipped = sum(1 for r in self.rows if r.status == "已跳过")
        head = f"本批完成：成功 {ok} 张 / 失败 {total} 张 / 跳过 {skipped} 张"
        if count > total:
            head += f"（失败事件 {count} 次）"
        detail = "；".join(m[:200] for m in msgs[:4])
        if len(msgs) > 4:
            detail += f"；… 另有 {len(msgs) - 4} 条不同的错误"
        sb = self.statusBar()
        sb.showMessage(f"{head} —— {detail}" if detail else head, 0)
        sb.setToolTip("\n".join(f"• {m[:400]}" for m in msgs))

    def _on_cancelled(self, row: int):
        r = self.rows[row]
        r.status = "已取消"
        self._done += 1
        self.active_workers.pop(row, None)
        # W14 N4：运行中的任务补记取消态（排队中的已在 cancel_all 里标掉）
        q = getattr(self, "_queue", None)
        if q is not None:
            task = q.task_for_row(row)
            if task is not None and task.state == batch_queue.RUNNING:
                q.mark_cancelled(task)
        self._update_row(row)
        self._update_summary()
        if not self.active_workers and (q is None or q.waiting_count == 0):
            self._show_failure_summary()
            self._on_batch_end()

    def _update_row(self, row: int):
        if row >= self.table.rowCount():
            return
        r = self.rows[row]
        # 「成功但有偏离」必须在行里一眼看见，不能只藏在 tooltip 或
        # Result.message 里：超标（W9 规则 2）优先显示 ✗ 超标，缩小显示 ⚠（W3）
        over = r.status == "完成" and _over_budget(r.message)
        warn = r.status == "完成" and not over and _deviation(r.message)
        # W14 N4：处理中显示进度、终态显示耗时（一列看全，不用悬停）
        extra = ""
        if r.status in ("完成", "失败", "已跳过", "已取消") and r.elapsed > 0:
            extra = f" · {r.elapsed:.1f}s"
        if over:
            status_text = f"{r.status} ✗ 超标{extra}"
        elif warn:
            status_text = f"{r.status} ⚠{extra}"
        else:
            status_text = r.status
            if 0 < r.progress < 100 and \
                    r.status not in ("排队中", "等待中", "已跳过"):
                status_text = f"{status_text} {r.progress:.0f}%"
            status_text += extra
        status_item = QTableWidgetItem(status_text)
        # 状态单元格提示：成功时显示压缩详情，失败时显示错误原因
        tip = r.message or ""
        if not tip and r.status == "完成":
            tip = "完成"
        if r.status == "失败":
            # 1.3.3 ③：失败行给一句人话原因 + 一条照着做的建议，
            # 原始信息一个字不丢地留在最后（用户要查细节时用得上）
            reason, advice = _failure_reason_advice(r.message)
            status_item.setText(f"✗ 失败{extra}")
            status_item.setForeground(QColor(_token_color("danger")))
            tip = (f"原因：{reason}\n建议：{advice}\n\n"
                   f"原始信息：{r.message or '（无）'}\n\n"
                   "双击这一行打开「看图 / 编辑」；点上方「任务详情」可展开完整原因")
        status_item.setToolTip(tip)
        if over:
            status_item.setForeground(QColor(_token_color("orange")))
        elif warn:
            status_item.setForeground(QColor(_token_color("warning")))
        self.table.setItem(row, 3, status_item)

        size_item = QTableWidgetItem(human_size(r.dst_size) if r.dst_size else "—")
        if over:
            size_item.setForeground(QColor(_token_color("orange")))
        elif warn:
            size_item.setForeground(QColor(_token_color("warning")))
        # 目标体积模式下，额外提示是否达标
        if self.chk_target_size.isChecked() and r.status == "完成" and r.dst_size:
            budget = self._target_bytes()
            mark = "✓ 达标" if r.dst_size <= budget else "✗ 超标"
            size_item.setToolTip(
                f"{human_size(r.dst_size)}\n目标 {human_size(budget)}　{mark}")
        self.table.setItem(row, 5, size_item)
        self.table.setItem(row, 6, QTableWidgetItem(self._saved_text(r)))

    def _update_summary(self):
        if self.active_workers:
            self._update_stats()
            return
        # W14 N4：队列里还有等待任务（暂停中）——批还没结束，
        # 不许把「开始」重新亮起来让用户开出第二个批
        if getattr(self, "_queue", None) is not None and \
                self._queue.waiting_count:
            self._update_stats()
            return
        # W60 修①：批末停心跳，把条归位到最近真实值（下面批末逻辑再定格
        # 成功→100；失败/取消→保留真实进度，不许呼吸值冒充结果）
        if getattr(self, "_hb_timer", None) is not None and self._hb_timer.isActive():
            self._hb_timer.stop()
            self.bar.setValue(getattr(self, "_hb_base", 0))
        self.btn_cancel.setEnabled(False)
        self.btn_start.setEnabled(bool(self.rows))
        self._sync_run_btn_tips()
        failed = sum(1 for r in self.rows if r.status == "失败")
        cancelled = sum(1 for r in self.rows if r.status == "已取消")
        self._update_stats()
        self.bar.setValue(100 if not failed and not cancelled else self.bar.value())
        # 批末汇总写清「成功 N / 失败 M / 跳过 K」，放在状态栏（常驻、不打断）
        ok = sum(1 for r in self.rows if r.status == "完成")
        skipped = sum(1 for r in self.rows if r.status == "已跳过")
        if ok or failed or skipped or cancelled:
            txt = f"成功 {ok} 张 / 失败 {failed} 张 / 跳过 {skipped} 张"
            if cancelled:
                txt += f" / 已取消 {cancelled} 张"
            self.statusBar().showMessage(txt, 0)
        else:
            self.statusBar().clearMessage()

    # ---------------- 拖放窗口级 ----------------

    def keyPressEvent(self, event):
        """1.3.3 ②C：Ctrl+V 粘贴图片。

        焦点在输入框里时事件被输入框吃掉（那里粘的是文字），这里只管主窗。
        """
        if event.matches(QKeySequence.StandardKey.Paste):
            self._paste_from_clipboard()
            event.accept()
            return
        super().keyPressEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.toLocalFile()]
        if paths:
            self.add_paths(paths)

    def showEvent(self, event):
        # QSS 的 polish 发生在 showEvent 之后，sizeHint 随之变化（theme 与锁层对
        # min-height/padding 的定值不同），而已建立的布局不会自动重跑——推迟到
        # 事件循环首轮强制重排，否则控件几何停在 polish 前的旧值上（例如
        # 「添加文件」34 变 30）
        super().showEvent(event)
        if getattr(self, "_relaid_out", False):
            return
        self._relaid_out = True
        QTimer.singleShot(0, self._relayout_after_polish)

    def _relayout_after_polish(self):
        # polish 之后 QSS 的 min-height/padding 才写进各控件 sizeHint（例如左行
        # 主按钮 30→34），但**每层 QLayout 都缓存着自己的 sizeHint**（实测
        # HBox 行缓存 457×30），updateGeometry() 并不清这些缓存——必须逐布局
        # invalidate() 再 activate()，否则行高按旧缓存 30 分配，主按钮被
        # Fixed 政策压在 30 上（探针12实证）。
        for lay in self.findChildren(QLayout):
            lay.invalidate()
        for w in self.findChildren(QWidget):
            w.updateGeometry()
        if self.layout() is not None:
            self.layout().activate()

    def closeEvent(self, event):
        if self._media_win is not None:
            self._media_win.close()
            self._media_win = None
        if self.active_workers:
            ans = QMessageBox.question(
                self, "仍在处理", "还有任务在运行，确定退出吗？")
            if ans != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            for flag in self._cancel_flags.values():
                flag.set()
        # W215：退出时让后台「深度检查」尽快停下（QRunnable 无外部 termin，
        # 只置取消标记，任务在下一张开始前自行结束）
        deep = getattr(self, "_deep_task", None)
        if deep is not None:
            deep.cancelled = True
        self._save_settings()
        event.accept()


class _CancelFlag:
    """线程安全的取消标记。"""

    def __init__(self):
        import threading
        self._e = threading.Event()

    def set(self):
        self._e.set()

    def is_set(self) -> bool:
        return self._e.is_set()


def apply_global_theme(qapp: QApplication) -> bool:
    """把全局 theme 设为 QApplication 级样式表（W29 批1 的「全局层」）。

    样式分两层：这里是全局层（design theme 经令牌渲染，负责颜色/字体族/
    圆角等设计），MainWindow._apply_style 是窗口级「几何锁定层」—— Qt 的
    级联保证窗口级按属性覆盖全局级，两者合起来 = 设计生效且几何不变。
    任何一步失败都静默降级：没有 theme 也能跑（只是回到旧版配色）。

    W92 §3：按 theme_manager.saved()（QSettings 键 ui/theme，缺省 light）定主题，
    走 theme_manager.apply——它内部先定 _current（窗口锁层/卡片阴影与之保持一致）
    再现场渲染。冻结 exe 里 _internal/design 没有 qss 文件，渲染失败时按主题回退到
    预渲染文件 design/theme_light.generated.qss / theme.generated.qss，
    再失败回退旧的现场渲染（与 W92 之前完全等价），保证永不少于原行为。
    """
    from design import theme_manager as _theme
    theme = _theme.saved(qapp)
    if _theme.apply(qapp, theme):
        return True
    # 2) 预渲染文件回退（按主题选；theme_light.generated.qss 由 build_theme.py 生成）
    gen_name = "theme_light.generated.qss" if theme == "light" else "theme.generated.qss"
    gen = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "design", gen_name)
    try:
        with open(gen, "r", encoding="utf-8") as fh:
            qapp.setStyleSheet(_theme.fix_icon_urls(fh.read()))
        return True
    except Exception:
        pass
    # 3) 旧路径兜底（W92 之前的行为：现场渲染 dark tokens）
    try:
        from design import tokens as _tokens
        qapp.setStyleSheet(_theme.fix_icon_urls(_tokens.build_qss()))
        return True
    except Exception:
        return False


def _setup_file_log():
    """W60 修④：exe 以 console=False 打包时零日志，排障无痕迹。

    落一份滚动文件日志 + 全局异常落盘：
      - 目录：exe 旁 logs\\（可写时），否则 %LOCALAPPDATA%\\Nkart\\logs；
        绝不写 TEMP（重启即丢，保不住现场）。
      - 滚动：单文件 1MB × 3 份备份，不会撑爆目录。
      - sys.excepthook：未捕获异常（含 Qt 槽里抛出的）写进同一文件。

    任何一步失败都静默降级——日志绝不能反过来弄崩应用。
    """
    try:
        candidates = []
        if getattr(sys, "frozen", False):
            # 打包 exe：优先 exe 旁 logs\\（用户一眼能找到）
            candidates.append(os.path.join(
                os.path.dirname(os.path.abspath(sys.executable)), "logs"))
        base = os.environ.get("LOCALAPPDATA") or ""
        if base:
            candidates.append(os.path.join(base, "Qingshi", "logs"))
            candidates.append(os.path.join(base, "Nkart", "logs"))  # 旧目录兜底
        log_dir = None
        for d in candidates:
            try:
                os.makedirs(d, exist_ok=True)
                probe = os.path.join(d, ".w")
                with open(probe, "w", encoding="utf-8"):
                    pass
                os.remove(probe)
                log_dir = d
                break
            except Exception:
                continue
        if not log_dir:
            return None

        logger = logging.getLogger("nkart")
        if not any(isinstance(h, RotatingFileHandler)
                   for h in logger.handlers):
            # W62 OBS-5：双开 exe 时两个进程各持一个 handler，滚动 rename
            # 竞争可能让其中一方丢一行日志——低危、单实例场景无此问题，
            # 按约定只注释说明，不改实现。
            handler = RotatingFileHandler(
                os.path.join(log_dir, "nkart.log"),
                maxBytes=1024 * 1024, backupCount=3, encoding="utf-8")
            handler.setFormatter(logging.Formatter(
                "%(asctime)s %(levelname)s %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S"))
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)

        # W63 P2-c：链式 excepthook——覆盖前先留住已有的 hook；异常时先落盘，
        # 再调用被覆盖前的旧 hook（第三方/框架装的不被吞），最后走默认
        # 崩溃对话框。已装过就不再包一层（重复调用不会把同一条异常记两遍）。
        if not getattr(sys.excepthook, "_nkart_hook", False):
            prev_hook = sys.excepthook

            def _hook(exc_type, exc, tb):
                logging.getLogger("nkart").error(
                    "未捕获异常:\n%s",
                    "".join(traceback.format_exception(exc_type, exc, tb)))
                if prev_hook is not None and prev_hook is not sys.__excepthook__:
                    prev_hook(exc_type, exc, tb)  # 覆盖前已存在的 hook
                # 保持默认行为：终端/崩溃对话框照常
                sys.__excepthook__(exc_type, exc, tb)

            _hook._nkart_hook = True  # 标记：防二次调用重复包装
            sys.excepthook = _hook

        logging.getLogger("nkart").info(
            "启动 %s v%s frozen=%s py=%s",
            APP_NAME, APP_VERSION, bool(getattr(sys, "frozen", False)),
            sys.version.split()[0])
        return log_dir
    except Exception:
        return None


def parse_cli_paths(args, exists=None):
    """从命令行参数里挑出可打开的图片文件/目录（W98）。

    Windows「打开方式」/双击会传 `"%1"`（路径可含空格、中文，系统已解包）；
    Qt 内部参数（-style / -platform 等开关及其取值）不当文件收。
    返回 (paths, skipped)：paths 按出现顺序去重；skipped=[(原参数, 原因)]。
    纯函数，exists 可注入便于测试；0 字节/空串参数直接忽略，不抛异常。
    """
    if exists is None:
        exists = os.path.exists
    paths, skipped, seen = [], [], set()
    for raw in (args or []):
        if not isinstance(raw, str) or not raw.strip():
            continue
        a = raw.strip()
        if a.startswith("-"):                     # Qt/应用开关位，不当文件
            continue
        cand = a
        if not exists(cand) and len(a) > 1 and a[0] == a[-1] and a[0] in "\"'":
            cand = a[1:-1]                        # 个别 shell 把引号一起传进来
        if not exists(cand):
            # 看着像路径（带分隔符或带扩展名）才报「不存在」；否则视为
            # Qt 开关的取值（如 -style fusion 的 fusion）静默忽略。
            if ("/" in a) or ("\\" in a) or ("." in os.path.basename(a)):
                skipped.append((raw, "不存在"))
            continue
        if os.path.isfile(cand):
            if os.path.splitext(cand)[1].lower() not in core.INPUT_EXTS:
                skipped.append((raw, "不是支持的图片格式"))
                continue
        elif not os.path.isdir(cand):
            skipped.append((raw, "不是普通文件或目录"))
            continue
        key = os.path.normcase(os.path.abspath(cand))
        if key in seen:
            continue
        seen.add(key)
        paths.append(cand)
    return paths, skipped


def _apply_cli_paths(win, paths, skipped=None):
    """命令行路径入队 + 直接打开看图窗口（W98）。

    复用 add_paths（含目录递归收集）；多文件全部入队、看第一张（新入队
    首行）。失败/不支持的参数给状态栏友好提示，不弹窗不崩。返回实际
    打开的路径（没开则 None）。

    W105④④：启动期 CLI 已改走 ``_apply_cli_media``（只开看图窗）；
    本函数保留给批量窗内的路径入队场景与既有测试。
    """
    opened = None
    if paths:
        before = len(win.rows)
        try:
            win.add_paths(paths)
        except Exception:
            logging.getLogger("nkart").exception("命令行入队失败: %r", paths)
        if len(win.rows) > before:
            opened = win.rows[before].src
    if opened:
        win.open_editor(opened)
    # 提示（打开与否都发；open_editor 成功时不写状态栏，不会互相覆盖）
    parts = []
    if skipped:
        parts.append("忽略无法打开的参数：" + "；".join(
            f"{p}（{why}）" for p, why in skipped[:3])
            + ("…" if len(skipped) > 3 else ""))
    if opened:
        if parts:
            parts.insert(0, f"已打开 {os.path.basename(opened)}")
    elif paths:
        parts.append("所选内容里没有可打开的图片")
    if parts:
        win.statusBar().showMessage("；".join(parts), 6000)
    return opened


def _apply_cli_media(media, paths, skipped=None):
    """W105④④：带文件参数启动 → 只开看图窗显示该图，不弹批量窗。

    目录参数递归收集后取第一张；失败/不支持的参数写进看图窗文件标签，
    不弹窗不崩。返回实际打开的路径（没开则 None）。
    """
    log = logging.getLogger("nkart")
    files = []
    for p in (paths or []):
        if os.path.isdir(p):
            for root_, _dirs, names in os.walk(p):
                for n in sorted(names):
                    if os.path.splitext(n)[1].lower() in core.INPUT_EXTS:
                        files.append(os.path.join(root_, n))
        else:
            files.append(p)
    opened = None
    for f in files:
        try:
            if media.open(f):
                opened = f
                break
        except Exception:                       # noqa: BLE001 友好提示不崩
            log.exception("命令行打开失败: %r", f)
    parts = []
    if skipped:
        parts.append("忽略无法打开的参数：" + "；".join(
            f"{p}（{why}）" for p, why in skipped[:3])
            + ("…" if len(skipped) > 3 else ""))
    if opened:
        if parts:
            media.lbl_file.setText(
                f"已打开 {os.path.basename(opened)}；" + "；".join(parts))
    else:
        if paths:
            parts.append("所选内容里没有可打开的图片")
        if parts:
            media.lbl_file.setText("；".join(parts))
    return opened


def create_primary_window(app, argv=None):
    """W105④①：第一界面装配（可测，不进 event loop）。

    无参/带参都先建 MediaWindow（看图/编辑）；MainWindow 懒加载——只有
    点看图窗的「批量处理…」才创建并显示。返回 (media, holder)，
    holder["main"] 是已创建的批量窗（未点则为 None）。
    """
    icon_file = _icon_path()
    holder: dict = {"main": None}

    def show_batch():
        m = holder.get("main")
        if m is None:
            m = MainWindow()
            if icon_file:
                m.setWindowIcon(QIcon(icon_file))
            # W238/W241：批量页顶栏「‹ 返回看图」→ 回到看图/编辑窗。
            m.on_back = _back_to_media
            holder["main"] = m
        m.show()
        m.raise_()
        m.activateWindow()
        return m

    def _back_to_media():
        m = holder.get("main")
        if m is not None:
            m.hide()
        media.show()
        media.raise_()
        media.activateWindow()
        # W238：显式恢复批量前状态（媒体窗一直可见时不会有 showEvent/激活事件）
        restore = getattr(media, "_restore_after_batch", None)
        if callable(restore):
            restore()

    from editor_ui import MediaWindow
    media = MediaWindow(on_batch=show_batch)
    if icon_file:
        media.setWindowIcon(QIcon(icon_file))
    if argv is None:
        argv = app.arguments()[1:]
    cli_paths, cli_skipped = parse_cli_paths(argv)
    if cli_paths or cli_skipped:
        _apply_cli_media(media, cli_paths, cli_skipped)
    return media, holder


def main():
    _setup_file_log()
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(APP_ID)
    app.setApplicationVersion(APP_VERSION)

    # 中文字体兜底（审查清单 P3-11）：打包后的 exe 里 Qt 可能找不到
    # 字体目录（日志里的 QFontDatabase: Cannot find font directory），
    # 界面中文有变方框的风险。这里显式挑一个系统里存在的中文字体，
    # Qt 的默认字体（Segoe UI）没有中文字形。
    try:
        # 先显式加载系统中文字体文件（离屏/打包环境下 Qt 可能读不到
        # 系统字体目录），再从可用字体族里挑一个做界面字体。
        for fn in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf", "msyhbl.ttc"):
            fp = os.path.join(r"C:\Windows\Fonts", fn)
            if os.path.exists(fp):
                try:
                    QFontDatabase.addApplicationFont(fp)
                except Exception:
                    pass
        fams = set(QFontDatabase.families())
        # W186（看图细节优化 §4.1）：候选顺序与定稿 mock 一致——Segoe UI 优先，
        # 中文回落雅黑；原雅黑第一会把拉丁/数字/S/M/L 渲染得又细又宽。
        for name in ("Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei",
                     "SimHei", "DengXian"):
            if name in fams:
                app.setFont(QFont(name))
                break
    except Exception:
        pass

    # 全局 theme（design/theme.qss）—— 必须在 MainWindow 之前装好；
    # 窗口级几何锁定层由 MainWindow._apply_style 叠加
    apply_global_theme(app)

    # 应用图标
    icon_file = _icon_path()
    if icon_file:
        icon = QIcon(icon_file)
        if not icon.isNull():
            app.setWindowIcon(icon)
            QApplication.setWindowIcon(icon)

    # W105④：第一界面 = 看图窗（空态/带图都先开它）；批量窗懒加载，
    # 只有点看图窗的「批量处理…」才创建/显示 MainWindow。
    media, _holder = create_primary_window(app)
    media.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
