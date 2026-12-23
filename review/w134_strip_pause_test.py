# -*- coding: utf-8 -*-
"""W134（1.3.4）胶片条性能修复回归：旧实现判红 / 新实现绿。

背景：W122 的空窗期 tick 断言在全量 test_gui 里被压到 7（要求 ≥10）→ 根因是
胶片条隐藏后 50ms shimmer 仍 update() 全部格子（目录 981 张）+ 线程池继续
解码整目录。本测试锁三件事：
  T1 隐藏即停：shimmer 定时器停、排队清空、在飞任务作废（gen +1、池清空）、
     隐藏期间已出图数不再增长、池 activeThreadCount()==0；
  T2 shimmer 只重绘可视区格子（旧实现 update() 全量格子）；
  T3 再次显示能恢复解码（不永久死锁）；
  T0 旧实现源码探针：backup/viewer_w129_pre_134.py 里没有 _pause_thumbs /
     hideEvent / _gen_box（旧实现跑本测试必红）。
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WORK = os.path.join(ROOT, "_w134_pause_work")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["NKART_NO_SETTINGS"] = "1"

LINES = []
FAILS = []


def check(cond, name, extra=""):
    tag = "PASS" if cond else "FAIL"
    LINES.append("  %s  %s  %s" % (tag, name, extra))
    if not cond:
        FAILS.append(name)
    return bool(cond)


def load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def main():
    out_path = os.path.join(HERE, "w134_strip_pause_result.txt")
    argv = sys.argv[1:]
    for i, a in enumerate(argv):
        if a == "--out" and i + 1 < len(argv):
            out_path = argv[i + 1]
    app_mod = load_mod("w134_viewer_app", os.path.join(ROOT, "viewer.py"))

    from PySide6.QtWidgets import QApplication, QWidget
    from PySide6.QtCore import QEventLoop, QTimer

    app = QApplication.instance() or QApplication([])
    LINES.append("W134 胶片条隐藏暂停 / 可视区 shimmer 回归（旧实现判红 / 新实现绿）")

    # ---- T0 旧实现源码探针 ----
    old = os.path.join(ROOT, "backup", "viewer_w129_pre_134.py")
    old_src = open(old, "r", encoding="utf-8").read() if os.path.exists(old) else ""
    LINES.append("T0 旧实现（1.3.4 之前 backup/viewer_w129_pre_134.py）无隐藏暂停/代际号")
    check(bool(old_src), "旧实现备份可读", "bytes=%d" % len(old_src))
    check("def _pause_thumbs" not in old_src, "旧实现无 _pause_thumbs")
    check("def hideEvent" not in old_src, "旧实现 FilmStrip 无 hideEvent")
    check("_gen_box" not in old_src, "旧实现无 _gen_box 代际号")
    check("self._labels[max(0, lo):hi + 1]" not in old_src,
          "旧实现 shimmer 不是只看可视区（全量 update）")

    # 准备 40 张 640x480 噪声 JPEG（解码耗时够长，能观察到隐藏前未解完）
    if os.path.isdir(WORK):
        shutil.rmtree(WORK)
    os.makedirs(WORK)
    from PIL import Image
    files = []
    for i in range(40):
        p = os.path.join(WORK, "p%02d.jpg" % i)
        im = Image.effect_noise((640, 480), 64 + i).convert("RGB")
        im.save(p, quality=85)
        files.append(p)

    def pump(ms=0.0):
        end = time.time() + ms
        while True:
            app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)
            if time.time() >= end:
                break
            time.sleep(0.01)

    # 单独 FilmStrip 放进顶层窗口（offscreen 也能 isVisible）
    host = QWidget()
    from PySide6.QtWidgets import QVBoxLayout
    lay = QVBoxLayout(host)
    lay.setContentsMargins(0, 0, 0, 0)
    strip = app_mod.FilmStrip()
    lay.addWidget(strip)
    host.resize(500, 200)
    host.show()
    pump(0.05)

    # ---- T1 隐藏即停 ----
    LINES.append("T1 显示→解码若干→隐藏：定时器停 / 队列清空 / 不再增长 / 池空闲")
    strip.set_files(files, select=files[0])
    pump(0.01)
    n_before = len(strip._done)
    LINES.append("    隐藏前已出图 %d / 40" % n_before)
    strip.hide()
    pump(0.05)
    n_hide = len(strip._done)
    check(n_hide <= n_before + 4, "hide 前出图数少（未解完）", "n=%d" % n_hide)
    check(strip._paused is True, "hide 后 _paused=True")
    check(not strip._shimmer_timer.isActive(), "hide 后 shimmer 定时器已停")
    check(strip._pending == [], "hide 后 pending 清空", "pending=%r" % strip._pending)
    check(strip._inflight == set(), "hide 后 inflight 清空",
          "inflight=%r" % list(strip._inflight)[:5])
    # 隐藏期间：让事件循环跑 0.8s（旧实现后台继续解码整目录）
    pump(0.8)
    n_after = len(strip._done)
    check(n_after == n_hide, "隐藏 0.8s 后已出图数不增长",
          "%d -> %d" % (n_hide, n_after))
    check(strip._shimmer_timer.isActive() is False, "隐藏期间 shimmer 未被重新拉起")
    pump(0.05)
    check(strip._pool.activeThreadCount() == 0, "隐藏后线程池无活跃线程",
          "active=%d" % strip._pool.activeThreadCount())

    # ---- T2 shimmer 只重绘可视区 ----
    LINES.append("T2 80 格目录、可视区只有几格：_tick_shimmer 只 update 可视区未出图格")
    strip.show()
    pump(0.02)
    big = files * 2                          # 80 个不同路径的 cell
    strip.set_files(big, select=big[0])
    strip._shimmer_timer.stop()
    lo, hi = strip._visible_range()
    vis = hi - lo + 1
    # 清掉可视区外已出图的（防止 decode 已完成干扰 update 计数）
    for c in strip._labels:
        c._pixmap = None
        c._error = False
    calls = {"n": 0}
    cell_cls = app_mod._ThumbCell
    orig_update = cell_cls.update
    cell_cls.update = lambda self, *a, **k: (calls.__setitem__("n", calls["n"] + 1),
                                             orig_update(self, *a, **k))
    try:
        strip._tick_shimmer()
    finally:
        cell_cls.update = orig_update
    LINES.append("    总格数=%d 可视区=%d(%d..%d) update 次数=%d"
                 % (len(big), vis, lo, hi, calls["n"]))
    check(calls["n"] <= vis, "shimmer 仅重绘可视区", "update=%d <= vis=%d"
          % (calls["n"], vis))
    check(not strip._shimmer_timer.isActive(), "手动调用后定时器仍未跑")

    # ---- T3 再次显示恢复 ----
    LINES.append("T3 再次 show：恢复 _paused=False，继续解码直到出图")
    strip._done.clear()
    strip._pending.clear()
    strip._inflight.clear()
    strip.show()
    pump(0.35)
    check(strip._paused is False, "show 后 _paused=False")
    got = len(strip._done)
    check(got > 0, "show 后重新出图", "done=%d" % got)
    check(strip._gen_box[0] > 0, "代际号已递增", "gen=%d" % strip._gen_box[0])

    host.close()
    app.processEvents()
    LINES.append("")
    LINES.append("结果：%s  FAILS=%d" % ("FAIL" if FAILS else "PASS", len(FAILS)))
    text = "\n".join(LINES) + "\n"
    print(text)
    try:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())
