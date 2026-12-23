# -*- coding: utf-8 -*-
"""W135 ③ 安装向导「选择附加任务」勾选页截图（v6）。

历史与关键结论：
  * v1 `SetThreadDesktop` 主线程失败（err=170）；v2 泄漏安全阀按标题误判；v3 诊断处 API 用错；
  * v4 控制组证明「隐藏桌面 + CreateProcess(lpDesktop)」可用，但安装器 t≈2.9s 静默退出；
  * v5 快轮询拿到**退出码 0xC0000142 (STATUS_DLL_INIT_FAILED)**、零窗口、零临时目录、无崩溃 dump；
    —— 同时 v5 的 `interesting()` 把用户已安装实例（路径含 "nkart"）当成安装器泄漏并 taskkill 了它，
    属误伤；v6 起所有判定统一走 `is_installer_path()`，**显式排除用户实例目录**。
  * v6 相对 v4/v5 的关键改动：**不再传自定义环境块**（newEnvironment=None，继承父进程），
    以排除「自定义 env block 导致 DLL 初始化失败」的假设；cwd 改为安装器所在目录；
    轮询 0.25s；退出码用 ctypes GetExitCodeProcess；结束后只清理本次运行新增的 is-* 临时目录。

安全边界：只 kill 映像路径含 `nkartsetup` / `\\temp\\is-` / `w135_inno_tmp` 的进程；
`AppData\\Local\\Programs\\NkartImageEditor` 下的用户实例永不触碰。
退出码：0 成功且注册表零增量；2 创建桌面失败；4 未找到向导；5 未到任务页；6 截图失败；7 注册表有增量。
"""
import ctypes
import os
import shutil
import subprocess
import sys
import threading
import time
import winreg
from ctypes import wintypes

import win32api
import win32con
import win32event
import win32gui
import win32process
import win32ui
from PIL import Image

ROOT = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
SETUP = os.path.join(ROOT, r"dist_w124\NkartSetup.exe")
SETUP_DIR = os.path.dirname(SETUP)
OUT = os.path.join(ROOT, r"review\w134")
TMP = r"C:\Users\82389\.dsh\bot\workspace\w135_inno_tmp"
USER_TEMP = os.environ.get("LOCALAPPDATA", r"C:\Users\82389\AppData\Local") + r"\Temp"
USER_APP_DIR = r"appdata\local\programs\nkartimageeditor"
DESK = "omw135desk"
SHOT = os.path.join(OUT, "w135_wizard_tasks_page.png")
LOG = os.path.join(OUT, "w135_wizard_shot_log.txt")
SETUP_LOG = os.path.join(TMP, "setup.log")

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GENERIC_ALL = 0x10000000
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

user32.CreateDesktopW.restype = wintypes.HANDLE
user32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p,
                                  wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
user32.EnumDesktopWindows.argtypes = [wintypes.HANDLE, WNDENUMPROC, wintypes.LPARAM]
user32.EnumDesktopWindows.restype = wintypes.BOOL
user32.SetThreadDesktop.argtypes = [wintypes.HANDLE]
user32.SetThreadDesktop.restype = wintypes.BOOL
user32.CloseDesktop.argtypes = [wintypes.HANDLE]
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
user32.PrintWindow.restype = wintypes.BOOL
gdi32.CreateDCW.restype = wintypes.HDC
gdi32.CreateDCW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p]
gdi32.DeleteDC.argtypes = [wintypes.HDC]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                                wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.GetExitCodeProcess.restype = wintypes.BOOL
kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

H_DESK = [None]


def log(*parts):
    line = " ".join(str(p) for p in parts)
    print(line, flush=True)
    try:
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:  # noqa: BLE001
        pass


def reg_snapshot(depth=3):
    seen = set()

    def walk(path, left):
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path)
        except OSError:
            return
        try:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(key, i)
                except OSError:
                    break
                i += 1
                full = path + "\\" + sub
                seen.add(full)
                if left > 0:
                    walk(full, left - 1)
            j = 0
            while True:
                try:
                    name, _val, _typ = winreg.EnumValue(key, j)
                except OSError:
                    break
                j += 1
                seen.add(path + "|" + name)
        finally:
            winreg.CloseKey(key)

    walk(r"Software\Classes", depth)
    return seen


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


