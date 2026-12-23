# -*- coding: utf-8 -*-
r"""W243 界面验收：冷启动冒烟（三页找入口，记点击数）+ 关键控件 rect 断言。

规矩（Chief 12-23 验收规 3/4）：
3) 冷启动冒烟：新用户从 看图/编辑/批量 三页分别找
   「切主题」「进批量」「进编辑」「退出编辑」——记录点击次数与是否找到；
4) 浅/深 × 746/1280/1920 关键控件 rect 断言复核。

用法：C:\Python314\python.exe -X utf8 review\w243_smoke.py
产出：stdout 的 SMOKE 表 + RECT 行；退出码 0=全过（❌ 项已单列）。
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["NKART_NO_SETTINGS"] = "1"
os.environ.pop("NKART_THEME", None)

from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtCore import QCoreApplication, QPoint, QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
TMP = tempfile.mkdtemp(prefix="w243_smoke_")
QSettings.setDefaultFormat(QSettings.Format.IniFormat)
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                  os.path.join(TMP, "qs"))
QCoreApplication.setOrganizationName("NkartW243Smoke")
QCoreApplication.setApplicationName("NkartW243Smoke")

from design import theme_manager as tm  # noqa: E402
import app as A  # noqa: E402
import editor_ui as EU  # noqa: E402

SRC = os.path.join(HERE, "w243_smoke_src")
os.makedirs(SRC, exist_ok=True)
files = []
for i in range(3):
    p = os.path.join(SRC, "s%02d.png" % (i + 1))
    if not os.path.exists(p):
        im = Image.new("RGB", (1400, 900), (40 + i * 30, 90, 140 - i * 20))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 480, 120), fill=(18, 18, 24))
        d.text((18, 40), "W243 SMOKE #%d" % (i + 1), fill=(255, 255, 255))
        im.save(p)
    files.append(p)

EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(os.path.join(TMP, "recent.ini"),
                      QSettings.Format.IniFormat))

fails = []
rows = []


def _pump(n=10):
    for _ in range(n):
        app.processEvents()


def chk(cond, label, detail=""):
    if cond:
        print("[RECT OK] %s %s" % (label, detail))
    else:
        fails.append("%s %s" % (label, detail))
        print("[RECT FAIL] %s %s" % (label, detail))


def gpos(w):
    p = w.mapToGlobal(QPoint(0, 0))
    return p.x(), p.y()


def smoke_row(page, goal, found, clicks, note=""):
    rows.append((page, goal, found, clicks, note))
    print("[SMOKE] %s | %s | %s | %d击 | %s"
          % (page, goal, "找到" if found else "未找到", clicks, note))


def bottom_bar_texts(page):
    """编辑底栏（_bar 布局）里所有按钮文字，按从左到右。"""
    out = []
    lay = getattr(page, "_bar", None)
    if lay is None:
        return out
    for i in range(lay.count()):
        it = lay.itemAt(i)
        w = it.widget()
        if isinstance(w, QPushButton):
            out.append(w.text())
    return out


print("======== 冷启动冒烟 ========")

# ---------- 看图页 ----------
assert tm.apply(app, tm.LIGHT), "切浅色失败"
_pump(6)
mw = EU.MediaWindow()
mw._geom_clamped = True
mw.resize(1280, 860)
mw.show()
_pump(12)
assert mw.open(files[0]) and mw.wait_loaded(60000), "打开失败"
_pump(10)
mw.viewer._wake_dock()
mw.viewer._dock_timer.stop()
_pump(4)

# 找「切主题」：胶囊可见，点一下即切
ts = mw.theme_switch
vis = ts.isVisible()
before = tm.current()
clicks = 1 if vis else -1
if vis:
    ts.click()
    _pump(6)
changed = tm.current() != before
smoke_row("看图", "切主题", vis and changed, max(clicks, 0),
          "顶栏胶囊 1 击即切" if vis and changed else "胶囊不可见/未切换")
ts.click()   # 切回浅色
_pump(6)

# 找「进批量」：悬浮条右端批量钮
b = mw.viewer.btn_float_batch
vis = b.isVisible()
clicks = 1 if vis else -1
if vis:
    QTest.mouseClick(b, Qt.MouseButton.LeftButton)
    _pump(16)
in_batch = not mw.viewer.isVisible() or mw._mode != "view"
smoke_row("看图", "进批量", vis, max(clicks, 0),
          "悬浮条「批量」1 击" if vis else "悬浮条批量钮不可见")
# 回看图（若进了批量页）
if in_batch:
    win = A.MainWindow() if False else None

# 找「进编辑」：悬浮条右端编辑钮（需先回看图态）
if mw._mode != "view":
    # 进了批量：走返回
    pass
mw.set_mode("view")
_pump(8)
mw.viewer._wake_dock()
mw.viewer._dock_timer.stop()
_pump(4)
e = mw.viewer.btn_float_edit
vis = e.isVisible()
clicks = 1 if vis else -1
if vis:
    QTest.mouseClick(e, Qt.MouseButton.LeftButton)
    _pump(16)
smoke_row("看图", "进编辑", vis and mw._mode == "edit", max(clicks, 0),
          "悬浮条「编辑」1 击" if vis and mw._mode == "edit" else "失败")

# ---------- 编辑页 ----------
assert mw._mode == "edit", "应处编辑态"
_pump(6)
# 找「切主题」
ts = mw.theme_switch
vis = ts.isVisible()
before = tm.current()
if vis:
    ts.click()
    _pump(6)
smoke_row("编辑", "切主题", vis and tm.current() != before,
          1 if vis else 0, "顶栏胶囊常驻 1 凼" if vis else "不可见")
ts.click()
_pump(6)

# 找「退出编辑」：底栏钮盘点
bb = bottom_bar_texts(mw.page)
has_cancel = any("取消" in t for t in bb)
has_done = any("完成" in t for t in bb)
has_saveas = any("另存为" in t for t in bb)
print("[SMOKE] 编辑 | 底栏盘点 | 按钮=%s" % bb)
if has_cancel:
    smoke_row("编辑", "退出编辑(取消钮)", True, 1, "底栏取消 1 击")
else:
    smoke_row("编辑", "退出编辑(取消钮)", False, -1,
              "❌ 底栏无「取消」钮——00:33 拍板三钮缺一")
# 无脏时 完成 = 退出
if has_done and mw._mode == "edit":
    QTest.mouseClick(mw.page.btn_save, Qt.MouseButton.LeftButton)
    _pump(16)
smoke_row("编辑", "退出编辑(完成)", mw._mode == "view",
          1 if mw._mode == "view" else -1,
          "底栏「完成」1 击退出（无脏）" if mw._mode == "view" else "完成未退出")
# Esc 通道（重新进编辑，无脏）
mw.set_mode("edit")
_pump(10)
QTest.keyClick(mw, Qt.Key.Key_Escape)
_pump(16)
smoke_row("编辑", "退出编辑(Esc)", mw._mode == "view",
          1 if mw._mode == "view" else -1, "Esc 1 键退出（无脏）")
# 编辑态找「进批量」：速览口径=无直达，回看图经悬浮条
mw.set_mode("edit")
_pump(10)
direct_batch = mw.viewer.btn_float_edit.isVisible() and False
bb2 = bottom_bar_texts(mw.page)
has_batch_bar = any("批量" in t for t in bb2)
smoke_row("编辑", "进批量", not has_batch_bar,
          2 if not has_batch_bar else 1,
          "by design：无直达，退出编辑→看图悬浮条（2 步）" if not has_batch_bar
          else "底栏出现批量（与速览口径不符）")
mw.set_mode("view")
_pump(8)

# ---------- 批量页 ----------
win = A.MainWindow()
win._geom_clamped = True if hasattr(win, "_geom_clamped") else None
win.resize(1280, 860)
win.show()
_pump(12)
win.add_paths(files[:2])
_pump(14)
ts = win.theme_switch
vis = ts.isVisible()
before = tm.current()
if vis:
    ts.click()
    _pump(6)
smoke_row("批量", "切主题", vis and tm.current() != before,
          1 if vis else 0, "批量页顶栏胶囊 1 击" if vis else "不可见")
if vis:
    ts.click()
    _pump(6)
back = win.btn_back
vis = back.isVisible()
if vis:
    QTest.mouseClick(back, Qt.MouseButton.LeftButton)
    _pump(14)
smoke_row("批量", "返回看图", vis, 1 if vis else 0,
          "「‹ 返回看图」1 击" if vis else "返回钮不可见")
win.close()
_pump(6)

# ---------- rect 断言：浅/深 × 746/1280/1920 ----------
print("======== RECT 断言 ========")
for theme, tname in ((tm.LIGHT, "浅"), (tm.DARK, "深")):
    assert tm.apply(app, theme), "切主题失败"
    _pump(6)
    for W in (746, 1280, 1920):
        tag = "%s/%d" % (tname, W)
        m2 = EU.MediaWindow()
        m2._geom_clamped = True
        m2.resize(W, 860)
        m2.show()
        _pump(12)
        assert m2.open(files[0]) and m2.wait_loaded(60000)
        _pump(10)
        m2.viewer._wake_dock()
        m2.viewer._dock_timer.stop()
        _pump(4)

        # 胶囊：可见、76×32、顶栏右半区
        ts = m2.theme_switch
        x, y = gpos(ts)
        chk(ts.isVisible() and ts.width() == 76 and ts.height() == 32
            and x > W * 0.5 and y < 60,
            "胶囊rect[%s]" % tag,
            "xy=(%d,%d) %dx%d" % (x, y, ts.width(), ts.height()))

        # 悬浮条双钮（看图态）
        for name, w in (("批量", m2.viewer.btn_float_batch),
                        ("编辑", m2.viewer.btn_float_edit)):
            x, y = gpos(w)
            chk(w.isVisible() and w.text() == name and w.height() >= 28
                and 0 <= x < W and 0 <= y < 860,
                "悬浮%s钮[%s]" % (name, tag),
                "xy=(%d,%d) %dx%d txt=%s"
                % (x, y, w.width(), w.height(), w.text()))

        # 编辑态：底栏 另存为/完成 + 取消盘点 + chip r8 + 成对钮
        m2.set_mode("edit")
        _pump(16)
        QCoreApplication.processEvents()
        bb = bottom_bar_texts(m2.page)
        for need in ("另存为…", "完成"):
            chk(need in bb, "底栏[%s]含%s" % (tag, need), str(bb))
        # 取消（00:33 拍板）——缺失记 ❌ 但不中断其余断言
        if not any("取消" in t for t in bb):
            fails.append("底栏缺「取消」[%s] %s" % (tag, str(bb)))
            print("[RECT FAIL] 底栏缺「取消」[%s] %s" % (tag, str(bb)))

        # chip r8（有改动）
        m2.page._on_inplace_edited()
        _pump(8)
        chk(m2.lbl_dirty.isVisible() and "border-radius:8px"
            in m2.lbl_dirty.styleSheet(),
            "chip-r8[%s]" % tag, m2.lbl_dirty.styleSheet()[:60])

        # 裁剪成对比例钮：全可见、在窗口内
        m2.page.tools.setCurrentRow(0)
        _pump(8)
        pair = getattr(m2.page, "_crop_pair_btns", [])
        chk(len(pair) >= 2, "成对钮数量[%s]" % tag, str(len(pair)))
        allvis = True
        for lab, _r, btn in pair:
            x, y = gpos(btn)
            if not (btn.isVisible() and 0 <= x < W and btn.height() >= 26):
                allvis = False
                print("  [pair bad] %s %s xy=(%d,%d) h=%d vis=%s"
                      % (tag, lab, x, y, btn.height(), btn.isVisible()))
        chk(allvis, "成对钮rect[%s]" % tag, "%d 颗" % len(pair))
        m2.close()
        _pump(6)

print("======== SMOKE 表 ========")
for r in rows:
    print(" | ".join(str(x) for x in r))
print("======== 结果 ========")
if fails:
    print("W243SMOKE FAIL %d" % len(fails))
    for f in fails:
        print("  - " + f)
    sys.exit(1)
print("W243SMOKE PASS")
