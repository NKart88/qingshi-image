# -*- coding: utf-8 -*-
"""W142 悬浮任务条探针（offscreen）。

用法:
  python review\\w142_dock_probe.py fade      # 淡出机制复现（show 后空转 3s，任务条应已自动隐藏）
  python review\\w142_dock_probe.py geo <tag> # 几何测量 + 双主题截图（tag: before/after）

几何测量输出到 stdout；截图存 review\\w142_shots\\<tag>_<theme>_<name>.png。
"""
import json
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("NKART_NO_SETTINGS", "1")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from PIL import Image  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton, QToolTip  # noqa: E402
from PySide6.QtCore import QPoint, QTimer, Qt  # noqa: E402


def make_src():
    p = os.path.join(ROOT, "review", "w142_probe_src.png")
    Image.new("RGB", (640, 480), (176, 192, 214)).save(p)
    return p


def build(tag):
    import viewer as V
    from design import theme_manager as tm

    app = QApplication.instance() or QApplication(sys.argv)
    src = make_src()
    v = V.ImageViewer()
    v.show()
    v.resize(1100, 700)
    assert v.open(src), "open failed"
    assert v.wait_loaded(), "wait_loaded timeout"
    # 模拟编辑窗挂载（editor_ui.py:1397/1442 同款）
    btn_batch = QPushButton("批量处理…")
    btn_batch.setObjectName("mediaBatch")
    v.add_dock_widget(btn_batch)
    for _ in range(5):
        app.processEvents()
    return app, v, btn_batch


