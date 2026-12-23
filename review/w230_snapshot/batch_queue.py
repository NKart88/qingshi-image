# -*- coding: utf-8 -*-
"""
队列调度与容错（N4，#W14）——纯逻辑，无 Qt。

职责（#W14 四·N4）：
- 暂停/继续：暂停后不再取新任务，正在跑的跑完；
- 失败自动重试 1 次（可配置），仍失败标记跳过继续；
- 损坏文件跳过并在汇总里列出路径与原因；
- 每行状态：等待中/处理中/已完成/已跳过/失败（+已取消），带进度与耗时；
- 绝不覆盖原图：产物与源同位置同名时自动改名（`_converted`，再撞加序号），
  由 app.py 批次循环与 core.run_job 双层兜底（W69 A2），本模块不再拦行。

app.py 只做接线：把 UI 的开始/暂停/回调翻译成这里的入队、领取与标记。
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

# 状态常量（与表格展示文案一致）
WAITING = "等待中"
RUNNING = "处理中"
DONE = "已完成"
SKIPPED = "已跳过"
FAILED = "失败"
CANCELLED = "已取消"

# 损坏文件的判定特征（Worker 失败消息里出现任一即视为源文件损坏，
# **不重试**——重试一个打不开的文件只会再失败一次）。
CORRUPT_PATTERNS = (
    "UnidentifiedImageError",
    "cannot identify image file",
    "broken data stream",
    "image file is truncated",
    "not a TIFF file",
    "decoding error",
    "SyntaxError",            # JPEG 头损坏时 Pillow 报的
    "EOFError",
    "Truncated File Read",    # 【W50·Q3】OSError: Truncated File Read → 判「跳过·损坏」非「失败·重试」
)


def is_corrupt(message: str) -> bool:
    """失败原因是否属于「源文件损坏」——损坏跳过，不重试。"""
    m = message or ""
    return any(p in m for p in CORRUPT_PATTERNS)


@dataclass
class Task:
    """一条队列任务（一个 输出 = 一个 task）。"""
    row: int                       # 对应表格行号
    src: str
    dst: str = ""
    state: str = WAITING
    attempts: int = 0              # 已发起次数（领取一次 +1）
    error: str = ""
    preset_key: str = ""           # 平台预设导出时非空
    started_at: float = 0.0        # 本行首次开始时间
    finished_at: float = 0.0
    elapsed: float = 0.0           # 累计耗时（秒，重试会累加）
    progress: float = 0.0          # 0-100
    stage: str = ""
    check_result: dict = None      # W215 主图体检结果（挂在任务旁，不动队列内核）

    @property
    def total_elapsed(self) -> float:
        if self.started_at <= 0:
            return self.elapsed
        end = self.finished_at or time.time()
        return self.elapsed + (end - self.started_at)


@dataclass
class Summary:
    """批末汇总：成功/跳过/失败 计数 + 可点开的明细列表。"""
    done: list = field(default_factory=list)       # (src, dst)
    failed: list = field(default_factory=list)     # (src, 原因)
    skipped: list = field(default_factory=list)    # (src, 原因)
    cancelled: list = field(default_factory=list)
    waiting: int = 0
    running: int = 0
    retried: int = 0                                # 发生过重试的任务数

    @property
    def ok_count(self) -> int:
        return len(self.done)

    @property
    def fail_count(self) -> int:
        return len(self.failed)

    @property
    def skip_count(self) -> int:
        return len(self.skipped)

    def brief(self) -> str:
        return (f"成功 {self.ok_count} 张 / 跳过 {self.skip_count} 张 "
                f"/ 失败 {self.fail_count} 张"
                + (f" / 已取消 {len(self.cancelled)} 张" if self.cancelled else "")
                + (f"（其中 {self.retried} 张重试过）" if self.retried else ""))


class BatchQueue:
    """
    任务队列：入队 → 领取（受暂停/并发限制）→ 标记完成/失败/跳过/取消。

    重试策略：失败时 ``retry=True`` 且 attempts < max_attempts → 回到
    等待中（由调用方再次 pump 领取）；否则终态失败。
    损坏文件（is_corrupt）不重试，直接跳过并进汇总明细。
    """

    def __init__(self, max_attempts: int = 2, retry_enabled: bool = True):
        # max_attempts=2 → 失败自动重试 1 次（首发 + 重试）
        self.max_attempts = max(1, int(max_attempts))
        self.retry_enabled = bool(retry_enabled)
        self.paused = False
        self.tasks: list[Task] = []
        self._retried_rows: set[int] = set()

    # ---------- 入队与领取 ----------

    def add(self, task: Task) -> Task:
        self.tasks.append(task)
        return task

    def claim_next(self, active_rows: set[int],
                   skip_rows: set[int] | None = None) -> Task | None:
        """
        取下一个可跑任务（FIFO）。暂停中、没有等待任务、或该行已在跑
        （重试与在跑任务不并发）时返回 None。

        ``skip_rows``（W123-⑥）：本轮**跳过**的行（例如「内存维度下暂时
        放不下的巨图」）。跳过的任务保持「等待中」，下轮仍会被领取——
        这是「巨图等其它任务跑完再单独跑」的实现点。
        """
        if self.paused:
            return None
        skip = skip_rows or set()
        for t in self.tasks:
            if (t.state == WAITING and t.row not in active_rows
                    and t.row not in skip):
                t.state = RUNNING
                t.attempts += 1
                if t.started_at <= 0:
                    t.started_at = time.time()
                t.progress = 0.0
                t.stage = ""
                return t
        return None

    def release(self, task: Task):
        """W123-⑥：领取后本轮暂不放行（如内存维度放不下）→ 放回等待中。

        不计尝试次数，也不保留首次开始时间——这是一次「没真正开跑」的领取。
        不归还的话任务会一直停在「处理中」：下一轮 pump 领不到它，
        批末判断（无等待任务）还会误以为整批已结束、把它丢掉。
        """
        if task.state == RUNNING:
            task.state = WAITING
            task.attempts = max(0, task.attempts - 1)
            if task.attempts == 0:
                task.started_at = 0.0

    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False

    # ---------- 终态标记 ----------

    def mark_done(self, task: Task, dst: str = "", elapsed: float = 0.0):
        task.state = DONE
        task.finished_at = time.time()
        task.elapsed += max(0.0, float(elapsed))
        task.progress = 100.0
        if dst:
            task.dst = dst

    def mark_failed(self, task: Task, error: str,
                    elapsed: float = 0.0) -> str:
        """
        标记一次失败，返回处置结果：

        - ``"skipped"``：源文件损坏 → 跳过（不重试），进汇总明细；
        - ``"retried"``：还有重试额度 → 回等待中，由调用方重新领取；
        - ``"failed"``：终态失败。
        """
        task.error = error or "未知错误"
        task.elapsed += max(0.0, float(elapsed))
        if is_corrupt(task.error):
            task.state = SKIPPED
            task.finished_at = time.time()
            return "skipped"
        if self.retry_enabled and task.attempts < self.max_attempts:
            task.state = WAITING
            self._retried_rows.add(task.row)
            return "retried"
        task.state = FAILED
        task.finished_at = time.time()
        return "failed"

    def mark_skipped(self, task: Task, reason: str):
        task.state = SKIPPED
        task.error = reason
        task.finished_at = time.time()

    def mark_cancelled(self, task: Task, elapsed: float = 0.0):
        task.state = CANCELLED
        task.finished_at = time.time()
        task.elapsed += max(0.0, float(elapsed))

    # ---------- 查询 ----------

    def task_for_row(self, row: int) -> Task | None:
        for t in self.tasks:
            if t.row == row:
                return t
        return None

    @property
    def active_count(self) -> int:
        return sum(1 for t in self.tasks if t.state == RUNNING)

    @property
    def waiting_count(self) -> int:
        return sum(1 for t in self.tasks if t.state == WAITING)

    @property
    def finished(self) -> bool:
        return all(t.state in (DONE, SKIPPED, FAILED, CANCELLED)
                   for t in self.tasks)

    def summary(self) -> Summary:
        s = Summary()
        for t in self.tasks:
            if t.state == DONE:
                s.done.append((t.src, t.dst))
            elif t.state == FAILED:
                s.failed.append((t.src, t.error))
            elif t.state == SKIPPED:
                s.skipped.append((t.src, t.error or "跳过"))
            elif t.state == CANCELLED:
                s.cancelled.append((t.src, "已取消"))
            elif t.state == WAITING:
                s.waiting += 1
            elif t.state == RUNNING:
                s.running += 1
        s.retried = len(self._retried_rows)
        return s


# 【W69 A1/A2 退役】原 preset_out_dir / source_in_output / guard_output 三件套
# （强制「原目录\_输出\预设名」落点 + 源在输出目录内跳过 + 套娃守卫）已删除：
# 预设导出改写用户选的输出目录（app._out_dir_for），源冲突一律改名 `_converted`
# 不再跳行——保护「绝不覆盖原图」由 app.py 批次循环与 core.run_job 兜底。
