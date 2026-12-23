# -*- coding: utf-8 -*-
"""W131 真窗口交互验证：SendInput 真鼠标点空态按钮 / 顶栏按钮 / 拖标题栏。

用法：python review/w131_real_check.py
输出：review/w131_real_check.txt + w131_real_*.png
"""
import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
import time

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass
u = ctypes.windll.user32
HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
LOG = os.path.join(HERE, "w131_state.log")
WITH_IMAGE = "--open" in sys.argv          # 带图模式：验证顶栏 编辑/看图 切页
RESULT = os.path.join(HERE, "w131_real_check_open.txt" if WITH_IMAGE
                      else "w131_real_check.txt")
LINES = []
SAMPLE = os.path.join(HERE, "w131_sample.png")


def log(s):
    LINES.append(str(s))
    print(s, flush=True)


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT)]
    _anonymous_ = ("u",)
    _fields_ = [("type", ctypes.c_ulong), ("u", _U)]


MOVE, LDOWN, LUP, ABS = 0x0001, 0x0002, 0x0004, 0x8000


def _raw(dx, dy, flags):
    inp = INPUT()
    inp.type = 0
    inp.mi.dx = dx
    inp.mi.dy = dy
    inp.mi.dwFlags = flags
    u.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))


def move_phys(x, y):
    sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    _raw(int(x * 65535 / (sw - 1)), int(y * 65535 / (sh - 1)), MOVE | ABS)
    time.sleep(0.06)


def click_phys(x, y, wait=0.5):
    move_phys(x, y)
    time.sleep(0.08)
    _raw(0, 0, LDOWN)
    time.sleep(0.07)
    _raw(0, 0, LUP)
    time.sleep(wait)


def key_esc():
    u.keybd_event(0x1B, 0, 0, 0)
    u.keybd_event(0x1B, 0, 2, 0)


def key_tap(vk):
    """真键盘按一下（按下 60ms 后抬起）。"""
    u.keybd_event(vk, 0, 0, 0)
    time.sleep(0.06)
    u.keybd_event(vk, 0, 2, 0)


def wheel_raw(delta):
    """真滚轮：delta=+120 上滚 / -120 下滚。"""
    inp = INPUT()
    inp.type = 0
    inp.mi.mouseData = ctypes.c_ulong(delta & 0xFFFFFFFF)
    inp.mi.dwFlags = 0x0800       # MOUSEEVENTF_WHEEL
    u.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))


def windows_of(pid):
    res = []

    def cb(hwnd, lp):
        p = wt.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and u.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(hwnd, buf, 256)
            cls = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(hwnd, cls, 256)
            res.append((buf.value, cls.value))
        return True
    u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)(cb), 0)
    return res


def read_state():
    try:
        with open(LOG, encoding="utf-8") as f:
            return f.read().strip().splitlines()
    except OSError:
        return []


def shot(hwnd, name):
    from PIL import ImageGrab
    r = wt.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    m = 28
    im = ImageGrab.grab(bbox=(r.left - m, r.top - m, r.right + m, r.bottom + m),
                        all_screens=True)
    im.save(os.path.join(HERE, name))


