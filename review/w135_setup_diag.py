# -*- coding: utf-8 -*-
"""W135 安装器静默退出诊断（v5）：0.25s 快轮询 + 退出码 + 子进程/窗口/临时目录增量。

已知事实（v4）：
  * 控制组（python+PySide6，同一 lpDesktop/env 启动路径）窗口能在隐藏桌面上枚举到 → 启动路径可用；
  * NkartSetup.exe 进程创建成功、t=0 存活、t≈2.9s 已退出；隐藏桌面零窗口；TMP 空；无 setup.log；
    用户 %LOCALAPPDATA%\\Temp 无新 is-* 目录；无 NkartSetup 崩溃 dump 与事件日志。
本脚本要回答：退出码是多少？期间是否起过子进程（is-*.tmp\\NkartSetup.tmp）？是否出现过任何窗口？
是否在 TMP / 用户 Temp 留下过痕迹？
"""
import ctypes
import os
import subprocess
import sys
import time
import winreg
from ctypes import wintypes

import win32api
import win32con
import win32event
import win32gui
import win32process

ROOT = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
SETUP = os.path.join(ROOT, r"dist_w124\NkartSetup.exe")
OUT = os.path.join(ROOT, r"review\w134")
TMP = r"C:\Users\82389\.dsh\bot\workspace\w135_inno_tmp"
USER_TEMP = os.environ.get("LOCALAPPDATA", r"C:\Users\82389\AppData\Local") + r"\Temp"
DESK = "omw135desk"
LOG = os.path.join(OUT, "w135_setup_diag_log.txt")
SETUP_LOG = os.path.join(TMP, "setup.log")

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

GENERIC_ALL = 0x10000000
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

user32.CreateDesktopW.restype = wintypes.HANDLE
user32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p,
                                  wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
user32.EnumDesktopWindows.argtypes = [wintypes.HANDLE, WNDENUMPROC, wintypes.LPARAM]
user32.EnumDesktopWindows.restype = wintypes.BOOL
user32.CloseDesktop.argtypes = [wintypes.HANDLE]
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


def interesting(path):
    low = (path or "").lower()
    return ("nkart" in low or "w135_inno_tmp" in low or "\\temp\\is-" in low
            or low.endswith(".tmp"))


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
    return (hwnd, win32gui.GetWindowText(hwnd), win32gui.GetClassName(hwnd),
            (l, t, r, b), vis, pid)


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


def kill_tree(pid, tag=""):
    if not pid:
        return
    res = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True)
    log("taskkill%s pid=%s ->" % (tag, pid), res.returncode,
        (res.stdout or "").strip()[:120], (res.stderr or "").strip()[:120])


def snapshot_dir(path):
    try:
        return set(os.listdir(path))
    except OSError:
        return set()


def main():
    os.makedirs(TMP, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(LOG):
        os.remove(LOG)
    log("== W135 安装器静默退出诊断 v5 ==")
    log("SETUP=", SETUP)
    log("TMP=", TMP, "USER_TEMP=", USER_TEMP)

    hdesk = user32.CreateDesktopW(DESK, None, None, 0, GENERIC_ALL, None)
    if not hdesk:
        log("CreateDesktopW 失败 err=", ctypes.get_last_error())
        return 2
    H_DESK[0] = hdesk

    tmp_before = snapshot_dir(TMP)
    utmp_before = snapshot_dir(USER_TEMP)
    seen_hdesk = set()
    known_pids = {}
    pid = None
    hp = None
    leaked = []
    try:
        si = win32process.STARTUPINFO()
        si.lpDesktop = DESK
        si.dwFlags = win32con.STARTF_USESHOWWINDOW
        si.wShowWindow = win32con.SW_SHOWNORMAL
        env = dict(os.environ)
        env["TEMP"] = TMP
        env["TMP"] = TMP
        cmdline = '"%s" /LOG="%s"' % (SETUP, SETUP_LOG)
        hp, ht, pid, _tid = win32process.CreateProcess(SETUP, cmdline, None, None, False, 0,
                                                       env, TMP, si)
        win32api.CloseHandle(ht)
        log("安装器 pid=%s" % pid)
        known_pids[pid] = pid_image_path(pid)

        t0 = time.time()
        dead_at = None
        for i in range(60):
            now = time.time() - t0
            for new_pid in win32process.EnumProcesses():
                if new_pid in known_pids:
                    continue
                path = pid_image_path(new_pid)
                known_pids[new_pid] = path
                if interesting(path):
                    log("t=%5.2fs 新进程 pid=%s img=%s" % (now, new_pid, path))

            for info in list_desktop_windows(hdesk):
                if info[0] not in seen_hdesk:
                    seen_hdesk.add(info[0])
                    log("t=%5.2fs 隐藏桌面新窗口: %s" % (now, fmt(info)))

            for info in list_my_windows():
                if info[4] and interesting(pid_image_path(info[5])):
                    leaked.append(info)
                    log("t=%5.2fs !! 用户桌面出现安装器窗口: %s" % (now, fmt(info)))
                    kill_tree(info[5], "(泄漏)")
                    break

            new_tmp = snapshot_dir(TMP) - tmp_before
            if new_tmp:
                log("t=%5.2fs TMP 新增: %s" % (now, sorted(new_tmp)))
                tmp_before |= new_tmp
            new_utmp = snapshot_dir(USER_TEMP) - utmp_before
            if new_utmp:
                log("t=%5.2fs 用户Temp 新增: %s" % (now, sorted(new_utmp)[:20]))
                utmp_before |= new_utmp

            if dead_at is None:
                try:
                    alive = win32event.WaitForSingleObject(hp, 0) == win32con.WAIT_TIMEOUT
                except Exception as exc:  # noqa: BLE001
                    alive = None
                    log("WaitForSingleObject 异常:", exc)
                if alive is False:
                    code = exit_code(hp)
                    dead_at = now
                    log("t=%5.2fs 主进程已退出 退出码=%s (0x%08X)" %
                        (now, code, code if code is not None else 0))
                    break
            time.sleep(0.25)

        if dead_at is None:
            log("12s 内主进程未退出")
        log("隐藏桌面窗口总数:", len(seen_hdesk))
        log("TMP 最终:", sorted(snapshot_dir(TMP))[:20])
        log("用户Temp is-* 目录:", sorted(n for n in snapshot_dir(USER_TEMP) if n.startswith("is-"))[:20])
        log("setup.log:", os.path.getsize(SETUP_LOG) if os.path.exists(SETUP_LOG) else "不存在")
        log("泄漏窗口数:", len(leaked))
        return 0
    finally:
        kill_tree(pid, "(安装器)")
        for info in leaked:
            kill_tree(info[5], "(泄漏清理)")
        time.sleep(0.5)
        user32.CloseDesktop(hdesk)
        if hp:
            try:
                win32api.CloseHandle(hp)
            except Exception:  # noqa: BLE001
                pass
        log("诊断结束")


if __name__ == "__main__":
    sys.exit(main())
