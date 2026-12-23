# -*- coding: utf-8 -*-
"""
W14 证据截图（3 张，offscreen）：
  _w14/shots/preset_selected.png   预设多选选中态（卡头摘要、预设（N）、提示行）
  _w14/shots/enlarge_dialog.png    N3 放大询问弹窗（是/否/取消）
  _w14/shots/failure_summary.png   批末状态栏非模态失败汇总
运行：python _w14_shots.py
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app as app_mod  # noqa: E402
from app import MainWindow  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "_w14", "shots")
WORK = os.path.join(HERE, "_test_gui")


def _mk(name: str, size=(400, 300), bad: bool = False) -> str:
    from PIL import Image, ImageDraw
    os.makedirs(WORK, exist_ok=True)
    p = os.path.join(WORK, name)
    if bad:
        with open(p, "wb") as f:
            f.write(b"not-an-image" * 10)
        return p
    im = Image.new("RGB", size, (120, 160, 200))
    d = ImageDraw.Draw(im)
    d.ellipse((40, 40, size[0] - 40, size[1] - 40), fill=(230, 200, 90))
    im.save(p)
    return p


def shot_preset(app) -> None:
    w = MainWindow()
    w.resize(1366, 768)
    w.add_paths([_mk("shot_src.png")])
    for key in ("amazon_main_2000", "doudian_sq_1500"):
        act = next((a for a in w.btn_platform.menu().actions()
                    if a.data() == key), None)
        if act is not None:
            act.setChecked(True)
            w._on_platform_action(key)
    w.show()
    app.processEvents()
    app.processEvents()
    w.grab().save(os.path.join(OUT, "preset_selected.png"))
    print("shot:", os.path.join(OUT, "preset_selected.png"))
    w.close()


def shot_enlarge_dialog(app) -> None:
    """用与 _ask_enlarge 完全相同的参数弹一个真 QMessageBox，抓完即关。"""
    w = MainWindow()
    w.add_paths([_mk("shot_src.png")])
    text = ("以下任务的目标尺寸大于原图，放大不会增加真实细节：\n\n"
            "• shot_src.png（amazon_main_2000）：原图 400×300，预设目标 2000×2000\n\n"
            "选「是」＝按原尺寸/适配尺寸输出（推荐，不放大）\n"
            "选「否」＝仍然放大（结果行标 ⚠ 已放大）\n"
            "选「取消」＝这批先不跑")
    box = QMessageBox(w)
    box.setWindowTitle("目标大于原图")
    box.setText(text)
    box.setStandardButtons(QMessageBox.StandardButton.Yes
                           | QMessageBox.StandardButton.No
                           | QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(QMessageBox.StandardButton.Yes)
    box.show()
    for _ in range(3):
        app.processEvents()
    box.grab().save(os.path.join(OUT, "enlarge_dialog.png"))
    print("shot:", os.path.join(OUT, "enlarge_dialog.png"))
    box.close()
    w.close()


def shot_failure_summary(app) -> None:
    """跑一个必失败的小批，等批末，抓状态栏汇总。"""
    w = MainWindow()
    w.resize(1366, 768)
    w.add_paths([_mk("bad1.png", bad=True), _mk("bad2.png", bad=True)])
    w.chk_retry.setChecked(False)
    act = next((a for a in w.btn_platform.menu().actions()
                if a.data() == "amazon_main_2000"), None)
    if act is not None:
        act.setChecked(True)
        w._on_platform_action("amazon_main_2000")
    # 放大弹窗自动答「是」，不挡批
    real_box = app_mod.QMessageBox

    class _Auto:
        StandardButton = real_box.StandardButton

        @classmethod
        def question(cls, *a, **k):
            return cls.StandardButton.Yes

        @classmethod
        def warning(cls, *a, **k):
            return cls.StandardButton.Ok

        information = warning
        critical = warning

    app_mod.QMessageBox = _Auto
    w.show()
    w.start_all()
    shot = os.path.join(OUT, "failure_summary.png")

    def done():
        if w.active_workers or (w._queue is not None and w._queue.waiting_count):
            return
        timer.stop()
        app.processEvents()
        w.grab().save(shot)
        print("shot:", shot, "| 状态栏:", w.statusBar().currentMessage())
        app_mod.QMessageBox = real_box
        w.close()
        app.quit()

    timer = QTimer()
    timer.timeout.connect(done)
    timer.start(200)
    QTimer.singleShot(30000, lambda: (print("超时"), app.quit()))
    app.exec()
    timer.stop()


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    app = QApplication(sys.argv)
    shot_preset(app)
    shot_enlarge_dialog(app)
    shot_failure_summary(app)
    print("W14 截图完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
