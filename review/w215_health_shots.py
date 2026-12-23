# -*- coding: utf-8 -*-
r"""W215/W216：主图体检取证（校验卡勾选 + 结果表体检列 ✓/⚠/✗，浅/深）。

产出 review\w215_shots\：校验卡勾选、结果表体检列（3 张样张）。
样张：ok_white_1600.png（1600×1600 白底产品 → ✓ PASS）、
      warn_1200_white.png（1200×1200 白底产品 → ⚠ WARN 最长边）、
      fail_small_400x300.png（400×300 彩色 → ✗ FAIL）。
用法：C:\Python314\python.exe -X utf8 review\w215_health_shots.py
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import app as app_mod  # noqa: E402
import checker  # noqa: E402

OUT = os.path.join(HERE, "w215_shots")
os.makedirs(OUT, exist_ok=True)
DEMO = os.path.join(HERE, "_w215_demo")
os.makedirs(DEMO, exist_ok=True)


def _white_product(name, size, prod=400):
    im = Image.new("RGB", (size, size), (255, 255, 255))
    d = ImageDraw.Draw(im)
    x0 = (size - prod) // 2
    d.rounded_rectangle((x0, x0, x0 + prod, x0 + prod), radius=40,
                        fill=(52, 96, 190))
    p = os.path.join(DEMO, name)
    im.save(p)
    return p


def _make_samples():
    p1 = _white_product("ok_white_1600.png", 1600)
    p2 = _white_product("warn_1200_white.png", 1200)
    p3 = os.path.join(DEMO, "fail_small_400x300.png")
    Image.new("RGB", (400, 300), (120, 130, 200)).save(p3)
    return [p1, p2, p3]


IMGS = _make_samples()
INI = os.path.join(tempfile.mkdtemp(prefix="w215_shots_"), "s.ini")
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
    win.cmb_mode.setCurrentIndex(1)          # 高级模式：校验卡可见
    _pump(20)
    win.chk_health.setChecked(True)
    _pump(8)
    entries = [(i, None, {}) for i in range(len(win.rows))]
    win._run_health_prepass(entries)
    _pump(10)
    verdicts = [(r.check_result or {}).get("verdict") for r in win.rows]
    print("[%s] 预检结论：%s" % (tag, verdicts))
    assert verdicts == ["PASS", "WARN", "FAIL"], verdicts
    assert "；".join(win.rows[1].check_result["reasons"]), \
        win.rows[1].check_result["reasons"]
    # 滚动到校验卡
    for sa in win.findChildren(QScrollArea):
        if sa.widget() is not None and sa.widget().isAncestorOf(win.w_check):
            sa.ensureWidgetVisible(win.w_check)
            break
    _pump(16)
    _save(win.grab().toImage(), "w215-校验卡-勾选-%s.png" % tag)

    # 结果表：全部落定 → 主图体检列 ✓/⚠/✗（显示夹具：输出大小按源 80%）
    for r in win.rows:
        r.status = "完成"
        r.dst_size = int((r.src_size or 0) * 0.8)
        r.dst = r.src
    win._refresh_table()
    _pump(10)
    win._goto_page(2)
    _pump(16)
    texts = [win.table_result.item(i, 7).text()
             for i in range(win.table_result.rowCount())]
    print("[%s] 结果表体检列：%s" % (tag, texts))
    assert texts[0].startswith("✓") and texts[1].startswith("⚠") \
        and texts[2].startswith("✗"), texts
    assert win.btn_deep_check.isEnabled(), "深度检查按钮应启用"
    _save(win.grab().toImage(), "w215-结果表-体检-%s.png" % tag)
    win.close()
    _pump(8)

print("W215SHOTS %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                               sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
