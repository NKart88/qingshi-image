# -*- coding: utf-8 -*-
"""W135 ③：截取安装向导「选择附加任务（按格式勾选）」页。

已实测的前提：
  * 安装器在 CreateDesktopW 隐藏桌面上 loader 阶段即 0xC0000142（最后加载 imm32.dll）；
    在**默认桌面**上能正常启动。
  * 向导窗口属于**子进程**（SetupLdr 以 /SL5= 重新执行同一 exe），必须按映像路径枚举窗口，
    不能只看启动 pid。
  * 我的 shell 无法写入用户安装目录（code 5），即使有人点「安装」也只会失败并回滚。

本脚本策略（最小侵入）：
  1. 默认桌面启动，TEMP/TMP 重定向到本机可写目录，/LOG= 落盘；
  2. 轮询（10ms）**所有**安装器相关进程的窗口，一出现就 ShowWindow(SW_HIDE) + 移到 (-4000,-4000)，
     用户看不到也点不到；
  3. 只对文案含「下一步」/「Next」且**不含**「安装」的按钮发 BM_CLICK；
     若前进按钮变成「安装」（准备安装页）立即停止，绝不点击；
  4. 检测到勾选列表（CheckList/ListBox）+ 「图像」/「关联」文案即判定到达勾选页，停止点击；
  5. 截图瞬间把窗口 SW_SHOWNOACTIVATE（仍在屏幕外）→ PrintWindow(flag 2/0) → 立刻 SW_HIDE；
  6. 收尾只 kill 映像路径为本次 exe / \\temp\\is- / w135_inno_tmp / nkartsetup 的进程，
     绝不碰用户安装目录（appdata\\local\\programs\\nkartimageeditor）。
"""
import ctypes
import os
import subprocess
import sys
import time
import winreg
from ctypes import wintypes

import win32con
import win32gui
import win32process
import win32ui
from PIL import Image

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SWP_NOSIZE = 0x0001
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
BM_CLICK = 0x00F5
SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
USER_APP_DIR = r"appdata\local\programs\nkartimageeditor"
INSTALL_DIR = r"C:\Users\82389\AppData\Local\Programs\NkartImageEditor"

REPO = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
EXE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, r"dist_w124\NkartSetup.exe")
TMPDIR = r"C:\Users\82389\.dsh\bot\workspace\w135_inno_tmp"
OUT_PNG = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
    REPO, r"review\w134\w135_wizard_tasks_page.png")
LOGFILE = os.path.join(TMPDIR, "wizard.log")
OFFSCREEN = (-4000, -4000)
SKIP_CLASSES = ("IME", "MSCTFIME UI", "tooltips_class32")

kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                                wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
user32.PrintWindow.restype = wintypes.BOOL
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.SetWindowPos.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL

# 关键：向导是 DPI-aware 进程，我的 python 默认 DPI-unaware，GetWindowRect 会被虚拟化，
# 导致截图只截到窗口左上角（右边/下边被裁）。这里声明 Per-Monitor V2 感知，拿到真实像素。
try:
    user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
    _ok = user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
    if not _ok:
        user32.SetProcessDPIAware()
except Exception:  # noqa: BLE001
    try:
        user32.SetProcessDPIAware()
    except Exception:  # noqa: BLE001
        pass

LB_SETTOPINDEX = 0x0197


def log(*p):
    print(" ".join(str(x) for x in p), flush=True)


def pid_image_path(pid):
    if not pid:
        return ""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(4096)
        size = wintypes.DWORD(4096)
        ok = kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
        return buf.value if ok else ""
    finally:
        kernel32.CloseHandle(handle)


def is_target(pid, launched):
    path = (pid_image_path(pid) or "").lower()
    if not path or USER_APP_DIR in path:
        return False
    if launched and path == launched.lower():
        return True
    return ("\\temp\\is-" in path) or ("w135_inno_tmp" in path) or ("nkartsetup" in path)


def scan_target_pids(launched):
    out = set()
    for p in win32process.EnumProcesses():
        try:
            if is_target(p, launched):
                out.add(p)
        except Exception:  # noqa: BLE001
            pass
    return out


def looks_like_dialog(cls):
    if cls in SKIP_CLASSES:
        return False
    low = cls.lower()
    return cls == "#32770" or "wizard" in low or "form" in low


