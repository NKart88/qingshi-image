# -*- coding: utf-8 -*-
"""W148 品牌单一来源（brand.py）：产品名 / 版本 / 联系方式 / 关于页。

单一来源口径：
- app.py 的 APP_NAME / APP_VERSION 从这里取；
- 关于页对话框 about_dialog() 在这里（看图窗顶栏「关于」与批量页齿轮菜单共用）；
- installer.iss 无法 import 本文件，其 AppName / AppPublisher / VersionInfo* /
  FriendlyAppName 等同名字段须手工同步（iss [Setup] 内有注释提醒）。
"""
from __future__ import annotations

import os
import sys

PRODUCT_NAME = "轻识图片批量处理器"
SLOGAN = "图片批量处理器"      # W170 P1-1：副标统一（规范 §6；关于页已不排文本行，
                              # 竖版 lockup 图内含副标，此常量仅作单一来源备查）
COMPANY = "NK"
EMAIL = "82389890@qq.com"
URL = "https://yjiw7bbxzs2c.meoo.run"
VERSION = "1.4.3"           # 与 installer.iss 的 AppVer / VersionInfo* 同步
VERSION_INFO = "1.4.3.0"    # 四段式（exe 版本资源用）
COPYRIGHT = "\u00a9 NK"     # © NK


def asset_path(*parts: str) -> str:
    """资源根：冻结包=_internal（datas 落点），源码=仓库根。"""
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, *parts)


