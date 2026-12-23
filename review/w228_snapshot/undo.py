# -*- coding: utf-8 -*-
"""
撤销栈（第 2 阶段 W6）。

纯 Python、无 Qt 依赖，供 ``editor.py`` 与界面共用。

设计要点：

- 栈里存的是**操作描述**（``Op``，含参数），不是整张图的位图快照——
  这样 30 步撤销不会吃掉几百 MB 内存，大图也能撑住；
- 每次 ``push`` 都会清空 redo 分支（和所有编辑器一致）；
- ``undo()`` / ``redo()`` 返回 ``(label, op)``，``label`` 是中文，
  界面直接显示「已撤销：裁剪」「已重做：亮度」；
- 上限默认 100 步（要求是至少 30 步），超限时丢掉最老的一步。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class Op:
    """一次可撤销的编辑操作：类型 + 参数 + 中文名。"""

    kind: str
    params: dict = field(default_factory=dict)
    label: str = ""

    def __post_init__(self):
        if not self.label:
            self.label = OP_LABELS.get(self.kind, self.kind)


#: 操作类型的中文名（撤销提示、图层列表、历史记录都用它）
OP_LABELS = {
    "crop": "裁剪",
    "rotate90": "旋转 90°",
    "rotate": "旋转",
    "flip_h": "水平翻转",
    "flip_v": "垂直翻转",
    "adjust": "调色",
    "brightness": "亮度",
    "contrast": "对比度",
    "saturation": "饱和度",
    "temperature": "色温",
    "tint": "色调",
    "highlights": "高光",
    "shadows": "阴影",
    "sharpness": "锐度",
    "brush": "画笔",
    "eraser": "橡皮擦",
    "mosaic": "马赛克",
    "blur_brush": "模糊涂抹",
    "text": "文字",
    "shape": "形状",
    "resize": "调整尺寸",
    "canvas": "画布",
    "filter": "滤镜",
}


class UndoStack:
    """
    操作栈：记录已做的操作，支持撤销 / 重做。

    ``limit`` 默认 100（要求 ≥30）。返回值约定：

    - ``undo()`` → ``(中文提示, Op)``，没有可撤销时返回 ``(None, None)``；
    - ``redo()`` 同理；
    - ``peek_undo_label()`` 只看提示不弹栈，界面用来把菜单项置灰/显示文案。
    """

    def __init__(self, limit: int = 100):
        if limit < 1:
            raise ValueError("撤销步数上限至少为 1")
        self.limit = int(limit)
        self._done: list[Op] = []
        self._redo: list[Op] = []

    # ---- 写入 ----
    def push(self, op: Op) -> Op:
        """记录一步新操作；同时清空重做分支。"""
        if not isinstance(op, Op):
            raise TypeError(f"只能压入 Op，收到 {type(op).__name__}")
        self._done.append(op)
        if len(self._done) > self.limit:      # 超限丢最老的
            del self._done[0]
        self._redo.clear()
        return op

    # ---- 读取 ----
    def __len__(self) -> int:
        return len(self._done)

    @property
    def can_undo(self) -> bool:
        return bool(self._done)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    @property
    def ops(self) -> list[Op]:
        """当前生效的操作序列（按顺序，从原图开始重放）。"""
        return list(self._done)

    @property
    def undo_labels(self) -> list[str]:
        """历史记录用：已做操作的中文名。"""
        return [o.label for o in self._done]

    def peek_undo_label(self) -> Optional[str]:
        return self._done[-1].label if self._done else None

    def peek_redo_label(self) -> Optional[str]:
        return self._redo[-1].label if self._redo else None

    # ---- 撤销 / 重做 ----
    def undo(self) -> tuple[Optional[str], Optional[Op]]:
        if not self._done:
            return None, None
        op = self._done.pop()
        self._redo.append(op)
        return f"已撤销：{op.label}", op

    def redo(self) -> tuple[Optional[str], Optional[Op]]:
        if not self._redo:
            return None, None
        op = self._redo.pop()
        self._done.append(op)
        return f"已重做：{op.label}", op

    def clear(self) -> None:
        self._done.clear()
        self._redo.clear()

    def snapshot(self) -> dict:
        """给测试/调试用的可序列化快照。"""
        return {
            "done": [(o.kind, dict(o.params), o.label) for o in self._done],
            "redo": [(o.kind, dict(o.params), o.label) for o in self._redo],
        }


def replay(image: Any, ops: list[Op], apply_fn) -> Any:
    """
    把操作序列重放到图上——``apply_fn(image, op) -> image`` 由 editor 提供。

    预览（代理图）和导出（全分辨率）走的是同一份 ``ops``，
    只是底图不同，这就是「无损编辑：保存前才合成全分辨率」的实现方式。
    """
    for op in ops:
        image = apply_fn(image, op)
    return image
