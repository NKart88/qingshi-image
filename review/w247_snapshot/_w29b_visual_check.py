# -*- coding: utf-8 -*-
"""W29 批3 验收1：1240×900 实窗视觉自检（截图 + 关键布局断言）。

用法：QT_QPA_PLATFORM=offscreen python w29b_visual_check.py
输出：_shot_simple.png / _shot_advanced.png + 断言结果
"""
import os
import sys

sys.path.insert(0, r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool")
os.environ.setdefault("NKART_NO_SETTINGS", "1")

from PySide6.QtWidgets import QApplication  # noqa: E402
import app  # noqa: E402

IMG_DIR = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\_test_gui"


def main() -> int:
    qa = QApplication.instance() or QApplication(sys.argv)
    win = app.MainWindow()
    win.resize(1240, 900)
    win.show()
    qa.processEvents()

    fails = []

    def check(name, ok, extra=""):
        print(("  ok   " if ok else "  FAIL ") + name + (f"  [{extra}]" if extra else ""))
        if not ok:
            fails.append(name)

    # 塞两张测试图并选中第一行
    imgs = sorted(
        os.path.join(IMG_DIR, f) for f in os.listdir(IMG_DIR)
        if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
    )[:2]
    if imgs:
        win.add_paths(imgs)
        win.table.selectRow(0)
    qa.processEvents()

    print("== 布局断言（1240×900 简单模式）==")
    # 要点2：开始/取消在右上（用全局坐标比较，geometry() 是相对父控件的）
    def gpos(w):
        p = w.mapTo(win, w.rect().topLeft())
        return p.x(), p.y()
    sx, sy = gpos(win.btn_start)
    cx, cy = gpos(win.btn_cancel)
    rx, _ = gpos(win.splitter.widget(1))
    check("开始/取消在右列（右上区域）", sx >= rx and cx >= rx,
          f"start=({sx},{sy}) right_pane_x={rx}")
    check("开始/取消 y 在参数区顶部", sy < 260, f"y={sy}")
    # 要点3：左列预览区
    check("预览区存在且可见", win.previewFrame.isVisible())
    check("选中行后缩略图有 pixmap",
          not win.preview_thumb.pixmap().isNull() if imgs else True)
    check("预览信息含状态文字", "状态" in win.preview_info.text(),
          win.preview_info.text().splitlines()[0][:40] if win.preview_info.text() else "")
    # 要点1：简单模式只有压缩目标展开
    check("简单模式：压缩目标卡展开", win.w_output.is_expanded)
    check("简单模式：裁剪与变换折叠", not win.w_transform.is_expanded)
    # 要点4：阶段文字
    check("页脚有阶段标签", hasattr(win, "lbl_stage") and win.lbl_stage is not None)
    check("开始按钮在运行行（页脚之外）",
          win.btn_start.parent() is not None and win.btn_start.geometry().y() < 300)

    win.grab().save(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 "_shot_simple.png"))
    print("截图：_shot_simple.png")

    print("== 高级模式 ==")
    win.cmb_mode.setCurrentIndex(1)
    qa.processEvents()
    check("高级模式：裁剪与变换展开", win.w_transform.is_expanded)
    win.grab().save(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 "_shot_advanced.png"))
    print("截图：_shot_advanced.png")

    if fails:
        print(f"FAIL {len(fails)} 项: {fails}")
        return 1
    print("批3 视觉自检全部通过 ✔")
    return 0


if __name__ == "__main__":
    sys.exit(main())