def about_dialog(parent=None):
    """W148/W170/W187 关于页：lockup + 版本胶囊 + 链接钮 + 底栏（© NK / 知道了）。

    lockup 取图按主题配对（logo应用规范 §1 浅贴浅/深贴深）：
    浅主题 assets/brand/lockup-v-light.png、深主题 lockup-v-dark.png
    （2026-12-22 定稿竖版 560x724，图内已含副标「图片批量处理器」，
    故不再另排 slogan 文本行，避免重复——规范 §2.5 / 140 巡检 polish-04）。
    产品名统一「轻识」（规范 §6 / 140 巡检 P1-1）。
    W187（关于页优化）：删重复「轻识 v1.4.0」黑体行 → 26 高版本胶囊（只写
    v1.4.0）；邮箱/主页改扁平 QPushButton 链钮（@brand-ink/深 @brand-soft，
    hover @brand-soft/深 @brand-ghost，press @bg-sel）；底栏左「© NK」右
    「知道了」88×36 实心 @brand；标题栏走 title_frame.set_colors 跟主题。
    """
    from PySide6.QtCore import Qt, QTimer, QUrl
    from PySide6.QtGui import QColor, QDesktopServices, QPixmap
    from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton,
                                   QSizePolicy, QVBoxLayout)

    from design import theme_manager as _tm

    col = _tm.modules().COLORS
    light = _tm.current() == _tm.LIGHT
    fg2 = col.get("fg-2", "#4f5869")
    brand = col.get("brand", "#4553d6")
    brand_h = col.get("brand-hover", brand)
    brand_p = col.get("brand-pressed", brand_h)
    line = col.get("line", "#e3e6ec")
    card = col.get("bg-card", "#ffffff")
    # W187（关于页优化）：以下均为既有令牌兜底，不新增色值
    sunken = col.get("bg-sunken", card)
    link_c = col.get("brand-ink") or col.get("brand-soft", brand)
    wash = col.get("brand-ghost") or col.get("brand-soft", card)
    bg_sel = col.get("bg-sel", wash)
    muted = col.get("fg-muted", fg2)

    dlg = QDialog(parent)
    dlg.setObjectName("aboutDialog")
    dlg.setWindowTitle("关于 " + PRODUCT_NAME)
    dlg.setFixedWidth(420)
    # W259 P1-3「关于页主区白底」：主区底色显式落到 bg-card（浅白/深暗），
    # 同时开 autoFill 兜底，避免平台默认底/标题栏时序导致的白块或串主题。
    dlg.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    dlg.setAutoFillBackground(True)
    _pal = dlg.palette()
    _pal.setColor(_pal.ColorRole.Window, QColor(card))
    dlg.setPalette(_pal)

    root = QVBoxLayout(dlg)
    # W259 P1-3：关于页主区收口到基线 §5 对话框 padding 20；
    # 主区底色显式用 bg-card 令牌填充（浅=白 / 深=深底），不再靠默认底。
    root.setContentsMargins(20, 20, 20, 20)
    root.setSpacing(0)

    # ---- lockup（W170：定稿竖版，按主题配对；读不到则退化为纯文本）----
    lock_path = asset_path(
        "assets", "brand",
        "lockup-v-light.png" if light else "lockup-v-dark.png")
    lock = QLabel()
    lock.setObjectName("aboutLockup")
    lock.setAlignment(Qt.AlignmentFlag.AlignCenter)
    # W259 P1-3：容器固定高 176、透明底（PNG 本身四角 alpha=0）、12px 圆角
    # 裁切 + 不自动撑满，避免图块底色/留白被看成「溢出边框」。
    lock.setFixedHeight(176)
    lock.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    lock.setStyleSheet(
        "QLabel#aboutLockup{background:transparent; border:none;"
        " border-radius:12px;}")
    pm = QPixmap(lock_path)
    if not pm.isNull():
        # 规范 §2.5：竖版整图高 160-200（取 176；560x724 等比≈136x176）
        lock.setPixmap(pm.scaledToHeight(
            176, Qt.TransformationMode.SmoothTransformation))
    else:
        lock.setText(PRODUCT_NAME)
    root.addWidget(lock, 0, Qt.AlignmentFlag.AlignHCenter)
    root.addSpacing(16)

    # ---- 版本胶囊（W187：只写版本，品牌名交给 lockup；删重复「轻识」行）----
    row_ver = QHBoxLayout()
    ver = QLabel("v" + VERSION)
    ver.setObjectName("aboutVer")
    ver.setFixedHeight(26)
    row_ver.addStretch(1)
    row_ver.addWidget(ver)
    row_ver.addStretch(1)
    root.addLayout(row_ver)
    root.addSpacing(22)

    sep = QLabel()
    sep.setObjectName("aboutSep")
    sep.setFixedHeight(1)
    root.addWidget(sep)
    root.addSpacing(16)

    # ---- 邮箱 / 主页（W187：扁平链接钮 QPushButton，不再用 QLabel 富文本 <a>）----
    def _link(text: str, target: str) -> QPushButton:
        b = QPushButton(text)
        b.setObjectName("aboutLink")
        b.setFlat(True)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFixedHeight(26)
        b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        b.clicked.connect(lambda _checked=False: QDesktopServices.openUrl(
            QUrl(target)))
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(b)
        row.addStretch(1)
        root.addLayout(row)
        return b

    _link(EMAIL, "mailto:" + EMAIL)
    root.addSpacing(4)
    _link(URL, URL)
    root.addSpacing(20)

    # ---- 底栏（W187：左 © NK，右「知道了」88×36 实心 brand）----
    row = QHBoxLayout()
    copy = QLabel(COPYRIGHT)
    copy.setObjectName("aboutCopy")
    row.addWidget(copy)
    row.addStretch(1)
    ok = QPushButton("知道了")
    ok.setObjectName("aboutClose")
    ok.setCursor(Qt.CursorShape.PointingHandCursor)
    ok.setFixedHeight(36)
    ok.setFixedWidth(88)
    ok.setDefault(True)                       # W187：Enter 触发关闭
    ok.clicked.connect(dlg.accept)
    row.addWidget(ok)
    root.addLayout(row)

    dlg.setStyleSheet(
        "QDialog#aboutDialog{background:%s;}" % card
        + "QLabel#aboutVer{background:%s; color:%s; font-size:12px;"
          " border-radius:999px; padding:0 12px;}" % (sunken, fg2)
        + "QLabel#aboutSep{background:%s;}" % line
        + "QPushButton#aboutLink{background:transparent; border:none;"
          " border-radius:6px; color:%s; font-size:13px;"
          " padding:0 10px; min-height:26px; max-height:26px;}" % link_c
        + "QPushButton#aboutLink:hover{background:%s;}" % wash
        + "QPushButton#aboutLink:pressed{background:%s;}" % bg_sel
        + "QLabel#aboutCopy{font-size:11px; color:%s;}" % muted
        + "QPushButton#aboutClose{background:%s; border:none; color:%s;"
          " border-radius:8px; font-size:13px; min-height:36px;"
          " max-height:36px;}" % (brand, col.get("ink", "#ffffff"))
        + "QPushButton#aboutClose:hover{background:%s;}" % brand_h
        + "QPushButton#aboutClose:pressed{background:%s;}" % brand_p)

    # ---- 标题栏跟主题（W187：复用 title_frame.set_colors；非 Windows 静默）----
    def _tint_caption() -> None:
        try:
            from title_frame import set_colors
            set_colors(int(dlg.winId()), card, dark=not light)
        except Exception:                      # noqa: BLE001
            pass

    _tint_caption()                         # 先设一次，减少一帧闪烁
    QTimer.singleShot(0, _tint_caption)     # exec 进事件循环后再补一次
    return dlg
