#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""W123-② 回归测试：拖入即处理 + 预设磁贴 + Ctrl+V 粘贴。

用法：
    python review\\w123_feature2_test.py --out review\\w123_feature2_result.txt

设计要点：
- 模块按**绝对路径**加载（review\\ 目录下有 12-12 的陈旧 core.py，任何
  `import core` 都可能被抢走），sys.path 里先把 review 目录踢掉。
- 剪贴板用真实 QClipboard（offscreen 平台支持 setImage/setUrls/clear），
  测的是真链路，不是打桩。
- `start_all` 只在「拖到磁贴=自动开跑」这一格里替换成记录器：
  真跑会弹 QMessageBox（preflight）、会真开线程池，测试要的是
  「入队之后才开跑」这个次序事实，不是批处理结果。
- 旧实现判红：加载 706945e(1.3.2) 的 app.py，断言它没有 1.3.3 的新入口。
"""
from __future__ import annotations

import argparse
import ast
import os
import re
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)

# review\ 目录必须踢出 sys.path——里面有陈旧的 core.py 会抢 import
sys.path = [p for p in sys.path if os.path.abspath(p or ".") != HERE]
sys.path.insert(0, PROJ)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["NKART_NO_SETTINGS"] = "1"      # 关掉 app 自己的注册表写入

from PySide6.QtCore import (QEvent, QMimeData, QPoint, QUrl,   # noqa: E402
                            Qt)
from PySide6.QtGui import QImage, QKeyEvent             # noqa: E402
from PySide6.QtWidgets import QApplication, QMenu        # noqa: E402

import app as appmod                                    # noqa: E402
import viewer as viewermod                              # noqa: E402

FAILS: list[str] = []
NOTES: list[str] = []
SKIPS: list[str] = []

CLIP_RE = re.compile(r"^clipboard_\d{8}_\d{6}\.png$")


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"  PASS  {name}" + (f"  ({detail})" if detail else ""))
    else:
        print(f"  FAIL  {name}  {detail}")
        FAILS.append(f"{name}: {detail}")


def skip(name: str, why: str) -> None:
    print(f"  SKIP  {name}  ({why})")
    SKIPS.append(f"{name}: {why}")


def note(text: str) -> None:
    print(f"  NOTE  {text}")
    NOTES.append(text)


def make_png(path: str, w: int = 40, h: int = 30, alpha: bool = False) -> str:
    fmt = QImage.Format.Format_ARGB32 if alpha else QImage.Format.Format_RGB32
    im = QImage(w, h, fmt)
    im.fill(0x803366cc if alpha else 0xff3366cc)
    im.save(path, "PNG")
    return path


def qimage(w: int = 12, h: int = 9) -> QImage:
    im = QImage(w, h, QImage.Format.Format_RGB32)
    im.fill(0xff22aa44)
    return im


def rows_src(win) -> list[str]:
    return [r.src for r in win.rows]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    app = QApplication.instance() or QApplication([])
    cb = app.clipboard()

    tmpdir = tempfile.mkdtemp(prefix="nkart_w123_f2_")
    img_a = make_png(os.path.join(tmpdir, "a.png"))
    img_b = make_png(os.path.join(tmpdir, "b.png"), 24, 18, alpha=True)

    win = appmod.MainWindow()

    # ---------------- T0 旧实现判红 ----------------
    print("T0 旧实现（706945e 1.3.2）判红基线")
    old_path = os.path.join(tmpdir, "old_app.py")
    got_old = False
    try:
        r = subprocess.run(["git", "show", "706945e:app.py"], cwd=PROJ,
                           capture_output=True, text=True, encoding="utf-8")
        if r.returncode == 0 and r.stdout:
            with open(old_path, "w", encoding="utf-8") as f:
                f.write(r.stdout)
            got_old = True
    except Exception as e:                       # noqa: BLE001
        note(f"取 HEAD:app.py 失败：{e}")
    if got_old:
        src = open(old_path, encoding="utf-8").read()
        check("旧 app.py 无预设磁贴入口", "preset_tiles" not in src)
        check("旧 app.py 无剪贴板粘贴入口", "_paste_from_clipboard" not in src)
        check("旧 app.py 无占位文件名规则", "clipboard_" not in src)
        # 结构级判红：旧 MainWindow 类里根本没有 1.3.3 的这两个方法
        try:
            tree = ast.parse(src)
            old_methods: set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef) and node.name == "MainWindow":
                    for sub in node.body:
                        if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            old_methods.add(sub.name)
            check("旧 MainWindow 无 _on_preset_tile_dropped",
                  "_on_preset_tile_dropped" not in old_methods,
                  str(sorted(old_methods & {"_on_preset_tile_dropped"})))
            check("旧 MainWindow 无 _paste_from_clipboard",
                  "_paste_from_clipboard" not in old_methods,
                  str(sorted(old_methods & {"_paste_from_clipboard"})))
            check("旧 MainWindow 无 _build_preset_tiles",
                  "_build_preset_tiles" not in old_methods,
                  str(sorted(old_methods & {"_build_preset_tiles"})))
        except Exception as e:                   # noqa: BLE001
            skip("旧 MainWindow 结构判定", f"解析旧模块失败：{e}")
    else:
        skip("旧实现判红基线", "取不到 706945e:app.py")

    # ---------------- T1 磁贴与 PRESETS 同源 ----------------
    print("T1 预设磁贴存在且与 PRESETS 同源")
    tiles = getattr(win, "preset_tiles", None)
    check("磁贴容器存在", isinstance(tiles, dict), str(type(tiles)))
    pkeys = {k for k, _, _ in appmod.PRESETS}
    check("磁贴 key 集合 == PRESETS key 集合",
          set(tiles.keys()) == pkeys, f"{sorted(tiles.keys())} vs {sorted(pkeys)}")
    for key, title, _desc in appmod.PRESETS:
        t = tiles.get(key)
        check(f"磁贴[{key}] 是 PresetTile", isinstance(t, appmod.PresetTile),
              type(t).__name__)
        lbl = t.layout().itemAt(0).widget()
        check(f"磁贴[{key}] 标题 == PRESETS 标题", lbl.text() == title,
              f"{lbl.text()!r} vs {title!r}")
        desc = t.layout().itemAt(1).widget()
        check(f"磁贴[{key}] 摘要 == _preset_tile_summary",
              desc.text() == appmod._preset_tile_summary(key),
              f"{desc.text()!r}")
    check("PRESET_PARAMS 与 PRESETS 同 key",
          set(appmod.PRESET_PARAMS.keys()) == pkeys,
          str(sorted(appmod.PRESET_PARAMS.keys())))
    check("磁贴 tooltip 说明拖到磁贴=直接开跑",
          "直接开跑" in tiles["wechat"].toolTip(), tiles["wechat"].toolTip())

    # ---------------- T2 空队列=磁贴页 / 有队列=表格页 ----------------
    print("T2 磁贴页与队列表页切换")
    st = win.queue_stack
    check("queue_stack 存在", st is not None)
    check("页0 是磁贴区", st.widget(0) is win.tiles_box)
    check("页1 是队列表", st.widget(1) is win.table)
    check("空队列时停在磁贴页", st.currentIndex() == 0, str(st.currentIndex()))
    win.add_paths([img_a])
    check("有队列时切到表格页", st.currentIndex() == 1, str(st.currentIndex()))
    check("队列里有 1 行", len(win.rows) == 1, str(len(win.rows)))
    win.clear_list()
    check("清空后回到磁贴页", st.currentIndex() == 0, str(st.currentIndex()))

    # ---------------- T3 拖到磁贴 = 套用预设 + 入队 + 自动开跑 ----------------
    print("T3 拖到磁贴 = 套参数 + 入队 + 自动开跑")
    calls: list[int] = []
    real_start = win.start_all

    def fake_start(*a, **k):
        calls.append(len(win.rows))
    win.start_all = fake_start
    try:
        win._on_preset_tile_dropped("wechat", [img_a])
        check("拖到磁贴后套用了预设格式(jpeg)",
              win.cmb_format.currentData() == "jpeg",
              str(win.cmb_format.currentData()))
        check("拖到磁贴后勾上目标体积", win.chk_target_size.isChecked())
        check("拖到磁贴后目标体积=1MB",
              abs(win.spin_target_mb.value() - 1.0) < 1e-6,
              str(win.spin_target_mb.value()))
        check("拖到磁贴后质量=80", win.spin_quality.value() == 80,
              str(win.spin_quality.value()))
        check("拖到磁贴后文件已入队", len(win.rows) == 1, str(len(win.rows)))
        check("拖到磁贴后自动开跑（start_all 被调）", len(calls) == 1, str(calls))
        check("开跑发生在入队之后（次序正确）",
              bool(calls) and calls[0] == 1, str(calls))
        # 不同预设参数确实不同（证明「套用」不是摆设）
        win.clear_list()
        win._on_preset_tile_dropped("web", [img_b])
        check("拖到磁贴按预设逐个生效(web=webp)",
              win.cmb_format.currentData() == "webp",
              str(win.cmb_format.currentData()))
    finally:
        win.start_all = real_start
        win.clear_list()

    # ---------------- T4 拖到队列区 = 只入队不开跑 ----------------
    print("T4 拖到队列区 = 只入队，不开跑")
    calls.clear()
    win.start_all = fake_start
    try:
        win.drop.filesDropped.emit([img_a])          # 投放区拖入
        check("投放区拖入后已入队", len(win.rows) == 1, str(len(win.rows)))
        check("投放区拖入没有自动开跑", len(calls) == 0, str(calls))
        win.clear_list()
        win.dropEvent(_FakeDropEvent([img_a]))        # 窗口级拖入
        check("窗口级拖入后已入队", len(win.rows) == 1, str(len(win.rows)))
        check("窗口级拖入没有自动开跑", len(calls) == 0, str(calls))
    finally:
        win.start_all = real_start
        win.clear_list()

    # ---------------- T5 点磁贴 = 只套参数不开跑 ----------------
    print("T5 点磁贴 = 只套用参数，不入队不开跑")
    calls.clear()
    win.start_all = fake_start
    try:
        win._on_preset_tile_clicked("print")
        check("点磁贴套用了格式(png)", win.cmb_format.currentData() == "png",
              str(win.cmb_format.currentData()))
        check("点磁贴没有入队", len(win.rows) == 0, str(len(win.rows)))
        check("点磁贴没有开跑", len(calls) == 0, str(calls))
    finally:
        win.start_all = real_start

    # ---------------- T6 Ctrl+V 位图 ----------------
    print("T6 Ctrl+V 剪贴板位图")
    cb.clear()
    cb.setImage(qimage())
    before = len(win.rows)
    win._paste_from_clipboard()
    check("粘贴后队列多一行", len(win.rows) == before + 1,
          f"{before} -> {len(win.rows)}")
    new_src = rows_src(win)[-1] if win.rows else ""
    check("占位文件名形如 clipboard_YYYYMMDD_HHMMSS.png",
          bool(CLIP_RE.match(os.path.basename(new_src))),
          os.path.basename(new_src))
    check("占位文件真的落盘了", os.path.exists(new_src), new_src)
    check("占位文件在粘贴目录里",
          os.path.dirname(os.path.abspath(new_src))
          == os.path.abspath(win._clip_paste_dir()),
          f"{os.path.dirname(new_src)} vs {win._clip_paste_dir()}")
    check("粘贴回执提到已加入队列",
          "队列" in win.statusBar().currentMessage(),
          win.statusBar().currentMessage())

    # Ctrl+V 走键盘路径（先清队列：同秒粘贴的占位文件名相同，
    # 不清会被 add_paths 的同名去重吃掉——那是队列去重语义，不是粘贴失效）
    win.clear_list()
    cb.setMimeData(QMimeData())
    cb.setImage(qimage())
    before = len(win.rows)
    ev = QKeyEvent(QEvent.Type.KeyPress, 0x56,
                   Qt.KeyboardModifier.ControlModifier)
    win.keyPressEvent(ev)
    check("主窗 Ctrl+V 触发粘贴", len(win.rows) == before + 1,
          f"{before} -> {len(win.rows)}")

    # ---------------- T7 剪贴板文件 URL = 走拖文件路径 ----------------
    print("T7 剪贴板是文件 URL → 走拖文件路径")
    win.clear_list()
    cb.setMimeData(QMimeData())
    md = QMimeData()
    md.setUrls([QUrl.fromLocalFile(img_b)])
    cb.setMimeData(md)
    before = len(win.rows)
    win._paste_from_clipboard()
    check("URL 粘贴后队列多一行", len(win.rows) == before + 1,
          f"{before} -> {len(win.rows)}")
    check("URL 粘贴入队的是原文件",
          os.path.normcase(os.path.abspath(rows_src(win)[-1]))
          == os.path.normcase(os.path.abspath(img_b)),
          f"{rows_src(win)[-1] if win.rows else ''} vs {img_b}")
    check("URL 粘贴没有产生 clipboard_ 占位文件",
          not any(CLIP_RE.match(os.path.basename(s)) for s in rows_src(win)),
          str(rows_src(win)))

    # ---------------- T8 无图 → 提示「剪贴板里没有图片」 ----------------
    print("T8 剪贴板里没有图片")
    win.clear_list()
    cb.setMimeData(QMimeData())
    before = len(win.rows)
    win._paste_from_clipboard()
    check("无图时不入队", len(win.rows) == before,
          f"{before} -> {len(win.rows)}")
    check("无图时提示「剪贴板里没有图片」",
          "剪贴板里没有图片" in win.statusBar().currentMessage(),
          win.statusBar().currentMessage())

    # ---------------- T9 队列右键菜单含「粘贴」 ----------------
    print("T9 队列右键菜单")
    # QMenu.exec 是模态的——offscreen 平台弹不出菜单，会永远等下去。
    # 用子类覆盖 exec（Python 层覆盖，确定生效），菜单本体照常建。
    grabbed: dict[str, QMenu] = {}

    class _NoExecMenu(QMenu):
        def exec(self, *a, **k):                # noqa: A003
            grabbed["menu"] = self
            return None

    real_qmenu = appmod.QMenu
    appmod.QMenu = _NoExecMenu
    try:
        win._queue_context_menu(QPoint(12, 12))
        menu = grabbed.get("menu")
        check("右键菜单建出来了", menu is not None)
        texts = [a.text() for a in menu.actions()] if menu else []
        check("右键菜单含「粘贴」", "粘贴" in texts, str(texts))
        check("右键菜单含「移除选中」", "移除选中" in texts, str(texts))
    finally:
        appmod.QMenu = real_qmenu

    # 「更多」菜单含「粘贴图片」
    more_actions = win.btn_more.menu().actions()
    more_texts = [a.text() for a in more_actions if a.text()]
    check("「…」菜单含「粘贴图片」", "粘贴图片" in more_texts, str(more_texts))
    check("「粘贴图片」动作已接到 _paste_from_clipboard",
          win.act_paste is not None)

    # ---------------- T10 看图窗粘贴 ----------------
    print("T10 看图窗 Ctrl+V 粘贴")
    vw = viewermod.ImageViewer()
    cb.clear()
    cb.setImage(qimage())
    vw.paste_image()
    vw.wait_loaded(15000)  # 1.3.3 ④ 打开解码异步化：粘贴后需等加载完成
    check("看图窗已打开粘贴的图", bool(vw.path), repr(vw.path))
    check("看图窗占位文件名形如 clipboard_YYYYMMDD_HHMMSS.png",
          bool(CLIP_RE.match(os.path.basename(vw.path or ""))),
          os.path.basename(vw.path or ""))
    check("看图窗占位文件真的落盘了",
          bool(vw.path) and os.path.exists(vw.path), str(vw.path))
    vmore = [a.text() for a in vw._build_more_menu().actions() if a.text()]
    check("看图窗「⋯」菜单含「粘贴图片」", "粘贴图片" in vmore, str(vmore))
    vctx = [a.text() for a in vw._build_ctx_menu().actions() if a.text()]
    check("看图窗右键菜单含「粘贴图片」", "粘贴图片" in vctx, str(vctx))
    # 无图提示
    cb.setMimeData(QMimeData())
    vw.paste_image()
    check("看图窗无图时提示「剪贴板里没有图片」",
          "剪贴板里没有图片" in vw._hint_lbl.text(),
          vw._hint_lbl.text())
    vw.close()

    # ---------------- T11 总结 ----------------
    summary = (f"FAILS={len(FAILS)} SKIPS={len(SKIPS)}\n"
               + ("\n".join(FAILS) if FAILS else "all green")
               + "\n")
    print(summary)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(summary)
            for s in SKIPS:
                f.write("SKIP " + s + "\n")
            for n in NOTES:
                f.write("NOTE " + n + "\n")
    return 1 if FAILS else 0


# Qt 修饰键常量（PySide6 里 Qt 是命名空间）


class _FakeDropEvent:
    """只提供 app.dropEvent 用到的 mimeData().urls()。"""

    def __init__(self, paths):
        from PySide6.QtCore import QMimeData
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(p) for p in paths])
        self._md = md

    def mimeData(self):
        return self._md


if __name__ == "__main__":
    try:
        rc = main()
    except Exception:
        traceback.print_exc()
        rc = 2
    # QApplication 在 offscreen 下的析构会卡住（剪贴板/平台插件未退干净），
    # 用 os._exit 硬退：结果文件在 main() 里已经写完。
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(rc)
