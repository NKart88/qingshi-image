# -*- coding: utf-8 -*-
"""W134 ③：看图窗自绘标题栏的 Win32 窗口框架（DWM 扩展帧 + WM_NCHITTEST）。

纯 ctypes，无新依赖；非 Windows 平台全部是 no-op。
窗口仍是标准 ``WS_THICKFRAME`` 窗口：去掉 ``WS_CAPTION`` 后由本模块的
``WM_NCCALCSIZE``（返回 0，客户区铺满整窗）与 ``WM_NCHITTEST``（标题区
HTCAPTION / 按钮区 HTCLIENT / 四边四角 HT*）交给系统托管拖拽、双击最大化、
吸附、Alt+F4 与缩放。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import sys

IS_WIN = sys.platform == "win32"

WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084

GWL_STYLE = -16
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_SYSMENU = 0x00080000

SWP_FRAMECHANGED = 0x0020
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010

HTCLIENT = 1
HTCAPTION = 2
HTLEFT = 10
HTRIGHT = 11
HTTOP = 12
HTTOPLEFT = 13
HTTOPRIGHT = 14
HTBOTTOM = 15
HTBOTTOMLEFT = 16
HTBOTTOMRIGHT = 17

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_CAPTION_COLOR = 35
MONITOR_DEFAULTTONEAREST = 2


class MARGINS(ctypes.Structure):
    _fields_ = [("cxLeftWidth", ctypes.c_int),
                ("cxRightWidth", ctypes.c_int),
                ("cyTopHeight", ctypes.c_int),
                ("cyBottomHeight", ctypes.c_int)]


def _user32():
    return ctypes.windll.user32


def _dwmapi():
    return ctypes.windll.dwmapi


def _colorref(hex_color: str) -> int:
    """'#rrggbb' → COLORREF (0x00BBGGRR)。"""
    s = str(hex_color or "").strip().lstrip("#")
    if len(s) != 6:
        return 0x00221A16
    try:
        r, g, b = int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except ValueError:
        return 0x00221A16
    return (b << 16) | (g << 8) | r


def enable(hwnd: int, bg_hex: str = "#161a22", dark: bool = True) -> bool:
    """去掉系统标题栏、保留缩放边框、DWM 配色；返回是否成功。"""
    if not IS_WIN or not hwnd:
        return False
    try:
        u = _user32()
        style = u.GetWindowLongPtrW(int(hwnd), GWL_STYLE)
        style = (int(style) & ~WS_CAPTION) | WS_THICKFRAME | WS_MINIMIZEBOX \
            | WS_MAXIMIZEBOX | WS_SYSMENU
        u.SetWindowLongPtrW(int(hwnd), GWL_STYLE, ctypes.c_void_p(style))
        set_colors(hwnd, bg_hex, dark)
        m = MARGINS(0, 0, 0, 0)
        try:
            _dwmapi().DwmExtendFrameIntoClientArea(int(hwnd), ctypes.byref(m))
        except Exception:                       # noqa: BLE001
            pass
        u.SetWindowPos(int(hwnd), 0, 0, 0, 0, 0,
                       SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE
                       | SWP_NOZORDER | SWP_NOACTIVATE)
        return True
    except Exception:                           # noqa: BLE001
        return False


def set_colors(hwnd: int, bg_hex: str, dark: bool) -> None:
    """DWM 标题栏配色（深/浅跟随），失败静默。"""
    if not IS_WIN or not hwnd:
        return
    try:
        d = _dwmapi()
        v = ctypes.c_int(1 if dark else 0)
        d.DwmSetWindowAttribute(int(hwnd), DWMWA_USE_IMMERSIVE_DARK_MODE,
                                ctypes.byref(v), ctypes.sizeof(v))
        c = ctypes.c_int(_colorref(bg_hex))
        d.DwmSetWindowAttribute(int(hwnd), DWMWA_CAPTION_COLOR,
                                ctypes.byref(c), ctypes.sizeof(c))
    except Exception:                           # noqa: BLE001
        pass


def restore(hwnd: int) -> None:
    """恢复系统标题栏（降级回退用）。"""
    if not IS_WIN or not hwnd:
        return
    try:
        u = _user32()
        style = u.GetWindowLongPtrW(int(hwnd), GWL_STYLE)
        u.SetWindowLongPtrW(int(hwnd), GWL_STYLE,
                            ctypes.c_void_p(int(style) | WS_CAPTION))
        u.SetWindowPos(int(hwnd), 0, 0, 0, 0, 0,
                       SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE
                       | SWP_NOZORDER | SWP_NOACTIVATE)
    except Exception:                           # noqa: BLE001
        pass


def hit_test_rect(x: int, y: int, w: int, h: int, maximized: bool,
                  passthrough, border: int = 6) -> int:
    """纯函数：窗口内坐标 → HT* 值。

    ``passthrough`` 是按钮矩形列表 ``[(x, y, w, h), ...]``（窗口内坐标），
    落在里面的点返回 HTCLIENT（普通 Qt 点击）。标题栏高度固定 40。
    """
    x, y, w, h = int(x), int(y), int(w), int(h)
    if not maximized and border > 0:
        left = x < border
        right = x >= w - border
        top = y < border
        bottom = y >= h - border
        if top and left:
            return HTTOPLEFT
        if top and right:
            return HTTOPRIGHT
        if bottom and left:
            return HTBOTTOMLEFT
        if bottom and right:
            return HTBOTTOMRIGHT
        if left:
            return HTLEFT
        if right:
            return HTRIGHT
        if top:
            return HTTOP
        if bottom:
            return HTBOTTOM
    for rx, ry, rw, rh in passthrough:
        if rx <= x < rx + rw and ry <= y < ry + rh:
            return HTCLIENT
    if 0 <= y < 40 and 0 <= x < w:
        return HTCAPTION
    return HTCLIENT


def nccalc_maximized(hwnd: int, lparam: int) -> bool:
    """WM_NCCALCSIZE 处理：非最大化直接接受（返回 0）；最大化缩回工作区
    避免四边被裁。成功处理返回 True。"""
    if not IS_WIN:
        return False
    try:
        u = _user32()
        if not u.IsZoomed(int(hwnd)):
            return True                         # 客户区 = 窗口矩形
        class _MI(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint32),
                        ("rcMonitor", ctypes.wintypes.RECT),
                        ("rcWork", ctypes.wintypes.RECT),
                        ("dwFlags", ctypes.c_uint32)]
        class _P(ctypes.Structure):
            _fields_ = [("rgrc", ctypes.wintypes.RECT * 3),
                        ("lppos", ctypes.c_void_p)]
        mi = _MI()
        mi.cbSize = ctypes.sizeof(_MI)
        mon = u.MonitorFromWindow(int(hwnd), MONITOR_DEFAULTTONEAREST)
        if mon and u.GetMonitorInfoW(mon, ctypes.byref(mi)):
            p = _P.from_address(int(lparam))
            p.rgrc[0] = mi.rcWork
        return True
    except Exception:                           # noqa: BLE001
        return False


def lparam_point(lparam: int):
    """WM_NCHITTEST 的 lParam（屏幕坐标）→ (x, y)，带符号。"""
    x = ctypes.c_short(int(lparam) & 0xFFFF).value
    y = ctypes.c_short((int(lparam) >> 16) & 0xFFFF).value
    return x, y


def screen_to_client(px: int, py: int, origin_x: int, origin_y: int,
                     dpr: float = 1.0):
    """物理屏幕坐标 → 客户区逻辑坐标（纯函数，便于回归测试）。

    WM_NCHITTEST 的 lParam 是**物理**屏幕像素，而 Qt 控件坐标是**逻辑**像素。
    进入 hit_test_rect 前必须先 ``(p - 客户区屏幕原点) / DPR``；否则高 DPI 下
    整窗坐标被放大 DPR 倍：2x 屏点窗内中部会被算成右下缩放边框（HTRIGHT /
    HTBOTTOM），点标题栏按钮被判成 HTCAPTION——按钮、拖拽、缩放全失灵。
    """
    s = float(dpr) or 1.0
    return int(round((px - origin_x) / s)), int(round((py - origin_y) / s))


def client_point(hwnd: int, lparam: int):
    """WM_NCHITTEST 的 lParam → 客户区逻辑像素 (x, y)。

    用 Win32 ``ScreenToClient`` 先得到相对客户区原点的**物理**偏移，再按
    ``GetDpiForWindow / 96`` 换成 Qt 逻辑像素（单/多屏均落在本窗口坐标系内，
    不依赖 Qt 的全局 logical 坐标换算）。
    """
    x, y = lparam_point(lparam)
    pt = ctypes.wintypes.POINT(x, y)
    u = _user32()
    try:
        u.ScreenToClient(int(hwnd), ctypes.byref(pt))
    except Exception:                           # noqa: BLE001
        return x, y
    dpi = 96
    try:
        dpi = int(u.GetDpiForWindow(int(hwnd))) or 96
    except Exception:                           # noqa: BLE001
        pass
    return screen_to_client(pt.x, pt.y, 0, 0, dpi / 96.0)