def is_installer_path(path):
    """只认安装器相关映像；显式排除用户已安装实例（绝不误杀）。"""
    low = (path or "").lower()
    if USER_APP_DIR in low:
        return False
    return ("nkartsetup" in low) or ("\\temp\\is-" in low) or ("w135_inno_tmp" in low)


def is_installer_pid(pid):
    return is_installer_path(pid_image_path(pid))


def exit_code(hp):
    code = wintypes.DWORD(0)
    ok = kernel32.GetExitCodeProcess(int(hp), ctypes.byref(code))
    return code.value if ok else None


def win_info(hwnd):
    try:
        l, t, r, b = win32gui.GetWindowRect(hwnd)
        _tid, pid = win32process.GetWindowThreadProcessId(hwnd)
        vis = bool(win32gui.IsWindowVisible(hwnd))
    except Exception:  # noqa: BLE001
        return None
    return (hwnd, win32gui.GetWindowText(hwnd), win32gui.GetClassName(hwnd), (l, t, r, b), vis, pid)


def list_desktop_windows(hdesk):
    out = []

    def cb(hwnd, _lparam):
        info = win_info(hwnd)
        if info:
            out.append(info)
        return True

    user32.EnumDesktopWindows(hdesk, WNDENUMPROC(cb), 0)
    return out


def list_my_windows():
    out = []

    def cb(hwnd, _):
        info = win_info(hwnd)
        if info:
            out.append(info)
        return True

    win32gui.EnumWindows(cb, None)
    return out


def fmt(info):
    hwnd, title, cls, rect, vis, pid = info
    return "hwnd=%s cls=%s title=%r rect=%dx%d vis=%s pid=%s img=%s" % (
        hwnd, cls, title[:40], rect[2] - rect[0], rect[3] - rect[1], vis, pid,
        pid_image_path(pid) or "?")


def kids(hwnd):
    out = []

    def cb(child, _):
        out.append((child, win32gui.GetClassName(child), win32gui.GetWindowText(child)))
        return True

    try:
        win32gui.EnumChildWindows(hwnd, cb, None)
    except Exception as exc:  # noqa: BLE001
        log("EnumChildWindows 失败:", exc)
    return out


def on_tasks_page(hwnd):
    for _h, cls, txt in kids(hwnd):
        if "CheckListBox" in cls or "附加任务" in txt:
            return True
    return False


def click_button(hwnd, keywords):
    for child, cls, txt in kids(hwnd):
        if "Button" not in cls:
            continue
        for kw in keywords:
            if kw and kw in txt:
                win32gui.PostMessage(child, win32con.BM_CLICK, 0, 0)
                return txt
    return None


def _bits_to_img(bmp):
    info = bmp.GetInfo()
    bits = bmp.GetBitmapBits(True)
    return Image.frombuffer("RGB", (info["bmWidth"], info["bmHeight"]), bits, "raw", "BGRX", 0, 1)


def _grab_from_dc(hwnd, src_dc, mode, rect):
    l, t, r, b = rect
    w, h = r - l, b - t
    mfc = win32ui.CreateDCFromHandle(src_dc)
    save = mfc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(mfc, w, h)
    save.SelectObject(bmp)
    if mode == "blt":
        save.BitBlt((0, 0), (w, h), mfc, (l, t), win32con.SRCCOPY)
    else:
        flag = 2 if mode == "pw2" else 0
        if not user32.PrintWindow(hwnd, save.GetSafeHdc(), flag):
            log("PrintWindow 返回 False mode=", mode)
    img = _bits_to_img(bmp).copy()
    try:
        save.DeleteDC()
        mfc.DeleteDC()
    except Exception:  # noqa: BLE001
        pass
    return img


