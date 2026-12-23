# -*- coding: utf-8 -*-
"""W112 §1.9 取证：启动最终 dist exe（真实平台，非 offscreen），全屏抓图，
一张图同时给出「顶栏实拍 + 任务栏图标实拍」。用法：python _w112_taskbar_shot.py
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(HERE, "dist", "NkartImageEditor", "NkartImageEditor.exe")
OUT = os.path.join(HERE, "review", "w112_taskbar_real.png")


def main() -> int:
    if not os.path.isfile(EXE):
        print("missing exe:", EXE)
        return 2
    env = dict(os.environ)
    env.pop("QT_QPA_PLATFORM", None)      # 真实窗口，任务栏才会有图标
    env["NKART_NO_SETTINGS"] = "1"
    proc = subprocess.Popen([EXE], env=env)
    try:
        time.sleep(9)                      # 等窗口 + 任务栏按钮就位
        from PIL import ImageGrab
        img = ImageGrab.grab()
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        img.save(OUT)
        print("saved:", OUT, img.size)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
    return 0


if __name__ == "__main__":
    sys.exit(main())
