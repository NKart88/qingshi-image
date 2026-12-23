# -*- coding: utf-8 -*-
r"""W235 官网素材 8 项重拍（最终码 6ced0f9/2af8ea4，深色主题，假素材全脱敏）。

产出：
  review\w235_shots\        -- 本脚本的取证图（同时复制到 site_assets\w235\）
  site_assets\w235\01..08   -- 官网素材（jpg/png/mp4）
用法：
  C:\Python314\python.exe -X utf8 review\w235_site_shots.py
  C:\Python314\python.exe -X utf8 review\w235_site_shots.py 01 03 04 05 06 07 08 02
"""
import os
import sys
import json
import copy
import math
import time
import shutil
import traceback

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
# 真实桌面（DPR 2）渲染 -> 1820x1024 逻辑窗口抓出 3640x2048 像素，和旧 site_assets 一致
os.environ.pop("QT_QPA_PLATFORM", None)

from PySide6.QtCore import (QSettings, QPoint, QPointF, QEvent, Qt, QMimeData,  # noqa: E402
                            QUrl, QTimer)
from PySide6.QtGui import (QMouseEvent, QImage, QDropEvent, QPixmap,  # noqa: E402
                           QColor)
from PySide6.QtWidgets import (QApplication, QScrollArea, QSlider, QDialog,  # noqa: E402
                               QWidget)
from PySide6.QtTest import QTest  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import app as app_mod  # noqa: E402
import editor_ui as EU  # noqa: E402

OUT = os.path.join(HERE, "w235_shots")
SITE = os.path.join(ROOT, "site_assets", "w235")
os.makedirs(OUT, exist_ok=True)
os.makedirs(SITE, exist_ok=True)
DEMO = os.path.join(HERE, "_w235_demo")
PROD_DIR = os.path.join(DEMO, "products")
GAL_DIR = os.path.join(DEMO, "gallery")
PRODS = [os.path.join(PROD_DIR, n) for n in sorted(os.listdir(PROD_DIR))
         if n.lower().endswith((".jpg", ".jpeg", ".png"))]
POSTER = os.path.join(GAL_DIR, "a01-海报-6000x4000.jpg")
GIF = os.path.join(GAL_DIR, "g01-示例动图-8帧.gif")
PDF = os.path.join(GAL_DIR, "d01-示例文档-3页.pdf")
OCR_IMG = os.path.join(GAL_DIR, "ocr01-文字提取示例.png")
ID_IMG = os.path.join(GAL_DIR, "id01-假证件-打码示例.png")
CHAT_IMG = os.path.join(GAL_DIR, "chat01-假聊天截图.png")
BATCH10 = os.path.join(DEMO, "batch")
ID_REGIONS = os.path.join(DEMO, "id_regions.json")

# 输出目录（全部假素材）
RUN_OUT = os.path.join(DEMO, "_run_out")
VIDEO_DIR = os.path.join(DEMO, "_video_src")
VIEW_DIR = os.path.join(DEMO, "_viewer")
FRAMES = os.path.join(DEMO, "_frames")
WORK_INI = os.path.join(DEMO, "_w235_shots.ini")

WIN = 1820
HEI = 1024

results = []


# ---------------- 隔离 QSettings（绝不写用户配置） ----------------
class _IsoQS(QSettings):
    def __init__(self, *a, **k):
        super().__init__(WORK_INI, QSettings.Format.IniFormat)


app_mod.QSettings = _IsoQS
EU.QSettings = _IsoQS


def pump(n=16):
    for _ in range(n):
        app.processEvents()


def wait(ms=160):
    QTest.qWait(ms)


def _save_pix(img, name, to_site=True):
    path = os.path.join(OUT, name)
    img.save(path)
    if to_site:
        shutil.copyfile(path, os.path.join(SITE, name))
    size = os.path.getsize(path)
    good = size > 20000 and img.width() >= 1440
    results.append((name, img.width(), img.height(), size, good))
    print("[%s] %dx%d %d bytes %s" % (
        name, img.width(), img.height(), size, "OK" if good else "FAIL"))
    return path


def shot(widget, name, to_site=True):
    return _save_pix(widget.grab().toImage().copy(), name, to_site)


def _pil_rgb(path):
    return Image.open(path).convert("RGB")


