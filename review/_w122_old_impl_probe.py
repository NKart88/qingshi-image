# -*- coding: utf-8 -*-
"""W122 对照探针：把 W122 回归用例跑在「修复前的 viewer.py」上，必须红灯。

同时定量演示旧实现为什么会被 Windows 标「未响应」：
同样一个「不报进度、只睡 1 秒」的假 core，同一段空窗里——
  旧实现（同步跑在 UI 线程）：UI 定时器几乎一次都转不动 → 窗口冻结；
  新实现（后台线程 + 信号）：UI 定时器照常转 → 窗口活着。

用法：python review/_w122_old_impl_probe.py
"""
import importlib.util
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("NKART_THEME", "dark")

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import core  # noqa: E402
import test_gui  # noqa: E402

OLD = os.path.join(HERE, "review", "_viewer_before_w122.py")

app = QApplication.instance() or QApplication(sys.argv)

spec = importlib.util.spec_from_file_location("viewer", OLD)
old_viewer = importlib.util.module_from_spec(spec)
sys.modules["viewer"] = old_viewer
spec.loader.exec_module(old_viewer)
print("[probe] 已加载修复前 viewer.py：", OLD)

# ---------- 1) 同一套回归断言跑在旧实现上：必须失败 ----------
try:
    test_gui.test_viewer_w122_compress_thread()
except BaseException as e:  # noqa: BLE001
    print(f"[probe] 旧实现 → 用例红灯（预期）：{type(e).__name__}: {e}")
else:
    print("[probe] 旧实现竟然通过了 —— 回归用例没抓到 bug，用例需重写")
    sys.exit(1)

# ---------- 2) 定量演示：旧实现 UI 线程在无进度空窗期间冻结 ----------
real = core.compress_to_size
ticks = {"n": 0, "silent_delta": -1, "silent_secs": 0.0}


def slow(job, progress=None, should_cancel=None):
    """假 core：先空窗 1 秒（完全不报进度），再交给真实现。"""
    t0 = time.time()
    b = ticks["n"]
    time.sleep(1.0)
    ticks["silent_delta"] = ticks["n"] - b
    ticks["silent_secs"] = time.time() - t0
    return real(job, progress=progress, should_cancel=should_cancel)


core.compress_to_size = slow
try:
    src = test_gui.make_noisy_src("w122_probe.png", (900, 700))
    dlg = old_viewer.CompressDialog(src, 900, 700)
    dlg.spin_mb.setValue(1.0)

    timer = QTimer()
    timer.setInterval(10)
    timer.timeout.connect(lambda: ticks.__setitem__("n", ticks["n"] + 1))
    timer.start()

    t0 = time.time()
    dlg._on_go()          # 旧实现：同步跑在 UI 线程上
    blocked = time.time() - t0
    timer.stop()
    print(
        f"[probe] 旧实现 _on_go() 同步占住 UI 线程 {blocked:.2f}s；"
        f"其中无进度空窗 {ticks['silent_secs']:.2f}s 内，"
        f"UI 定时器只转了 {ticks['silent_delta']} 次"
        f"（新实现同一段是 ~80 次）→ 空窗期间窗口无响应"
    )
finally:
    core.compress_to_size = real
print("[probe] 完成")
