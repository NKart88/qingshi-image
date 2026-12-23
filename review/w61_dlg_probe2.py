# -*- coding: utf-8 -*-
r"""W61 探针2：走冒烟同款路径（添加文件 → set_path → BM_CLICK 打开），
每 0.5s 打印进程内全部 #32770（class/title/按钮）+ 队列是否含文件 + 主窗是否可用，
60s 时间线，实锤「残留窗口」是什么、何时出现。"""
import os
import sys
import time
import ctypes
import subprocess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from w61_smoke import (PROJ, EXE, IMGS, find_pid_window, find_file_dialog,
                       dialog_set_path, dialog_click_open, _child_by_class)
from pywinauto import Desktop

user32 = ctypes.windll.user32
WM_CLOSE = 0x0010


def list_dlg(pid):
    """进程内所有 #32770：(hwnd, title, [按钮文案])"""
    out = []
    hs = find_pid_window(pid, lambda h, t, c: "#32770" in c)
    for h in hs:
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(h, buf, 512)
        title = buf.value
        btns = []

        def cb(ch, _):
            b = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(ch, b, 128)
            if b.value == "Button":
                t = ctypes.create_unicode_buffer(128)
                user32.GetWindowTextW(ch, t, 128)
                btns.append(t.value)
            return True

        import ctypes.wintypes as wt
        user32.EnumChildWindows(
            h, ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND,
                                  ctypes.c_void_p)(cb), 0)
        out.append((h, title, btns))
    return out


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

    # 起点：清场确认无 #32770
    print("t=0.0 pre: dlgs=%s" % list_dlg(p.pid))

    btn = mainw.descendants(title="添加文件")
    if not btn:
        print("FAIL no 添加文件")
        p.kill()
        return 1
    # 优先 UIA invoke（不依赖前台焦点），失败退回 click_input
    invoked = False
    try:
        btn[0].invoke()
        invoked = True
        print("invoked 添加文件 (UIA)")
    except Exception as ex:
        print("invoke failed: %r, fallback click_input" % ex)
        btn[0].click_input()
        print("clicked 添加文件 (click_input)")

    # 等对话框出现；8s 没等到就诊断（全部 #32770 + 重试点击一次）
    dlg = None
    t0 = time.time()
    retried = False
    while time.time() - t0 < 25 and not dlg:
        dlg = find_file_dialog(p.pid)
        if not dlg:
            if time.time() - t0 > 8 and not retried:
                retried = True
                allh = find_pid_window(p.pid, lambda h, t, c: "#32770" in c)
                print("diag t=%+.1fs all #32770=%s" % (
                    time.time() - t0, [hex(x) for x in allh]))
                try:
                    btn = mainw.descendants(title="添加文件")
                    if btn:
                        btn[0].click_input()
                        print("diag: retried 添加文件 click")
                except Exception as ex:
                    print("diag retry click err=%r" % ex)
            time.sleep(0.3)
    if not dlg:
        allh = find_pid_window(p.pid, lambda h, t, c: "#32770" in c)
        print("FAIL no file dialog; all #32770=%s" % [hex(x) for x in allh])
        for h in allh:
            b = ctypes.create_unicode_buffer(512)
            user32.GetWindowTextW(h, b, 512)
            print("  title=%r" % b.value)
        p.kill()
        return 1
    print("file dialog 0x%x" % dlg)
    time.sleep(0.4)

    img = IMGS[0]
    print("set_path img=%r" % img)
    got, msg = dialog_set_path(dlg, img)
    print("set_path got=%s msg=%r" % (got, msg))
    if not got:
        p.kill()
        return 1
    print("click_open(BM_CLICK)=%s" % dialog_click_open(dlg))

    # 观察 10s：BM_CLICK 若没关，依次降级 UIA invoke → Enter
    def wait_close(seconds):
        tt = time.time()
        while time.time() - tt < seconds:
            if find_file_dialog(p.pid) is None:
                return True
            time.sleep(0.4)
        return False

    if not wait_close(10):
        print("BM_CLICK did not close; fallback: UIA invoke on 打开")
        try:
            dw = d.window(handle=dlg)
            for b in dw.descendants(control_type="Button"):
                if (b.window_text() or "").startswith("打开"):
                    try:
                        b.invoke()
                        print("  invoke %r sent" % b.window_text())
                    except Exception as ex:
                        print("  invoke err=%r, click_input" % ex)
                        b.click_input()
                    break
        except Exception as ex:
            print("  uia stage err=%r" % ex)
        if not wait_close(10):
            print("invoke did not close; fallback: Enter to filename edit")
            try:
                e = _child_by_class(dlg, "Edit")
                if e:
                    user32.SetFocus(e)
                    time.sleep(0.3)
                    user32.PostMessageW(e, 0x0100, 0x0D, 0)   # WM_KEYDOWN VK_RETURN
                    user32.PostMessageW(e, 0x0101, 0x0D, 0)   # WM_KEYUP
                    print("  Enter posted to edit 0x%x" % e)
            except Exception as ex:
                print("  enter err=%r" % ex)
        if not wait_close(10):
            print("FAIL: dialog still open after all strategies")
        else:
            print("dialog closed by fallback")
    else:
        print("dialog closed by BM_CLICK")
    t_click = time.time()

    # 60s 密集时间线
    last = None
    while time.time() - t_click < 60:
        dlgs = list_dlg(p.pid)
        # 队列状态：主窗文本里找 stem
        stem = os.path.splitext(os.path.basename(img))[0]
        try:
            mainw.wait('exists', timeout=0.1)
            txt = mainw.window_text()
        except Exception:
            txt = "?"
        # 用 UIA 拿队列面板文本更靠谱：直接查主窗 descendants 文本含 stem
        in_queue = False
        try:
            hits = mainw.descendants(title=stem)
            in_queue = bool(hits)
        except Exception:
            pass
        # 主窗可用性
        try:
            enabled = bool(mainw.is_enabled())
        except Exception:
            enabled = "?"
        sig = (tuple((h, t, tuple(b)) for h, t, b in dlgs), in_queue, enabled)
        if sig != last:
            print("t=%+.1fs dlgs=%s in_queue=%s main_enabled=%s" % (
                time.time() - t_click,
                [(hex(h), t, b) for h, t, b in dlgs],
                in_queue, enabled))
            last = sig
        time.sleep(0.5)

    # 清场
    for h, t, b in list_dlg(p.pid):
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