def comp_overlay(base_img, overlay_img, x, y, name, to_site=True):
    """把浮层（菜单/对话框）按真实屏幕位置叠到窗口图上（坐标是 2x 像素）。"""
    bp = os.path.join(OUT, "_base_tmp.png")
    op = os.path.join(OUT, "_ov_tmp.png")
    base_img.save(bp)
    overlay_img.save(op)
    b = _pil_rgb(bp)
    o = _pil_rgb(op)
    bx, by = int(round(x)), int(round(y))
    b.paste(o, (bx, by))
    path = os.path.join(OUT, name)
    b.save(path)
    if to_site:
        shutil.copyfile(path, os.path.join(SITE, name))
    size = os.path.getsize(path)
    good = size > 20000 and b.width >= 1440
    results.append((name, b.width, b.height, size, good))
    print("[%s] %dx%d %d bytes %s" % (
        name, b.width, b.height, size, "OK" if good else "FAIL"))
    for p in (bp, op):
        try:
            os.remove(p)
        except OSError:
            pass
    return path


# ---------------- 公共窗口构造 ----------------
def new_main(theme="dark", h=HEI, w=WIN):
    assert tm.apply(app, theme), "theme apply failed"
    win = app_mod.MainWindow()
    win.move(0, 0)
    win.resize(w, h)
    win.show()
    pump(20)
    wait(240)
    return win


def new_media(path):
    mw = EU.MediaWindow()
    mw._geom_clamped = True
    mw.move(0, 0)
    mw.resize(WIN, HEI)
    mw.show()
    pump(20)
    wait(200)
    assert mw.open(path), "open fail: %s" % path
    assert mw.wait_loaded(60000), "wait_loaded timeout: %s" % path
    pump(12)
    wait(300)
    return mw


def _setup_scroll(win):
    for sa in win.findChildren(QScrollArea):
        w = sa.widget()
        if w is not None and w.isAncestorOf(win.w_platform):
            return sa
    return None


def _close_win(w):
    try:
        w._close_ok = True
    except Exception:
        pass
    try:
        w.close()
    except Exception:
        pass
    pump(10)
    wait(120)


def _statuses(win):
    return [r.status for r in win.rows]


# ============================================================
# 01 批量处理主界面：队列 12 张 + 8 项预设 chips + 目标体积输入框
# ============================================================
def stage01():
    win = new_main()
    win._goto_page(0)
    pump(10)
    wait(150)
    win.add_paths(PRODS)                 # 12 张假商品图
    pump(24)
    wait(300)
    win._goto_page(1)
    pump(16)
    wait(300)
    win.cmb_mode.setCurrentIndex(0)       # 简单模式（默认）
    pump(12)
    wait(200)
    sa = _setup_scroll(win)
    if sa is not None:
        sa.verticalScrollBar().setValue(0)
    pump(12)
    wait(200)
    # 选「微信上传」预设（chips 那组）
    btn = getattr(win, "preset_buttons", {}).get("wechat")
    print("[01] preset buttons:", sorted(getattr(win, "preset_buttons", {}).keys()))
    if btn is not None:
        btn.click()
        pump(16)
        wait(300)
        print("[01] after chip: fmt=%s quality=%s target_on=%s target=%s" % (
            win.cmb_format.currentData(), win.spin_quality.value(),
            win.chk_target_size.isChecked(), win.spin_target_mb.value()))
    shot(win, "01-批量处理主界面-深色.png")
    # 目标体积输入框：确保在画面内（简单模式滚动到 w_dims）
    if sa is not None:
        sa.ensureWidgetVisible(win.w_dims)
        pump(12)
        wait(200)
    shot(win, "01b-批量主界面-目标体积-深色.png")
    _close_win(win)


# ============================================================
# 01c 处理中进度条（大批量 120 张，抓「等待/处理中/完成」混合态）
# ============================================================
def _make_big_batch(n=120):
    src = os.path.join(DEMO, "_batch_big")
    if os.path.isdir(src):
        shutil.rmtree(src, ignore_errors=True)
    os.makedirs(src, exist_ok=True)
    files = []
    for i in range(n):
        base = PRODS[i % len(PRODS)]
        name = "%02d-%s" % (i + 1, os.path.basename(base))
        dst = os.path.join(src, name)
        shutil.copyfile(base, dst)
        files.append(dst)
    return files


