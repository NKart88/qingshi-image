# -*- coding: utf-8 -*-
"""W165 探针2：屏幕 DC 抓取 vs 窗 DC 抓取（人眼所见 vs 窗口缓冲）。"""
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


def windows_of(pid):
    import win32process
    out = []

    def cb(h, _):
        try:
            if win32process.GetWindowThreadProcessId(h)[1] == pid and \
                    win32gui.IsWindowVisible(h):
                out.append((h, win32gui.GetWindowText(h), win32gui.GetWindowRect(h)))
        except Exception:
            pass

    win32gui.EnumWindows(cb, None)
    return out


class BMIH(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_long),
                ("biHeight", ctypes.c_long), ("biPlanes", ctypes.c_uint16),
                ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", ctypes.c_uint32),
                ("biClrImportant", ctypes.c_uint32)]


def _dib_to_png(hdc, w, h, path):
    bi = BMIH()
    bi.biSize = ctypes.sizeof(BMIH)
    bi.biWidth = w
    bi.biHeight = -h
    bi.biPlanes = 1
    bi.biBitCount = 32
    buf = ctypes.create_string_buffer(w * h * 4)
    g32.GetDIBits(hdc, 0, 0, h, buf, ctypes.byref(bi), 0)
    from PIL import Image, ImageStat
    im = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
    im.save(path)
    W, H = im.size
    c = im.crop((W // 4, H // 4, 3 * W // 4, 3 * H // 4)).convert("RGB")
    return sum(ImageStat.Stat(c).stddev) / 3.0


def grab_screen(rect, path):
    l, t, r, b = rect
    w, h = r - l, b - t
    hdc = user32.GetDC(0)
    mfc = g32.CreateCompatibleDC(hdc)
    bmp = g32.CreateCompatibleBitmap(hdc, w, h)
    g32.SelectObject(mfc, bmp)
    g32.BitBlt(mfc, 0, 0, w, h, hdc, l, t, 0x40CC0020)
    s = _dib_to_png(mfc, w, h, path)
    g32.DeleteObject(bmp)
    g32.DeleteDC(mfc)
    user32.ReleaseDC(0, hdc)
    return s


def grab_win(hwnd, path):
    l, t, r, b = win32gui.GetWindowRect(hwnd)
    w, h = r - l, b - t
    hdc = user32.GetWindowDC(hwnd)
    mfc = g32.CreateCompatibleDC(hdc)
    bmp = g32.CreateCompatibleBitmap(hdc, w, h)
    g32.SelectObject(mfc, bmp)
    g32.BitBlt(mfc, 0, 0, w, h, hdc, 0, 0, 0x40CC0020)
    s = _dib_to_png(mfc, w, h, path)
    g32.DeleteObject(bmp)
    g32.DeleteDC(mfc)
    user32.ReleaseDC(hwnd, hdc)
    return s


def main():
    p = subprocess.Popen([EXE, PNG], cwd=EXE_DIR)
    deadline = time.time() + 60
    wins = []
    while time.time() < deadline:
        if not pid_alive(p.pid):
            print("early exit")
            return 2
        wins = windows_of(p.pid)
        if wins:
            break
        time.sleep(1)
    time.sleep(5)
    wins = windows_of(p.pid)
    cand = [x for x in wins if "轻识" in x[1]] or wins
    hwnd = cand[0][0]
    rect = win32gui.GetWindowRect(hwnd)
    print("hwnd=%d rect=%s title=%r" % (hwnd, rect, cand[0][1]))
    s1 = grab_screen(rect, BASE + r"\site_assets\_probe_screen.png")
    print("[screen] std=%.2f -> _probe_screen.png" % s1)
    s2 = grab_win(hwnd, BASE + r"\site_assets\_probe_windc.png")
    print("[windc]  std=%.2f -> _probe_windc.png" % s2)
    p.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
