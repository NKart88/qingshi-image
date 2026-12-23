# -*- coding: utf-8 -*-
"""W98 打包 exe 冒烟：命令行打开图片 -> 断言出现「看图 / 编辑」窗口 -> 优雅关闭。
先清掉前次冒烟遗留实例（本脚本启动的，不算用户进程）。"""
import subprocess
import sys
import time

import win32con
import win32gui
import win32process

EXE = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\dist\NkartImageEditor\NkartImageEditor.exe"
PNG = r"C:\Users\82389\AppData\Local\Temp\w98_smoke\带 空格目录\测试 图.png"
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


def close_pid(pid, grace=10.0):
    """向该进程所有顶层窗口发 WM_CLOSE，超时则终止。"""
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
    # 兜底：终止（本脚本启动的进程）
    subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
    time.sleep(1)
    return "killed" if pid_alive(pid) else "killed_ok"


def pid_alive(pid):
    import ctypes
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if h:
        code = ctypes.c_ulong(0)
        k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return code.value == 259
    return False


def main():
    # 1) 清理遗留冒烟实例
    import ctypes
    k32 = ctypes.windll.kernel32
    snap = ctypes.windll.kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    orphan_pids = []
    if snap != -1:
        class PE(ctypes.Structure):
            _fields_ = [("dwSize", ctypes.c_ulong), ("cntUsage", ctypes.c_ulong),
                        ("th32ProcessID", ctypes.c_ulong), ("th32DefaultHeapID", ctypes.c_size_t),
                        ("th32ModuleID", ctypes.c_ulong), ("cntThreads", ctypes.c_ulong),
                        ("th32ParentProcessID", ctypes.c_ulong), ("pcPriClassBase", ctypes.c_long),
                        ("dwFlags", ctypes.c_ulong), ("szExeFile", ctypes.c_char * 260)]
        pe = PE(); pe.dwSize = ctypes.sizeof(PE)
        if ctypes.windll.kernel32.Process32First(snap, ctypes.byref(pe)):
            while True:
                if pe.szExeFile.lower() == b"nkartimageeditor.exe":
                    orphan_pids.append(pe.th32ProcessID)
                if not ctypes.windll.kernel32.Process32Next(snap, ctypes.byref(pe)):
                    break
        ctypes.windll.kernel32.CloseHandle(snap)
    print("existing instances:", orphan_pids, flush=True)
    for pid in orphan_pids:
        print("  cleanup pid", pid, "->", close_pid(pid), flush=True)

    # 2) 启动带文件参数的新实例
    t0 = time.time()
    print("launching...", flush=True)
    p = subprocess.Popen([EXE, PNG], cwd=r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\dist\NkartImageEditor")
    print("popen returned in %.1fs pid=%d" % (time.time() - t0, p.pid), flush=True)

    # 3) 等窗口出现，最多 90s（含杀软扫描延迟）
    wins = []
    deadline = time.time() + 90
    while time.time() < deadline:
        if not pid_alive(p.pid):
            rc = p.poll()
            print("PROCESS_EXITED_EARLY rc=%s" % rc, flush=True)
            return 2
        wins = windows_of(p.pid)
        if wins:
            break
        time.sleep(1)
    time.sleep(6)  # 再等 6s 让看图窗口完成打开
    wins = windows_of(p.pid)
    print("windows:", wins, flush=True)
    titles = [t for _, t in wins]
    ok = any(VIEWER_TITLE in t for t in titles)
    print("VIEWER_OPENED=%s" % ok, flush=True)

    # 4) 关闭
    print("closing ->", close_pid(p.pid), flush=True)
    print("SMOKE_PY_DONE ok=%s" % ok, flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
