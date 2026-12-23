# -*- coding: utf-8 -*-
"""W164 网站素材：新包 dist_qingshi（轻识改名后）真实窗口截图。
产出 site_assets\\：01-批量首屏 / 02-看图页（+ 并入关于页双主题与冒烟看图全窗）。
复用 w134_smoke_cli 的窗口枚举/BitBlt 抓窗/收尾工具。
"""
import os
import sys
import time
import subprocess
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from w134_smoke_cli import windows_of, grab_window, close_pid  # noqa: E402

EXE_DIR = os.path.join(ROOT, "dist_qingshi", "QingshiImage")
EXE = os.path.join(EXE_DIR, "QingshiImage.exe")
IMG = os.path.join(ROOT, "pi_test", "ocr_sample.png")
OUT = os.path.join(ROOT, "site_assets")
os.makedirs(OUT, exist_ok=True)


def wait_win(pid, sec=40):
    t0 = time.time()
    while time.time() - t0 < sec:
        ws = windows_of(pid)
        if ws:
            return ws[0][0]
        time.sleep(0.3)
    return None


def _to_front(hwnd):
    """把窗口拉到前台再抓：BitBlt 抓的是屏幕合成像素，窗口被别的窗盖住
    （如桌面 IM）时会把别人的画面抓进来（W164 首跑 01 即中招）。"""
    import ctypes
    u32 = ctypes.windll.user32
    for _ in range(5):
        u32.SetForegroundWindow(hwnd)
        time.sleep(0.6)
        if u32.GetForegroundWindow() == hwnd:
            return True
    # 兜底：模拟一次 Alt 释放前台锁
    u32.keybd_event(0x12, 0, 0, 0)
    u32.keybd_event(0x12, 0, 2, 0)
    time.sleep(0.3)
    u32.SetForegroundWindow(hwnd)
    time.sleep(0.8)
    return u32.GetForegroundWindow() == hwnd


def _content_ok(path):
    """抓图内容自检：纯色/全黑（抓错或未渲染）判失败。"""
    try:
        from PIL import Image, ImageStat
        im = Image.open(path).convert("L")
        return ImageStat.Stat(im).stddev[0] > 8
    except Exception:
        return False


def _grab_screen00(hwnd, path, w=1280, h=860):
    """W165 修：窗口 DC 的 BitBlt 实测=屏幕左上裁剪（T1 定案），会把桌面 IM
    抓进来。改为：把我方窗移到 (0,0) 置顶铺满 1280x860 → 抓屏幕 DC (0,0) →
    画面=我方窗独占，零渗色。"""
    import ctypes
    u32 = ctypes.windll.user32
    g32 = ctypes.windll.gdi32
    u32.SetWindowPos(hwnd, -1, 0, 0, w, h, 0x0002 | 0x0040)  # TOPMOST|NOACTIVATE
    time.sleep(0.4)
    front = _to_front(hwnd)
    time.sleep(1.0)
    hdc = u32.GetDC(0)
    mfc = g32.CreateCompatibleDC(hdc)
    bmp = g32.CreateCompatibleBitmap(hdc, w, h)
    g32.SelectObject(mfc, bmp)
    g32.BitBlt(mfc, 0, 0, w, h, hdc, 0, 0, 0x40CC0020)

    class BMIH(ctypes.Structure):
        _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_long),
                    ("biHeight", ctypes.c_long), ("biPlanes", ctypes.c_uint16),
                    ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                    ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_long),
                    ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", ctypes.c_uint32),
                    ("biClrImportant", ctypes.c_uint32)]
    bi = BMIH()
    bi.biSize = ctypes.sizeof(BMIH)
    bi.biWidth = w
    bi.biHeight = -h
    bi.biPlanes = 1
    bi.biBitCount = 32
    buf = ctypes.create_string_buffer(w * h * 4)
    g32.GetDIBits(mfc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    from PIL import Image
    Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1).save(path)
    g32.DeleteObject(bmp)
    g32.DeleteDC(mfc)
    u32.ReleaseDC(0, hdc)
    return w, h, front


def run(name, args, settle=4.0):
    p = subprocess.Popen([EXE] + args, cwd=EXE_DIR)
    hwnd = wait_win(p.pid)
    if not hwnd:
        print("[%s] FAIL no window" % name)
        try:
            p.kill()
        except Exception:
            pass
        return False
    title0 = ""
    try:
        import win32gui
        title0 = win32gui.GetWindowText(hwnd)
    except Exception:
        pass
    time.sleep(settle)
    front = _to_front(hwnd)
    path = os.path.join(OUT, name)
    w, h, front = _grab_screen00(hwnd, path)
    title1 = ""
    try:
        import win32gui
        title1 = win32gui.GetWindowText(hwnd)
    except Exception:
        pass
    size = os.path.getsize(path) if os.path.exists(path) else 0
    okc = _content_ok(path)
    print("[%s] pid=%d hwnd=%d title0=%r title1=%r %dx%d front=%s "
          "content_ok=%s -> %s (%d bytes)"
          % (name, p.pid, hwnd, title0, title1, w, h, front, okc, path, size))
    close_pid(p.pid)
    return size > 10000 and okc


ok = []
ok.append(run("01-批量首屏.png", []))          # 无参数 → 第一界面（批量页）
ok.append(run("02-看图页.png", [IMG]))          # 带参 → 看图窗

# 关于页双主题（brand.about_dialog，与包内同源）
# 注：W165 修——原 05（冒烟全窗）含桌面 IM 渗色，撤下不入站。
for src, dst in [
    (os.path.join(ROOT, "review", "w148_about_light.png"),
     os.path.join(OUT, "03-关于页-浅色.png")),
    (os.path.join(ROOT, "review", "w148_about_dark.png"),
     os.path.join(OUT, "04-关于页-深色.png")),
]:
    if os.path.exists(src):
        shutil.copy2(src, dst)
        print("[copy] %s -> %s (%d bytes)"
              % (os.path.basename(src), os.path.basename(dst),
                 os.path.getsize(dst)))
        ok.append(os.path.getsize(dst) > 5000)

print("SITE_SHOTS %s (%d/%d)" % ("PASS" if all(ok) else "FAIL",
                                 sum(1 for x in ok if x), len(ok)))
sys.exit(0 if all(ok) else 1)