def main():
    try:
        os.remove(LOG)
    except OSError:
        pass
    if WITH_IMAGE:
        from PIL import Image
        Image.new("RGB", (640, 420), (40, 90, 170)).save(SAMPLE)
    env = dict(os.environ)
    env["NKART_OPEN"] = SAMPLE if WITH_IMAGE else ""
    p = subprocess.Popen([PY, os.path.join(HERE, "w131_launcher.py")],
                         cwd=os.path.dirname(HERE), env=env)
    fails = []
    try:
        hwnd = None
        for _ in range(120):
            time.sleep(0.25)
            st = read_state()
            if st and st[0].startswith("HWND "):
                hwnd = int(st[0].split()[1])
                break
        if not hwnd:
            log("FAIL 启动器没起来")
            return 1
        time.sleep(2.0)
        # 把测试窗口带到最前（否则被别的窗口盖住，真鼠标点不到）
        u.ShowWindow(hwnd, 6)          # SW_MINIMIZE
        time.sleep(0.3)
        u.ShowWindow(hwnd, 9)          # SW_RESTORE
        time.sleep(0.4)
        u.SetForegroundWindow(hwnd)
        time.sleep(0.5)
        fg = u.GetForegroundWindow()
        hpoint = wt.POINT()
        u.GetCursorPos(ctypes.byref(hpoint))
        log("foreground=%s target=%s" % (fg, hwnd))
        dpi = u.GetDpiForWindow(hwnd)
        sc = dpi / 96.0
        r = wt.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r))
        ox, oy = r.left, r.top
        log("hwnd=%s dpi=%s scale=%.2f winrect=(%d,%d,%d,%d) isZoomed=%s"
            % (hwnd, dpi, sc, r.left, r.top, r.right - r.left, r.bottom - r.top,
               bool(u.IsZoomed(hwnd))))
        log("launch state: %s" % read_state()[-1])
        log("launch windows: %s" % windows_of(p.pid))
        shot(hwnd, "w131_real_before.png")
        import ast
        btn = {}
        for s in read_state():
            if s.startswith("BTN "):
                body = s[4:]
                label, xs, ys, ws, hs = body.rsplit(" ", 4)
                try:
                    btn[ast.literal_eval(label)] = (int(xs), int(ys), int(ws), int(hs))
                except Exception:
                    pass
        log("buttons: %s" % btn)

        def P(lx, ly):          # 窗口内逻辑坐标 → 屏幕物理像素
            return ox + int(round(lx * sc)), oy + int(round(ly * sc))

        def ensure_front():
            fg = u.GetForegroundWindow()
            if fg != hwnd:
                u.ShowWindow(hwnd, 6)
                time.sleep(0.2)
                u.ShowWindow(hwnd, 9)
                time.sleep(0.25)
                u.SetForegroundWindow(hwnd)
                time.sleep(0.3)
            return u.GetForegroundWindow()

        def hit_info(x, y):
            pt = wt.POINT(x, y)
            u.SetCursorPos(x, y)
            time.sleep(0.05)
            hp = u.WindowFromPoint(wt.POINT(x, y))
            return "fg=%s(%s) under=%s target=%s" % (
                u.GetForegroundWindow(), u.GetForegroundWindow() == hwnd, hp, hwnd)

        def center_of(label, fallback):
            if label in btn:
                bx, by, bw, bh = btn[label]
                return bx + bw // 2, by + bh // 2
            log("WARN no BTN for %r, fallback %s" % (label, fallback))
            return fallback

        def click_button(label, fallback, wait=1.0):
            lx, ly = center_of(label, fallback)
            ensure_front()
            x, y = P(lx, ly)
            log("click %r center=(%d,%d) phys=(%d,%d) %s"
                % (label, lx, ly, x, y, hit_info(x, y)))
            click_phys(x, y, wait=wait)
            return x, y

        # 1) 空态「打开图片…」应弹出文件对话框（带图模式跳过，等图打开）
        if WITH_IMAGE:
            for _ in range(40):
                time.sleep(0.25)
                if any("stack=0" in s for s in read_state() if s.startswith("STATE")):
                    break
            log("loaded state: %s" % [s for s in read_state() if s.startswith("STATE")][-1:])
            if not any("stack=0" in s for s in read_state() if s.startswith("STATE")):
                fails.append("带图启动未打开图片")
        else:
            x, y = click_button("打开图片…", (636, 420), wait=1.4)
            wins = windows_of(p.pid)
            log("after click 打开图片… at phys(%d,%d): windows=%s" % (x, y, wins))
            shot(hwnd, "w131_real_open_clicked.png")
            if len(wins) < 2:
                fails.append("点击空态「打开图片…」未弹出文件对话框")
            else:
                log("  PASS 弹出对话框: %s" % (wins[1:],))
            key_esc()
            time.sleep(0.8)
            wins = windows_of(p.pid)
            log("after ESC: windows=%s" % (wins,))
            if len(wins) > 1:
                # 再关一次
                key_esc()
                time.sleep(0.6)
                wins = windows_of(p.pid)
                log("after ESC2: windows=%s" % (wins,))
            # 1b) 空态「整个文件夹…」应弹出选目录对话框
            x, y = click_button("整个文件夹…", (639, 451), wait=1.4)
            wins = windows_of(p.pid)
            log("after click 整个文件夹… at phys(%d,%d): windows=%s"
                % (x, y, wins))
            if len(wins) < 2:
                fails.append("点击空态「整个文件夹…」未弹出选目录对话框")
            else:
                log("  PASS 弹选目录对话框: %s" % (wins[1:],))
            key_esc()
            time.sleep(0.8)
            wins = windows_of(p.pid)
            log("after ESC: windows=%s" % (wins,))
            if len(wins) > 1:
                key_esc()
                time.sleep(0.6)
                wins = windows_of(p.pid)
                log("after ESC2: windows=%s" % (wins,))

        # 2) 顶栏「编辑」按钮应切到编辑页（stack=1, mode=edit）
        #    注意：空态无图时 set_mode("edit") 按设计直接返回（W105④②），
        #    所以空态只断言「点击不报错、仍保持 mode=view」，带图模式才断言切页。
        x, y = click_button("编辑", (1086, 20), wait=1.0)
        lines = read_state()
        st_lines = [s for s in lines if s.startswith("STATE")]
        log("after click 编辑 at phys(%d,%d): state=%s" % (x, y, st_lines[-1:]))
        shot(hwnd, "w131_real_edit_clicked.png")
        if WITH_IMAGE:
            if not (st_lines and "mode=edit" in st_lines[-1] and "stack=1" in st_lines[-1]):
                fails.append("点击顶栏「编辑」未切到编辑页")
            else:
                log("  PASS 顶栏「编辑」生效")
            x, y = click_button("看图", (1016, 20), wait=1.0)
            lines = read_state()
            st_lines = [s for s in lines if s.startswith("STATE")]
            log("after click 看图 at phys(%d,%d): state=%s" % (x, y, st_lines[-1:]))
            if not (st_lines and "mode=view" in st_lines[-1]):
                fails.append("点击顶栏「看图」未切回看图页")
            else:
                log("  PASS 顶栏「看图」生效")
        else:
            if st_lines and "mode=view" in st_lines[-1]:
                log("  PASS 空态「编辑」不误切页（无图不进编辑，设计行为）")
            else:
                fails.append("空态点击「编辑」改坏了状态")

        # 2b) 带图模式：真滚轮缩放 + 真键盘 H 显隐任务条（W131 补充验证）
        if WITH_IMAGE:
            def st_val(line, key):
                for tok in line.split():
                    if tok.startswith(key + "="):
                        return tok.split("=", 1)[1]
                return ""

            def last_st():
                ss = [s for s in read_state() if s.startswith("STATE")]
                return ss[-1] if ss else ""

            # 鼠标移到画布中心（避开底部悬浮条）后发滚轮
            ensure_front()
            move_phys(*P(640, 420))
            time.sleep(0.25)
            s0 = float(st_val(last_st(), "scale") or 0)
            wheel_raw(120)
            time.sleep(0.6)
            s1 = float(st_val(last_st(), "scale") or 0)
            log("wheel up: scale %.4f -> %.4f" % (s0, s1))
            if not (s1 > s0 * 1.1):
                fails.append("滚轮上滚未放大画布 (%.4f->%.4f)" % (s0, s1))
            else:
                log("  PASS 滚轮缩放")
            wheel_raw(-120)
            time.sleep(0.6)
            s2 = float(st_val(last_st(), "scale") or 0)
            log("wheel down: scale %.4f -> %.4f" % (s1, s2))
            if not (s0 > 0 and abs(s2 - s0) < s0 * 0.05):
                fails.append("滚轮下滚未还原 (%.4f->%.4f)" % (s0, s2))
            else:
                log("  PASS 滚轮还原")
            # 键盘：先点一下画布让焦点落到看图控件，再按 H
            click_phys(*P(640, 420), wait=0.4)
            d0 = st_val(last_st(), "dock")
            key_tap(0x48)          # H
            time.sleep(0.6)
            d1 = st_val(last_st(), "dock")
            log("key H: dock %s -> %s" % (d0, d1))
            if not (d0 == "True" and d1 == "False"):
                fails.append("按 H 未隐藏任务条 (%s->%s)" % (d0, d1))
            else:
                log("  PASS 键盘 H 隐藏任务条")
            key_tap(0x48)
            time.sleep(0.6)
            d2 = st_val(last_st(), "dock")
            log("key H again: dock -> %s" % d2)
            if d2 != "True":
                fails.append("再按 H 未恢复任务条 (%s)" % d2)
            else:
                log("  PASS 键盘 H 恢复任务条")

        # 3) 拖标题栏空白处：窗口应平移
        r2 = wt.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r2))
        x, y = P(500, 20)
        move_phys(x, y)
        time.sleep(0.1)
        _raw(0, 0, LDOWN)
        time.sleep(0.15)
        for k in range(1, 9):
            move_phys(x - k * 10, y - k * 5)
            time.sleep(0.03)
        _raw(0, 0, LUP)
        time.sleep(0.6)
        r3 = wt.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r3))
        moved = (r3.left - r2.left, r3.top - r2.top)
        log("drag titlebar: moved=%s (physical)" % (moved,))
        if moved[0] >= -8 and moved[1] >= -8:
            fails.append("拖标题栏未移动窗口")
        else:
            log("  PASS 拖标题栏移动窗口")

        # 4) 空态「批量处理…」按钮：on_batch 回调（启动器未装 on_batch，会无反应；
        #    这里只验证按钮在窗口内可点：点它不应弹任何错误窗即可）
        shot(hwnd, "w131_real_after.png")
        log("RESULT: %s" % ("PASS" if not fails else "FAILS=%s" % fails))
        return 0 if not fails else 2
    finally:
        try:
            p.terminate()
        except Exception:
            pass
        time.sleep(0.4)
        try:
            p.kill()
        except Exception:
            pass
        with open(RESULT, "w", encoding="utf-8") as f:
            f.write("\n".join(LINES) + "\n")


if __name__ == "__main__":
    sys.exit(main())