def enum_installer_windows(launched, known_pids):
    """返回 [(hwnd, cls, title, pid, vis)]，仅含安装器相关进程的对话框/向导窗口。"""
    out = []

    def cb(hwnd, _):
        try:
            if not win32gui.IsWindow(hwnd):
                return True
            cls = win32gui.GetClassName(hwnd)
            if not looks_like_dialog(cls):
                return True
            _, wpid = win32process.GetWindowThreadProcessId(hwnd)
            if wpid not in known_pids and not is_target(wpid, launched):
                return True
            out.append((hwnd, cls, win32gui.GetWindowText(hwnd), wpid,
                        win32gui.IsWindowVisible(hwnd)))
        except Exception:  # noqa: BLE001
            pass
        return True

    try:
        win32gui.EnumWindows(cb, None)
    except Exception as exc:  # noqa: BLE001
        log("EnumWindows 异常:", exc)
    return out


def children(hwnd):
    out = []

    def cb(child, _):
        try:
            out.append((child, win32gui.GetClassName(child), win32gui.GetWindowText(child)))
        except Exception:  # noqa: BLE001
            pass
        return True

    try:
        win32gui.EnumChildWindows(hwnd, cb, None)
    except Exception as exc:  # noqa: BLE001
        log("EnumChildWindows 异常:", exc)
    return out


