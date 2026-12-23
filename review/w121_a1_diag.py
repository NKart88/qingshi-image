# -*- coding: utf-8 -*-
"""W121 A1 诊断：看图窗按钮清单 + 点「压缩」后全桌面窗口清单。"""
import os
import subprocess
import time

from pywinauto import Desktop

EXE_DIR = os.path.join(os.environ["TEMP"], "w121_dist", "NkartImageEditor")
EXE = os.path.join(EXE_DIR, "NkartImageEditor.exe")
PNG = os.path.join(os.environ["TEMP"], "w121_probe", "small.png")

env = dict(os.environ)
env["NKART_NO_SETTINGS"] = "1"
p = subprocess.Popen([EXE, PNG], cwd=EXE_DIR, env=env)
print("pid", p.pid, flush=True)
d = Desktop(backend="uia")
vw = None
deadline = time.time() + 90
while time.time() < deadline:
    for w in d.windows():
        try:
            if w.process_id() == p.pid and "看图" in (w.window_text() or ""):
                vw = w
                break
        except Exception:
            continue
    if vw:
        break
    time.sleep(0.5)
print("viewer", vw.window_text() if vw else None, flush=True)
time.sleep(2)
btns = vw.descendants(control_type="Button")
print("buttons:", [(b.window_text() or "") for b in btns], flush=True)

target = [b for b in btns if (b.window_text() or "").strip() == "压缩"]
print("target count", len(target), flush=True)
if target:
    b = target[0]
    try:
        print("bbox", b.rectangle(), flush=True)
    except Exception as e:
        print("bbox err", repr(e), flush=True)
    try:
        print("enabled", b.is_enabled(), flush=True)
    except Exception as e:
        print("enabled err", repr(e), flush=True)
    # 图是否真加载了？看「打印/转格式」是否可用 + 窗口内文本
    try:
        texts = [t.window_text() for t in vw.descendants(control_type="Text")
                 if (t.window_text() or "").strip()]
        print("texts:", texts[:20], flush=True)
    except Exception as e:
        print("texts err", repr(e), flush=True)
    # 方式1：Invoke pattern（不依赖坐标点击）
    try:
        b.invoke()
        print("invoke() ok", flush=True)
    except Exception as e:
        print("invoke err", repr(e), flush=True)
        b.click_input()
        print("fallback click_input", flush=True)
print("after invoke, sleep 4", flush=True)
time.sleep(4)
print("ALL desktop windows:", flush=True)
for w in d.windows():
    try:
        print("  ", w.process_id(), repr(w.window_text()), flush=True)
    except Exception:
        pass
# 本进程窗口
print("pid windows:", flush=True)
for w in d.windows():
    try:
        if w.process_id() == p.pid:
            print("  ", repr(w.window_text()), "visible=", w.is_visible(), flush=True)
    except Exception:
        pass
p.terminate()
time.sleep(2)
if p.poll() is None:
    p.kill()
print("done", flush=True)
