# -*- coding: utf-8 -*-
"""W244 ④ 真实操作路径冒烟（offscreen 脚本模拟，跑 0c7715c 快照代码）。

路径：开文件夹 → 翻图 → 点缩略图 → 悬浮条进编辑 → 改一笔 → 点取消
     → 守卫浮条三钮各分支（取消/放弃并看图/保存并看图）→ 完成
     → 批量 → 返回恢复 → Delete → undo（不复活已删文件，W227 口径）。
每步截图存 review\\w244_smoke\\。
"""
import hashlib
import os
import sys

os.environ.setdefault("NKART_NO_SETTINGS", "1")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "w244_snapshot"))
SHOTS = os.path.join(HERE, "w244_smoke")
SRC = os.path.join(SHOTS, "_src")
os.makedirs(SRC, exist_ok=True)

from PIL import Image  # noqa: E402
from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (QApplication, QMainWindow,  # noqa: E402
                               QMessageBox, QPushButton)

import app as appmod  # noqa: E402
import editor_ui as EU  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
fails = []
log_lines = []


def check(cond, msg):
    tag = "ok" if cond else "FAIL"
    if not cond:
        fails.append(msg)
    log_lines.append("%s %s" % (tag, msg))
    print(tag, msg)


def pump(n=10):
    for _ in range(n):
        app.processEvents()


def shot(widget, name):
    fn = os.path.join(SHOTS, name + ".png")
    widget.grab().save(fn)
    print("shot:", fn)


def sha(p):
    return hashlib.sha1(open(p, "rb").read()).hexdigest()[:12]


def auto_modal_yes():
    w = app.activeModalWidget()
    if isinstance(w, QMessageBox):
        b = w.button(QMessageBox.StandardButton.Yes)
        if b is not None:
            b.click()


def arm_modal():
    for t in (60, 160, 320, 600):
        QTimer.singleShot(t, auto_modal_yes)


def find_btn(root, text):
    for b in root.findChildren(QPushButton):
        if b.text() == text:
            return b
    return None


def rotate_once(page):
    """真实点击旋转页「90°」方向钮 = 改一笔（W197 口径一步撤销）。"""
    page.tools.setCurrentRow(1)
    pump(6)
    b = None
    for cand in page.findChildren(QPushButton):
        if cand.text() == "90°":
            b = cand
            break
    assert b is not None, "找不到 90° 旋转钮"
    before = len(page.ed.stack.ops)
    b.click()
    pump(8)
    assert len(page.ed.stack.ops) == before + 1, "旋转未入栈"
    assert page.is_dirty(), "旋转后应为未保存"


# ---------- 0) 准备 8 张样张（留在 w244_smoke\\_src 作证据） ----------
files = []
for i in range(8):
    p = os.path.join(SRC, "smoke%02d.png" % (i + 1))
    Image.new("RGB", (320, 240), (40 + i * 25, 120, 200 - i * 20)).save(p)
    files.append(p)

