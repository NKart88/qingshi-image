# -*- coding: utf-8 -*-
"""W121 A1b：冻结 exe 批量写 F: 探针子目录确认。

启动 **%TEMP% 复制副本**（NKART_NO_SETTINGS=1，不动用户设置与安装副本）：
带小图参数 → 看图窗「批量处理…」→ 主窗「添加文件」（文件对话框）→
取消「输出到原目录」并把输出目录设为 F:\\...\\_w121_probe_<pid> →
切到步骤③「开始处理」→ 等批结束 → 记录：
  1) 探针目录产物（成功）或缺失（失败）；
  2) 结果表/状态行的错误文案（是否 PermissionError/写入被拒）；
  3) nkart.log 尾部。
只管理本脚本启动的 PID；结束时清理探针目录（测完即删，回报用）。
"""
import atexit
import ctypes
import os
import shutil
import subprocess
import sys
import time

from pywinauto import Desktop
from pywinauto.keyboard import send_keys

EXE_DIR = os.path.join(os.environ["TEMP"], "w121_dist", "NkartImageEditor")
EXE = os.path.join(EXE_DIR, "NkartImageEditor.exe")
PNG = os.path.join(os.environ["TEMP"], "w121_probe", "small.png")
F_ROOT = r"F:\ai设计素材库\AI 8K转9MB"
PROBE = os.path.join(F_ROOT, "_w121_probe_%d" % os.getpid())

fails = []
LOGS = []


def log(s):
    print(s, flush=True)
    LOGS.append(s)


# --------------------------------------------------------------- win32 helpers
user32 = ctypes.windll.user32


def pid_windows(pid):
    out = []

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        p = ctypes.wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid:
            n = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            out.append((hwnd, buf.value))
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p,
                                          ctypes.c_void_p)(cb), 0)
    return out


