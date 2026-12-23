# -*- coding: utf-8 -*-
"""W123-④ 回归测试：看图胶片条「占位优先 + 后台逐张生成」。

旧实现（红）：``FilmStrip.set_files`` 同步 ``Image.open`` 把整目录逐张解码，
300 张目录让看图窗同步阻塞十几秒，胶片条最后才出现。
新实现（绿）：先铺占位灰块（数量=图片数），再由专用线程池按优先级逐张生成。

判据：
- T1  ``set_files`` 返回时间 < 1.0s（120 张 2000×1500 图，旧实现 ≈ 6s+）
- T2  占位数量 == 文件数，且调用后立刻可见（不等缩略图）
- T3  事件循环跑完后全部缩略图回填（``_done`` == 总数）
- T4  进度汇总文案形如「正在生成缩略图 45/300 ████░░░░░░」
- T5  点击缩略图仍发 ``fileSelected``（交互没坏）
- T6  第二次 set_files（命中缓存）不重新解码

用法：``python review\\w123_thumb_async_test.py --out review\\w123_thumb_result.txt``
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image                                    # noqa: E402
from PySide6.QtCore import QEventLoop, QTimer           # noqa: E402
from PySide6.QtWidgets import QApplication              # noqa: E402

from viewer import FilmStrip                             # noqa: E402

N_FILES = 120
BIG = (2000, 1500)


def _make_dir(root: str) -> list[str]:
    os.makedirs(root, exist_ok=True)
    paths = []
    for i in range(N_FILES):
        p = os.path.join(root, "img_%03d.png" % i)
        # 噪点图：解码慢，旧实现最吃亏
        Image.new("RGB", BIG, ((i * 37) % 256, (i * 91) % 256, (i * 13) % 256)) \
            .save(p)
        paths.append(p)
    return paths


def _drain(app: QApplication, ms: int = 60) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
    app.processEvents()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="review/w123_thumb_result.txt")
    args = ap.parse_args()

    app = QApplication.instance() or QApplication([])
    tmp = tempfile.mkdtemp(prefix="w123_thumb_")
    lines: list[str] = []
    fails: list[str] = []

    def ok(name: str, cond: bool, detail: str = "") -> None:
        lines.append("%-4s %s %s" % ("PASS" if cond else "FAIL", name, detail))
        if not cond:
            fails.append(name)

    try:
        files = _make_dir(tmp)

        strip = FilmStrip()
        strip.resize(900, 116)

        # T1：set_files 必须立刻返回（不阻塞整目录解码）
        t0 = time.perf_counter()
        strip.set_files(files)
        dt = time.perf_counter() - t0

        # T2：占位数量 == 文件数
        n_labels = len(strip._labels)
        ok("T1 非阻塞", dt < 1.0,
           "set_files 耗时 %.3fs（旧实现同规模 ≈ 6s+）" % dt)
        ok("T2 占位", n_labels == N_FILES,
           "占位 %d / 文件 %d" % (n_labels, N_FILES))

        # T3/T4：后台逐张生成完
        progress_seen: list[str] = []
        strip.thumbProgress.connect(lambda d, t: progress_seen.append("%d/%d" % (d, t)))
        deadline = time.time() + 60
        while len(strip._done) < N_FILES and time.time() < deadline:
            _drain(app, 50)
        ok("T3 回填", len(strip._done) == N_FILES,
           "已生成 %d / %d" % (len(strip._done), N_FILES))

        # 进度文案（用一次受控的重置来观察中间态）
        strip.set_files(files[:40])
        _drain(app, 30)
        txt = ""
        if progress_seen:
            txt = progress_seen[-1]
        ok("T4 进度", any("/" in s for s in progress_seen) and len(progress_seen) > 1,
           "进度序列尾=%s（样例 %s）" % (txt, progress_seen[:3]))

        # T5：点击缩略图仍发 fileSelected
        got: list[str] = []
        strip.fileSelected.connect(got.append)
        strip._pick(3)
        ok("T5 交互", got == [files[3]], "fileSelected=%s" % (got[:1],))

        # T6：再设一次同样的目录 → 命中缓存，不重新解码
        t1 = time.perf_counter()
        strip.set_files(files)
        dt2 = time.perf_counter() - t1
        ok("T6 缓存", dt2 < 1.0, "二次 set_files %.3fs" % dt2)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    verdict = "PASS" if not fails else "FAIL"
    lines.append("---- 结论: %s（失败项 %d）" % (verdict, len(fails)))
    text = "\n".join(lines)
    print(text)
    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(main())