main = mw = None
try:
    # ---------- 1) 开文件夹 ----------
    main = appmod.MainWindow()
    main.resize(1280, 860)
    main.show()
    pump(10)
    main.open_editor(files[0])
    pump(10)
    mw = main._media_win
    assert mw is not None and mw.wait_loaded(60000), "看图窗打开失败"
    strip = mw.viewer.strip
    n = strip.set_directory(files[0])
    pump(10)
    check(n == 8, "s01 开文件夹：胶片条装载 %d/8" % n)
    check(mw.viewer.path == files[0] or
          os.path.abspath(mw.viewer.path) == os.path.abspath(files[0]),
          "s01 当前图=第 1 张")
    shot(mw, "s01_open_folder")

    # ---------- 2) 翻图 ----------
    QTest.keyClick(mw.viewer, Qt.Key.Key_Right)
    pump(10)
    check(os.path.abspath(mw.viewer.path) == os.path.abspath(files[1]),
          "s02 翻图：→ 到第 2 张")
    shot(mw, "s02_next_image")

    # ---------- 3) 点缩略图 ----------
    cells = strip._labels
    check(len(cells) >= 5, "s03 缩略图单元存在：%d" % len(cells))
    QTest.mouseClick(cells[4], Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.NoModifier, cells[4].rect().center())
    pump(12)
    check(os.path.abspath(mw.viewer.path) == os.path.abspath(files[4]),
          "s03 点缩略图：跳到第 5 张")
    shot(mw, "s03_thumb_click")

    # ---------- 4) 悬浮条进编辑 ----------
    fe = mw.viewer.btn_float_edit
    check(fe.isEnabled(), "s04 悬浮条「编辑」可用")
    fe.click()
    pump(12)
    check(mw._mode == "edit", "s04 悬浮条进编辑态")
    shot(mw, "s04_enter_edit")

    # ---------- 5) 改一笔 ----------
    rotate_once(mw.page)
    check(mw.lbl_dirty.text() == "● 未保存", "s05 改一笔后 chip=未保存")
    shot(mw, "s05_stroke")

    # ---------- 6) 点取消（守卫第三钮）----------
    mw.set_mode("view")            # 脏态切看图 → 弹底栏守卫
    pump(8)
    g = mw._guard
    check(g.isVisible(), "s06 未保存守卫浮条出现")
    labels = [b.text() for b in g.findChildren(QPushButton)]
    check(labels == ["保存并看图", "放弃并看图", "取消"],
          "s06 守卫三钮顺序：%s" % labels)
    shot(mw, "s06_guard_cancel")
    b_cancel = find_btn(g, "取消")
    b_cancel.click()
    pump(8)
    check(mw._mode == "edit", "s06 点取消：留在编辑态")
    check(mw.page.is_dirty(), "s06 点取消：改动保留")

    # ---------- 7) 守卫三钮分支：放弃并看图 ----------
    mw.set_mode("view")
    pump(8)
    b_disc = find_btn(mw._guard, "放弃并看图")
    h_before = sha(files[4])
    b_disc.click()
    pump(12)
    check(mw._mode == "view", "s07 放弃并看图：回看图态")
    check(not mw.page.is_dirty(), "s07 放弃后不再脏")
    check(len(mw.page.ed.stack.ops) == 0, "s07 放弃后撤销栈清空")
    check(sha(files[4]) == h_before, "s07 放弃=磁盘文件不变")
    shot(mw, "s07_guard_discard")

    # ---------- 8) 守卫三钮分支：保存并看图 ----------
    fe.click()
    pump(10)
    rotate_once(mw.page)
    mw.set_mode("view")
    pump(8)
    b_save = find_btn(mw._guard, "保存并看图")
    b_save.click()
    pump(15)
    check(mw._mode == "view", "s08 保存并看图：回看图态")
    check(not mw.page.is_dirty(), "s08 保存后清脏")
    check(sha(files[4]) != h_before, "s08 保存=磁盘文件已更新")
    shot(mw, "s08_guard_save")

    # ---------- 9) 完成（btn_save=btn_done）----------
    fe.click()
    pump(10)
    rotate_once(mw.page)
    mw.page.btn_save.click()
    pump(15)
    check(mw._mode == "view", "s09 「完成」保存并退出到看图")
    check(not mw.page.is_dirty(), "s09 完成后清脏")
    shot(mw, "s09_done")

    # ---------- 10) 批量 ----------
    bar = strip._scroll.horizontalScrollBar()
    if bar.maximum() > 0:
        bar.setValue(min(120, bar.maximum()))
        pump(6)
    scroll_before = bar.value()
    mw.viewer.btn_float_batch.click()
    pump(15)
    check(main.isVisible(), "s10 悬浮条「批量」打开批量页")
    check(main.lbl_top_title.text() == "批量处理", "s10 批量页标题")
    shot(main, "s10_batch")

    # ---------- 11) 返回恢复 ----------
    main.btn_back.click()
    pump(20)
    check(not main.isVisible() and mw.isVisible(), "s11 返回钮回到看图窗")
    check(mw._mode == "view", "s11 返回后模式保持")
    check(os.path.abspath(mw.viewer.path) == os.path.abspath(files[4]),
          "s11 返回后当前图不变")
    check(strip._scroll.horizontalScrollBar().value() == scroll_before,
          "s11 胶片条位置恢复：%d" % scroll_before)
    shot(mw, "s11_back_restore")

    # ---------- 12) Delete → 13) undo（W227：不复活已删文件）----------
    fe.click()
    pump(10)
    rotate_once(mw.page)                 # 让撤销栈非空
    target = os.path.abspath(mw.viewer.path)
    files_before = len(strip._files)
    arm_modal()
    QTest.keyClick(mw, Qt.Key.Key_Delete)   # MediaWindow.keyPressEvent（编辑态 Delete）
    pump(20)
    check(not os.path.exists(target), "s12 Delete：文件已入回收站（磁盘无此文件）")
    check(len(strip._files) == files_before - 1,
          "s12 胶片条同步移除：%d→%d" % (files_before, len(strip._files)))
    shot(mw, "s12_delete")
    check(len(mw.page.ed.stack.ops) == 0, "s13 Delete 后撤销栈清空（新会话）")
    mw.page.undo()
    pump(10)
    check(len(mw.page.ed.stack.ops) == 0, "s13 undo 后仍为空（无可撤销操作）")
    check(not os.path.exists(target), "s13 undo 未复活已删文件")
    check(target not in [os.path.abspath(f) for f in (strip._files or [])],
          "s13 已删文件不回胶片条")
    shot(mw, "s13_undo")

finally:
    for w in (mw, main):
        if w is not None:
            try:
                w.close()
            except Exception:
                pass
    pump(6)

with open(os.path.join(SHOTS, "w244_smoke_steps.log"), "w",
          encoding="utf-8") as f:
    f.write("\n".join(log_lines) + "\n")
print("=" * 50)
print("W244_SMOKE:", "PASS" if not fails else ("FAIL %d" % len(fails)))
for f_ in fails:
    print("  -", f_)
sys.exit(0 if not fails else 1)
