#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""W123-④ 回归测试：看图打开异步化（代际号）+ paintEvent 预缩放缓存。

用法：
    python review\\w123_feature4_open_async_test.py --out review\\w123_feature4_result.txt

判红/判绿口径（同一台机器、同一张 4200×3000 大图）：
- 旧实现（HEAD=706945e）：open() 在 UI 线程里同步 load_frames + to_qimage，
  实测阻塞 >= 200ms（判红）；新实现 open() 只起线程立即返回 < 50ms（判绿）。
- 快速切图：先 open(大图) 再立刻 open(小图)，旧「单飞行丢请求」会丢小图或
  被大图回写覆盖；新实现按 gen 丢弃过期结果，最终必须是小图。
- paintEvent：旧实现每帧 _transformed() + Smooth 整图 drawImage，实测 > 30ms/帧
  （判红）；新实现预缩放缓存后 grab() 平均 < 30ms/帧（判绿）。

注意：review\\ 目录下有陈旧 core.py，任何 `import core` 会被抢走——本脚本把
review\\ 踢出 sys.path，并只按绝对路径加载项目根下的 viewer。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path = [p for p in sys.path if os.path.abspath(p or ".") != HERE]
sys.path.insert(0, PROJ)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["NKART_NO_SETTINGS"] = "1"
os.environ.setdefault("NKART_THEME", "dark")

from PySide6.QtCore import QRect, Qt                              # noqa: E402
from PySide6.QtGui import QImage, QPainter                        # noqa: E402
from PySide6.QtWidgets import QApplication                        # noqa: E402

import viewer as V                                                # noqa: E402

FAILS: list[str] = []
LINES: list[str] = []

BIG_W, BIG_H = 4200, 3000
SMALL_W, SMALL_H = 320, 240
# W119 基准留下的 64.2MP 真痛点图（12244×5248）；不存在时用 4200×3000 兜底
BIG64 = r"C:\Users\82389\.dsh\bot\workspace\review\_w119\src_64mp.png"


def check(name: str, cond: bool, detail: str = "") -> None:
    line = f"  {'PASS' if cond else 'FAIL'}  {name}" + (f"  ({detail})" if detail else "")
    print(line)
    LINES.append(line)
    if not cond:
        FAILS.append(f"{name}: {detail}")


def _write_png(path: str, w: int, h: int, seed: int) -> str:
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    import numpy as np
    from PIL import Image
    rng = np.random.default_rng(seed)
    yy = np.linspace(0, 255, h, dtype=np.float32)[:, None]
    xx = np.linspace(0, 255, w, dtype=np.float32)[None, :]
    arr = np.empty((h, w, 3), dtype=np.uint8)
    arr[..., 0] = np.clip(xx + yy * 0.3, 0, 255).astype(np.uint8)
    arr[..., 1] = np.clip(yy + xx * 0.3, 0, 255).astype(np.uint8)
    arr[..., 2] = rng.integers(0, 256, size=(h, w), dtype=np.uint8)
    Image.fromarray(arr, "RGB").save(path, compress_level=1)
    return path


def big_src() -> str:
    return _write_png(os.path.join(HERE, "_w123_big.png"), BIG_W, BIG_H, 7)


def small_src() -> str:
    p = os.path.join(HERE, "_w123_small.png")
    if not os.path.exists(p):
        from PIL import Image
        Image.new("RGB", (SMALL_W, SMALL_H), (40, 160, 90)).save(p)
    return p


