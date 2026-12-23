# -*- coding: utf-8 -*-
"""W131 诊断：直接向真窗口 SendMessage WM_NCHITTEST，看命中值与光标/前台。"""
import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
import time

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass
u = ctypes.windll.user32
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "w131_state.log")
try:
    os.remove(LOG)
except OSError:
    pass
p = subprocess.Popen([sys.executable, os.path.join(HERE, "w131_launcher.py")],
                     cwd=os.path.dirname(HERE))
try:
    hwnd = None
    for _ in range(100):
        time.sleep(0.25)
        try:
            with open(LOG, encoding="utf-8") as f:
                s = f.read().strip().splitlines()
            if s and s[0].startswith("HWND "):
                hwnd = int(s[0].split()[1])
                break
        except OSError:
            pass
    time.sleep(2.0)
    print("hwnd", hwnd)
    r = wt.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    print("winrect", (r.left, r.top, r.right - r.left, r.bottom - r.top))
    dpi = u.GetDpiForWindow(hwnd)
    sc = dpi / 96.0
    pt = wt.POINT()
    u.GetCursorPos(ctypes.byref(pt))
    print("cursor now:", (pt.x, pt.y), "dpi", dpi)

    def lparam(x, y):
        return ((y & 0xFFFF) << 16) | (x & 0xFFFF)

    # logical window-local points -> physical screen
    for label, (lx, ly) in (
            ("body_open_btn", (640, 433)),
            ("title_caption", (500, 20)),
            ("btn_edit", (1104, 20)),
            ("btn_close", (1257, 20)),
            ("left_border", (2, 400)),
            ("body_left", (300, 300))):
        px = r.left + int(lx * sc)
        py = r.top + int(ly * sc)
        res = u.SendMessageW(hwnd, 0x84, 0, lparam(px, py))
        print("HT %-14s phys=(%d,%d) -> %s" % (label, px, py, int(res)))
    # 向窗口发真实点击测试：先移到按钮物理坐标，读光标与 WindowFromPoint/ChildWindowFromPoint
    from PIL import ImageGrab
    px = r.left + int(640 * sc)
    py = r.top + int(433 * sc)
    print("target physical:", (px, py))
    print("foreground hwnd:", u.GetForegroundWindow(), "app hwnd:", hwnd)
    u.SetCursorPos(px, py)
    time.sleep(0.2)
    u.GetCursorPos(ctypes.byref(pt))
    print("cursor after SetCursorPos:", (pt.x, pt.y))
    hp = u.WindowFromPoint(wt.POINT(pt.x, pt.y))
    print("WindowFromPoint:", hp, "child:", u.ChildWindowFromPointEx(hwnd, wt.POINT(pt.x - r.left, pt.y - r.top), 1))
    print("isWindowVisible", u.IsWindowVisible(hwnd), "isEnabled", u.IsWindowEnabled(hwnd),
          "isHung", getattr(u, 'IsHungAppWindow', lambda h: 'n/a')(hwnd))
finally:
    try:
        p.terminate()
    except Exception:
        pass
    time.sleep(0.4)
    try:
        p.kill()
    except Exception:
        pass
