# -*- coding: utf-8 -*-
"""W121 打包 exe 冒烟 A/B：
A) 无参数启动 → 只出「看图 / 编辑」，不出批量主窗；
B) 带文件参数启动 → 只出「看图 / 编辑」，并抓窗口位图证明图片真画出来
   （中心区域像素方差 > 阈值；纯空态背景是均匀色）。
清理只针对 dist 目录下的实例，绝不碰用户安装目录进程。"""
import ctypes
import subprocess
import sys
import time

import win32con
import win32gui
import win32process

EXE_DIR = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\dist\NkartImageEditor"
EXE = EXE_DIR + r"\NkartImageEditor.exe"
PNG = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\_test_gui\w121_shot_a.png"
VIEWER_TITLE = "看图 / 编辑"
MAIN_TITLE = "Nkart 图片批量处理器"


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
    """只列可执行文件路径在 dist 目录下的实例（用户安装目录的不碰）。"""
    out = []
    snap = k32 = ctypes.windll.kernel32
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)
    if snap == -1:
        return out

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", ctypes.c_ulong), ("cntUsage", ctypes.c_ulong),
                    ("th32ProcessID", ctypes.c_ulong), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", ctypes.c_ulong), ("cntThreads", ctypes.c_ulong),
                    ("th32ParentProcessID", ctypes.c_ulong), ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", ctypes.c_ulong), ("szExeFile", ctypes.c_char * 260)]

    pe = PE()
    pe.dwSize = ctypes.sizeof(PE)
    if k32.Process32First(snap, ctypes.byref(pe)):
        while True:
            if pe.szExeFile.lower() == b"nkartimageeditor.exe":
                pid = pe.th32ProcessID
                path = exe_path_of(pid)
                if path.lower().startswith(EXE_DIR.lower()):
                    out.append(pid)
            if not k32.Process32Next(snap, ctypes.byref(pe)):
                break
    k32.CloseHandle(snap)
    return out


def grab_window(hwnd, path):
    """屏幕 BitBlt 抓窗口位图存 PNG，返回 (w, h)。
    Qt 加速渲染下 PrintWindow 全黑，改抓屏幕合成像素（窗口置前后取屏）。"""
    from PIL import Image
    import win32ui

    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    w, h = right - left, bottom - top
    if w <= 0 or h <= 0:
        return 0, 0
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass
    time.sleep(0.8)
    hdc = win32gui.GetDC(0)
    mfc = win32ui.CreateDCFromHandle(hdc)
    save = mfc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(mfc, w, h)
    save.SelectObject(bmp)
    ctypes.windll.gdi32.BitBlt(save.GetSafeHdc(), 0, 0, w, h, hdc,
                               left, top, win32con.SRCCOPY)
    bits = bmp.GetBitmapBits(True)
    im = Image.frombuffer("RGB", (w, h), bits, "raw", "BGRX", 0, 1)
    im.save(path)
    win32gui.DeleteObject(bmp.GetHandle())
    save.DeleteDC()
    mfc.DeleteDC()
    win32gui.ReleaseDC(0, hdc)
    return w, h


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
    for pid in dist_instances():
        print("cleanup dist instance", pid, "->", close_pid(pid), flush=True)

    # ---- A 无参数 ----
    p, wins, note = launch([])
    titles = [t for _, t in wins]
    print("A windows:", wins, "in", note, flush=True)
    a_viewer = any(VIEWER_TITLE in t for t in titles)
    # 看图窗标题是「看图 / 编辑 - Nkart 图片批量处理器」带应用名后缀，
    # 批量主窗判定用前缀，避免把后缀当成主窗
    a_nomain = not any(t.startswith(MAIN_TITLE) for t in titles)
    print("A viewer=%s no_main=%s" % (a_viewer, a_nomain), flush=True)
    if not (a_viewer and a_nomain):
        fails.append("A(无参→仅看图窗)")
    print("closing A ->", close_pid(p.pid), flush=True)

    # ---- B 带文件参数 ----
    p, wins, note = launch([PNG])
    titles = [t for _, t in wins]
    print("B windows:", wins, "in", note, flush=True)
    b_viewer = any(VIEWER_TITLE in t for t in titles)
    b_nomain = not any(t.startswith(MAIN_TITLE) for t in titles)
    print("B viewer=%s no_main=%s" % (b_viewer, b_nomain), flush=True)
    if not (b_viewer and b_nomain):
        fails.append("B(带图→仅看图窗)")

    shot = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\review\w121_smoke_viewer.png"
    if b_viewer:
        vh = [h for h, t in wins if VIEWER_TITLE in t][0]
        w, h = grab_window(vh, shot)
        print("B shot:", shot, (w, h), flush=True)
        if w > 0:
            from PIL import Image, ImageStat
            im = Image.open(shot).convert("RGB")
            W, H = im.size
            crop = im.crop((W // 4, H // 4, 3 * W // 4, 3 * H // 4))
            std = sum(ImageStat.Stat(crop).stddev) / 3.0
            print("B center_stddev=%.2f" % std, flush=True)
            if std < 8.0:
                fails.append("B(画布无内容/全黑)")
        else:
            fails.append("B(窗口位图抓取失败)")
    print("closing B ->", close_pid(p.pid), flush=True)

    print("SMOKE_FAILS=%d %s" % (len(fails), fails), flush=True)
    print("W121_SMOKE_AB %s" % ("PASS" if not fails else "FAIL"), flush=True)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