def _make_big_slow(n=14):
    """大图（6000x4000 海报复制品）+ 1MB 目标体积：单张编码要数秒，才能抓到处理中。"""
    src = os.path.join(DEMO, "_batch_slow")
    if os.path.isdir(src):
        shutil.rmtree(src, ignore_errors=True)
    os.makedirs(src, exist_ok=True)
    files = []
    for i in range(n):
        dst = os.path.join(src, "%02d-海报-%d.jpg" % (i + 1, i + 1))
        shutil.copyfile(POSTER, dst)
        files.append(dst)
    return files


def stage01c():
    files = _make_big_slow(12)
    out = os.path.join(DEMO, "_big_out")
    if os.path.isdir(out):
        shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    win = new_main()
    win._goto_page(0)
    pump(8)
    wait(120)
    win.add_paths(files)
    pump(20)
    wait(300)
    win.chk_same_dir.setChecked(False)
    win.ed_outdir.setText(out)
    win._goto_page(1)
    pump(14)
    wait(200)
    btn = getattr(win, "preset_buttons", {}).get("wechat")
    if btn is not None:
        btn.click()
        pump(10)
        wait(150)
    # 输出 PNG（无损编码 6000x4000 单张 1-3 秒，才抓得到处理中）
    win.cmb_format.setCurrentIndex(win.cmb_format.findData("png"))
    pump(10)
    wait(150)
    print("[01c] queue=%d page=%d target_on=%s target=%s fmt=%s" % (
        len(win.rows), win.wizard.currentIndex(),
        win.chk_target_size.isChecked(), win.spin_target_mb.value(),
        win.cmb_format.currentData()))
    win._goto_page(2)
    pump(14)
    wait(200)
    win.start_all()
    assert win.active_workers, "批次没启动"
    print("[01c] right after start:", {s: _statuses(win).count(s) for s in set(_statuses(win))},
          "bar=%s" % win.bar.value(), flush=True)
    QTest.qWait(60)
    pump(4)
    best = None
    t0 = time.time()
    lastp = 0
    while time.time() - t0 < 150:
        st = _statuses(win)
        done = sum(1 for s in st if s in ("完成", "失败", "已跳过", "已取消"))
        waitn = sum(1 for s in st if s in ("等待中", "排队中"))
        running_set = [s for s in st
                       if s not in ("完成", "失败", "已跳过", "已取消",
                                    "等待中", "排队中")]
        proc = len(running_set)
        if proc >= 2 and best is None:
            best = (win.grab().toImage().copy(), done, proc, waitn)
            print("[01c] grabbed: done=%d running=%d wait=%d bar=%s stage=%s set=%s" % (
                done, proc, waitn, win.bar.value(), win.lbl_stage.text(),
                sorted(set(running_set))))
            break
        if not win.active_workers:
            break
        if time.time() - lastp > 4:
            lastp = time.time()
            print("[01c] ... done=%d running=%d wait=%d bar=%s st=%s" % (
                done, proc, waitn, win.bar.value(),
                sorted(set(st))[:6]), flush=True)
        app.processEvents()
        QTest.qWait(2)
    # 等批次结束
    t1 = time.time()
    while time.time() - t1 < 150:
        app.processEvents()
        QTest.qWait(30)
        q = getattr(win, "_queue", None)
        if not win.active_workers and (q is None or q.waiting_count == 0):
            break
    pump(20)
    wait(300)
    print("[01c] final:", {s: _statuses(win).count(s) for s in set(_statuses(win))})
    if best is None:
        print("[01c] MISS 处理中窗口，改用完成态")
        shot(win, "01c-批量-处理中-深色.png")
    else:
        _save_pix(best[0], "01c-批量-处理中-进度条-深色.png")
    _close_win(win)