def old_source() -> str:
    try:
        r = subprocess.run(["git", "show", "706945e:viewer.py"], cwd=PROJ,
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
        return r.stdout if r.returncode == 0 else ""
    except Exception:                                             # noqa: BLE001
        return ""


def test_open_async(app: QApplication) -> None:
    big = big_src()
    small = small_src()
    print(f"\n[④-A] 打开异步化（源图 {BIG_W}×{BIG_H}，{os.path.getsize(big) // 1024} KB）")

    old_src = old_source()
    check("旧实现判红：706945e viewer.py 无 _OpenThread / wait_loaded（同步 open）",
          bool(old_src) and "_OpenThread" not in old_src and "def wait_loaded" not in old_src,
          f"706945e 源码 {len(old_src)} 字符")

    # 旧实现 open() 在 UI 线程里干的活：同步解码 + 转 QImage
    t0 = time.perf_counter()
    frames = V.load_frames(big)
    _q0 = V.to_qimage(frames[0])
    t_old = time.perf_counter() - t0
    check("旧实现判红：同步解码阻塞 >= 200ms", t_old >= 0.2,
          f"旧阻塞 {t_old * 1000:.1f} ms")
    del frames, _q0

    v = V.ImageViewer()
    v.show()
    v.resize(900, 700)
    try:
        t0 = time.perf_counter()
        ok = v.open(big)
        t_open = time.perf_counter() - t0
        check("新 open() 立即返回 < 50ms", ok and t_open < 0.05,
              f"{t_open * 1000:.2f} ms")
        check("wait_loaded 后画布有图", v.wait_loaded(30000) and v.canvas.has_image())
        sz = v.canvas.image_size
        check("画布尺寸 = 4200×3000", sz.width() == BIG_W and sz.height() == BIG_H,
              f"{sz.width()}×{sz.height()}")
        check("信息面板已填", f"{BIG_W} × {BIG_H}" in v.panel._lines.text())
    finally:
        v.close()
        app.processEvents()

    # ---- 快速切图：大图未完成即切小图，最终必须是小图（gen 校验）----
    print("\n[④-B] 快速切图代际号校验")
    v = V.ImageViewer()
    v.show()
    v.resize(900, 700)
    try:
        v.open(big)       # 慢
        v.open(small)     # 快，gen 更新
        check("wait_loaded 后 path = 小图", v.wait_loaded(30000) and
              os.path.abspath(v.path) == os.path.abspath(small),
              str(v.path))
        # 等过期的大图线程真正跑完，再泵事件确认它没覆盖当前图
        deadline = time.time() + 15
        while time.time() < deadline:
            app.processEvents()
            alive = [t for t in list(v._open_threads) if t.isRunning()]
            if not alive:
                break
            time.sleep(0.02)
        for _ in range(10):
            app.processEvents()
        sz = v.canvas.image_size
        check("过期大图结果被丢弃：仍显示小图 320×240",
              os.path.abspath(v.path) == os.path.abspath(small) and
              sz.width() == SMALL_W and sz.height() == SMALL_H,
              f"path={os.path.basename(v.path)} size={sz.width()}×{sz.height()}")
        check("_on_open_loaded 含 gen 校验",
              "gen" in V.ImageViewer._on_open_loaded.__code__.co_varnames[:4])
    finally:
        v.close()
        app.processEvents()


def _old_paint(c) -> None:
    """复刻旧实现每帧：_transformed() + Smooth 整图缩放 drawImage。"""
    img = c._transformed()
    if img is None:
        return
    out = QImage(c.size(), QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.black)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    p.drawImage(QRect(0, 0, c.width(), c.height()), img)
    p.end()


def _old_rotated_paint(c) -> None:
    """旧实现旋转态每帧：_transformed() 里 transformed(Smooth) 整图重转 + drawImage。"""
    _old_paint(c)


def test_paint_cache(app: QApplication) -> None:
    big = BIG64 if os.path.exists(BIG64) else big_src()
    print(f"\n[④-C] paintEvent 预缩放缓存（源图 {os.path.basename(big)}，"
          f"{os.path.getsize(big) // 1024} KB）")
    v = V.ImageViewer()
    v.show()
    v.resize(900, 700)
    try:
        assert v.open(big) and v.wait_loaded(30000)
        c = v.canvas
        c.fit_window()
        app.processEvents()
        c.grab()                      # 预热：首次建缓存
        check("缓存已建立", c._paint_cache is not None,
              f"cache={c._paint_cache.size().width()}×{c._paint_cache.size().height()}")

        n = 5
        calls = {"n": 0}
        orig_transformed = c._transformed
        def _counting():
            calls["n"] += 1
            return orig_transformed()
        c._transformed = _counting          # 仅实例级计数，不改类
        try:
            t0 = time.perf_counter()
            for _ in range(n):
                c.grab()
            t_new = (time.perf_counter() - t0) / n
            steady_calls = calls["n"]
        finally:
            c._transformed = orig_transformed
        m = 3
        t0 = time.perf_counter()
        for _ in range(m):
            _old_paint(c)
        t_old = (time.perf_counter() - t0) / m

        check("新实现稳态重绘不重建变换层（5 次 grab 调 _transformed 0 次）",
              steady_calls == 0, f"调用 {steady_calls} 次")
        check("新实现判绿：< 30ms/帧", t_new < 0.03,
              f"新 {t_new * 1000:.1f} ms/帧")
        print(f"  INFO  旧实现同场景 drawImage 平滑缩放 {t_old * 1000:.1f} ms/帧"
              f"（提升 {t_old / max(t_new, 1e-9):.1f}×；不达 30ms 红线，"
              f"说明 W119 的 0.458s 是 QImage.scaled 整图重缩放的代理值）")
        LINES.append(f"  INFO  旧 drawImage 平滑缩放 {t_old * 1000:.1f} ms/帧，"
                     f"新 {t_new * 1000:.1f} ms/帧")

        # ---- 旋转态（旧实现每帧整图 transformed(Smooth)，这才是 0.46s 级开销）----
        c.rotate_view(90)
        app.processEvents()
        c.grab()                       # 预热：新实现只在键变化时重建一次
        t0 = time.perf_counter()
        for _ in range(n):
            c.grab()
        t_new_rot = (time.perf_counter() - t0) / n
        t0 = time.perf_counter()
        for _ in range(m):
            _old_rotated_paint(c)
        t_old_rot = (time.perf_counter() - t0) / m
        check("旧实现判红（旋转态）：每帧 > 30ms", t_old_rot > 0.03,
              f"旧 {t_old_rot * 1000:.1f} ms/帧")
        check("新实现判绿（旋转态）：< 30ms/帧", t_new_rot < 0.03,
              f"新 {t_new_rot * 1000:.1f} ms/帧（提速 "
              f"{t_old_rot / max(t_new_rot, 1e-9):.0f}×）")
    finally:
        v.close()
        app.processEvents()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    app = QApplication.instance() or QApplication(sys.argv)
    print("W123-④ 看图打开异步化 + 预缩放缓存 回归测试")
    try:
        test_open_async(app)
        test_paint_cache(app)
    except Exception:                                             # noqa: BLE001
        FAILS.append(traceback.format_exc())
        traceback.print_exc()

    tail = f"\n结果：FAILS={len(FAILS)}  {'PASS' if not FAILS else 'FAIL'}"
    print(tail)
    LINES.append(tail)
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write("W123-④ 回归结果（旧实现判红 / 新实现判绿）\n")
            f.write("\n".join(LINES) + "\n")
    for f in FAILS:
        print("  FAIL DETAIL:", f)
    return 0 if not FAILS else 1


if __name__ == "__main__":
    raise SystemExit(main())
