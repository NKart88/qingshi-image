# -*- coding: utf-8 -*-
"""W165 透明背景判定探针：
A. 列出我方 pid 全部窗口（hwnd/title/rect）
B. WindowFromPoint 多点采样（谁在屏上）
C. 垫一扇纯白窗在我方窗之下 → BitBlt 我方窗（白垫出现=我方窗真透明；仍见 IM=抓屏层级错）
D. PrintWindow(PW_RENDERFULLCONTENT) 备用抓法
"""
import ctypes
import subprocess
import sys
import time

import win32con
import win32gui

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
EXE_DIR = BASE + r"\dist_qingshi\QingshiImage"
EXE = EXE_DIR + r"\QingshiImage.exe"
PNG = BASE + r"\site_assets\ocr_sample.png"

user32 = ctypes.windll.user32
g32 = ctypes.windll.gdi32


def pid_alive(pid):
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)
    if h:
        code = ctypes.c_ulong(0)
        k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return code.value == 259
    return False


def windows_of(pid, visible_only=False):
    out = []

    def cb(h, _):
        try:
            if win32process.GetWindowThreadProcessId(h)[1] != pid:
                return
            if visible_only and not win32gui.IsWindowVisible(h):
                return
            out.append((h, win32gui.GetWindowText(h), win32gui.GetWindowRect(h)))
        except Exception:
            pass

    import win32process
    win32gui.EnumWindows(cb, None)
    return out


