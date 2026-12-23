# -*- coding: utf-8 -*-
r"""W197/W199 编辑页裁剪/旋转/画笔/形状 行为探针（offscreen，不写盘不保存）。

用法：C:\Python314\python.exe -X utf8 review\w197_panels_probe.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QPushButton  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from design import theme_manager as tm  # noqa: E402
import editor_ui as EU  # noqa: E402

IMG = os.path.join(HERE, "_site_demo", "demo1.png")
INI = os.path.join(HERE, "w213_shots", "w197_probe.ini")
os.makedirs(os.path.dirname(INI), exist_ok=True)
EU.MediaWindow._recent_settings = staticmethod(
    lambda: QSettings(INI, QSettings.Format.IniFormat))

FAILS = []


def chk(ok, msg):
    print(("OK   " if ok else "FAIL ") + msg)
    if not ok:
        FAILS.append(msg)


def pump(n=10):
    for _ in range(n):
        app.processEvents()


assert tm.apply(app, "light")
mw = EU.MediaWindow()
mw._geom_clamped = True
mw.resize(1600, 900)
mw.show()
pump(14)
assert mw.open(IMG) and mw.wait_loaded(), "打开样张失败"
mw.set_mode("edit")
pump(12)
page = mw.page
cv = page.canvas

# ---- 裁剪：分段 16:9 → 改宽 → 高按比例 → 应用裁剪 → 撤销 ----
page.tools.setCurrentRow(0)
pump(8)
chk(not page.btn_apply_crop.isEnabled(), "裁剪：未框选时主按钮禁用")
chk(page.ed_crop_w.text() == "1600" and page.ed_crop_h.text() == "1000",
    "裁剪：初始宽高=图像尺寸(1600x1000)")
seg = [b for _n, _r, b in page._crop_seg_btns if b.text() == "16:9"][0]
seg.setChecked(True)
pump(6)
chk(abs(cv._crop_ratio - 16 / 9) < 1e-6, "裁剪：选 16:9 比例写入 canvas")
chk(page.cmb_ratio.currentText() == "16:9", "裁剪：下拉同步到 16:9")
page.ed_crop_w.setText("800")
page.ed_crop_w.setFocus()
page.ed_crop_w.editingFinished.emit()
pump(8)
crop = cv._crop
chk(crop is not None, "裁剪：改宽后生成选区")
if crop is not None:
    chk((round(crop.width()), round(crop.height())) == (800, 450),
        "裁剪：固定比例改宽自动算高 800x450（实得 %dx%d）"
        % (round(crop.width()), round(crop.height())))
    chk(page.ed_crop_h.text() == "450", "裁剪：高胶囊回显 450")
chk(page.btn_apply_crop.isEnabled(), "裁剪：有选区后主按钮启用")
before = (cv._img.width(), cv._img.height())
page.btn_apply_crop.click()
pump(12)
cur = (cv._img.width(), cv._img.height())
chk(cur == (800, 450), "裁剪：应用后图像变 800x450（实得 %s）" % (cur,))
page.btn_undo.click()
pump(10)
cur = (cv._img.width(), cv._img.height())
chk(cur == before, "裁剪：撤销后恢复 %s（实得 %s）" % (before, cur))

# ---- 旋转：图标钮 90° → 尺寸互换 → 撤销 ----
page.tools.setCurrentRow(1)
pump(8)
rots = [b for b in page._rot_btns if b.objectName() == "rotBtn"]
texts = sorted(b.text() for b in rots)
chk(texts == sorted(["90°", "180°", "270°", "水平翻转", "垂直翻转"]),
    "旋转：5 个图标钮文案 %s" % texts)
r90 = [b for b in rots if b.text() == "90°"][0]
r90.click()
pump(12)
cur = (cv._img.width(), cv._img.height())
chk(cur == (1000, 1600), "旋转：90° 后尺寸 1000x1600（实得 %s）" % (cur,))
page.btn_undo.click()
pump(10)
cur = (cv._img.width(), cv._img.height())
chk(cur == (1600, 1000), "旋转：撤销恢复 1600x1000（实得 %s）" % (cur,))
# 任意角度：数值输入 + 主按钮
page.spn_angle.setValue(45)
pump(6)
chk(abs(page.ang_slider.value() - 45) <= 1, "旋转：角度输入联动滑杆")
ang_btn = [b for b in page.findChildren(QPushButton)
           if b.objectName() == "primary" and b.text() == "旋转"][0]
ang_btn.click()
pump(12)
cur = (cv._img.width(), cv._img.height())
chk(cur != (1600, 1000) and max(cur) > 1600,
    "旋转：45° 后画布变大 %s" % (cur,))
page.btn_undo.click()
pump(10)

# ---- 画笔：改大小只更该行数值列（W174 late-binding 回归）----
page.tools.setCurrentRow(3)
pump(8)
page.spn_brush.setValue(36)
pump(6)
vals = [l.text() for l in page.props.widget(3).findChildren(QLabel)
        if l.objectName() == "sliderValue"]
chk(vals[:3] == ["36", "60", "100"],
    "画笔：改大小只更新本行数值列（实得 %s）" % vals[:3])
erase = page._brush_mode_btns.get("erase")
if erase is not None:
    erase.setChecked(True)
    pump(6)
    chk(bool(cv.p.get("erase")) is True, "画笔：模式分段选橡皮擦写入 canvas.p")
    page._brush_mode_btns["paint"].setChecked(True)
    pump(6)
    chk(bool(cv.p.get("erase")) is False, "画笔：切回画笔复位 erase")

# ---- 形状：线宽滑杆数值列 + 填充开关 ----
page.tools.setCurrentRow(7)
pump(8)
page.spn_shape_width.setValue(9)
pump(6)
vals7 = [l.text() for l in page.props.widget(7).findChildren(QLabel)
         if l.objectName() == "sliderValue"]
chk(vals7 and vals7[0] == "9", "形状：线宽滑杆数值列=9（实得 %s）" % vals7)
chk(cv.p.get("shape_width") == 9, "形状：线宽写回 canvas.p（实得 %r）"
    % cv.p.get("shape_width"))
sw = [b for b in page.props.widget(7).findChildren(QPushButton)
      if b.property("switch") == "true"][0]
before_fill = bool(cv.p.get("shape_fill"))
sw.setChecked(not before_fill)
pump(6)
chk(bool(cv.p.get("shape_fill")) is (not before_fill), "形状：填充开关写回 canvas.p")

# ---- 主题切换后图标重画 ----
assert tm.apply(app, "dark")
pump(8)
chk(not page.tools.item(0).icon().isNull(), "切深色后工具列图标非空")
assert tm.apply(app, "light")
pump(8)

mw.close()
pump(6)
print("W197_PROBE %s (%d fails)" % ("PASS" if not FAILS else "FAIL", len(FAILS)))
for f in FAILS:
    print("  - " + f)
sys.exit(1 if FAILS else 0)
