# -*- coding: utf-8 -*-
r"""W207：批量页「平台预设」菜单按平台分组，淘宝组 4 个条目浅/深取证。
产出 review\w207_shots\：窗口图 + 菜单展开合成图 + 单选截图。
用法：C:\Python314\python.exe -X utf8 review\w207_presets_shots.py
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image  # noqa: E402
from PySide6.QtCore import QPoint, QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import app as app_mod  # noqa: E402

OUT = os.path.join(HERE, "w207_shots")
os.makedirs(OUT, exist_ok=True)
DEMO = os.path.join(HERE, "_site_demo")
IMGS = [os.path.join(DEMO, n) for n in ("demo1.png", "demo2.png", "demo3.png")]
INI = os.path.join(tempfile.mkdtemp(prefix="w207_shots_"), "s.ini")
app_mod.QSettings = lambda *a, **k: QSettings(INI, QSettings.Format.IniFormat)

ok = []


def _pump(n=18):
    for _ in range(n):
        app.processEvents()


def _save(pix, name):
    p = os.path.join(OUT, name)
    pix.save(p)
    good = os.path.getsize(p) > 8000
    ok.append(good)
    print("[%s] %dx%d %d bytes %s" % (name, pix.width(), pix.height(),
                                      os.path.getsize(p),
                                      "OK" if good else "FAIL"))


for theme, tag in (("light", "浅"), ("dark", "深")):
    assert tm.apply(app, theme)
    win = app_mod.MainWindow()
    win.resize(1600, 1000)
    win.show()
    win._goto_page(0)
    win.add_paths(IMGS)
    _pump(20)
    win._goto_page(1)
    _pump(16)
    win.cmb_mode.setCurrentIndex(1)          # 高级模式：平台预设卡可见
    _pump(20)
    # 滚动到平台预设卡
    for sa in win.findChildren(QScrollArea):
        if sa.widget() is not None and sa.widget().isAncestorOf(win.w_platform):
            sa.ensureWidgetVisible(win.w_platform)
            break
    _pump(16)
    base = win.grab().toImage()
    _save(base, "w207-批量-平台预设卡-%s.png" % tag)
    # 展开平台预设菜单
    menu = win._platform_menu
    btn = win.btn_platform
    pos = btn.mapToGlobal(QPoint(0, btn.height()))
    menu.popup(pos)
    _pump(24)
    mp = menu.grab().toImage()
    _save(mp, "w207-平台预设菜单-%s.png" % tag)
    # 合成：窗口底图 + 菜单叠在按钮下方
    bw, bh = base.width(), base.height()
    canvas = Image.new("RGB", (bw, bh + 40), (250, 251, 253))
    canvas.paste(Image.frombytes("RGBA", (bw, bh),
                                 base.constBits().tobytes(),
                                 "raw", "BGRA").convert("RGB"), (0, 0))
    mimg = Image.frombytes("RGBA", (mp.width(), mp.height()),
                           mp.constBits().tobytes(), "raw", "BGRA")
    bx, by = btn.mapTo(win, QPoint(0, 0)).x(), btn.mapTo(win, QPoint(0, 0)).y() + btn.height()
    canvas.paste(mimg, (bx, by), mimg)
    comp = os.path.join(OUT, "w207-批量-平台预设展开-%s.png" % tag)
    canvas.save(comp)
    good = os.path.getsize(comp) > 8000
    ok.append(good)
    print("[%s] %dx%d %d bytes %s" % (os.path.basename(comp), canvas.size[0],
                                      canvas.size[1], os.path.getsize(comp),
                                      "OK" if good else "FAIL"))
    menu.close()
    # 勾选淘宝 1:1 合规 800：摘要应显示淘宝条目
    for a in win._platform_menu.actions():
        if a.isCheckable() and a.data() == "taobao_sq_800":
            a.setChecked(True)
    win._on_platform_action("taobao_sq_800")
    _pump(16)
    hint = win.lbl_platform_hint.text()
    print("[%s] 选中 taobao_sq_800 后摘要：%s" % (tag, hint))
    assert "800" in hint and "淘宝" in hint, hint
    _pump(16)
    _save(win.grab().toImage(), "w207-批量-选中淘宝800-%s.png" % tag)
    win.close()
    _pump(8)

print("W207SHOTS %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                               sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
