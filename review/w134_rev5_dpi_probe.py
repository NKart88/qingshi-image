# -*- coding: utf-8 -*-
"""W135：编辑页「任何 DPI / 主题不得截字」探针（Chief 要求①的 DPI/主题覆盖）。

用法：python review\\w134_rev5_dpi_probe.py
父进程按 (主题 × QT_SCALE_FACTOR × app 字体像素 × QSS 字号覆盖) 组合起子进程——
缩放环境变量必须在 QApplication 创建前生效，所以不能在同一进程里循环。
QT_FONT_DPI 在 offscreen + PassThrough 下实测不生效（logical_dpi 恒为 96），故：
  - app 字体像素 setPixelSize(16/24) 模拟 Windows「文本大小 100% / 150%」
    （回归维度：修复前 _fit_btn_text 未 polish 时按 app 字体量宽，会把按钮挤出侧栏）；
  - QSS 字号覆盖（追加 `QPushButton { font-size: 18px|24px; }`）才是真实渲染字号
    变大的等价场景，用来验证「两列放不下自动退一列」。
子进程复用 test_gui 的判红口径：
  - 属性侧栏固定 250px，任何可见按钮 / 分组不得越界；
  - 可用宽度（按钮宽 - QSS padding 0 12px×2 - 1px 边框）不得小于文字像素宽；
  - 旋转/翻转 5 钮文案完整、等最小宽、最小宽覆盖文字像素。
输出：review\\w134\\rev5_dpi_<theme>_s<scale>_a<apppx>_q<qsspx>.png
      review\\w134\\rev5_dpi_result.txt（同时打印）
退出码 0 = 全部组合通过。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "w134")
sys.path.insert(0, ROOT)

# (theme, QT_SCALE_FACTOR, app 字体像素, QSS 字号覆盖)
COMBOS = [
    ("light", "1", "16", ""), ("light", "1.5", "16", ""), ("light", "2", "16", ""),
    ("dark", "1", "16", ""), ("dark", "1.5", "16", ""), ("dark", "2", "16", ""),
    ("light", "1", "16", "18"), ("light", "1", "16", "24"),
    ("dark", "1", "16", "18"), ("dark", "1", "16", "24"),
    ("light", "1", "24", ""), ("dark", "1", "24", ""),          # 系统文本大小 150% 回归
    ("light", "2", "16", "24"), ("dark", "2", "16", "24"),      # 高分屏 + 大字号
]

ROT_TEXTS = {"顺时针 90°", "顺时针 180°", "顺时针 270°", "水平翻转", "垂直翻转"}
SAMPLE = os.path.join(HERE, "w133", "sample.png")


def child() -> int:
    from PySide6.QtGui import QFont, QFontDatabase, QFontInfo
    from PySide6.QtWidgets import QApplication, QGroupBox, QPushButton
    import editor_ui as EU
    from design import theme_manager as tm

    theme = os.environ["NKART_DPI_THEME"]
    scale = os.environ.get("QT_SCALE_FACTOR", "1")

    app = QApplication(sys.argv)
    for fn in ("msyh.ttc", "msyhbd.ttc", "simhei.ttf"):
        fp = os.path.join(r"C:\Windows\Fonts", fn)
        if os.path.exists(fp):
            QFontDatabase.addApplicationFont(fp)
    fams = set(QFontDatabase.families())
    assert any(n in fams for n in ("Microsoft YaHei UI", "Microsoft YaHei")), \
        "未注册到中文字体，截字断言不可信"
    fpx = int(os.environ.get("NKART_DPI_FONT_PX", "16"))
    for name in ("Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "Segoe UI"):
        if name in fams:
            f = QFont(name)
            f.setPixelSize(fpx)
            app.setFont(f)
            break
    assert tm.apply(app, theme), "apply(%s) 失败" % theme
    qss_px = os.environ.get("NKART_DPI_QSS_FONT_PX", "")
    if qss_px:
        app.setStyleSheet(app.styleSheet()
                          + "\nQPushButton { font-size: %spx; }" % qss_px)
        app.processEvents()

    mw = EU.MediaWindow(SAMPLE)
    mw.resize(1280, 860)
    mw.show()
    mw.set_mode("edit")
    page, props = mw.page, mw.page.props
    for _ in range(5):
        app.processEvents()
    assert props.width() == 250, props.width()

    overflow, clipped = [], []
    for row in range(page.tools.count()):
        page.tools.setCurrentRow(row)
        props.setCurrentIndex(row)
        app.processEvents()
        cur = props.currentWidget()
        for b in cur.findChildren(QPushButton):
            txt = b.text()
            if not txt or not b.isVisible():
                continue
            tl = b.mapTo(props, b.rect().topLeft())
            right = tl.x() + b.width()
            adv = b.fontMetrics().horizontalAdvance(txt)
            avail = b.width() - 2 * 12 - 2      # QSS padding 0 12px + 1px 边框
            if tl.x() < 0 or right > props.width():
                overflow.append((row, txt, tl.x(), right))
            if adv > avail:
                clipped.append((row, txt, b.width(), adv, avail - adv))
        for g in cur.findChildren(QGroupBox):
            gl = g.mapTo(props, g.rect().topLeft())
            assert gl.x() >= 0 and gl.x() + g.width() <= props.width(), \
                "分组越出属性侧栏：%r x=%d w=%d" % (g.title(), gl.x(), g.width())
    assert not overflow, "按钮越出 250px 属性侧栏：%s" % overflow
    assert not clipped, "按钮文字被截：%s" % clipped

    page.tools.setCurrentRow(1)
    props.setCurrentIndex(1)
    app.processEvents()
    rot = None
    for g in props.currentWidget().findChildren(QGroupBox):
        if g.title().startswith("旋转"):
            rot = g
            break
    assert rot is not None, "未找到「旋转 / 翻转」分组"
    btns = [b for b in rot.findChildren(QPushButton) if b.text() and b.isVisible()]
    assert {b.text() for b in btns} == ROT_TEXTS, [b.text() for b in btns]
    mins = {b.minimumWidth() for b in btns}
    assert len(mins) == 1, "旋转组 5 钮最小宽应统一：%s" % sorted(mins)
    cols = int(getattr(page, "_rot_cols", 0))
    assert cols in (1, 2), "旋转组列数异常：%s" % cols
    for b in btns:
        need = b.fontMetrics().horizontalAdvance(b.text()) + 2 * 12 + 2
        assert b.minimumWidth() >= need, \
            "旋转钮最小宽不足：%r minW=%d need=%d" % (b.text(), b.minimumWidth(), need)
        assert b.width() >= b.minimumWidth(), \
            "旋转钮被压到最小宽以下：%r w=%d minW=%d" % (b.text(), b.width(), b.minimumWidth())

    shot = os.path.join(OUT, "rev5_dpi_%s_s%s_a%d_q%s.png"
                        % (theme, scale, fpx, qss_px or "13"))
    props.grab().save(shot)

    info = {
        "theme": theme, "scale": scale, "font_px_req": fpx,
        "qss_font_px": qss_px,
        "dpr": round(float(mw.devicePixelRatioF()), 3),
        "logical_dpi": round(float(app.primaryScreen().logicalDotsPerInch()), 1),
        "font_px": int(QFontInfo(app.font()).pixelSize()),
        "btn_font_px": int(QFontInfo(btns[0].font()).pixelSize()),
        "rot_cols": cols,
        "rot_min_w": sorted(mins)[0],
        "rot_w": [b.width() for b in btns],
        "shot": os.path.basename(shot),
    }
    print("CHILD_OK " + json.dumps(info, ensure_ascii=False))
    sys.stdout.flush()
    for th in list(getattr(mw.viewer, "_open_threads", [])):
        th.wait(2000)
    mw.close()
    mw.deleteLater()
    app.processEvents()
    return 0


def parent() -> int:
    os.makedirs(OUT, exist_ok=True)
    lines, fails = [], 0
    for theme, scale, fpx, qss_px in COMBOS:
        env = dict(os.environ)
        env.update({
            "NKART_DPI_CHILD": "1",
            "NKART_DPI_THEME": theme,
            "QT_SCALE_FACTOR": scale,
            "NKART_DPI_FONT_PX": str(fpx),
            "NKART_DPI_QSS_FONT_PX": qss_px,
            "NKART_NO_SETTINGS": "1",
            "QT_QPA_PLATFORM": "offscreen",
            "PYTHONIOENCODING": "utf-8",
        })
        p = subprocess.run([sys.executable, os.path.abspath(__file__)],
                           cwd=ROOT, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        ok = [l for l in p.stdout.splitlines() if l.startswith("CHILD_OK")]
        if p.returncode == 0 and ok:
            info = json.loads(ok[-1][len("CHILD_OK "):])
            lines.append(
                "PASS  theme=%s scale=%s app_px=%s qss_px=%s dpr=%s logical_dpi=%s "
                "btn_font_px=%s rot_cols=%s rot_min_w=%s rot_w=%s shot=%s"
                % (info["theme"], info["scale"], info["font_px_req"],
                   info["qss_font_px"] or "-", info["dpr"], info["logical_dpi"],
                   info["btn_font_px"], info["rot_cols"], info["rot_min_w"],
                   info["rot_w"], info["shot"]))
        else:
            fails += 1
            tail = (p.stdout + p.stderr).strip().splitlines()[-6:]
            lines.append("FAIL  theme=%s scale=%s app_px=%s qss_px=%s :: %s"
                         % (theme, scale, fpx, qss_px or "-", " | ".join(tail)))
        print(lines[-1])
    lines.append("FAILS=%d COMBOS=%d" % (fails, len(COMBOS)))
    txt = "\n".join(lines) + "\n"
    with open(os.path.join(OUT, "rev5_dpi_result.txt"), "w", encoding="utf-8") as fh:
        fh.write(txt)
    print(lines[-1])
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(child() if os.environ.get("NKART_DPI_CHILD") else parent())