# ============================================================
# 03 平台规格预设：高级模式预设菜单展开（亚马逊/抖店等平台组）
# ============================================================
def stage03():
    win = new_main(h=1100)                 # 预设菜单 ~1057 高，窗口加高才装得下整张菜单
    win._goto_page(0)
    pump(8)
    wait(120)
    win.add_paths(PRODS[:8])
    pump(20)
    wait(280)
    win._goto_page(1)
    pump(16)
    wait(250)
    win.cmb_mode.setCurrentIndex(1)           # 高级模式：平台预设卡可见
    pump(20)
    wait(300)
    sa = _setup_scroll(win)

    def scroll_platform():
        if sa is None:
            return
        inner = sa.widget()
        if inner is None:
            return
        y = win.w_platform.mapTo(inner, QPoint(0, 0)).y()
        sb = sa.verticalScrollBar()
        sb.setValue(max(0, y - 8))
        print("[03] scroll: platform_y=%d sb=%d/%d inner_h=%d vp_h=%d" % (
            y, sb.value(), sb.maximum(), inner.height(), sa.viewport().height()))

    scroll_platform()
    pump(16)
    wait(250)
    # 选 3 个平台预设（亚马逊 / 淘宝 / 拼多多）
    for key in ("amazon_main_1600", "taobao_sq_800", "pdd_34_750x1000"):
        men = win._platform_menu
        for a in men.actions():
            if a.isCheckable() and a.data() == key:
                a.setChecked(True)
                break
        win._on_platform_action(key)
        pump(8)
        wait(80)
    pump(14)
    wait(250)
    scroll_platform()
    pump(16)
    wait(300)
    print("[03] btn=%r hint=%r" % (
        win.btn_platform.text(), win.lbl_platform_hint.text()))
    base = win.grab().toImage().copy()
    menu = win._platform_menu
    btn = win.btn_platform
    menu.popup(btn.mapToGlobal(QPoint(0, btn.height())))
    pump(20)
    wait(300)
    mg = menu.mapToGlobal(QPoint(0, 0))
    rel = win.mapFromGlobal(mg)
    mimg = menu.grab().toImage().copy()
    menu.close()
    pump(10)
    wait(120)
    k = base.width() / float(win.width())
    mx, my = rel.x(), rel.y()
    mh_logical = mimg.height() / k
    if my < 4:
        my = 4
    if my + mh_logical > win.height() - 4:
        my = max(4, int(win.height() - mh_logical - 4))
    print("[03] menu real win-rel (%d,%d), placed (%d,%d) logical, k=%.2f, "
          "menu %dx%d px, win %dx%d" % (
              rel.x(), rel.y(), mx, my, k, mimg.width(), mimg.height(),
              win.width(), win.height()))
    comp_overlay(base, mimg, mx * k, my * k,
                 "03-平台规格预设-菜单展开-深色.png")
    # 单选摘要态（不展开菜单）
    win.cmb_mode.setCurrentIndex(1)
    pump(10)
    scroll_platform()
    pump(14)
    wait(200)
    shot(win, "03b-平台规格预设-单选-深色.png")
    _close_win(win)


# ============================================================
# 04 看图页：超大图 6000x4000 + 胶片条 + 右侧信息面板
# ============================================================
def _make_viewer_dir():
    if os.path.isdir(VIEW_DIR):
        shutil.rmtree(VIEW_DIR, ignore_errors=True)
    os.makedirs(VIEW_DIR, exist_ok=True)
    shutil.copyfile(POSTER, os.path.join(VIEW_DIR, "01-海报-6000x4000.jpg"))
    shutil.copyfile(GIF, os.path.join(VIEW_DIR, "02-动图-8帧.gif"))
    shutil.copyfile(PDF, os.path.join(VIEW_DIR, "03-示例文档-3页.pdf"))
    for i, p in enumerate(PRODS[:9]):
        shutil.copyfile(p, os.path.join(VIEW_DIR, "1%d-%s" % (i, os.path.basename(p))))
    return os.path.join(VIEW_DIR, "01-海报-6000x4000.jpg")


