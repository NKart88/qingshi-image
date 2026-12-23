# -*- coding: utf-8 -*-
"""隔离预览：只加载 design theme，渲染卡片/子组/分段/指标/单位，验证品质感 B 档。"""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from PySide6.QtWidgets import (QApplication, QWidget, QMainWindow, QVBoxLayout, QHBoxLayout,
    QGroupBox, QToolButton, QLabel, QPushButton, QFrame, QLineEdit, QGraphicsDropShadowEffect)
from PySide6.QtGui import QFont, QFontDatabase, QColor
from PySide6.QtCore import Qt

app = QApplication(sys.argv)
for d in (r"C:\Windows\Fonts",):
    QFontDatabase.addApplicationFont(os.path.join(d,"msyh.ttc"))
    QFontDatabase.addApplicationFont(os.path.join(d,"msyhbd.ttc"))
app.setFont(QFont("Microsoft YaHei UI", -1))

LIGHT = os.environ.get("LIGHT_THEME") == "1"
if LIGHT:
    from design.tokens_light import build_qss
else:
    from design.tokens import build_qss
app.setStyleSheet(build_qss())

mw = QMainWindow()
# ---- 看图器画布底（参考图：浅灰画布 + 居中悬浮「图片压缩」弹窗）----
viewer = QFrame(); viewer.setObjectName("viewer")
mw.setCentralWidget(viewer)
vl = QVBoxLayout(viewer); vl.setContentsMargins(40, 30, 40, 30); vl.setSpacing(0)
vl.addStretch(1)

def row_icon(label, glyph):
    box = QHBoxLayout(); box.setSpacing(10)
    if glyph:  # 空则省略（真实图标为 SVG，预览用 YaHei 可渲染字形占位）
        ic = QLabel(glyph); ic.setObjectName("rowIcon"); box.addWidget(ic)
    lab = QLabel(label); lab.setObjectName("rowLabel")
    box.addWidget(lab); box.addStretch(1)
    return box

def field_pill(parts):
    """把若干 QLabel 装进一个填充灰胶囊；parts=[(text, objName), ...]"""
    f = QFrame(); f.setObjectName("field")
    fl = QHBoxLayout(f); fl.setContentsMargins(18, 0, 16, 0); fl.setSpacing(14)
    for txt, obj in parts:
        lb = QLabel(txt); lb.setObjectName(obj); fl.addWidget(lb)
    return f

# 焦点弹窗卡（参考图弹窗为纯白无顶饰线，故不设 hero 顶线）
hero = QGroupBox(); hero.setObjectName("card")
hero.setMaximumWidth(440)
hl = QVBoxLayout(hero); hl.setContentsMargins(28, 26, 28, 24); hl.setSpacing(20)

t = QLabel("图片压缩"); t.setObjectName("title")
hl.addWidget(t)

# 行1：大小 —— 字段胶囊(9 MB▾) + 智能胶囊
r1 = QHBoxLayout(); r1.setSpacing(12)
r1.addLayout(row_icon("大小", "□"))
f1 = field_pill([("9", "fieldText"), ("MB  ▾", "fieldUnit")]); f1.setMinimumWidth(150)
smart = QPushButton("智能"); smart.setObjectName("pill")
r1.addWidget(f1); r1.addWidget(smart)
hl.addLayout(r1)

# 行2：分辨率 —— joined 胶囊(12244 ↕ 5248)
r2 = QHBoxLayout(); r2.setSpacing(12)
r2.addLayout(row_icon("分辨率", "↔"))
f2 = field_pill([("12244", "fieldText"), ("↕", "fieldSwap"), ("5248", "fieldText")])
f2.setMinimumWidth(210)
r2.addWidget(f2); r2.addStretch(1)
hl.addLayout(r2)

# 状态行：√ 已成功从 73MB 压缩至 9MB
st = QHBoxLayout(); st.setSpacing(8)
ck = QLabel("√"); ck.setObjectName("statusOkCheck")
tx = QLabel("已成功从 73MB 压缩至 9MB"); tx.setObjectName("statusOk")
st.addWidget(ck); st.addWidget(tx); st.addStretch(1)
hl.addLayout(st)

# 按钮行：导出（实心 brand）+ 取消（描边）
btn = QHBoxLayout(); btn.setSpacing(14)
exp = QPushButton("导出"); exp.setObjectName("primary"); exp.setMinimumWidth(120); exp.setMinimumHeight(44)
cancel = QPushButton("取消"); cancel.setObjectName("secondary"); cancel.setMinimumWidth(120); cancel.setMinimumHeight(44)
btn.addWidget(exp); btn.addWidget(cancel); btn.addStretch(1)
hl.addLayout(btn)

wrap = QHBoxLayout(); wrap.addStretch(1); wrap.addWidget(hero); wrap.addStretch(1)
vl.addLayout(wrap)
vl.addStretch(1)

# 卡片柔影（QSS 不支持 box-shadow，靠 QGraphicsDropShadowEffect；浅色靠投影拉开层次）
_sh = QGraphicsDropShadowEffect(hero)
_sh.setBlurRadius(46); _sh.setOffset(0, 14)
_sh.setColor(QColor(20, 24, 40, 40 if LIGHT else 170))
hero.setGraphicsEffect(_sh)

mw.resize(880, 600); mw.show()
app.processEvents()
out = os.path.join(os.path.dirname(HERE), "_shot",
                   "theme_preview_light.png" if LIGHT else "theme_preview.png")
mw.grab().save(out); print("saved", out)

