# -*- coding: utf-8 -*-
"""W142 P0：悬浮条 +/- 缩放钮点击探针（offscreen）。
根因：btn_zoom_in/btn_zoom_out 历史上从未 connect clicked。
验证：点 + 应放大、点 - 应缩小、滑块跟随回写。"""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
sys.path.insert(0, ROOT)

from PIL import Image  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import viewer as V  # noqa: E402


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    img = os.path.join(tempfile.gettempdir(), "w142_zoom_probe.png")
    Image.new("RGB", (400, 300), (120, 160, 220)).save(img)

    v = V.ImageViewer()
    v.show()
    v.resize(900, 700)
    assert v.open(img), "open() 失败"
    assert v.wait_loaded(), "异步打开超时"

    s0 = v.canvas.scale
    v.btn_zoom_in.click()
    s1 = v.canvas.scale
    v.btn_zoom_out.click()
    s2 = v.canvas.scale

    fails = []
    if not (s1 > s0):
        fails.append(f"btn_zoom_in 点击未放大: {s0} -> {s1}")
    if not (s2 < s1):
        fails.append(f"btn_zoom_out 点击未缩小: {s1} -> {s2}")
    want = V._scale_to_slider(v.canvas.scale)
    if abs(v.sld_zoom.value() - want) > 1:
        fails.append(f"滑块未回写: slider={v.sld_zoom.value()} want={want}")

    print(f"s0={s0:.4f} s1={s1:.4f} s2={s2:.4f} slider={v.sld_zoom.value()}")
    if fails:
        for f in fails:
            print("FAIL:", f)
        return 1
    print("PROBE_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