def stage04():
    poster = _make_viewer_dir()
    mw = new_media(poster)
    mw.set_mode("view")
    pump(10)
    v = mw.viewer
    v.btn_info.setChecked(True)     # 图片信息面板
    pump(16)
    wait(400)
    print("[04] panel visible=%s size=%dx%d info=%r" % (
        v.panel.isVisible(), v.panel.width(), v.panel.height(),
        {k: v.info.get(k) for k in ("width", "height", "frames", "pages")}))
    shot(mw, "04-看图页-超大图-胶片条-信息面板-深色.png")
    # 顺带：GIF 多帧（帧数）与 PDF 多页（页数）各一张
    try:
        mw2 = new_media(GIF)
        mw2.set_mode("view")
        v2 = mw2.viewer
        v2.btn_info.setChecked(True)
        pump(14)
        wait(300)
        print("[04] GIF info=", {k: v2.info.get(k) for k in
                                  ("width", "height", "frames", "pages")})
        shot(mw2, "04b-看图页-GIF多帧-深色.png")
        _close_win(mw2)
    except Exception:
        traceback.print_exc()
    try:
        mw3 = new_media(PDF)
        mw3.set_mode("view")
        v3 = mw3.viewer
        v3.btn_info.setChecked(True)
        pump(14)
        wait(300)
        print("[04] PDF info=", {k: v3.info.get(k) for k in
                                  ("width", "height", "frames", "pages")})
        shot(mw3, "04c-看图页-PDF多页-深色.png")
        _close_win(mw3)
    except Exception:
        traceback.print_exc()
    _close_win(mw)


# ============================================================
# 05 编辑页调色：8 项滑杆 + 撤销栈 + 对比原图
# ============================================================
def stage05():
    src = PRODS[0]
    mw = new_media(src)
    mw.set_mode("edit")
    pump(14)
    wait(300)
    page = mw.page
    page.tools.setCurrentRow(2)
    page.props.setCurrentIndex(2)
    pump(14)
    wait(250)
    assert page.canvas.mode == "adjust", page.canvas.mode
    # 已做 2 步（撤销栈非空、可撤销）
    page.ed.apply("adjust", brightness=22, contrast=-10)
    page.canvas.refresh()
    page._sync_history()
    pump(8)
    page.ed.apply("adjust", saturation=18, temperature=8)
    page.canvas.refresh()
    page._sync_history()
    pump(8)
    # 8 项滑杆都给出非零值（实时预览态，不额外压栈）
    want = {"brightness": 14, "contrast": 6, "highlights": -10, "shadows": 16,
            "saturation": 18, "temperature": 10, "tint": 5, "sharpness": 20}
    for k, val in want.items():
        s = page.adj_sliders.get(k)
        if s is not None:
            s.setValue(val)
    pump(14)
    wait(350)
    print("[05] undo enabled=%s redo=%s hist=%r compare=%s" % (
        page.btn_undo.isEnabled(), page.btn_redo.isEnabled(),
        page.lbl_hist.text(), page.btn_compare.isEnabled()))
    shot(mw, "05-编辑页调色-8滑杆-撤销栈-深色.png")
    _close_win(mw)