def grab(hwnd, path):
    rect = win32gui.GetWindowRect(hwnd)
    shots = []
    hdc = win32gui.GetWindowDC(hwnd)
    try:
        for mode in ("pw2", "pw0"):
            try:
                shots.append((mode, _grab_from_dc(hwnd, hdc, mode, rect)))
            except Exception as exc:  # noqa: BLE001
                log("抓图失败 mode=%s err=%s" % (mode, exc))
    finally:
        win32gui.ReleaseDC(hwnd, hdc)

    result = {}

    def worker():
        try:
            if not user32.SetThreadDesktop(H_DESK[0]):
                result["err"] = "SetThreadDesktop err=%d" % ctypes.get_last_error()
                return
            hdesk_dc = gdi32.CreateDCW("DISPLAY", None, None, None)
            if not hdesk_dc:
                result["err"] = "CreateDCW(DISPLAY) 失败"
                return
            try:
                result["img"] = _grab_from_dc(hwnd, hdesk_dc, "blt", rect)
            finally:
                gdi32.DeleteDC(hdesk_dc)
        except Exception as exc:  # noqa: BLE001
            result["err"] = "worker 异常 %s" % exc

    th = threading.Thread(target=worker, daemon=True)
    th.start()
    th.join(20)
    if result.get("img") is not None:
        shots.append(("thread-blt", result["img"]))
    elif result.get("err"):
        log("线程兜底截图失败:", result["err"])

    for mode, img in shots:
        lo, hi = img.convert("L").getextrema()
        log("capture mode=%s size=%s extrema=%s" % (mode, img.size, (lo, hi)))
        if hi - lo > 30:
            img.save(path)
            return mode, img.size, (lo, hi)
    if shots:
        shots[0][1].save(path)
        return shots[0][0] + "(纯色兜底)", shots[0][1].size, shots[0][1].convert("L").getextrema()
    return None, None, None


def kill_tree(pid, tag=""):
    if not pid:
        return
    if not is_installer_pid(pid):
        log("!! 拒绝 kill 非安装器进程 pid=%s img=%s" % (pid, pid_image_path(pid)))
        return
    res = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True)
    log("taskkill%s pid=%s ->" % (tag, pid), res.returncode,
        (res.stdout or "").strip()[:120], (res.stderr or "").strip()[:120])


def snapshot_dir(path):
    try:
        return set(os.listdir(path))
    except OSError:
        return set()


def installer_pids():
    out = []
    for pid in win32process.EnumProcesses():
        try:
            if is_installer_pid(pid):
                out.append((pid, pid_image_path(pid)))
        except Exception:  # noqa: BLE001
            continue
    return out


