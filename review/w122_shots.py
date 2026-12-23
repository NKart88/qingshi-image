# -*- coding: utf-8 -*-
"""W122 双主题截图：main（②设置·压缩与格式）+ compress（压缩弹窗·压缩中态）。

产 4 张离屏图：
    review\\w122_light_main.png / w122_dark_main.png
    review\\w122_light_compress.png / w122_dark_compress.png

compress 截图走的是 W122 新增的**后台线程路径**（_on_go → _run_async →
_CompressThread），画面上应看到「压缩中…N%」与置灰的输入项——这是本轮
改动最直观的可见面。

NKART_NO_SETTINGS=1，不碰用户设置；结束复原深色、不写注册表。
"""
import os
import sys
import time

os.environ.setdefault("NKART_NO_SETTINGS", "1")
# 注意：**不要**设 QT_QPA_PLATFORM=offscreen——离屏平台下 Windows 中文字体
# 取不到（实测整屏豆腐块）；W121 截图脚本同样用默认 windows 平台。
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image                                 # noqa: E402
from PySide6.QtWidgets import QApplication            # noqa: E402

import app as appmod                                  # noqa: E402
import viewer as viewermod                           # noqa: E402
from design import theme_manager as tm                # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(os.path.dirname(HERE), "_test_gui")
W, H = 1240, 900


def make_src(name, size=(320, 240), color=(120, 60, 200)):
    p = os.path.join(WORK, name)
    os.makedirs(WORK, exist_ok=True)
    Image.new("RGB", size, color).save(p)
    return p


def make_noise_src(name, size=(4000, 3000)):
    """噪点图：纯色图压得飞快，截不到「压缩中」态；噪点图编码慢，
    能稳定停在探测阶段（W122 的进度可见面）。"""
    import numpy as np
    p = os.path.join(WORK, name)
    os.makedirs(WORK, exist_ok=True)
    rng = np.random.default_rng(20261219)
    arr = rng.integers(0, 256, size=(size[1], size[0], 3), dtype=np.uint8)
    Image.fromarray(arr, "RGB").save(p)
    return p


def pump(qapp, seconds):
    end = time.time() + seconds
    while time.time() < end:
        qapp.processEvents()
        time.sleep(0.01)


def shot_compress(qapp, theme, big_src, big_wh):
    """截压缩弹窗的「压缩中」态（W122 后台线程路径）。"""
    dlg = viewermod.CompressDialog(big_src, big_wh[0], big_wh[1])
    dlg.show()
    qapp.processEvents()
    dlg.spin_mb.setValue(0.4)          # 目标 0.4MB → 探测要走一会儿
    dlg._on_go()                        # → _run_async（后台线程）
    pump(qapp, 1.2)                     # 让第一帧进度刷出来（大图仍在探测阶段）
    dlg.grab().save(os.path.join(HERE, f"w122_{theme}_compress.png"))
    # 收尾：请求取消并等线程收工，别留悬挂 QThread
    dlg._on_cancel()
    for _ in range(600):
        qapp.processEvents()
        if not viewermod._LIVE_THREADS:
            break
        time.sleep(0.01)
    dlg.close()
    qapp.processEvents()


def main():
    qapp = QApplication(sys.argv)
    appmod.apply_global_theme(qapp)
    srcs = [make_src("w122_shot_a.png"), make_src("w122_shot_b.png")]
    big_wh = (4000, 3000)
    big_src = make_noise_src("w122_shot_big.png", big_wh)
    fails = []
    try:
        for theme in ("light", "dark"):
            if not tm.apply(qapp, theme):
                fails.append(f"tm.apply({theme})")
                continue
            win = appmod.MainWindow()
            win.resize(W, H)
            win.show()
            qapp.processEvents()
            win.add_paths(srcs)
            qapp.processEvents()
            win._goto_page(1)                 # ②设置
            win.nav.setCurrentRow(0)          # 压缩与格式
            qapp.processEvents()
            win.grab().save(os.path.join(HERE, f"w122_{theme}_main.png"))
            win.close()
            qapp.processEvents()
            shot_compress(qapp, theme, big_src, big_wh)
        print("SHOT_FAILS:", fails)
        print("W122_SHOTS", "PASS" if not fails else "FAIL")
    finally:
        tm.apply(qapp, "dark")                # 复原深色，不持久化


if __name__ == "__main__":
    main()