# ============================================================
# 06 马赛克打码：假证件
# ============================================================
def _send_drag(canvas, pts_img):
    """在画布上按图片坐标发一次左键拖拽（与真实鼠标同一条事件链）。"""
    pts = [canvas.to_widget(QPointF(x, y)) for x, y in pts_img]
    g0 = canvas.mapToGlobal(pts[0].toPoint())
    ev = QMouseEvent(QEvent.Type.MouseButtonPress, pts[0], QPointF(g0),
                     Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                     Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(canvas, ev)
    for p in pts[1:]:
        gp = canvas.mapToGlobal(p.toPoint())
        ev = QMouseEvent(QEvent.Type.MouseMove, p, QPointF(gp),
                         Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(canvas, ev)
    gl = canvas.mapToGlobal(pts[-1].toPoint())
    ev = QMouseEvent(QEvent.Type.MouseButtonRelease, pts[-1], QPointF(gl),
                     Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                     Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(canvas, ev)


def _mask_rect(canvas, rect, gap=44.0):
    x0, y0, x1, y1 = rect
    h = max(1.0, y1 - y0)
    n = max(1, int(math.ceil(h / gap)))
    for i in range(n):
        y = y0 + h * (i + 0.5) / n
        npts = 9
        pts = [(x0 - 8 + (x1 - x0 + 16) * t / (npts - 1), y)
               for t in range(npts)]
        _send_drag(canvas, pts)
        pump(4)


def stage06():
    mw = new_media(ID_IMG)
    mw.set_mode("edit")
    pump(14)
    wait(300)
    page = mw.page
    page.tools.setCurrentRow(4)          # 马赛克
    page.props.setCurrentIndex(4)
    pump(14)
    wait(250)
    assert page.canvas.mode == "mosaic", page.canvas.mode
    sliders = page.props.widget(4).findChildren(QSlider)
    if sliders:
        sliders[0].setValue(48)
    pump(10)
    wait(150)
    regs = json.load(open(ID_REGIONS, encoding="utf-8"))["regions"]
    for key in ("name", "birth", "address", "idno", "avatar", "shoulder"):
        _mask_rect(page.canvas, regs[key])
        pump(6)
    pump(14)
    wait(350)
    print("[06] hist=%r undo=%s img_size=%s" % (
        page.lbl_hist.text(), page.btn_undo.isEnabled(),
        page.canvas.image_size()))
    shot(mw, "06-马赛克打码-假证件-深色.png")
    _close_win(mw)


# ============================================================
# 07 OCR 提取文字：真 RapidOCR
# ============================================================
def stage07():
    mw = new_media(OCR_IMG)
    mw.set_mode("view")
    pump(10)
    wait(200)
    v = mw.viewer
    v._open_ocr()
    t0 = time.time()
    dlg = None
    while time.time() - t0 < 180:
        app.processEvents()
        QTest.qWait(80)
        dlg = v._ocr_dialog
        if not v._ocr_busy and dlg is not None:
            break
    assert dlg is not None, "OCR 对话框没建起来"
    txt = dlg.txt.toPlainText().strip()
    print("[07] OCR busy=%s text=%d chars elapsed=%.1fs" % (
        v._ocr_busy, len(txt), time.time() - t0))
    print("[07] text head:", txt[:80].replace("\n", " / "))
    assert txt, "OCR 没出结果：%r" % dlg.txt.placeholderText()
    dlg.setWindowTitle("提取文字")
    dlg.resize(660, 500)
    gw = mw.mapToGlobal(QPoint(0, 0))
    dlg.move(gw.x() + 1090, gw.y() + 300)
    dlg.show()
    pump(16)
    wait(350)
    base = mw.grab().toImage().copy()
    dimg = dlg.grab().toImage().copy()
    rel = mw.mapFromGlobal(dlg.mapToGlobal(QPoint(0, 0)))
    k = base.width() / float(mw.width())
    print("[07] dlg rel (%d,%d) k=%.2f size %dx%d" % (
        rel.x(), rel.y(), k, dimg.width(), dimg.height()))
    comp_overlay(base, dimg, rel.x() * k, rel.y() * k,
                 "07-OCR提取文字-结果面板-深色.png")
    try:
        dlg.close()
    except Exception:
        pass
    _close_win(mw)


# ============================================================
# 08 结果回执：成功 8 + 失败 2 + 完成摘要条
# ============================================================
def _run_batch_to_end(win, expect_timeout=240):
    t0 = time.time()
    while time.time() - t0 < expect_timeout:
        app.processEvents()
        QTest.qWait(30)
        if win.active_workers:
            continue
        q = getattr(win, "_queue", None)
        if q is not None and q.waiting_count:
            continue
        for w in list(getattr(win, "_workers", {}).values()) if hasattr(win, "_workers") else []:
            try:
                if w.isRunning():
                    raise RuntimeError
            except Exception:
                pass
        break
    return time.time() - t0


def _extra_fail_files():
    """两张必定失败的假素材（空文件 / 非图片内容的伪装 png），让回执里有失败行。"""
    d = os.path.join(DEMO, "_fail_extra")
    if os.path.isdir(d):
        shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    empty = os.path.join(d, "损坏示例-空文件.png")
    with open(empty, "wb"):
        pass
    fake = os.path.join(d, "损坏示例-非图片.png")
    with open(fake, "wb") as fh:
        fh.write(b"this is not a png file, only demo text\n" * 4)
    return [empty, fake]


def stage08():
    if os.path.isdir(RUN_OUT):
        shutil.rmtree(RUN_OUT, ignore_errors=True)
    os.makedirs(RUN_OUT, exist_ok=True)
    files = (list(PRODS[:8])
             + [os.path.join(BATCH10, "超大尺寸示例-20000x20000.png")])
    print("[08] files:", [os.path.basename(x) for x in files])
    win = new_main()
    win._goto_page(0)
    pump(8)
    wait(120)
    win.add_paths(files)
    pump(20)
    wait(300)
    win.chk_same_dir.setChecked(False)
    win.ed_outdir.setText(RUN_OUT)
    win._goto_page(1)
    pump(14)
    wait(220)
    btn = getattr(win, "preset_buttons", {}).get("wechat")
    if btn is not None:
        btn.click()
        pump(10)
        wait(160)
    win._goto_page(2)
    pump(14)
    wait(220)
    win.btn_start.click()
    pump(8)
    dt = _run_batch_to_end(win)
    pump(24)
    wait(600)
    print("[08] batch %.1fs status:" % dt,
          {s: _statuses(win).count(s) for s in set(_statuses(win))})
    win._goto_page(2)
    pump(16)
    wait(300)
    bar = getattr(win, "summaryBar", None)
    print("[08] summary visible=%s text=%r bar=%s" % (
        bar.isVisible() if bar is not None else None,
        getattr(win, "lbl_summary", None).text()
        if getattr(win, "lbl_summary", None) is not None else None,
        win.bar.value()))
    shot(win, "08-结果回执-成功失败清单-深色.png")
    # 08b：「导出汇总」对话框（成功/跳过/失败三段清单）
    try:
        win.show_batch_summary()
        pump(16)
        wait(400)
        dlg = getattr(win, "_summary_dlg", None)
        if dlg is not None:
            dlg.resize(600, 470)
            dlg.move(win.mapToGlobal(QPoint(380, 250)))
            pump(14)
            wait(350)
            base = win.grab().toImage().copy()
            dimg = dlg.grab().toImage().copy()
            rel = win.mapFromGlobal(dlg.mapToGlobal(QPoint(0, 0)))
            k = base.width() / float(win.width())
            print("[08b] dialog rel (%d,%d) k=%.2f size %dx%d" % (
                rel.x(), rel.y(), k, dimg.width(), dimg.height()))
            comp_overlay(base, dimg, rel.x() * k, rel.y() * k,
                         "08b-导出汇总-成功失败清单-深色.png")
            dlg.close()
            pump(8)
            wait(120)
        else:
            print("[08b] 没拿到汇总对话框")
    except Exception:
        traceback.print_exc()
    _close_win(win)


# ============================================================
# 02 演示视频：拖图→选预设→开始→出回执（20fps，逐帧抓窗口）
# ============================================================
def stage02():
    """演示视频：拖图→选预设→开始→出回执（1440×810，20fps，raw 帧管道喂 ffmpeg，无声）。
    逐帧 QWidget.render（~36ms/帧）+ raw RGBA 进 ffmpeg stdin，不落盘中间帧。"""
    import subprocess
    if os.path.isdir(VIDEO_DIR):
        shutil.rmtree(VIDEO_DIR, ignore_errors=True)
    os.makedirs(VIDEO_DIR, exist_ok=True)
    # 8 张 3000×2000 高质 JPEG（由 6000×4000 海报缩小）：处理要几秒，录屏能看到进度
    from PIL import Image as _PILImage
    best = _PILImage.open(POSTER).convert("RGB").resize((3000, 2000))
    vfiles = []
    for i in range(8):
        dst = os.path.join(VIDEO_DIR, "%02d-示例商品-%02d.jpg" % (i + 1, i + 1))
        best.save(dst, "JPEG", quality=92)
        vfiles.append(dst)
    win = new_main(w=1440, h=810)
    win._goto_page(0)
    pump(14)
    wait(300)
    print("[02] win %dx%d dpr %.2f" % (
        win.width(), win.height(), win.devicePixelRatioF()))
    mp4 = os.path.join(OUT, "02-演示视频-16x9-无声.mp4")
    errlog = os.path.join(HERE, "w235_video_ffmpeg.log")
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgba", "-s", "1440x810",
           "-r", "20", "-i", "-",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
           "-preset", "medium", "-movflags", "+faststart", "-an", mp4]
    errf = open(errlog, "wb")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errf)
    st = {"drop": False, "p1": False, "chip": False, "p2": False,
          "start": False, "done_at": None}
    T = {"drop": 0.8, "p1": 2.8, "chip": 4.2, "p2": 5.4, "start": 6.4}
    MAX_S = 40.0
    t0 = time.time()
    n = 0
    print("[02] recording...", flush=True)
    while True:
        now = time.time() - t0
        if not st["drop"] and now >= T["drop"]:
            # 合成 drop 事件（与真实拖入同一处理函数）
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(p) for p in vfiles])
            ev = QDropEvent(QPointF(200, 160), Qt.DropAction.CopyAction,
                            mime, Qt.MouseButton.NoButton,
                            Qt.KeyboardModifier.NoModifier)
            QApplication.sendEvent(win, ev)
            app.processEvents()
            if len(win.rows) == 0:
                win.add_paths(vfiles)
            st["drop"] = True
            print("[02] dropped -> rows=%d" % len(win.rows))
        if not st["p1"] and now >= T["p1"]:
            win._goto_page(1)
            app.processEvents()
            st["p1"] = True
        if not st["chip"] and now >= T["chip"]:
            b = getattr(win, "preset_buttons", {}).get("wechat")
            if b is not None:
                b.click()
                print("[02] chip clicked")
            st["chip"] = True
        if not st["p2"] and now >= T["p2"]:
            win._goto_page(2)
            app.processEvents()
            st["p2"] = True
        if not st["start"] and now >= T["start"]:
            win.btn_start.click()
            st["start"] = True
            print("[02] start clicked")
        app.processEvents()
        if st["start"] and st["done_at"] is None and not win.active_workers:
            st["done_at"] = now
            print("[02] batch settled at %.2fs" % now)
        if st["done_at"] is not None and now >= st["done_at"] + 3.5:
            break
        if now >= MAX_S:
            print("[02] hit MAX_S")
            break
        pm = QPixmap(1440, 810)
        win.render(pm)
        im = pm.toImage().convertToFormat(QImage.Format_RGBA8888)
        try:
            proc.stdin.write(im.constBits().tobytes())
        except Exception:
            traceback.print_exc()
            break
        n += 1
        # 对齐 20fps：等到下一帧时刻
        nxt = t0 + n / 20.0
        while time.time() < nxt:
            app.processEvents()
            time.sleep(0.002)
    try:
        proc.stdin.close()
    except Exception:
        pass
    try:
        proc.wait(timeout=30)
    except Exception:
        proc.kill()
        proc.wait(timeout=10)
    errf.close()
    print("[02] frames=%d ~%.1fs rc=%s mp4=%s exists=%s size=%s" % (
        n, n / 20.0, proc.returncode, mp4, os.path.exists(mp4),
        os.path.getsize(mp4) if os.path.exists(mp4) else 0))
    if os.path.exists(errlog):
        err = open(errlog, "rb").read().decode("utf-8", "replace").strip()
        if err:
            print("[02] ffmpeg stderr tail:", err[-600:])
    _close_win(win)
    if os.path.exists(mp4) and os.path.getsize(mp4) > 10000:
        shutil.copyfile(mp4, os.path.join(SITE, os.path.basename(mp4)))
        results.append((os.path.basename(mp4), 0, 0,
                        os.path.getsize(mp4), True))


STAGES = {
    "01": stage01,
    "01c": stage01c,
    "02": stage02,
    "03": stage03,
    "04": stage04,
    "05": stage05,
    "06": stage06,
    "07": stage07,
    "08": stage08,
}


def main():
    want = sys.argv[1:] or ["01", "01c", "03", "04", "05", "06", "07", "08", "02"]
    for key in want:
        fn = STAGES.get(key)
        if fn is None:
            print("unknown stage", key)
            continue
        t0 = time.time()
        print("=" * 20, key, fn.__name__, "=" * 20)
        try:
            fn()
            print("[%s] DONE %.1fs" % (key, time.time() - t0))
        except Exception:
            traceback.print_exc()
            print("[%s] FAILED %.1fs" % (key, time.time() - t0))
    bad = [r for r in results if not r[4]]
    print("\nW235 SHOTS %s (%d/%d)" % (
        "PASS" if (results and not bad) else "FAIL",
        len(results) - len(bad), len(results)))
    for r in bad:
        print("  FAIL:", r)
    sys.exit(0 if results and not bad else 1)


if __name__ == "__main__":
    main()