def grab_bitblt(hwnd, path):
    l, t, r, b = win32gui.GetWindowRect(hwnd)
    w, h = r - l, b - t
    if w <= 0 or h <= 0:
        return None
    hdc = user32.GetWindowDC(hwnd)
    mfc = g32.CreateCompatibleDC(hdc)
    bmp = g32.CreateCompatibleBitmap(hdc, w, h)
    g32.SelectObject(mfc, bmp)
    ok = g32.BitBlt(mfc, 0, 0, w, h, hdc, 0, 0, 0x40CC0020)
    import struct
    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_long),
                    ("biHeight", ctypes.c_long), ("biPlanes", ctypes.c_uint16),
                    ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                    ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_long),
                    ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", ctypes.c_uint32),
                    ("biClrImportant", ctypes.c_uint32)]
    bi = BITMAPINFOHEADER()
    bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.biWidth = w
    bi.biHeight = -h
    bi.biPlanes = 1
    bi.biBitCount = 32
    buf = ctypes.create_string_buffer(w * h * 4)
    g32.GetDIBits(mfc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    from PIL import Image
    im = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
    im.save(path)
    g32.DeleteObject(bmp)
    g32.DeleteDC(mfc)
    user32.ReleaseDC(hwnd, hdc)
    return im


def grab_printwindow(hwnd, path):
    l, t, r, b = win32gui.GetWindowRect(hwnd)
    w, h = r - l, b - t
    import struct
    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_long),
                    ("biHeight", ctypes.c_long), ("biPlanes", ctypes.c_uint16),
                    ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                    ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_long),
                    ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", ctypes.c_uint32),
                    ("biClrImportant", ctypes.c_uint32)]
    bi = BITMAPINFOHEADER()
    bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.biWidth = w
    bi.biHeight = -h
    bi.biPlanes = 1
    bi.biBitCount = 32
    buf = ctypes.create_string_buffer(w * h * 4)
    hdc = g32.CreateCompatibleDC(0)
    bmp = g32.CreateCompatibleBitmap(user32.GetDC(0), w, h)
    g32.SelectObject(hdc, bmp)
    PW_RENDERFULLCONTENT = 2
    user32.PrintWindow(hwnd, hdc, PW_RENDERFULLCONTENT)
    g32.GetDIBits(hdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    from PIL import Image, ImageStat
    im = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
    im.save(path)
    g32.DeleteObject(bmp)
    g32.DeleteDC(hdc)
    return im


def stddev(im):
    from PIL import ImageStat
    W, H = im.size
    c = im.crop((W // 4, H // 4, 3 * W // 4, 3 * H // 4)).convert("RGB")
    return sum(ImageStat.Stat(c).stddev) / 3.0


def white_backing(hwnd, rect):
    """在 rect 处创建一扇白色 Static 窗，置于 hwnd 之下。"""
    l, t, r, b = rect
    w, h = r - l, b - t
    white = g32.CreateSolidBrush(0xFFFFFF)
    wc = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_int,
                            ctypes.c_int)(lambda h_, m, wp, lp: user32.DefWindowProcW(h_, m, wp, lp))
    # 简化：用 SystemClass "Static"（系统类自带白背景笔）
    hback = user32.CreateWindowExW(0, "Static", "backing",
                                   win32con.WS_POPUP, l, t, w, h, 0, 0, 0, 0)
    # 置于 hwnd 之下：先放 bottom，再把 hwnd 提回 topmost
    user32.SetWindowPos(hback, win32con.HWND_BOTTOM, 0, 0, 0, 0,
                        0x0001 | 0x0002 | 0x0010)  # NOMOVE NOSIZE NOACTIVATE
    user32.ShowWindow(hback, 5)  # SW_SHOW
    user32.SetWindowPos(hwnd, win32con.HWND_TOPMOST, l, t, w, h,
                        0x0001 | 0x0040)  # NOMOVE NOACTIVATE
    time.sleep(0.6)
    return hback


def main():
    # 1) 起带图实例
    p = subprocess.Popen([EXE, PNG], cwd=EXE_DIR)
    wins = []
    deadline = time.time() + 60
    while time.time() < deadline:
        if not pid_alive(p.pid):
            print("EXE early exit")
            return 2
        wins = windows_of(p.pid)
        if wins:
            break
        time.sleep(1)
    time.sleep(5)
    wins = windows_of(p.pid)
    print("[1] pid=%d 窗口列表:" % p.pid)
    for h, t, rc in wins:
        print("    hwnd=%d vis=%s title=%r rect=%s" % (
            h, bool(win32gui.IsWindowVisible(h)), t, rc))

    # 2) 屏幕点采样
    print("[2] WindowFromPoint 采样:")
    for pt in [(50, 50), (340, 125), (640, 400), (1200, 800), (160, 500)]:
        try:
            hw = user32.WindowFromPoint((pt[1] << 16) | pt[0])
            root = user32.GetAncestor(hw, 2)  # GA_ROOT
            pid = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(root, ctypes.byref(pid))
            print("    %s -> hwnd=%d pid=%d title=%r" % (
                pt, root, pid.value, win32gui.GetWindowText(root)))
        except Exception as e:
            print("    %s -> err %s" % (pt, e))

    # 3) 选主窗：title 含「轻识」的 rect 最大者
    cand = [x for x in wins if "轻识" in x[1]] or wins
    cand.sort(key=lambda x: (x[2][2] - x[2][0]) * (x[2][3] - x[2][1]), reverse=True)
    hwnd = cand[0][0]
    print("[3] 主窗 hwnd=%d rect=%s" % (hwnd, win32gui.GetWindowRect(hwnd)))

    # C) 白垫后 BitBlt
    im1 = grab_bitblt(hwnd, BASE + r"\site_assets\_probe_whiteback.png")
    print("[4] 白垫前 BitBlt std=%.2f" % stddev(im1))
    hback = white_backing(hwnd, win32gui.GetWindowRect(hwnd))
    im2 = grab_bitblt(hwnd, BASE + r"\site_assets\_probe_whiteback2.png")
    print("[5] 白垫后 BitBlt std=%.2f -> _probe_whiteback2.png" % stddev(im2))
    user32.DestroyWindow(hback)

    # D) PrintWindow
    try:
        im3 = grab_printwindow(hwnd, BASE + r"\site_assets\_probe_printwindow.png")
        print("[6] PrintWindow std=%.2f -> _probe_printwindow.png" % stddev(im3))
    except Exception as e:
        print("[6] PrintWindow err:", e)

    # 收尾
    p.terminate()
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