def find_file_dialog(pid):
    """含「打开」按钮(id=1) 的 #32770。"""
    for h, _t in pid_windows(pid):
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(h, cls, 256)
        if "#32770" not in cls.value:
            continue
        found = []

        def cb(b, _):
            if user32.GetDlgCtrlID(b) == 1:
                buf = ctypes.create_unicode_buffer(256)
                user32.GetWindowTextW(b, buf, 256)
                if buf.value.startswith("打开"):
                    found.append(b)
            return True

        user32.EnumChildWindows(h, ctypes.WINFUNCTYPE(
            ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(cb), 0)
        if found:
            return h, found[0]
    return None, None


def dialog_set_path(dlg, path):
    out = []

    def cb(h, _):
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(h, cls, 256)
        if cls.value == "Edit":
            out.append(h)
        return True

    user32.EnumChildWindows(dlg, ctypes.WINFUNCTYPE(
        ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(cb), 0)
    edit = None
    for h in out:
        if user32.GetDlgCtrlID(h) == 1148:
            edit = h
            break
    if not edit and out:
        edit = out[0]
    if not edit:
        return False
    user32.SetWindowTextW(edit, path)
    return True


def close_pid(pid, grace=10.0):
    for h, _ in pid_windows(pid):
        try:
            user32.PostMessageW(h, 0x0010, 0, 0)   # WM_CLOSE
        except Exception:
            pass
    t0 = time.time()
    while time.time() - t0 < grace:
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not h:
            return "closed"
        code = ctypes.c_ulong(0)
        ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        if code.value != 259:
            return "closed"
        time.sleep(0.4)
    subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
    time.sleep(1)
    return "killed"


def set_clipboard(text):
    """CF_UNICODETEXT 写剪贴板（64 位句柄必须 restype=c_void_p，W61 教训）。"""
    kernel32 = ctypes.windll.kernel32
    user32_ = ctypes.windll.user32
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32_.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    if not user32_.OpenClipboard(None):
        return False
    try:
        user32_.EmptyClipboard()
        data = text + "\0"
        buf = kernel32.GlobalAlloc(0x42, len(data) * 2)
        if not buf:
            return False
        p = kernel32.GlobalLock(buf)
        if not p:
            return False
        ctypes.memmove(p, data, len(data) * 2)
        kernel32.GlobalUnlock(buf)
        return bool(user32_.SetClipboardData(13, buf))
    finally:
        user32_.CloseClipboard()


def btn_by_title(root, title):
    for b in root.descendants(control_type="Button"):
        try:
            if (b.window_text() or "").strip() == title:
                return b
        except Exception:
            continue
    return None


def wait_enabled(btn, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if btn.is_enabled():
                return True
        except Exception:
            return False
        time.sleep(0.4)
    return False


def main():
    if not os.path.isfile(EXE) or not os.path.isfile(PNG):
        log("MISSING exe/png")
        return 2
    # F: 探针目录（唯一子目录；python 侧实测可写）
    try:
        os.makedirs(PROBE, exist_ok=True)
    except Exception as e:  # noqa: BLE001
        log("FAIL 建 F: 探针目录 %s: %r" % (PROBE, e))
        return 2
    # 任何退出路径都不许在用户输出目录留探测残留（含 FAIL 早退）
    atexit.register(lambda: shutil.rmtree(PROBE, ignore_errors=True))
    log("probe dir: %s" % PROBE)

    env = dict(os.environ)
    env["NKART_NO_SETTINGS"] = "1"
    p = subprocess.Popen([EXE, PNG], cwd=EXE_DIR, env=env)
    log("launched pid=%d" % p.pid)
    d = Desktop(backend="uia")

    # 1) 看图窗
    vw = None
    deadline = time.time() + 90
    while time.time() < deadline:
        if p.poll() is not None:
            log("FAIL exe 早期退出 %s" % p.poll())
            return 1
        for w in d.windows():
            try:
                if w.process_id() == p.pid and "看图" in (w.window_text() or ""):
                    vw = w
                    break
            except Exception:
                continue
        if vw:
            break
        time.sleep(0.5)
    if vw is None:
        log("FAIL 看图窗未出现")
        return 1
    time.sleep(1.5)
    log("viewer ok")

    # 2) 批量处理… → 主窗
    go = btn_by_title(vw, "批量处理…")
    if go is None:
        log("FAIL 找不到「批量处理…」: %s" % [
            (b.window_text() or "") for b in vw.descendants(control_type="Button")])
        return 1
    go.click_input()
    mw = None
    deadline = time.time() + 20
    while time.time() < deadline:
        for w in d.windows():
            try:
                t = w.window_text() or ""
                if w.process_id() == p.pid and t.startswith("Nkart 图片批量处理器"):
                    mw = w
                    break
            except Exception:
                continue
        if mw:
            break
        time.sleep(0.5)
    if mw is None:
        log("FAIL 主窗未出现")
        return 1
    log("main window ok")
    time.sleep(1.5)

    # 3) 添加文件（Qt 文件对话框）
    add = btn_by_title(mw, "添加文件")
    if add is None:
        log("FAIL 找不到「添加文件」")
        return 1
    add.click_input()
    dlg_h = btn_h = None
    deadline = time.time() + 15
    while time.time() < deadline:
        dlg_h, btn_h = find_file_dialog(p.pid)
        if dlg_h:
            break
        time.sleep(0.4)
    if not dlg_h:
        log("FAIL 文件对话框未出现")
        return 1
    if not dialog_set_path(dlg_h, PNG):
        log("FAIL 文件名框设置失败")
        return 1
    time.sleep(0.3)
    # IFileDialog 不吃 BM_CLICK/PostMessage（W61 教训）：真实输入。
    # 先把对话框拉前台、焦点进文件名框，再 Ctrl+A 覆写 + 真实 Enter。
    try:
        user32.SetForegroundWindow(dlg_h)
    except Exception:
        pass
    time.sleep(0.5)
    send_keys("^a")
    time.sleep(0.2)
    send_keys(PNG, pause=0.02)
    time.sleep(0.4)
    send_keys("{ENTER}")
    time.sleep(2.0)
    if find_file_dialog(p.pid)[0]:
        _h, _b = find_file_dialog(p.pid)
        try:
            user32.SetForegroundWindow(_h)
        except Exception:
            pass
        time.sleep(0.4)
        send_keys("{ENTER}")
        time.sleep(2.0)
    if find_file_dialog(p.pid)[0]:
        log("FAIL 文件对话框未关闭")
        return 1
    log("file added")

    # 4) 取消「输出到原目录」→ 设输出目录
    chk = None
    for c in mw.descendants(control_type="CheckBox"):
        try:
            if (c.window_text() or "").strip() == "输出到原目录":
                chk = c
                break
        except Exception:
            continue
    if chk is None:
        log("FAIL 找不到「输出到原目录」")
        return 1
    try:
        st = chk.iface_toggle.CurrentState if hasattr(chk, "iface_toggle") else None
    except Exception:
        st = None
    if st != 0:
        chk.click_input()
        time.sleep(0.6)
    log("same_dir unchecked")

    ed = None
    for e in mw.descendants(control_type="Edit"):
        try:
            if e.is_enabled() and e.is_visible():
                r = e.rectangle()
                if r.width() > 150:      # 输出目录行是宽输入框
                    ed = e
                    break
        except Exception:
            continue
    if ed is None:
        log("FAIL 找不到输出目录输入框")
        return 1
    ed.click_input()
    time.sleep(0.3)
    # send_keys 逐字输入会丢空格（上轮 AI 8K → AI8K 实测）——改剪贴板粘贴
    if not set_clipboard(PROBE):
        log("FAIL 写剪贴板失败")
        return 1
    send_keys("^a")
    time.sleep(0.2)
    send_keys("^v")
    time.sleep(0.6)
    send_keys("{ENTER}")
    time.sleep(0.6)
    got = ed.window_text()
    log("outdir set -> %s (edit text=%r)" % (PROBE, got))
    if got.strip() != PROBE:
        log("FAIL 输出目录回读不一致（空格丢失？）")
        return 1

    # 5) 切步骤③：点「下一步 →」直到「开始处理」可见
    for i in range(3):
        start = btn_by_title(mw, "开始处理")
        if start is not None and start.is_visible():
            break
        nxt = btn_by_title(mw, "下一步 →")
        if nxt is None:
            break
        nxt.click_input()
        time.sleep(0.8)
    start = btn_by_title(mw, "开始处理")
    if start is None or not start.is_visible():
        log("FAIL 「开始处理」不可见: %s" % [
            (b.window_text() or "") for b in mw.descendants(control_type="Button")])
        return 1
    if not wait_enabled(start, 20):
        log("FAIL 「开始处理」未启用")
        return 1

    # 6) 开始处理 → 等批结束（按钮重新启用 + 探针目录有产物或超时）
    before_files = set(os.listdir(PROBE))
    start.click_input()
    log("batch started")
    outcome = "TIMEOUT"
    deadline = time.time() + 180
    while time.time() < deadline:
        time.sleep(1.0)
        try:
            if start.is_enabled():
                outcome = "BATCH_DONE"
                break
        except Exception:
            pass
        files = set(os.listdir(PROBE))
        if files - before_files:
            outcome = "OUTPUT_APPEARED"
            # 批可能仍在收尾，再等按钮
            wait_enabled(start, 60)
            break
    log("outcome=%s" % outcome)
    if outcome == "TIMEOUT":
        fails.append("batch timeout")

    # 7) 证据：探针目录产物 + 主窗文本（错误文案）+ 日志
    outs = []
    for dp, _dn, fns in os.walk(PROBE):
        for fn in fns:
            fp = os.path.join(dp, fn)
            try:
                outs.append((fp, os.path.getsize(fp)))
            except OSError as e:
                outs.append((fp, "ERR:%r" % e))
    log("probe outputs: %s" % outs)
    texts = []
    for e in mw.descendants():
        try:
            t = e.window_text() or ""
            if t.strip():
                texts.append(t)
        except Exception:
            continue
    joined = " || ".join(texts)
    log("mainw texts: %s" % joined[:3000])
    for kw in ("PermissionError", "WinError 5", "写入被拒", "拒绝访问",
               "Access is denied"):
        if kw in joined:
            log("ERROR_KEYWORD=%s" % kw)
    # 结果表状态列
    for e in mw.descendants(control_type="DataItem"):
        try:
            t = e.window_text() or ""
            if t.strip():
                log("row: %s" % t)
        except Exception:
            continue
    # 日志
    for lp in (os.path.join(EXE_DIR, "logs", "nkart.log"),
               os.path.join(os.environ.get("LOCALAPPDATA", ""),
                            "Nkart", "logs", "nkart.log")):
        if os.path.isfile(lp) and os.path.getmtime(lp) > time.time() - 600:
            try:
                with open(lp, encoding="utf-8", errors="replace") as f:
                    tail = f.readlines()[-15:]
                log("log %s:" % lp)
                for ln in tail:
                    log("  | " + ln.rstrip())
            except Exception as e:  # noqa: BLE001
                log("log read fail %r" % e)

    # 8) 清理（只动本 PID + 探针目录）
    log("cleanup -> %s" % close_pid(p.pid))
    time.sleep(1)
    try:
        shutil.rmtree(PROBE, ignore_errors=True)
        log("probe dir removed: %s (exists=%s)" % (
            PROBE, os.path.exists(PROBE)))
    except Exception as e:  # noqa: BLE001
        log("probe cleanup err %r" % e)

    print("\n".join(LOGS))
    print("A1B_FAILS=%d %s" % (len(fails), fails))
    print("W121_A1B %s" % ("PASS" if not fails else "FAIL"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
