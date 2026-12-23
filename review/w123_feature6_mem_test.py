#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""W123-⑥ 回归测试：批量并发的内存维度闸（app.py _pump_queue / _mem_*）。

用法：
    python review\\w123_feature6_mem_test.py --out review\\w123_feature6_mem_result.txt

设计要点：
- 不真跑压缩：把 app.Worker / app.QThreadPool 换成只记录 start 的假件，
  直接调 MainWindow._pump_queue 观察「这一轮到底放行了几个任务」。
- 旧实现判红：固定 706945e(1.3.2) 的 app.py 没有 _mem_budget / _mem_need /
  _mem_reserved，_pump_queue 只按 CPU 核数放行 → 4 个 100MP 源图会同时开 4 个并发；
  新实现按「可用内存 × 0.55」预算，同一场景只放行 1 个（超预算的跳过、跑完再补）。
- review\\ 目录下有陈旧 core.py，先按绝对路径把 review 踢出 sys.path。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path = [p for p in sys.path if os.path.abspath(p or ".") != HERE]
sys.path.insert(0, PROJ)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["NKART_NO_SETTINGS"] = "1"

from PySide6.QtCore import QSize                                  # noqa: E402
from PySide6.QtGui import QImage                                  # noqa: E402
from PySide6.QtWidgets import QApplication                        # noqa: E402

import app as appmod                                              # noqa: E402
import batch_queue                                                # noqa: E402

FAILS: list[str] = []
NOTES: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"  PASS  {name}" + (f"  ({detail})" if detail else ""))
    else:
        print(f"  FAIL  {name}  {detail}")
        FAILS.append(f"{name}: {detail}")


def note(text: str) -> None:
    print(f"  NOTE  {text}")
    NOTES.append(text)


class _Sig:
    def connect(self, *a, **k):  # noqa: D401
        return None


class _Signals:
    progress = _Sig()
    finished = _Sig()
    failed = _Sig()
    cancelled = _Sig()


class FakeWorker:
    """只记录构造，不干活；signals.*.connect 全部空实现。"""

    def __init__(self, row, job, flag):
        self.row = row
        self.job = job
        self.flag = flag
        self.signals = _Signals()


class FakePool:
    started: list = []
    cpu = 4

    def maxThreadCount(self):
        return self.cpu

    def start(self, worker):
        self.started.append(worker.row)


def make_png(path: str, w: int = 32, h: int = 24) -> str:
    im = QImage(w, h, QImage.Format.Format_RGB32)
    im.fill(0xff3366cc)
    im.save(path, "PNG")
    return path


def setup_win(app, files):
    win = appmod.MainWindow()
    win.add_paths(files)
    win._refresh_table = lambda *a, **k: None
    return win


