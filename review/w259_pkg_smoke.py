# -*- coding: utf-8 -*-
"""W259 1.4.3 包内代码冒烟（offscreen，不注入键鼠、不抓屏）：

从 dist_143\\QingshiImage\\QingshiImage.exe 的 PYZ 里取出项目模块的 code 对象，
预加载进 sys.modules 后再运行仓库 test_gui.py 的 52 条断言。这样跑的
MainWindow / 看图 / 编辑 / 批量 全是**包内**字节码，只是测试脚本本身来自仓库。

退出码 0=test_gui 全绿；非 0=失败。输出写 review\\w248_pkg_smoke.log。
"""
import os
import sys
import tempfile
import types

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["NKART_NO_SETTINGS"] = "1"
os.environ["NKART_THEME"] = "dark"

REPO = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
EXE = os.path.join(REPO, "dist_143", "QingshiImage", "QingshiImage.exe")
sys.path.insert(0, REPO)

from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader

arch = CArchiveReader(EXE)
keys = [k for k in arch.toc if "PYZ" in str(k).upper()]
data = arch.extract(keys[0])
if isinstance(data, tuple):
    data = data[-1]
tmp = os.path.join(tempfile.gettempdir(), "w259_pkg_smoke.pyz")
with open(tmp, "wb") as fh:
    fh.write(data)
pyz = ZlibArchiveReader(tmp)

MOD_ORDER = [
    "brand", "undo", "core", "fit", "presets", "batch_queue", "checker",
    "editor", "title_frame", "viewer", "editor_ui", "app",
]
DESIGN_MODS = [
    "design.tokens", "design.tokens_light", "design.theme_manager",
    "design.theme_switch", "design.interaction", "design.titlebar",
]

import marshal


def load_module(name, is_pkg=False, has_file=True):
    if name == "app":
        # PyInstaller 把入口脚本 app 放在 CArchive（不在 PYZ）：toc 里是脚本项，
        # extract 返回的是 marshal 后的 code 字节串，需要 marshal.loads。
        raw = arch.extract("app")
        if isinstance(raw, tuple):
            raw = raw[-1]
        code = marshal.loads(bytes(raw)) if isinstance(raw, (bytes, bytearray)) else raw
    else:
        code = pyz.extract(name)
    mod = types.ModuleType(name)
    mod.__package__ = name.rpartition(".")[0]
    if is_pkg:
        mod.__path__ = [os.path.join(REPO, *name.split("."))]
    if has_file:
        parts = name.split(".")
        mod.__file__ = os.path.join(REPO, *parts[:-1], parts[-1] + ".py")
    sys.modules[name] = mod
    mod.__pkg_origin__ = ("CArchive:app" if name == "app" else "PYZ:" + name)
    exec(code, mod.__dict__)
    print("PKG_LOAD %-24s origin=%s code=%s"
          % (name, mod.__pkg_origin__, code.co_filename), flush=True)
    return mod


# design 是命名空间包（无 __init__.py），先造包壳再装子模块
pkg = types.ModuleType("design")
pkg.__path__ = [os.path.join(REPO, "design")]
sys.modules["design"] = pkg
for name in DESIGN_MODS:
    try:
        load_module(name)
    except KeyError:
        print("PKG_MISSING", name, flush=True)

missing = []
for name in MOD_ORDER:
    try:
        load_module(name)
    except KeyError:
        print("PKG_MISSING", name, flush=True)
        missing.append(name)

if missing:
    print("PKG_ABORT missing=%s" % missing, flush=True)
    sys.exit(2)
print("PKG_READY", flush=True)

# 确认关键类真的来自包内（app.MainWindow 的模块已进 sys.modules）
import app as pkg_app
import viewer as pkg_viewer
import editor_ui as pkg_eui
print("PKG_APP_ORIGIN", getattr(pkg_app, "__pkg_origin__", "REPO?"), flush=True)
print("PKG_APP_FILE", pkg_app.__file__, flush=True)
print("PKG_MAINWINDOW", pkg_app.MainWindow, flush=True)
print("PKG_VIEWER", pkg_viewer.ImageViewer, flush=True)
print("PKG_EDITORPAGE", pkg_eui.EditorPage, flush=True)

import runpy
try:
    runpy.run_path(os.path.join(REPO, "test_gui.py"), run_name="__main__")
except SystemExit as exc:
    print("TEST_GUI_SYSEXIT", exc.code, flush=True)
    if exc.code not in (0, None):
        sys.exit(1)
print("PKG_SMOKE_DONE", flush=True)