def hide_offscreen(hwnd):
    """窗口一出现就隐藏 + 移出屏幕，用户看不到也点不到。"""
    try:
        user32.ShowWindow(hwnd, SW_HIDE)
        l, _t, _r, _b = win32gui.GetWindowRect(hwnd)
        if l > -1000:
            user32.SetWindowPos(hwnd, 0, OFFSCREEN[0], OFFSCREEN[1], 0, 0,
                                SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
        return True
    except Exception as exc:  # noqa: BLE001
        log("hide_offscreen 异常:", exc)
        return False


def capture(hwnd, path, flag):
    l, t, r, b = win32gui.GetWindowRect(hwnd)
    w, h = max(r - l, 1), max(b - t, 1)
    hdc = win32gui.GetWindowDC(hwnd)
    mfc = win32ui.CreateDCFromHandle(hdc)
    save = mfc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(mfc, w, h)
    save.SelectObject(bmp)
    ok = user32.PrintWindow(hwnd, save.GetSafeHdc(), flag)
    info = bmp.GetInfo()
    bits = bmp.GetBitmapBits(True)
    img = Image.frombuffer("RGB", (info["bmWidth"], info["bmHeight"]), bits, "raw",
                           "BGRX", 0, 1)
    win32gui.DeleteObject(bmp.GetHandle())
    save.DeleteDC()
    mfc.DeleteDC()
    win32gui.ReleaseDC(hwnd, hdc)
    img.save(path)
    return ok, img


def variance(img):
    try:
        g = img.convert("L")
        px = list(g.getdata())
        n = len(px) or 1
        mean = sum(px) / n
        return sum((p - mean) ** 2 for p in px) / n
    except Exception:  # noqa: BLE001
        return 0.0


def snapshot(tag):
    nk = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes") as k:
            i = 0
            while True:
                try:
                    name = winreg.EnumKey(k, i)
                except OSError:
                    break
                if "nkart" in name.lower():
                    nk.append(name)
                i += 1
    except OSError as exc:
        nk = ["<读取失败 %s>" % exc]
    temp = os.environ.get("TEMP", "")
    is_dirs = sorted(x for x in (os.listdir(temp) if temp and os.path.isdir(temp) else [])
                     if x.lower().startswith("is-"))
    exe = os.path.join(INSTALL_DIR, "NkartImageEditor.exe")
    info = "不存在"
    if os.path.exists(exe):
        st = os.stat(exe)
        info = "bytes=%d mtime=%s" % (st.st_size, time.strftime("%Y-%m-%d %H:%M:%S",
                                                               time.localtime(st.st_mtime)))
    log("[%s] Classes Nkart 键=%d %s | is-*=%d | 安装目录 exe: %s" %
        (tag, len(nk), nk[:6], len(is_dirs), info))
    return {"nk": len(nk), "is": len(is_dirs), "exe": info}


def main():
    exe = os.path.abspath(EXE)
    log("目标:", exe, "size=", os.path.getsize(exe))
    log("截图输出:", OUT_PNG)
    os.makedirs(TMPDIR, exist_ok=True)
    os.makedirs(os.path.dirname(OUT_PNG), exist_ok=True)
    before = snapshot("启动前")

    env = dict(os.environ)
    env["TEMP"] = TMPDIR
    env["TMP"] = TMPDIR
    if os.path.exists(LOGFILE):
        os.remove(LOGFILE)

    si = win32process.STARTUPINFO()
    si.dwFlags = win32con.STARTF_USESHOWWINDOW
    si.wShowWindow = win32con.SW_HIDE
    cmdline = '"%s" /LOG="%s"' % (exe, LOGFILE)
    hp, ht, pid, tid = win32process.CreateProcess(
        exe, cmdline, None, None, False, 0, env, os.path.dirname(exe), si)
    log("启动 pid=%s（TEMP/TMP→%s）" % (pid, TMPDIR))

    known = {pid}
    last_scan = 0.0
    wizard = None
    error_box = None
    tasks_page = False
    ready_page = False
    clicks = 0
    stalls = 0
    last_sig = None
    t0 = time.time()
    while time.time() - t0 < 60:
        now = time.time()
        if now - last_scan > 0.3:
            known |= scan_target_pids(exe)
            last_scan = now
        wins = enum_installer_windows(exe, known)
        for hwnd, cls, title, wpid, vis in wins:
            hide_offscreen(hwnd)  # 第一时间隐藏，用户看不到
            if cls == "#32770":
                texts = [t for _h, _c, t in children(hwnd) if t.strip()]
                joined = " ".join(texts)
                if ("拒绝访问" in joined or "unable" in joined.lower()
                        or "错误" in joined or "Error" in title or "error" in title.lower()):
                    error_box = (hwnd, cls, title, texts[:10])
                    log("!! 错误对话框 hwnd=%s pid=%s title=%r 内容=%s"
                        % (hwnd, wpid, title, texts[:10]))
            elif "wizard" in cls.lower() or "form" in cls.lower():
                if wizard is None:
                    log("发现向导窗口 hwnd=%s cls=%s title=%r pid=%s vis=%s"
                        % (hwnd, cls, title, wpid, vis))
                wizard = hwnd
        if error_box:
            break
        if wizard is not None:
            kids = children(wizard)
            sig = (len(kids), tuple(sorted({c for _h, c, _t in kids})))
            if sig != last_sig:
                last_sig = sig
                stalls = 0
                labels = [t for _h, _c, t in kids if t.strip()][:14]
                log("t=%5.2fs 子控件=%d 类别=%s" % (time.time() - t0, len(kids),
                                                  sorted({c for _h, c, _t in kids})[:10]))
                log("   文案样本: %s" % labels)
            has_list = any("CheckList" in c or "Checklist" in c or "ListBox" in c
                           for _h, c, _t in kids)
            page_text = " ".join(t for _h, _c, t in kids if t.strip())
            low_page = page_text.lower()
            has_assoc = any(("图像" in t or "关联" in t) for _h, _c, t in kids)
            # 勾选页判定：出现勾选列表控件 + 页面标题/说明含「附加任务 / Additional Tasks」。
            # 注意：列表项文案不是子窗口文本（GetWindowText 读不到），所以不能只靠「图像/关联」。
            is_tasks_page = has_list and (
                has_assoc
                or "additional tasks" in low_page
                or "附加任务" in page_text)
            if is_tasks_page:
                tasks_page = True
                log("✔ 到达「选择附加任务」页（勾选列表 + 附加任务文案）")
                break
            if "ready to install" in low_page or "准备安装" in page_text:
                ready_page = True
                log("!! 到达「准备安装」页，停止点击，绝不安装")
                break
            next_btn = None
            install_btn = None
            for h, c, t in kids:
                if "Button" not in c:
                    continue
                low_t = t.lower()
                if "安装" in t or "install" in low_t:
                    install_btn = (h, t)
                elif "下一步" in t or "next" in low_t:
                    next_btn = (h, t)
            if next_btn is None and install_btn is not None:
                ready_page = True
                log("!! 到达「准备安装」页（按钮=%r），停止点击，绝不安装" % (install_btn[1],))
                break
            if next_btn and clicks < 20:
                h, t = next_btn
                try:
                    enabled = win32gui.IsWindowEnabled(h)
                except Exception:  # noqa: BLE001
                    enabled = True
                if not enabled:
                    clicked = False
                    for h2, c2, t2 in kids:
                        if ("Radio" in c2 or "Check" in c2) and ("接受" in t2
                                                               or "accept" in t2.lower()):
                            win32gui.PostMessage(h2, BM_CLICK, 0, 0)
                            log("   勾选许可: %r" % t2)
                            clicked = True
                            break
                    if not clicked:
                        log("   下一步按钮不可用且未找到许可项，停止")
                        break
                    time.sleep(0.2)
                    continue
                log("   点击「下一步」(%r) 第%d次" % (t, clicks + 1))
                win32gui.PostMessage(h, BM_CLICK, 0, 0)
                clicks += 1
                stalls += 1
                if stalls >= 4:
                    log("   连续 4 次点击页面无变化，停止")
                    break
                time.sleep(0.25)
                continue
        time.sleep(0.01)

    shots = []
    target = wizard or (error_box[0] if error_box else None)
    # 只有真的到达勾选页才写交付路径，避免把「准备安装」页误当交付截图
    out_main = OUT_PNG if tasks_page else OUT_PNG.replace(".png", "_lastpage.png")
    if target is not None:
        try:
            user32.ShowWindow(target, SW_SHOWNOACTIVATE)  # 仍在屏幕外，仅为渲染
            user32.SetWindowPos(target, 0, OFFSCREEN[0], OFFSCREEN[1], 0, 0,
                                SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
        except Exception as exc:  # noqa: BLE001
            log("显示窗口失败:", exc)
        time.sleep(0.25)
        try:
            log("窗口矩形(真实像素)=%s" % (win32gui.GetWindowRect(target),))
        except Exception:  # noqa: BLE001
            pass
        for flag in (2, 0):
            path = out_main if flag == 2 else out_main.replace(".png", "_flag0.png")
            try:
                ok, img = capture(target, path, flag)
                var = variance(img)
                shots.append((flag, path, ok, img.size, round(var, 1)))
                log("截图 flag=%s ok=%s size=%s 方差=%.1f -> %s"
                    % (flag, ok, img.size, var, path))
            except Exception as exc:  # noqa: BLE001
                log("截图失败 flag=%s: %s" % (flag, exc))
        # 勾选列表默认只露出前几项，向下滚动逐段截图，证明「按格式逐条勾选」确实存在
        list_hwnd = None
        for h, c, _t in children(target):
            if "CheckList" in c or "Checklist" in c:
                list_hwnd = h
                break
        if list_hwnd:
            for idx in (0, 3, 6, 9, 12, 15, 18):
                try:
                    win32gui.SendMessage(list_hwnd, LB_SETTOPINDEX, idx, 0)
                    time.sleep(0.2)
                    sp = out_main.replace(".png", "_scroll%02d.png" % idx)
                    ok, img = capture(target, sp, 2)
                    var = variance(img)
                    shots.append(("scroll%d" % idx, sp, ok, img.size, round(var, 1)))
                    log("滚动截图 top=%d ok=%s size=%s 方差=%.1f -> %s"
                        % (idx, ok, img.size, var, sp))
                except Exception as exc:  # noqa: BLE001
                    log("滚动截图失败 top=%d: %s" % (idx, exc))
            try:
                win32gui.SendMessage(list_hwnd, LB_SETTOPINDEX, 0, 0)
            except Exception:  # noqa: BLE001
                pass
        else:
            log("未找到 CheckList 控件，跳过滚动截图")
        try:
            user32.ShowWindow(target, SW_HIDE)
        except Exception:  # noqa: BLE001
            pass
        kids = children(target)
        items = [(c, t) for _h, c, t in kids if t.strip()]
        log("窗口子控件文案（共 %d 条）:" % len(items))
        for c, t in items:
            log("   - [%s] %s" % (c, t))
    log("到达勾选页=%s 准备安装页=%s 错误框=%s 点击次数=%d"
        % (tasks_page, ready_page, bool(error_box), clicks))

    for p in scan_target_pids(exe):
        res = subprocess.run(["taskkill", "/PID", str(p), "/T", "/F"],
                             capture_output=True, text=True)
        log("kill pid=%s img=%s rc=%s" % (p, pid_image_path(p), res.returncode))
    after = snapshot("启动后")
    log("/LOG: %s" % (os.path.getsize(LOGFILE) if os.path.exists(LOGFILE) else "不存在"))
    if before["nk"] != after["nk"] or before["is"] != after["is"] or before["exe"] != after["exe"]:
        log("!! 副作用变化: %s -> %s" % (before, after))
    else:
        log("无副作用变化（注册表 Nkart 键 / is-* / 安装目录 exe 均未变）")
    log("截图清单: %s" % shots)
    log("完成: tasks_page=%s shots=%d" % (tasks_page, len(shots)))
    return 0 if (tasks_page and shots) else 1


if __name__ == "__main__":
    sys.exit(main())
