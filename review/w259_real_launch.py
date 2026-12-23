# -*- coding: utf-8 -*-
"""W259 1.4.3 真实启动冒烟（dist_143 独立目录，只碰本目录实例）：

只做窗口/进程级观察：A) 无参数启动 → 只出「看图 / 编辑」窗；B) 带图启动 →
只出看图窗。不抓屏、不注入键鼠（用户在机；GUI 断言交给 w248_pkg_smoke.py 的
offscreen 断言）。产物：review\\w248_real_launch.log。
"""
import ctypes
import os
import subprocess
import sys
import time

import win32con
import win32gui
import win32process

BASE = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
EXE_DIR = BASE + r"\dist_143\QingshiImage"
EXE = EXE_DIR + r"\QingshiImage.exe"
PNG = BASE + r"\_test_gui\w134_smoke_src.png"
VIEWER_TITLE = "看图 / 编辑"
MAIN_TITLE = "轻识图片批量处理器"


def make_smoke_src(path):
    import numpy as np
    from PIL import Image
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rng = np.random.default_rng(121)
    arr = rng.integers(0, 256, size=(480, 640, 3), dtype=np.uint8)
    Image.fromarray(arr, "RGB").save(path)
    return path


def windows_of(pid, visible_only=True):
    out = []

    def cb(h, _):
        try:
            if win32process.GetWindowThreadProcessId(h)[1] != pid:
                return
            if visible_only and not win32gui.IsWindowVisible(h):
                return
            out.append((h, win32gui.GetWindowText(h)))
        except Exception:
            pass

    win32gui.EnumWindows(cb, None)
    return out


def pid_alive(pid):
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)
    if h:
        code = ctypes.c_ulong(0)
        k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return code.value == 259
    return False


def exe_path_of(pid):
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)
    if not h:
        return ""
    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.c_ulong(len(buf))
    fn = k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
    k32.CloseHandle(h)
    return buf.value if fn else ""


def close_pid(pid, grace=10.0):
    for h, _ in windows_of(pid, visible_only=False):
        try:
            win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
        except Exception:
            pass
    deadline = time.time() + grace
    while time.time() < deadline:
        if not pid_alive(pid):
            return "closed"
        time.sleep(0.5)
    subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
    time.sleep(1)
    return "killed" if pid_alive(pid) else "killed_ok"


def dist_instances():
    """只列可执行文件在 dist_143 下的 QingshiImage.exe 实例。"""
    out = []
    k32 = ctypes.windll.kernel32
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)
    if snap == -1:
        return out

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", ctypes.c_ulong), ("cntUsage", ctypes.c_ulong),
                    ("th32ProcessID", ctypes.c_ulong),
                    ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", ctypes.c_ulong),
                    ("cntThreads", ctypes.c_ulong),
                    ("th32ParentProcessID", ctypes.c_ulong),
                    ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", ctypes.c_ulong),
                    ("szExeFile", ctypes.c_char * 260)]

    pe = PE()
    pe.dwSize = ctypes.sizeof(PE)
    if k32.Process32First(snap, ctypes.byref(pe)):
        while True:
            if pe.szExeFile.lower() == b"qingshiimage.exe":
                pid = pe.th32ProcessID
                path = exe_path_of(pid)
                if path.lower().startswith(EXE_DIR.lower()):
                    out.append(pid)
            if not k32.Process32Next(snap, ctypes.byref(pe)):
                break
    k32.CloseHandle(snap)
    return out


def launch(args, wait_viewer=90):
    t0 = time.time()
    p = subprocess.Popen([EXE] + args, cwd=EXE_DIR)
    wins = []
    deadline = time.time() + wait_viewer
    while time.time() < deadline:
        if not pid_alive(p.pid):
            return p, [], "early_exit:%s" % p.poll()
        wins = windows_of(p.pid)
        if wins:
            break
        time.sleep(1)
    time.sleep(6)
    return p, windows_of(p.pid), "%.1fs" % (time.time() - t0)


def main():
    fails = []
    make_smoke_src(PNG)
    if not os.path.exists(EXE):
        print("MISSING EXE", EXE, flush=True)
        return 2
    for pid in dist_instances():
        print("cleanup dist_143 instance", pid, "->", close_pid(pid), flush=True)

    # ---- A 无参数：空态看图窗 ----
    p, wins, note = launch([])
    titles = [t for _, t in wins]
    print("A windows:", wins, "in", note, flush=True)
    a_viewer = any(VIEWER_TITLE in t for t in titles)
    a_nomain = not any(t.startswith(MAIN_TITLE) for t in titles)
    print("A viewer=%s no_main=%s" % (a_viewer, a_nomain), flush=True)
    if not (a_viewer and a_nomain):
        fails.append("A(无参→仅看图窗)")
    print("closing A ->", close_pid(p.pid), flush=True)

    # ---- B 带文件参数：查看图窗 ----
    p, wins, note = launch([PNG])
    titles = [t for _, t in wins]
    print("B windows:", wins, "in", note, flush=True)
    b_viewer = any(VIEWER_TITLE in t for t in titles)
    b_nomain = not any(t.startswith(MAIN_TITLE) for t in titles)
    print("B viewer=%s no_main=%s" % (b_viewer, b_nomain), flush=True)
    if not (b_viewer and b_nomain):
        fails.append("B(带图→仅看图窗)")
    print("closing B ->", close_pid(p.pid), flush=True)

    print("REAL_SMOKE_FAILS=%d %s" % (len(fails), fails), flush=True)
    print("W259_REAL_SMOKE %s" % ("PASS" if not fails else "FAIL"), flush=True)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
