"""W47 自检（offscreen，不写注册表）。

覆盖：[打开输出文件夹] 新建按钮（存在/初始禁用/tooltip/点亮/点击打开/坏路径提示）、
「浏览…」两模式常驻、simplemode 文案判据（无旧词、写五项、提画质与目标大小、§4.4 句）。
用法：NKART_NO_SETTINGS=1 QT_QPA_PLATFORM=offscreen python _w47_check.py
"""
import os
import sys
import tempfile

os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

import app  # noqa: E402

FAILS: list[str] = []


def check(name: str, cond: bool, extra: str = ""):
    print(("  ok   " if cond else "  FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond:
        FAILS.append(name)


def main() -> int:
    qa = QApplication.instance() or QApplication(sys.argv)
    win = app.MainWindow()
    win.show()

    print("== 1) 文案（simplemode 判据要点）==")
    tip = win.cmb_mode.toolTip()
    hint0 = win.lbl_mode_hint.text()
    check("tip 无旧词（三个/三项）", ("三个" not in tip) and ("三项" not in tip))
    check("tip 写明五项", "五项" in tip, tip[:46])
    check("tip 提画质与目标大小", ("画质" in tip) and ("目标大小" in tip))
    check("hint 简单态 无旧词", "三个" not in hint0, hint0[:40])
    check("hint 简单态 提画质与目标大小",
          ("画质" in hint0) and ("目标大小" in hint0))
    src = open("app.py", encoding="utf-8").read()
    check("app.py 源码无「只留三个常用项」", "只留三个常用项" not in src)
    check("源码有 W47 产物目录记录钩子", "记最近成功产物目录" in src)
    win.cmb_mode.setCurrentIndex(1)
    hint1 = win.lbl_mode_hint.text()
    check("hint 高级态 §4.4 句", "锁比例、不覆盖原图仍按默认生效" in hint1, hint1[:46])
    win.cmb_mode.setCurrentIndex(0)

    print("== 2) 浏览… 两模式常驻（W47）==")
    check("简单模式 btn_outdir 可见", win.btn_outdir.isVisible())
    check("简单模式 chk_same_dir 仍隐藏（D9 归高级）",
          not win.chk_same_dir.isVisible())
    win.cmb_mode.setCurrentIndex(1)
    check("高级模式 btn_outdir 可见", win.btn_outdir.isVisible())
    check("高级模式 chk_same_dir 可见", win.chk_same_dir.isVisible())
    win.cmb_mode.setCurrentIndex(0)

    print("== 3) [打开输出文件夹] 新建按钮 ==")
    b = win.btn_open_outdir
    check("存在且简单模式可见", b.isVisible())
    check("初始禁用（未跑过批次）", not b.isEnabled())
    check("禁用 tooltip = 指定文案",
          b.toolTip() == "处理完成后点这里打开导出的图片文件夹", b.toolTip())
    win.cmb_mode.setCurrentIndex(1)
    check("高级模式也可见", b.isVisible())
    win.cmb_mode.setCurrentIndex(0)

    # monkeypatch：不真开资源管理器 / 不弹真对话框
    opened: list[str] = []

    class _DeskStub:
        @staticmethod
        def openUrl(url):
            opened.append(url.toString())
            return True

    msgs: list[str] = []

    class _MsgStub:
        @staticmethod
        def information(parent, title, text, *a, **k):
            msgs.append(f"info:{text}")

        @staticmethod
        def warning(parent, title, text, *a, **k):
            msgs.append(f"warn:{text}")

    app.QDesktopServices = _DeskStub
    app.QMessageBox = _MsgStub

    d = tempfile.mkdtemp(prefix="w47chk_")
    win._last_outdir = d
    b.setEnabled(True)
    b.setToolTip(d)
    b.click()
    check("点亮后点击 → openUrl 收到 file: 路径",
          len(opened) == 1 and opened[0].startswith("file:"), opened[:1])

    win._last_outdir = os.path.join(d, "不存在的子目录")
    b.click()
    check("路径不存在 → 提示且不崩", len(msgs) == 1, str(msgs)[:90])

    win._last_outdir = ""
    b.setEnabled(False)
    b.setToolTip("处理完成后点这里打开导出的图片文件夹")
    _before = len(opened)
    b.click()
    check("禁用态点击无动作（不打开）", len(opened) == _before)

    print(("W47 探针全部通过 ✔" if not FAILS
           else f"W47 探针 FAIL {len(FAILS)} 项：{FAILS}"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    raise SystemExit(main())
