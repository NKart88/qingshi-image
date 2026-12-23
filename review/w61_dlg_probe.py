# -*- coding: utf-8 -*-
r"""W61 对话框聚焦探针：起 exe → 点「添加文件」→ 枚举 #32770 内部
Edit/Button 结构 → 依次试 关法A(UIA ValuePattern+Invoke) / B(SetWindowText+BM_CLICK)
→ 打印每步结果。几分钟出结论，不跑全量冒烟。"""
import os
import sys
import time
import ctypes

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from w61_smoke import (PROJ, EXE, IMGS, find_pid_window, _child_by_class,
                       _all_buttons, dialog_set_path, dialog_click_open)
from pywinauto import Desktop

user32 = ctypes.windll.user32


def dump_dialog(dlg):
    print("  -- children of dlg 0x%x --" % dlg)
    edits, buttons = [], []

    def cb(h, _):
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(h, buf, 256)
        cls = buf.value
        tid = user32.GetDlgCtrlID(h)
        txt = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(h, txt, 512)
        rec = (tid, cls, txt.value)
        if cls == "Edit":
            edits.append((h,) + rec)
        elif cls == "Button":
            buttons.append((h,) + rec)
        return True

    import ctypes.wintypes as wt
    cb_t = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, ctypes.c_void_p)
    user32.EnumChildWindows(dlg, cb_t(cb), 0)
    for h, tid, cls, txt in edits:
        print("    EDIT   id=%s h=0x%x text=%r" % (tid, h, txt))
    for h, tid, cls, txt in buttons:
        print("    BUTTON id=%s h=0x%x text=%r" % (tid, h, txt))
    return edits, buttons


def dlg_exists(pid):
    return bool(find_pid_window(pid, lambda h, t, c: "#32770" in c))


def main():
    import subprocess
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
    print("main window ok")

    btn = mainw.descendants(title="添加文件")
    if not btn:
        print("FAIL no 添加文件 btn")
        p.kill()
        return 1
    btn[0].click_input()
    t0 = time.time()
    dlg = None
    while time.time() - t0 < 20 and not dlg:
        hs = find_pid_window(p.pid, lambda h, t, c: "#32770" in c)
        dlg = hs[0] if hs else None
        if not dlg:
            time.sleep(0.3)
    if not dlg:
        print("FAIL no dialog")
        p.kill()
        return 1
    print("dialog 0x%x" % dlg)
    time.sleep(0.5)
    edits, buttons = dump_dialog(dlg)

    # ---- 关法 A：UIA ValuePattern 写文件名 + Invoke 打开 ----------------
    print("--- strategy A: UIA value+invoke ---")
    try:
        dw = d.window(handle=dlg)
        uia_edits = dw.descendants(control_type="Edit")
        print("  uia edits: %d" % len(uia_edits))
        target = None
        for e in uia_edits:
            try:
                pid_ctrl = e.element_info.automation_id or ""
            except Exception:
                pid_ctrl = ""
            print("    uia edit aid=%r rect=%s" % (pid_ctrl, e.rectangle()))
            if target is None:
                target = e
        if target is not None and IMGS:
            target.set_edit_text(IMGS[0])
            print("  set_edit_text done, text now: %r" % target.window_text())
        opened = False
        for b in dw.descendants(control_type="Button"):
            if (b.window_text() or "").strip() in ("打开", "打开(O)", "Open"):
                print("  invoke %r" % b.window_text())
                try:
                    b.invoke()
                except Exception as ex:
                    print("  invoke failed: %r, try click_input" % ex)
                    b.click_input()
                opened = True
                break
        print("  opened=%s" % opened)
    except Exception as ex:
        print("  A crashed: %r" % ex)

    t1 = time.time()
    while time.time() - t1 < 8:
        if not dlg_exists(p.pid):
            print("  RESULT A: dialog closed")
            break
        time.sleep(0.4)
    else:
        print("  RESULT A: still open")

    # ---- 关法 B：SetWindowText + BM_CLICK（现行冒烟路径） ----------------
    if dlg_exists(p.pid):
        print("--- strategy B: SetWindowText + BM_CLICK ---")
        hs = find_pid_window(p.pid, lambda h, t, c: "#32770" in c)
        if hs:
            dlg = hs[0]
            dump_dialog(dlg)
            if IMGS:
                got, msg = dialog_set_path(dlg, IMGS[0])
                print("  set_path got=%s msg=%r" % (got, msg))
                print("  edit text after: %r" % (
                    ctypes.create_unicode_buffer(512).value,))
                e2 = _child_by_class(dlg, "Edit")
                if e2:
                    buf = ctypes.create_unicode_buffer(512)
                    user32.GetWindowTextW(e2, buf, 512)
                    print("  first Edit text=%r" % buf.value)
                print("  click_open=%s" % dialog_click_open(dlg))
        t2 = time.time()
        while time.time() - t2 < 8:
            if not dlg_exists(p.pid):
                print("  RESULT B: dialog closed")
                break
            time.sleep(0.4)
        else:
            print("  RESULT B: still open")

    # ---- 清场 ----------------------------------------------------------
    if dlg_exists(p.pid):
        hs = find_pid_window(p.pid, lambda h, t, c: "#32770" in c)
        if hs:
            user32.PostMessageW(hs[0], 0x0010, 0, 0)   # WM_CLOSE
            time.sleep(1)
    try:
        p.terminate()
    except Exception:
        pass
    time.sleep(1)
    os.system("taskkill /PID %d /F /T >nul 2>&1" % p.pid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
