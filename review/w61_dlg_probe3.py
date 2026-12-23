# -*- coding: utf-8 -*-
r"""W61 探针3：决定性诊断——
1) 每 0.5s 打印 IsHungAppWindow(对话框/主窗)：冻结 or 活着？
2) set_path 后用【真实鼠标】点「打开」（唯一未试路径）。
3) 若仍不关 → PostMessage WM_CLOSE 验证消息循环是否活着。
4) 时间线含队列状态。"""
import os
import sys
import time
import ctypes
import subprocess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from w61_smoke import (PROJ, EXE, IMGS, find_pid_window, find_file_dialog,
                       dialog_set_path, _child_by_class)
from pywinauto import Desktop

user32 = ctypes.windll.user32
WM_CLOSE = 0x0010


def hung(hwnd):
    try:
        return bool(user32.IsHungAppWindow(hwnd))
    except Exception:
        return "?"


def list_dlg(pid):
    out = []
    for h in find_pid_window(pid, lambda h, t, c: "#32770" in c):
        b = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(h, b, 512)
        out.append((h, b.value))
    return out


def click_real(hwnd):
    """把 hwnd 中心点移到前台并真实点击。"""
    import ctypes.wintypes as wt
    rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    cx = (rect.left + rect.right) // 2
    cy = (rect.top + rect.bottom) // 2
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.4)
    user32.SetCursorPos(cx, cy)
    time.sleep(0.2)
    user32.mouse_event(0x0002, 0, 0, 0, 0)   # LEFTDOWN
    time.sleep(0.06)
    user32.mouse_event(0x0004, 0, 0, 0, 0)   # LEFTUP
    return cx, cy


def find_open_btn(dlg):
    user32 = ctypes.windll.user32
    found = []

    def cb(ch, _):
        b = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(ch, b, 128)
        if b.value == "Button" and user32.GetDlgCtrlID(ch) == 1:
            t = ctypes.create_unicode_buffer(128)
            user32.GetWindowTextW(ch, t, 128)
            if t.value.startswith("打开"):
                found.append(ch)
        return True

    import ctypes.wintypes as wt
    user32.EnumChildWindows(
        dlg, ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND,
                                ctypes.c_void_p)(cb), 0)
    return found[0] if found else None


def main():
    p = subprocess.Popen([EXE])
    print("launched pid=%d" % p.pid)
    d = Desktop(backend="uia")
    mainw = None
    for _ in range(40):
        for w in d.windows():
            try:
                if w.process_id() == p.pid and "Nkart" in (w.window_text() or ""):
                    mainw = w
            except Exception:
                pass
        if mainw:
            break
        time.sleep(0.5)
    if not mainw:
        print("FAIL no main window")
        p.kill()
        return 1
    mh = mainw.handle
    print("main hwnd=0x%x hung=%s" % (mh, hung(mh)))

    btn = mainw.descendants(title="添加文件")
    if not btn:
        print("FAIL no 添加文件")
        p.kill()
        return 1
    try:
        btn[0].invoke()
        print("invoked 添加文件")
    except Exception as ex:
        print("invoke err=%r, click_input" % ex)
        btn[0].click_input()

    dlg = None
    t0 = time.time()
    while time.time() - t0 < 25 and not dlg:
        dlg = find_file_dialog(p.pid)
        if not dlg:
            time.sleep(0.3)
    if not dlg:
        print("FAIL no dialog")
        p.kill()
        return 1
    print("dialog 0x%x hung=%s" % (dlg, hung(dlg)))
    time.sleep(0.4)

    img = IMGS[0]
    got, msg = dialog_set_path(dlg, img)
    print("set_path got=%s msg=%r" % (got, msg))
    if not got:
        p.kill()
        return 1

    btn1 = find_open_btn(dlg)
    if not btn1:
        print("FAIL no 打开 btn")
        p.kill()
        return 1
    cx, cy = click_real(btn1)
    print("real click at (%d,%d) on btn 0x%x" % (cx, cy, btn1))
    t_click = time.time()

    # 15s 时间线：对话框状态 + hung + 队列
    last = None
    closed_at = None
    while time.time() - t_click < 15:
        fdlg = find_file_dialog(p.pid)
        stem = os.path.splitext(os.path.basename(img))[0]
        in_q = False
        try:
            in_q = bool(mainw.descendants(title=stem))
        except Exception:
            pass
        sig = (fdlg, hung(dlg), hung(mh), in_q)
        if sig != last:
            print("t=%+.1fs file_dlg=%s dlg_hung=%s main_hung=%s in_queue=%s" % (
                time.time() - t_click, hex(fdlg) if fdlg else None,
                hung(dlg), hung(mh), in_q))
            last = sig
        if fdlg is None and closed_at is None:
            closed_at = time.time() - t_click
        time.sleep(0.5)

    if closed_at is not None:
        print("RESULT: real click closed dialog at t=%.1fs" % closed_at)
    else:
        print("real click failed; WM_CLOSE test...")
        user32.PostMessageW(dlg, WM_CLOSE, 0, 0)
        t2 = time.time()
        while time.time() - t2 < 5:
            if find_file_dialog(p.pid) is None:
                print("RESULT: WM_CLOSE closed it (msg loop alive; "
                      "only 打开/accept path broken)")
                break
            time.sleep(0.4)
        else:
            print("RESULT: WM_CLOSE also failed — dialog thread frozen "
                  "(dlg_hung=%s)" % hung(dlg))

    # 清场
    for h, _t in list_dlg(p.pid):
        user32.PostMessageW(h, WM_CLOSE, 0, 0)
    time.sleep(1)
    try:
        p.terminate()
    except Exception:
        pass
    time.sleep(1)
    os.system("taskkill /PID %d /F /T >nul 2>&1" % p.pid)
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