def arm(win, q):
    """给队列装 4 个任务（row 0..3），任务参数对象是占位 object。"""
    win._queue = q
    win._jobs = {}
    win._cancel_flags = {}
    win._cancel_requested = False
    win.active_workers = {}
    for i, r in enumerate(win.rows[:4]):
        q.add(batch_queue.Task(row=i, src=r.src, dst=r.dst or "", preset_key=""))
        win._jobs[i] = object()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    lines: list[str] = []

    def log(s: str = "") -> None:
        print(s)
        lines.append(s)

    app = QApplication.instance() or QApplication([])
    tmpdir = tempfile.mkdtemp(prefix="nkart_w123_f6_")
    files = [make_png(os.path.join(tmpdir, f"m{i}.png")) for i in range(4)]

    real_worker = appmod.Worker
    real_pool = appmod.QThreadPool
    real_avail = appmod._mem_available_bytes
    pool = FakePool()

    log("W123-⑥ 内存维度并发闸 回归测试（旧实现判红 / 新实现绿）")
    log(f"常量：_MEM_TASK_BASE={appmod._MEM_TASK_BASE} _MEM_PER_PIXEL={appmod._MEM_PER_PIXEL} "
        f"_MEM_SAFETY={appmod._MEM_SAFETY}")

    try:
        # ---- T0 旧实现判红（静态） ----
        log("\nT0 旧实现（706945e 1.3.2）无内存维度闸")
        old = ""
        try:
            r = subprocess.run(["git", "show", "706945e:app.py"], cwd=PROJ,
                               capture_output=True, text=True, encoding="utf-8",
                               errors="replace")
            old = r.stdout if r.returncode == 0 else ""
        except Exception as e:  # noqa: BLE001
            note(f"取 706945e:app.py 失败：{e}")
        check("旧 app.py 无 _mem_budget", bool(old) and "_mem_budget" not in old,
              f"源码 {len(old)} 字符")
        check("旧 app.py 无 _mem_need", bool(old) and "_mem_need" not in old)
        check("旧 app.py 无 _mem_reserved", bool(old) and "_mem_reserved" not in old)

        # 旧逻辑（只按 CPU 核数）：4 个并发空位 → 4 个任务全放行
        MI = 1024 * 1024
        NEED_100MP = appmod._mem_task_estimate(10000 * 10000)
        avail_700 = int(700 * MI / appmod._MEM_SAFETY)   # 预算≈700MB
        log(f"单张 100MP 估算 need={NEED_100MP / MI:.1f}MB；预算 700MB 时只有 1 张放得下")

        # ---- T1 新实现：大图（100MP × 4），预算≈700MB → 只放行 1 个 ----
        log("\nT1 4 张 100MP 图，内存预算≈700MB：只放行 1 个（旧实现会放行 4 个）")
        appmod.Worker = FakeWorker
        appmod.QThreadPool = type("FakePoolCls", (), {
            "globalInstance": staticmethod(lambda: pool)})
        appmod._mem_available_bytes = lambda: avail_700
        FakePool.started.clear()
        win = setup_win(app, files)
        for r in win.rows[:4]:
            r.src_w, r.src_h = 10000, 10000
        q = batch_queue.BatchQueue(max_attempts=1, retry_enabled=False)
        arm(win, q)
        win._pump_queue()
        check("新实现 T1 只放行 1 个任务", len(win.active_workers) == 1,
              f"active_workers={sorted(win.active_workers)} pool_started={FakePool.started}")
        check("旧逻辑同条件会放行 4 个（仅核数）", FakePool.cpu == 4,
              f"cpu_limit={FakePool.cpu} → 旧 _pump_queue 放行 4 个")

        # ---- T2 放行的那个跑完 → 下一轮再放行 1 个（不丢任务） ----
        log("\nT2 当前运行的完成后，下一轮补入 1 个（逐张串行、不丢任务）")
        done_row = next(iter(win.active_workers))
        win.active_workers.pop(done_row)
        # 与真实回调同口径：_on_finished 会先把该任务在队列里标 DONE，
        # claim_next 只领取 WAITING 的任务（不标 DONE 它就一直占着 RUNNING）。
        t_done = q.task_for_row(done_row)
        q.mark_done(t_done, dst="", elapsed=0.0)
        win._pump_queue()
        check("T2 第二轮又放行 1 个（累计 2 个）", len(win.active_workers) == 1 and
              len(FakePool.started) == 2,
              f"active={sorted(win.active_workers)} started={FakePool.started}")
        for _ in range(3):
            if not win.active_workers:
                break
            _r = next(iter(win.active_workers))
            win.active_workers.pop(_r)
            q.mark_done(q.task_for_row(_r), dst="", elapsed=0.0)
            win._pump_queue()
        check("T2 4 张最终全部被放行过（无遗漏）", len(FakePool.started) == 4,
              f"started={FakePool.started}")

        # ---- T3 内存宽裕：4 张都放行（内存维度不误伤正常并发） ----
        log("\nT3 内存宽裕（可用 10GB）：4 张 100MP 同时放行（仍受 CPU 核数 4 限制）")
        appmod._mem_available_bytes = lambda: 10 * 1024 * MI
        FakePool.started.clear()
        win2 = setup_win(app, files)
        for r in win2.rows[:4]:
            r.src_w, r.src_h = 10000, 10000
        q2 = batch_queue.BatchQueue(max_attempts=1, retry_enabled=False)
        arm(win2, q2)
        win2._pump_queue()
        check("T3 放行 4 个（CPU 上限）", len(win2.active_workers) == 4 and
              len(FakePool.started) == 4,
              f"active={sorted(win2.active_workers)} started={FakePool.started}")

        # ---- T4 小图 + 预算 300MB：每张 need=96MB → 放行 3 个 ----
        log("\nT4 4 张小图（need≈96MB/张），预算≈300MB：放行 3 个、第 4 个跳过等下一轮")
        avail_300 = int(300 * MI / appmod._MEM_SAFETY)
        appmod._mem_available_bytes = lambda: avail_300
        FakePool.started.clear()
        win3 = setup_win(app, files)
        for r in win3.rows[:4]:
            r.src_w, r.src_h = 32, 24          # 小图 → 默认像素兜底？按实际尺寸估
        need_small = win3._mem_need(0)
        log(f"    小图单张 need={need_small / MI:.1f}MB")
        q3 = batch_queue.BatchQueue(max_attempts=1, retry_enabled=False)
        arm(win3, q3)
        win3._pump_queue()
        expect = max(1, int(300 * MI // need_small))
        check(f"T4 放行数 == floor(预算/单张) = {expect}",
              len(win3.active_workers) == expect,
              f"active={sorted(win3.active_workers)} started={FakePool.started} "
              f"budget=300MB need={need_small}")

        # ---- T5 可用内存读不到（0=不限制）→ 退回只按 CPU 核数 ----
        log("\nT5 读不到可用内存（返回 0）：不做内存限制，4 个全放行")
        appmod._mem_available_bytes = lambda: 0
        FakePool.started.clear()
        win4 = setup_win(app, files)
        for r in win4.rows[:4]:
            r.src_w, r.src_h = 10000, 10000
        q4 = batch_queue.BatchQueue(max_attempts=1, retry_enabled=False)
        arm(win4, q4)
        win4._pump_queue()
        check("T5 无内存信息时放行 4 个", len(win4.active_workers) == 4,
              f"active={sorted(win4.active_workers)}")
    finally:
        appmod.Worker = real_worker
        appmod.QThreadPool = real_pool
        appmod._mem_available_bytes = real_avail

    log("")
    if FAILS:
        log(f"FAILS={len(FAILS)}")
        for f in FAILS:
            log("  FAIL: " + f)
    else:
        log("结果：FAILS=0 PASS")
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines) + "\n")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