def dock_geo(v, btn_batch):
    dock = v.float_dock
    stage = v._stage
    out = {
        "one_row": dock._one_row,
        "dock": [dock.width(), dock.height()],
        "stage": [stage.width(), stage.height()],
        "dock_pos": [dock.x(), dock.y()],
        "bottom_gap": stage.height() - dock.y() - dock.height(),
        "centered_diff": abs((dock.x() + dock.width() // 2) - stage.width() // 2),
    }
    # 端帽内边距 + 各按钮几何（相对 dock）
    kids = []
    for bar in (v.ctl_bar, v.tool_bar):
        lay = bar.layout()
        for i in range(lay.count()):
            w = lay.itemAt(i).widget()
            if w is None or not w.isVisible() and w is not v.lbl_fit_hint:
                pass
            if w is None:
                continue
            g = w.mapTo(dock, QPoint(0, 0))
            kids.append({
                "name": w.objectName() or w.__class__.__name__,
                "text": (w.text()[:12] if hasattr(w, "text") else ""),
                "x": g.x(), "y": g.y(),
                "w": w.width(), "h": w.height(),
                "cy": g.y() + w.height() // 2,
            })
    kids.sort(key=lambda k: k["x"])
    out["buttons"] = kids
    if kids:
        out["end_caps"] = {
            "left": kids[0]["x"],
            "right": dock.width() - (kids[-1]["x"] + kids[-1]["w"]),
        }
        out["heights"] = sorted({k["h"] for k in kids})
        out["centers_y"] = sorted({k["cy"] for k in kids})
        gaps = []
        for a, b in zip(kids, kids[1:]):
            gaps.append(b["x"] - (a["x"] + a["w"]))
        out["gaps"] = gaps
    # 组间/组内位置
    cg = v.ctl_bar.mapTo(dock, QPoint(0, 0))
    tg = v.tool_bar.mapTo(dock, QPoint(0, 0))
    out["ctl"] = {"x": cg.x(), "y": cg.y(), "w": v.ctl_bar.width(), "h": v.ctl_bar.height(),
                  "bottom": cg.y() + v.ctl_bar.height()}
    out["tool"] = {"x": tg.x(), "y": tg.y(), "w": v.tool_bar.width(), "h": v.tool_bar.height(),
                   "bottom": tg.y() + v.tool_bar.height()}
    out["batch_btn_right"] = (btn_batch.mapTo(dock, QPoint(btn_batch.width(), 0)).x())
    out["batch_in_dock"] = dock.isAncestorOf(btn_batch)
    # W142 ⑥：兄弟遮影同几何/同显隐 + 影档
    sh = getattr(v, "_dock_shadow", None)
    if sh is not None:
        eff = sh.graphicsEffect()
        out["shadow"] = {
            "geom_eq": sh.geometry() == dock.geometry(),
            "visible_eq": sh.isVisible() == dock.isVisible(),
            "parent_is_stage": sh.parentWidget() is stage,
            "blur": (eff.blurRadius() if eff is not None else None),
            "transparent_for_mouse": sh.testAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents),
        }
    return out


def shots(app, v, tag):
    out_dir = os.path.join(ROOT, "review", "w142_shots")
    os.makedirs(out_dir, exist_ok=True)
    from design import theme_manager as tm
    res = {}
    for theme in (tm.DARK, tm.LIGHT):
        tm.apply(app, theme)
        for _ in range(5):
            app.processEvents()
        dock = v.float_dock
        dock.grab().save(os.path.join(out_dir, f"{tag}_{theme}_dock.png"))
        # 右缘特写：dock 右 220px
        pm = dock.grab()
        w = min(240, pm.width())
        pm.copy(pm.width() - w, 0, w, pm.height()).save(
            os.path.join(out_dir, f"{tag}_{theme}_right.png"))
        # 全舞台
        v._stage.grab().save(os.path.join(out_dir, f"{tag}_{theme}_stage.png"))
        # tooltip（转格式）：用 QToolTip.showText 主动弹
        btn = v.btn_convert
        g = btn.mapTo(v._stage, QPoint(0, btn.height()))
        QToolTip.showText(v._stage.mapToGlobal(g), btn.toolTip(), btn)
        app.processEvents()
        tip = QToolTip.isVisible()
        res[theme] = {"tooltip_visible": bool(tip)}
        # 尝试整屏抓图（offscreen 下若可用，能看到气泡实际样式）
        scr = app.primaryScreen()
        if scr is not None:
            pm2 = scr.grabWindow(0)
            if not pm2.isNull() and pm2.width() > 0:
                pm2.save(os.path.join(out_dir, f"{tag}_{theme}_screen.png"))
                res[theme]["screen_grab"] = [pm2.width(), pm2.height()]
        QToolTip.hideText()
    return res


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "geo"
    if mode == "fade":
        import viewer as V
        app = QApplication.instance() or QApplication(sys.argv)
        v = V.ImageViewer()
        v.show()
        v.resize(1100, 700)
        for _ in range(5):
            app.processEvents()
        print(f"t=0 visible={v.float_dock.isVisible()} manual_hide={v._dock_manual_hide}")
        t0 = time.time()
        # 空转 3s（不发鼠标事件，模拟测试体在断言前耗时）
        while time.time() - t0 < 3.0:
            app.processEvents()
            time.sleep(0.02)
        print(f"t=3s visible={v.float_dock.isVisible()} "
              f"(fade 起点=showEvent->_wake_dock->2500ms 自动隐藏)")
        v._wake_dock()
        for _ in range(5):
            app.processEvents()
        print(f"wake 后 visible={v.float_dock.isVisible()}")
        sys.exit(0)

    import re
    tag = sys.argv[2] if len(sys.argv) > 2 else "before"
    app, v, btn_batch = build(tag)
    if mode == "sweep":
        # W142 ③：多宽度扫描——任何窗宽下批量处理右缘不得被裁
        rows = []
        for w in (1100, 960, 900, 760, 640, 560):
            v.resize(w, 700)
            for _ in range(12):
                app.processEvents()
            g = dock_geo(v, btn_batch)
            stage = v._stage
            g["win"] = w
            g["batch_right_vs_stage"] = (
                stage.width()
                - btn_batch.mapTo(stage, QPoint(btn_batch.width(), 0)).x())
            rows.append(g)
        print("SWEEP " + json.dumps(rows, ensure_ascii=False))
        sys.exit(0)
    geo = dock_geo(v, btn_batch)
    geo["shots"] = shots(app, v, tag)
    # 取证：当前主题下 app 级 QToolTip 规则（应为深色气泡令牌）
    m = re.search(r"QToolTip\s*\{[^}]*\}", app.styleSheet())
    geo["tooltip_rule"] = (m.group(0).replace("\n", " ") if m else None)
    print("GEO " + json.dumps(geo, ensure_ascii=False))
    sys.exit(0)


if __name__ == "__main__":
    main()
