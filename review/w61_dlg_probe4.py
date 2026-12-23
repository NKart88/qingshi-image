# -*- coding: utf-8 -*-
r"""W61 探针4：真实输入关对话框——
诊断(enabled/foreground) → 真实点击文件名框 → Ctrl+A → 剪贴板 Ctrl+V → Enter
→ 30s 时间线(全部#32770 + enabled + 队列)。若失败再试真鼠标点打开(先验前台)。"""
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
kernel32 = ctypes.windll.kernel32
WM_CLOSE = 0x0010
CF_UNICODETEXT = 13

VK_CONTROL, VK_A, VK_V, VK_RETURN = 0x11, 0x41, 0x56, 0x0D


def hung(hwnd):
    try:
        return bool(user32.IsHungAppWindow(hwnd))
    except Exception:
        return "?"


def enabled(hwnd):
    try:
        return bool(user32.IsWindowEnabled(hwnd))
    except Exception:
        return "?"


def fg():
    h = user32.GetForegroundWindow()
    return h


def set_clipboard(text):
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    if not user32.OpenClipboard(None):
        return False
    try:
        user32.EmptyClipboard()
        data = text + "\0"
        buf = kernel32.GlobalAlloc(0x42, len(data) * 2)   # GMEM_MOVEABLE|ZEROINIT
        if not buf:
            print("WARN GlobalAlloc failed")
            return False
        p = kernel32.GlobalLock(buf)
        if not p:
            print("WARN GlobalLock failed")
            return False
        ctypes.memmove(p, data, len(data) * 2)
        kernel32.GlobalUnlock(buf)
        if not user32.SetClipboardData(CF_UNICODETEXT, buf):
            print("WARN SetClipboardData failed")
            return False
        return True
    finally:
        user32.CloseClipboard()


def key(vk, flags=0):
    user32.keybd_event(vk, 0, flags, 0)
    time.sleep(0.05)


def hotkey(*vks):
    for v in vks:
        key(v, 0)
    for v in reversed(vks):
        key(v, 2)


def rect_center(hwnd):
    import ctypes.wintypes as wt
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left + r.right) // 2, (r.top + r.bottom) // 2


def click_at(x, y):
    user32.SetCursorPos(x, y)
    time.sleep(0.15)
    user32.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.05)
    user32.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(0.2)


def list_dlg(pid):
    out = []
    for h in find_pid_window(pid, lambda h, t, c: "#32770" in c):
        b = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(h, b, 512)
        out.append((hex(h), b.value))
    return out


def find_name_edit(dlg):
    out = []

    def cb(h, _):
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(h, buf, 256)
        if buf.value == "Edit" and user32.GetDlgCtrlID(h) == 1148:
            out.append(h)
        return True

    import ctypes.wintypes as wt
    user32.EnumChildWindows(
        dlg, ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND,
                                ctypes.c_void_p)(cb), 0)
    return out[0] if out else None


def find_btn(dlg, prefix="打开"):
    out = []

    def cb(h, _):
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(h, buf, 256)
        if buf.value == "Button" and user32.GetDlgCtrlID(h) == 1:
            t = ctypes.create_unicode_buffer(128)
            user32.GetWindowTextW(h, t, 128)
            if t.value.startswith(prefix):
                out.append(h)
        return True

    import ctypes.wintypes as wt
    user32.EnumChildWindows(
        dlg, ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND,
                                ctypes.c_void_p)(cb), 0)
    return out[0] if out else None


def timeline(pid, mainw, stem, seconds, tag):
    last = None
    t0 = time.time()
    closed_at = None
    while time.time() - t0 < seconds:
        fdlg = find_file_dialog(pid)
        dlgs = list_dlg(pid)
        # 队列判定：主窗文本含「尚未添加」= 空（避开对话框文件列表假匹配）
        try:
            txts = " ".join(e.window_text() or ""
                            for e in mainw.descendants())
        except Exception:
            txts = "?"
        empty = "尚未添加" in txts
        sig = (tuple(dlgs), empty)
        if sig != last:
            print("[%s] t=%+.1fs dlgs=%s queue_empty=%s" % (
                tag, time.time() - t0, dlgs, empty))
            last = sig
        if fdlg is None and closed_at is None:
            closed_at = time.time() - t0
        time.sleep(0.5)
    return closed_at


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

    btn = mainw.descendants(title="添加文件")
    if not btn:
        print("FAIL no 添加文件")
        p.kill()
        return 1
    try:
        btn[0].invoke()
    except Exception:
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
    time.sleep(0.5)

    print("DIAG dlg=0x%x enabled=%s hung=%s fg=0x%x" % (
        dlg, enabled(dlg), hung(dlg), fg()))
    e = find_name_edit(dlg)
    b = find_btn(dlg)
    if not e or not b:
        print("FAIL edit=%s btn=%s" % (e, b))
        p.kill()
        return 1
    print("DIAG edit=0x%x enabled=%s | btn=0x%x enabled=%s" % (
        e, enabled(e), b, enabled(b)))

    img = IMGS[0]
    stem = os.path.splitext(os.path.basename(img))[0]

    # 路径同时走 SetWindowText（保回读基线）
    got, msg = dialog_set_path(dlg, img)
    print("set_path got=%s msg=%r" % (got, msg))

    # 真实输入：点中编辑框 → Ctrl+A → Ctrl+V → Enter
    if not set_clipboard(img):
        print("WARN clipboard set failed")
    cx, cy = rect_center(e)
    user32.SetForegroundWindow(dlg)
    time.sleep(0.4)
    print("DIAG fg after SetForegroundWindow=0x%x (want 0x%x)" % (fg(), dlg))
    click_at(cx, cy)
    print("clicked edit at (%d,%d); fg=0x%x" % (cx, cy, fg()))
    hotkey(VK_CONTROL, VK_A)
    hotkey(VK_CONTROL, VK_V)
    time.sleep(0.4)
    # 回读看真实键入是否落上
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(e, buf, 512)
    print("edit text after paste=%r" % buf.value)
    key(VK_RETURN, 0)
    key(VK_RETURN, 2)
    print("Enter sent; fg=0x%x" % fg())

    closed_at = timeline(p.pid, mainw, stem, 30, "paste")
    if closed_at is None:
        print("paste path failed; try real click on 打开 (fg-verified)")
        user32.SetForegroundWindow(dlg)
        time.sleep(0.4)
        print("DIAG fg=0x%x (want 0x%x)" % (fg(), dlg))
        bx, by = rect_center(b)
        click_at(bx, by)
        print("clicked 打开 at (%d,%d)" % (bx, by))
        closed_at = timeline(p.pid, mainw, stem, 20, "realclick")
        if closed_at is None:
            print("FAIL both paths; final dlgs=%s dlg_en=%s" % (
                list_dlg(p.pid), enabled(dlg)))

    if closed_at is not None:
        time.sleep(1.5)
        try:
            txts = " ".join(e2.window_text() or ""
                            for e2 in mainw.descendants())
        except Exception:
            txts = ""
        print("RESULT closed_at=%.1fs queue_empty=%s stem_in_main=%s" % (
            closed_at, "尚未添加" in txts, stem in txts))

    # 清场
    for hx, _t in list_dlg(p.pid):
        user32.PostMessageW(int(hx, 16), WM_CLOSE, 0, 0)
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
