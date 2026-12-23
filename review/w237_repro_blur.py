# -*- coding: utf-8 -*-
"""W237 Bug1 复现探针：编辑页选「模糊涂抹」→画布拖一笔，看操作是否入栈/像素是否变化。"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("NKART_THEME", "dark")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import numpy as np
from PIL import Image
from PySide6.QtCore import QPointF
from PySide6.QtGui import QMouseEvent
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication

import editor_ui as EU


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    work = os.path.join(HERE, "review", "_w237_probe")
    os.makedirs(work, exist_ok=True)
    src = os.path.join(work, "noise.png")
    rng = np.random.default_rng(7)
    Image.fromarray(rng.integers(0, 256, (240, 320, 3), dtype=np.uint8)).save(src)

    mw = EU.MediaWindow()
    mw.resize(1280, 860)
    mw.show()
    try:
        assert mw.open(src), "open failed"
        assert mw.wait_loaded(60000), "wait_loaded timeout"
        mw.set_mode("edit")
        for _ in range(12):
            app.processEvents()
        page, cv = mw.page, mw.page.canvas
        row = [i for i, (tid, _n) in enumerate(EU.TOOLS) if tid == "blur"][0]
        page.tools.setCurrentRow(row)
        for _ in range(6):
            app.processEvents()
        assert cv.mode == "blur", cv.mode
        before = np.asarray(cv.ed.preview()).astype(np.int16).copy()
        # 在图像中部横向拖一笔
        pts = [(80, 120), (140, 120), (200, 120)]
        wpts = [cv.to_widget(QPointF(x, y)) for x, y in pts]
        ev = QMouseEvent(QEvent.Type.MouseButtonPress, wpts[0],
                         Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier)
        cv.mousePressEvent(ev)
        for p in wpts[1:]:
            ev = QMouseEvent(QEvent.Type.MouseMove, p,
                             Qt.MouseButton.NoButton,
                             Qt.MouseButton.LeftButton,
                             Qt.KeyboardModifier.NoModifier)
            cv.mouseMoveEvent(ev)
        ev = QMouseEvent(QEvent.Type.MouseButtonRelease, wpts[-1],
                         Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                         Qt.KeyboardModifier.NoModifier)
        cv.mouseReleaseEvent(ev)
        for _ in range(8):
            app.processEvents()
        after = np.asarray(cv.ed.preview()).astype(np.int16)
        diff = np.abs(after - before).max()
        changed = int((np.abs(after - before).sum(axis=2) > 0).sum())
        print("history=", cv.ed.history)
        print("status=", page.status_lbl.text())
        print("max_diff=", diff, "changed_px=", changed)
        print("REPRO_RESULT", "OK" if (changed > 0 and cv.ed.history) else "FAIL")
    finally:
        mw.close()
        for _ in range(8):
            app.processEvents()


if __name__ == "__main__":
    main()
