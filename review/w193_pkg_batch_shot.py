# -*- coding: utf-8 -*-
"""W193 新包实机：启动 dist_141 的 QingshiImage.exe → 看图空态 → 批量处理
（优先 Ctrl+B；失败则点顶栏「查看 / 编辑」按钮）→ 抓批量主窗首屏。

产物：review\\w193_pkg-批量首屏-实机.png
用法：C:\\Python314\\python.exe -X utf8 review\\w193_pkg_batch_shot.py
"""
import ctypes
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w185_real_launch as RL  # noqa: E402
import win32api  # noqa: E402
import win32con  # noqa: E402
import win32gui  # noqa: E402


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    fails = []
    for pid in RL.dist_instances():
        print("cleanup", pid, "->", RL.close_pid(pid), flush=True)
    p, wins, note = RL.launch([])
    print("launch", wins, note, flush=True)
    vh = [h for h, t in wins if RL.VIEWER_TITLE in t]
    if not vh:
        print("NO VIEWER WINDOW", flush=True)
        RL.close_pid(p.pid)
        return 2
    vh = vh[0]
    time.sleep(4)

    # 1) Ctrl+B（W185 空态快捷键）
    try:
        win32gui.SetForegroundWindow(vh)
    except Exception:
        pass
    time.sleep(0.5)
    win32api.keybd_event(win32con.VK_CONTROL, 0, 0, 0)
    win32api.keybd_event(ord("B"), 0, 0, 0)
    time.sleep(0.08)
    win32api.keybd_event(ord("B"), 0, win32con.KEYEVENTF_KEYUP, 0)
    win32api.keybd_event(win32con.VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
    mh = []
    for _ in range(20):
        time.sleep(0.5)
        mh = [h for h, t in RL.windows_of(p.pid) if t.startswith(RL.MAIN_TITLE)]
        if mh:
            break
    if mh:
        print("batch window via Ctrl+B", flush=True)
    else:
        # 2) 回退：点顶栏「查看 / 编辑」分段（相对位置按 W185 实拍 2560x1720 量得）
        try:
            win32gui.SetWindowPos(vh, -1, 0, 0, 0, 0, 0x0001 | 0x0040)
        except Exception:
            pass
        time.sleep(1.0)
        l, t, r, b = win32gui.GetWindowRect(vh)
        # 空态页「批量处理 Ctrl B」幽灵钮中心（按 w185_real-空态-启动.png 实测比例）
        x = l + int((r - l) * 0.648)
        y = t + int((b - t) * 0.737)
        print("fallback click", (x, y), flush=True)
        win32api.SetCursorPos((x, y))
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        for _ in range(24):
            time.sleep(0.5)
            mh = [h for h, t in RL.windows_of(p.pid)
                  if t.startswith(RL.MAIN_TITLE)]
            if mh:
                break
    if not mh:
        fails.append("未打开批量主窗")
        print("NO BATCH WINDOW", flush=True)
    else:
        mh = mh[0]
        time.sleep(2.5)
        out = os.path.join(RL.BASE, "review", "w193_pkg-批量首屏-实机.png")
        w, h = RL.grab_window(mh, out)
        print("shot", out, (w, h), flush=True)
        if w <= 0:
            fails.append("抓图失败")
        win32gui.PostMessage(mh, win32con.WM_CLOSE, 0, 0)
        time.sleep(1.0)
    print("close", RL.close_pid(p.pid), flush=True)
    print("PKG_SHOT %s %s" % ("PASS" if not fails else "FAIL", fails),
          flush=True)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