def main():
    os.makedirs(TMP, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    for path in (LOG, SETUP_LOG):
        if os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass
    log("== W135 向导勾选页截图 v6（继承环境，不重定向 TEMP）==")
    log("SETUP=", SETUP)
    log("用户实例目录（保护，不触碰）:", USER_APP_DIR)

    before = reg_snapshot()
    log("HKCU\\Software\\Classes 快照(前) 条目数:", len(before))
    utmp_before = snapshot_dir(USER_TEMP)
    tmp_before = snapshot_dir(TMP)

    hdesk = user32.CreateDesktopW(DESK, None, None, 0, GENERIC_ALL, None)
    if not hdesk:
        log("CreateDesktopW 失败 err=", ctypes.get_last_error())
        return 2
    H_DESK[0] = hdesk
    log("隐藏桌面句柄:", hdesk)

    rc = 0
    pid = None
    wizard_pid = None
    hp = None
    new_isdirs = set()
    try:
        si = win32process.STARTUPINFO()
        si.lpDesktop = DESK
        si.dwFlags = win32con.STARTF_USESHOWWINDOW
        si.wShowWindow = win32con.SW_SHOWNORMAL
        cmdline = '"%s" /LOG="%s"' % (SETUP, SETUP_LOG)
        hp, ht, pid, _tid = win32process.CreateProcess(SETUP, cmdline, None, None, False, 0,
                                                       None, SETUP_DIR, si)
        win32api.CloseHandle(ht)
        log("安装器 pid=%s cmdline=%s cwd=%s" % (pid, cmdline, SETUP_DIR))

        seen_hdesk = set()
        known = set()
        wizard = None
        t0 = time.time()
        dead = False
        for _i in range(120):
            now = time.time() - t0
            for p, path in installer_pids():
                if p not in known:
                    known.add(p)
                    log("t=%5.2fs 安装器进程 pid=%s img=%s" % (now, p, path))
            for info in list_desktop_windows(hdesk):
                if info[0] not in seen_hdesk:
                    seen_hdesk.add(info[0])
                    log("t=%5.2fs 隐藏桌面新窗口: %s" % (now, fmt(info)))
            for info in list_my_windows():
                if info[4] and is_installer_pid(info[5]):
                    log("t=%5.2fs !! 安装器窗口出现在用户桌面，立即清理: %s" % (now, fmt(info)))
                    kill_tree(info[5], "(泄漏)")
            new_is = {n for n in snapshot_dir(USER_TEMP) - utmp_before if n.startswith("is-")}
            if new_is - new_isdirs:
                new_isdirs |= new_is
                log("t=%5.2fs 用户Temp 新增 is-*: %s" % (now, sorted(new_is)))
            new_tmp = snapshot_dir(TMP) - tmp_before
            if new_tmp:
                log("t=%5.2fs TMP 新增: %s" % (now, sorted(new_tmp)))
                tmp_before |= new_tmp

            if not dead:
                try:
                    alive = win32event.WaitForSingleObject(hp, 0) == win32con.WAIT_TIMEOUT
                except Exception as exc:  # noqa: BLE001
                    alive = True
                    log("WaitForSingleObject 异常:", exc)
                if not alive:
                    dead = True
                    code = exit_code(hp)
                    log("t=%5.2fs 主进程退出 退出码=%s (0x%08X)" %
                        (now, code, code if code is not None else 0))
            for info in list_desktop_windows(hdesk):
                if is_installer_pid(info[5]) and (info[3][2] - info[3][0]) >= 200 \
                        and (info[3][3] - info[3][1]) >= 150:
                    wizard = info
                    break
            if wizard or dead:
                break
            time.sleep(0.25)

        if not wizard:
            log("未找到向导窗口；隐藏桌面窗口数=%d" % len(seen_hdesk))
            log("setup.log:", os.path.getsize(SETUP_LOG) if os.path.exists(SETUP_LOG) else "不存在")
            rc = 4
        else:
            log("向导窗口:", fmt(wizard))
            wizard_pid = wizard[5]
            if not wizard[4]:
                win32gui.ShowWindow(wizard[0], win32con.SW_SHOWNORMAL)
                time.sleep(0.5)

            reached = False
            for step in range(8):
                wins = [w for w in list_desktop_windows(hdesk)
                        if is_installer_pid(w[5]) and (w[3][2] - w[3][0]) >= 200
                        and (w[3][3] - w[3][1]) >= 150]
                if wins:
                    wizard = max(wins, key=lambda w: (w[3][2] - w[3][0]) * (w[3][3] - w[3][1]))
                if on_tasks_page(wizard[0]):
                    reached = True
                    log("第%d步: 已在「选择附加任务」页" % step)
                    break
                got = click_button(wizard[0], ["下一步", "Next", "&Next"])
                log("第%d步: 点下一步 ->" % step, got)
                if not got:
                    time.sleep(0.8)
                    continue
                time.sleep(1.2)

            if not reached:
                log("未到达任务勾选页；当前子控件:", [(c[1], c[2]) for c in kids(wizard[0])][:40])
                rc = 5
            else:
                texts = [c[2] for c in kids(wizard[0]) if c[2]]
                log("任务页可见文本:", texts[:60])
                mode, size, extrema = grab(wizard[0], SHOT)
                log("截图:", SHOT, "mode=", mode, "size=", size, "extrema=", extrema)
                if not mode:
                    rc = 6
    finally:
        for p, path in installer_pids():
            kill_tree(p, "(安装器)")
        kill_tree(wizard_pid, "(向导)")
        kill_tree(pid, "(主进程)")
        time.sleep(0.8)
        for name in sorted(new_isdirs):
            full = os.path.join(USER_TEMP, name)
            if os.path.isdir(full):
                try:
                    shutil.rmtree(full, ignore_errors=True)
                    log("清理本次新增临时目录:", full)
                except Exception as exc:  # noqa: BLE001
                    log("清理失败:", full, exc)
        user32.CloseDesktop(hdesk)
        if hp:
            try:
                win32api.CloseHandle(hp)
            except Exception:  # noqa: BLE001
                pass

        after = reg_snapshot()
        delta = sorted(after - before)
        log("HKCU\\Software\\Classes 快照(后) 条目数:", len(after), "增量:", len(delta))
        if delta:
            log("增量明细(前 40):", delta[:40])
        if delta and rc == 0:
            rc = 7
        log("残留安装器进程:", installer_pids())

    if rc == 0:
        log("W135_WIZARD_SHOT_OK")
    return rc


if __name__ == "__main__":
    sys.exit(main())
