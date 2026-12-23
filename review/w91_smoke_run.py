# -*- coding: utf-8 -*-
r"""W61 exe 冒烟：从 HEAD 构建的 dist\NkartImageEditor\NkartImageEditor.exe。

覆盖：修④（exe 侧日志「启动 … frozen=True」）、修③（任务详情 message 含
覆盖说明）、修①（处理期进度条呼吸 + 批末定格 100）、3 张大 PNG →
JPEG XL + 压到指定大小 5 MB + 最高画质，产物 ≤5 MB 且 JXL 魔数合法。
只驱动 + 截图 + 断言，不改源码。
"""
import os
import re
import sys
import time
import shutil
import ctypes
import subprocess

from pywinauto import Desktop
from pywinauto.controls.uia_controls import ButtonWrapper
from pywinauto.keyboard import send_keys
from PIL import ImageGrab

# ---------------------------------------------------------------- paths
PROJ = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
SMOKE = os.path.join(PROJ, "review", "w91_smoke")
SRC = os.path.join(SMOKE, "src")
EXE = os.path.join(PROJ, "dist_staging", "NkartImageEditor", "NkartImageEditor.exe")
DL = os.path.join(os.environ["USERPROFILE"], "Downloads")
IMGS = [os.path.join(SMOKE, "..", "w61_smoke", "src", "红土会安 (1).png"),
        os.path.join(SMOKE, "..", "w61_smoke", "src", "图片节点 17 - 副本 (1).png"),
        os.path.join(SMOKE, "..", "w61_smoke", "src", "六分琦楠 (2).png")]
TARGET_MB = 5.0
TARGET_BYTES = int(TARGET_MB * 1024 * 1024)
LOGFILE = os.path.join(SMOKE, "smoke_log.txt")
EXE_LOG = os.path.join(PROJ, "dist_staging", "NkartImageEditor", "logs", "nkart.log")
APPDATA_LOG = os.path.join(os.environ["LOCALAPPDATA"], "Nkart", "logs", "nkart.log")
NEEDLE_3 = "覆盖原「平衡」策略"          # 修③ 覆盖说明（默认 balanced）
fails = []


def log(s):
    print(s, flush=True)
    with open(LOGFILE, "a", encoding="utf-8") as f:
        f.write(s + "\n")


def ok(s):
    log("PASS " + s)


def bad(s):
    fails.append(s)
    log("FAIL " + s)


def shot(name):
    p = os.path.join(SMOKE, name)
    ImageGrab.grab().save(p)
    log("shot %s" % name)
    return p


# ---------------------------------------------------------------- win32
def tops(pid):
    return [w for w in Desktop(backend="uia").windows() if w.process_id() == pid]


def find_detail_dlg(pid, mainw=None):
    """找「任务详情」QMessageBox。W61 教训（两层）：
    ① Qt 对话框 UIA window_text 可能拿不到「任务详情」标题 → 按按钮
       「Show Details...」/「Close」认；
    ② Qt 把 QMessageBox 暴露为主窗 UIA 树的**子元素**（nodetail dump 里
       Show Details 挂在 MainWindow 名下）→ tops() 永远看不到，必须扫
       mainw.descendants()。"""
    mh = getattr(mainw, "handle", None)
    # 先按顶层窗口找（万一 Qt 版本把它当独立窗）
    for w in tops(pid):
        try:
            if mh is not None and w.handle == mh:
                continue
            t = w.window_text() or ""
            if "任务详情" in t:
                return w
            btns = [b.window_text() or ""
                    for b in w.descendants(control_type="Button")]
            if any("Show Details" in b for b in btns):
                return w
        except Exception:
            continue
    # 再在主窗 UIA 树里找（Qt 子元素形态）
    if mainw is not None:
        for el in mainw.descendants():
            try:
                cn = el.element_info.class_name or ""
                if "QMessageBox" in cn:
                    return el
                if "任务详情" in (el.window_text() or "") and \
                        el.element_info.control_type in ("Window", "Pane"):
                    return el
            except Exception:
                continue
        # 兜底：拿到「Show Details...」按钮，向上找它的对话框容器
        for b in mainw.descendants(control_type="Button"):
            try:
                if "Show Details" in (b.window_text() or ""):
                    p = b.parent()
                    for _ in range(4):
                        if p is None:
                            break
                        if p.element_info.control_type in ("Window", "Pane"):
                            return p
                        p = p.parent()
                    return mainw      # 找不到容器就返回主窗（按钮仍在其树里）
            except Exception:
                continue
    return None


def find_main(pid):
    for w in tops(pid):
        try:
            if "Nkart" in w.window_text() or w.class_name() == "MainWindow":
                return w
        except Exception:
            pass
    return None


def fg(mainw, tries=6):
    """把主窗口拉到前台。click_input/send_keys 是物理输入，浏览器等别的
窗口盖在前台时会全部打到那个窗口上（W61 首跑教训：打字进过浏览器）。"""
    user32 = ctypes.windll.user32
    try:
        h = mainw.handle
    except Exception:
        return False
    for _ in range(tries):
        try:
            if user32.GetForegroundWindow() == h:
                return True
            if user32.IsIconic(h):
                user32.ShowWindow(h, 9)              # SW_RESTORE
            user32.BringWindowToTop(h)
            user32.SetForegroundWindow(h)
            time.sleep(0.3)
        except Exception:
            pass
    return user32.GetForegroundWindow() == h


def by_title(parent, txt):
    hits = parent.descendants(title=txt)
    return hits[0] if hits else None


def near_row(parent, txt, min_x=300):
    for el in parent.descendants():
        try:
            r = el.rectangle()
            if r.left >= min_x and txt in (el.window_text() or ""):
                return el
        except Exception:
            continue
    return None


def near_row_ctl(root, anchor, ctype):
    """与 anchor 同一行（top 最近、且在其右侧）的可见控件（W56 取法）。"""
    ar = anchor.rectangle()
    best, bd = None, None
    for e in root.descendants(control_type=ctype):
        try:
            if not e.is_visible() or not e.is_enabled():
                continue
            r = e.rectangle()
        except Exception:
            continue
        d = abs(r.top - ar.top) + (0 if r.left >= ar.left else 1000000)
        if bd is None or d < bd:
            bd, best = d, e
    return best


def find_pid_window(pid, pred):
    """枚举顶层窗口（含 pywinauto 可能漏掉的），pred(hwnd,title,cls)->bool。"""
    user32 = ctypes.windll.user32
    res = []

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        pid2 = ctypes.wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid2))
        if pid2.value != pid:
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        if pred(hwnd, buf.value, cls.value):
            res.append(hwnd)
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p,
                                          ctypes.c_void_p)(cb), 0)
    return res


def find_file_dialog(pid):
    """文件对话框 = 含 id=1 且文字以「打开」开头按钮的 #32770。
    同 pid 下可能还有别的 #32770（消息框的「确定」也是 id=1），hs[0]
    会取错窗口——靠按钮文字区分（W61 探针教训）。"""
    user32 = ctypes.windll.user32
    for h in find_pid_window(pid, lambda h, t, c: "#32770" in c):
        for b in _all_buttons(h):
            if user32.GetDlgCtrlID(b) == 1:
                buf = ctypes.create_unicode_buffer(256)
                user32.GetWindowTextW(b, buf, 256)
                if buf.value.startswith("打开"):
                    return h
    return None


def _child_by_class(parent_hwnd, cls, idx=0):
    user32 = ctypes.windll.user32
    out = []

    def cb(hwnd, _):
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buf, 256)
        if buf.value == cls:
            out.append(hwnd)
        return True

    user32.EnumChildWindows(parent_hwnd,
                            ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p,
                                               ctypes.c_void_p)(cb), 0)
    return out[idx] if len(out) > idx else None


def _find_name_edit(dlg_hwnd):
    """文件名框 = ctrl id=1148 的 Edit（探针4 实测）；EnumChildWindows 取
    第一个 Edit 会命中列表单元格/搜索框（W61 教训）。"""
    user32 = ctypes.windll.user32
    out = []

    def cb(h, _):
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(h, buf, 256)
        if buf.value == "Edit":
            out.append(h)
        return True

    user32.EnumChildWindows(dlg_hwnd,
                            ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p,
                                               ctypes.c_void_p)(cb), 0)
    for h in out:
        if user32.GetDlgCtrlID(h) == 1148:
            return h
    return None


def set_clipboard(text):
    """CF_UNICODETEXT 写剪贴板；64 位下 GlobalAlloc/GlobalLock 必须显式
    restype=c_void_p，否则句柄被截断 → memmove NULL 崩溃（探针4 教训）。"""
    kernel32 = ctypes.windll.kernel32
    user32 = ctypes.windll.user32
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    if not user32.OpenClipboard(None):
        return False
    try:
        user32.EmptyClipboard()
        data = text + "\0"
        buf = kernel32.GlobalAlloc(0x42, len(data) * 2)   # MOVEABLE|ZEROINIT
        if not buf:
            return False
        p = kernel32.GlobalLock(buf)
        if not p:
            return False
        ctypes.memmove(p, data, len(data) * 2)
        kernel32.GlobalUnlock(buf)
        return bool(user32.SetClipboardData(13, buf))
    finally:
        user32.CloseClipboard()


def _hotkey(*vks):
    """真实 keybd_event 组合键（非投递：BM_CLICK/PostMessage Enter 都骗
    不过 IFileDialog，必须真实输入——探针4 结论）。"""
    user32 = ctypes.windll.user32
    for v in vks:
        user32.keybd_event(v, 0, 0, 0)
        time.sleep(0.05)
    for v in reversed(vks):
        user32.keybd_event(v, 0, 2, 0)
        time.sleep(0.05)


def _rect_center(hwnd):
    import ctypes.wintypes as wt
    r = wt.RECT()
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left + r.right) // 2, (r.top + r.bottom) // 2


def dialog_set_path(dlg_hwnd, path):
    user32 = ctypes.windll.user32
    # 文件名框固定 ctrl id=1148（探针实测）；对话框里还有搜索框等多个
    # Edit，EnumChildWindows 取第一个会设错框——「打开」自然没反应（W61 教训）
    edit = _find_name_edit(dlg_hwnd)
    if not edit:
        edit = _child_by_class(dlg_hwnd, "Edit")
    if not edit:
        return False, "找不到文件名 Edit"
    user32.SetWindowTextW(edit, path)
    # 回读校验：设错框/被拒时立即暴露，而不是等到「对话框未关闭」
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(edit, buf, 512)
    if os.path.basename(path) not in buf.value:
        return False, "文件名未写入: readback=%r" % buf.value
    return True, ""


def dialog_click_open(dlg_hwnd):
    user32 = ctypes.windll.user32
    BM_CLICK = 0x00F5          # 发给按钮本人：按钮再回父对话框一条带正确
    # id(IDOK=1) 的 WM_COMMAND。之前直发 WM_COMMAND 给对话框但 wParam
    # 填了 BN_CLICKED=0（应为 ID=1），对话框忽略——「打开」从未点成功（W61 教训）。
    for h in _all_buttons(dlg_hwnd):
        nid = user32.GetDlgCtrlID(h)
        if nid == 1:
            user32.PostMessageW(h, BM_CLICK, 0, 0)
            return True
    return False


def _all_buttons(parent_hwnd):
    user32 = ctypes.windll.user32
    out = []

    def cb(hwnd, _):
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buf, 256)
        if buf.value == "Button":
            out.append(hwnd)
        return True

    user32.EnumChildWindows(parent_hwnd,
                            ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p,
                                               ctypes.c_void_p)(cb), 0)
    return out


def add_via_dialog(pid, path):
    """真实输入路径（探针4 唯一走通的）：点中文件名框 → Ctrl+A → 剪贴板
    Ctrl+V → 真实 Enter。BM_CLICK / UIA invoke / 投递 Enter / 真鼠标点按钮
    都关不掉 IFileDialog（W61 探针2/3 教训）——回读通过但内部模型不吃
    WM_SETTEXT，必须真实键入让焦点+Enter 走模态循环。"""
    user32 = ctypes.windll.user32
    dlg = None
    t0 = time.time()
    while time.time() - t0 < 25 and dlg is None:
        dlg = find_file_dialog(pid)
        if dlg is None:
            time.sleep(0.3)
    if dlg is None:
        return False, "文件对话框未出现"
    time.sleep(0.4)
    got, msg = dialog_set_path(dlg, path)
    if not got:
        return False, msg
    edit = _find_name_edit(dlg)
    if not edit:
        return False, "找不到文件名 Edit"
    if not set_clipboard(path):
        return False, "剪贴板写入失败"
    user32.SetForegroundWindow(dlg)
    time.sleep(0.4)
    if user32.GetForegroundWindow() != dlg:
        return False, "对话框未到前台"
    cx, cy = _rect_center(edit)
    click_abs(cx, cy)                  # 真鼠标点中文件名框（可聚焦）
    time.sleep(0.2)
    _hotkey(0x11, 0x41)                # Ctrl+A 全选
    _hotkey(0x11, 0x56)                # Ctrl+V 粘贴真实路径
    time.sleep(0.4)
    user32.keybd_event(0x0D, 0, 0, 0)  # 真实 Enter（投递的 WM_KEYDOWN 无效）
    time.sleep(0.05)
    user32.keybd_event(0x0D, 0, 2, 0)
    t1 = time.time()
    while time.time() - t1 < 12:
        if find_file_dialog(pid) is None:
            return True, ""
        time.sleep(0.5)
    return False, "对话框未关闭"


def click_abs(x, y):
    user32 = ctypes.windll.user32
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.1)
    user32.mouse_event(0x0002, 0, 0, 0, 0)   # LEFTDOWN
    time.sleep(0.06)
    user32.mouse_event(0x0004, 0, 0, 0, 0)   # LEFTUP
    time.sleep(0.3)


# ---------------------------------------------------------------- controls
def pick_combo_item(combo, text):
    """展开下拉选中以 text 开头的项。下拉项标题带类型说明（如
    「JPEG XL（有损/无损·新一代）」，core.format_label），精确 title=
    text 永远匹配不上（W61 教训）——按前缀匹配。"""
    def _find(root):
        try:
            els = root.descendants()
        except Exception:
            return None
        for e in els:
            try:
                if e.element_info.control_type not in (
                        "ListItem", "Text", "MenuItem", "List"):
                    continue
                t = e.window_text() or ""
                if t.startswith(text):
                    return e
            except Exception:
                continue
        return None

    try:
        combo.expand()
    except Exception:
        try:
            combo.click_input()
        except Exception:
            pass
        try:
            send_keys("{F4}")
        except Exception:
            pass
    time.sleep(0.6)
    target = None
    search_roots = [combo]
    try:
        search_roots.append(combo.parent())
    except Exception:
        pass
    for root in search_roots:
        target = _find(root)
        if target is not None:
            break
    if target is None:
        for w in Desktop(backend="uia").windows():
            target = _find(w)
            if target is not None:
                break
    if target is None:
        return False
    try:
        target.click_input()
    except Exception:
        try:
            target.select()
        except Exception:
            return False
    time.sleep(0.6)
    return True


def chk_set(chk, want=True):
    """点一次勾选框；UIA 按钮无 Toggle，状态由调用方副作用反证。"""
    try:
        st = chk.iface_toggle.CurrentState if hasattr(chk, "iface_toggle") else None
    except Exception:
        st = None
    if st is not None and ((st == 1) == want):
        return True
    try:
        chk.click_input()
    except Exception:
        return False
    time.sleep(0.5)
    try:
        st = chk.iface_toggle.CurrentState if hasattr(chk, "iface_toggle") else None
    except Exception:
        st = None
    if st is not None:
        return (st == 1) == want
    return True    # 无 Toggle 模式时由调用方副作用验证


def spin_set(spin, value):
    try:
        spin.click_input()
    except Exception:
        return False
    time.sleep(0.25)
    send_keys("^a")
    time.sleep(0.15)
    send_keys(str(value))
    time.sleep(0.15)
    send_keys("{ENTER}")
    time.sleep(0.5)
    txt = (spin.window_text() or "").strip()
    # 读回可能是「5.00 MB」带单位（W61 教训：float("5.00 MB") 抛异常 → 假 FAIL）
    m = re.search(r"[-+]?\d+(?:\.\d+)?", txt)
    if not m:
        return False
    try:
        return abs(float(m.group(0)) - float(value)) < 1e-6
    except Exception:
        return False


def read_bar(mainw):
    """返回 (value, how) 或 (None, why)。"""
    bars = mainw.descendants(control_type="ProgressBar")
    if not bars:
        bars = [e for e in mainw.descendants()
                if "Progress" in (e.element_info.class_name or "")]
    if not bars:
        return None, "no-bar"
    el = bars[0]
    for pat in ("iface_range_value", "iface_value"):
        try:
            p = getattr(el, pat, None)
            if p is not None:
                return int(p.CurrentValue), pat
        except Exception:
            pass
    try:
        t = el.window_text() or ""
        m = re.search(r"(\d+)", t)
        if m:
            return int(m.group(1)), "text:%s" % t
    except Exception:
        pass
    return None, "unread"


# ---------------------------------------------------------------- utils
def find_new_out(exts, before, root):
    out = []
    for dp, _, fns in os.walk(root):
        for fn in fns:
            if fn.lower().endswith(exts):
                p = os.path.join(dp, fn)
                if os.path.getsize(p) > 0 and p not in before:
                    out.append(p)
    return sorted(out)


def snapshot_tree(root):
    s = set()
    for dp, _, fns in os.walk(root):
        for fn in fns:
            s.add(os.path.join(dp, fn))
    return s


def _jxl_magic_ok(path):
    try:
        with open(path, "rb") as f:
            h = f.read(12)
        if h[:2] == b"\xff\x0a":
            return True
        if h[4:8] == b"JXL " and h[8:12] == b"\x0d\x0a\x87\x0a":
            return True
        return False
    except Exception:
        return False


def dismiss_stray(pid):
    """杀任何冒出来的模态弹窗，返回其标题列表。"""
    killed = []
    for w in list(tops(pid)):
        try:
            t = w.window_text() or ""
            c = w.class_name() or ""
        except Exception:
            continue
        if ("#32770" in c or "Dialog" in c or "MessageBox" in c) and \
                ("Nkart" in t or "错误" in t or "失败" in t or "警告" in t):
            try:
                for b in w.descendants(control_type="Button"):
                    try:
                        if (b.window_text() or "").strip() in ("确定", "OK", "是", "Yes", "关闭", "Close"):
                            b.click_input()
                            killed.append(t)
                            time.sleep(0.6)
                            break
                    except Exception:
                        continue
            except Exception:
                pass
    return killed


def dump_windows(pid, tag):
    for w in tops(pid):
        try:
            t = w.window_text() or ""
            c = w.class_name() or ""
        except Exception:
            continue
        if t or "Dialog" in c:
            log("  win[%s] cls=%s title=%s" % (tag, c, t[:120]))
            try:
                for b in w.descendants(control_type="Button"):
                    bt = b.window_text() or ""
                    if bt:
                        log("    btn: %s" % bt[:60])
            except Exception:
                pass


def _scan_dialog(pid):
    for w in tops(pid):
        try:
            c = w.class_name() or ""
            t = w.window_text() or ""
        except Exception:
            continue
        if "#32770" in c or "Qt515QMessageBox" in c or "MessageBox" in c:
            return w, t
    return None, None


def wait_batch(pid, mainw, btn_go, src_root, before, timeout=1800):
    """等批完成；同时采样进度条（修①证据）+ 中途截图 + 弹窗扫描。"""
    t0 = time.time()
    samples = []          # (elapsed, value, n_out)
    first_out_t = None
    shot4 = False
    last_sizes = None
    stable_since = None
    last_dump = 0
    while time.time() - t0 < timeout:
        el = time.time() - t0
        outs = find_new_out((".jxl",), before, src_root)
        n_out = len(outs)
        if n_out and first_out_t is None:
            first_out_t = el
            log("first output at t+%.0fs: %s" % (el, os.path.basename(outs[0])))
        val, how = read_bar(mainw)
        if val is not None:
            if not samples or samples[-1][1] != val:
                samples.append((round(el, 1), val, n_out))
                log("  bar t+%ds = %d (%s, n_out=%d)" % (el, val, how, n_out))
        if not shot4 and el >= 8:
            shot("stage4_progress.png")
            shot4 = True
        killed = dismiss_stray(pid)
        if killed:
            bad("处理期冒出阻塞弹窗: %s" % killed)
            dump_windows(pid, "stray")
            return None, samples
        dlg, dtitle = _scan_dialog(pid)
        if dlg:
            bad("处理期阻塞对话框: %s" % dtitle)
            dump_windows(pid, "dlg")
            return None, samples
        try:
            btn_on = btn_go.is_enabled()
        except Exception:
            btn_on = False
        if btn_on and n_out >= 3:
            sizes = [os.path.getsize(p) for p in outs]
            if sizes == last_sizes:
                if stable_since and time.time() - stable_since >= 3:
                    log("batch done at t+%.0fs, %d outputs" % (el, n_out))
                    return outs, samples
            else:
                last_sizes = sizes
                stable_since = time.time()
        if el - last_dump >= 20:
            dump_windows(pid, "t+%ds" % int(el))
            last_dump = el
        time.sleep(1.0)
    return None, samples


# ---------------------------------------------------------------- main
def main():
    if os.path.exists(LOGFILE):
        os.remove(LOGFILE)
    os.makedirs(SRC, exist_ok=True)
    log("=== W61 exe smoke %s ===" % time.strftime("%F %T"))

    # 残留进程 —— W91 起改为「只查不杀」：跑前由外层先查进程并 ask_back，
    # 不许 taskkill 用户正开着的窗口（不许杀用户进程）。
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq NkartImageEditor.exe"],
                         capture_output=True, text=True).stdout or ""
    if "NkartImageEditor.exe" in out:
        bad("跑前发现 NkartImageEditor 进程，拒绝继续（先 ask_back）")
        return 1
    time.sleep(1)

    # 复制 3 张大 PNG 进证据目录（输出落源目录 = src\）
    for p in IMGS:
        dst = os.path.join(SRC, os.path.basename(p))
        if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(p):
            shutil.copy2(p, dst)
            log("copied %s (%.1f MB)" % (os.path.basename(p),
                                        os.path.getsize(dst) / 1048576))

    # ---- 静态断言 ------------------------------------------------------
    log("--- static asserts ---")
    if not os.path.isfile(EXE):
        bad("exe 不存在: %s" % EXE)
        return 1
    ok("exe 存在 %d bytes mtime=%s" % (os.path.getsize(EXE),
                                       time.strftime("%F %T", time.localtime(os.path.getmtime(EXE)))))
    np_dir = os.path.join(PROJ, "dist", "NkartImageEditor", "_internal", "numpy")
    np_init = os.path.join(np_dir, "__init__.py")
    # PyInstaller 把纯 Python 打进 PYZ，磁盘侧 numpy 只剩 .pyd——认两种形态
    np_pyd = []
    if os.path.isdir(np_dir):
        np_pyd = [f for _, _, fs in os.walk(np_dir)
                  for f in fs if f.endswith(".pyd")]
    if os.path.isdir(np_dir) and (os.path.exists(np_init) or np_pyd):
        ok("numpy 在 exe 侧 _internal\\numpy（pyd×%d）" % len(np_pyd))
    else:
        bad("numpy 缺失: dir=%s init=%s pyd=%d" % (
            os.path.isdir(np_dir), os.path.exists(np_init), len(np_pyd)))
    rd = os.path.join(PROJ, "dist", "NkartImageEditor", "README.txt")
    if os.path.isfile(rd):
        ok("README.txt 在 dist 根")
    else:
        bad("README.txt 不在 dist 根: %s" % rd)

    # ---- 修④ 日志 pre-state -------------------------------------------
    def read_if(p):
        try:
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                return f.read()
        except Exception:
            return None
    pre = {EXE_LOG: read_if(EXE_LOG), APPDATA_LOG: read_if(APPDATA_LOG)}
    for p, c in pre.items():
        log("pre-log %s: %s" % (p, "None(不存在)" if c is None else "%d chars" % len(c)))

    # ---- 启动 ----------------------------------------------------------
    env = dict(os.environ)
    env["NKART_NO_SETTINGS"] = "1"
    p = subprocess.Popen([EXE], env=env)
    log("launched pid=%d" % p.pid)
    mainw = None
    t0 = time.time()
    while time.time() - t0 < 40:
        mainw = find_main(p.pid)
        if mainw:
            break
        time.sleep(0.5)
    if not mainw:
        bad("主窗口未出现")
        dump_windows(p.pid, "nomain")
        p.terminate()
        return 1
    ok("主窗口 pid=%d" % p.pid)
    time.sleep(1.5)
    shot("stage1_main.png")

    # 队列空
    txts = [e.window_text() or "" for e in mainw.descendants()]
    if any("尚未添加" in t for t in txts):
        ok("队列空（尚未添加）")
    else:
        log("NOTE: 未见「尚未添加」，texts=%s" % [t for t in txts if t][:10])

    # ---- 修④ 日志 post（启动即写） ------------------------------------
    log("--- xiu4 log ---")
    fresh_path, fresh = None, None
    for path in (EXE_LOG, APPDATA_LOG):
        post = read_if(path)
        if post is None:
            continue
        pre_c = pre[path]
        if pre_c and post.startswith(pre_c):
            tail = post[len(pre_c):]
        else:
            tail = post
        if "启动" in tail:
            fresh_path, fresh = path, tail
            break
    if fresh_path and "frozen=True" in fresh:
        line = [l for l in fresh.splitlines() if "启动" in l]
        ok("修④ 新启动记录 @%s: %s" % (fresh_path, (line[-1] if line else fresh.strip())[:160]))
    elif fresh_path:
        bad("修④ 有新日志但无 frozen=True: %s | %s" % (fresh_path, fresh[-300:]))
    else:
        bad("修④ 两个候选路径都没有新「启动」记录")

    # ---- 添加 3 张 ------------------------------------------------------
    # 队列必须加 SRC 副本而非 Downloads 原图：输出落「源文件所在目录」，
    # 加原图 → 产物落 Downloads，而 wait_batch 盯 SRC → 永远找不到产物
    # （W61 教训：批成功也会超时 FAIL；另 Downloads 有 WinError 5 前科）
    src_imgs = [os.path.join(SRC, os.path.basename(x)) for x in IMGS]
    log("--- add 3 files ---")
    for img in src_imgs:
        btn = by_title(mainw, "添加文件")
        if not btn:
            bad("找不到「添加文件」")
            break
        done, msg = False, ""
        for attempt in range(2):        # 前台被抢/对话框慢：重试一次
            if not fg(mainw):
                log("NOTE: 主窗口抢不到前台（attempt %d）" % attempt)
            try:
                btn.click_input()
            except Exception:
                ButtonWrapper(btn.element_info).click()
            time.sleep(0.6)
            done, msg = add_via_dialog(p.pid, img)
            if done:
                break
            log("add retry (%s) after: %s" % (attempt, msg))
        if not done:
            bad("添加失败 %s: %s" % (os.path.basename(img), msg))
            dump_windows(p.pid, "addfail")
            break
        log("queued %s" % os.path.basename(img))
    time.sleep(1.5)
    shot("stage2_queue3.png")
    # 队列文本必须排除仍开着的文件对话框：UIA descendants 会把 owned 对话框
    # 当主窗子树遍历，从对话框文件列表匹配到 stem → 假 PASS（W61 教训）
    dlg = find_file_dialog(p.pid)
    parts = []
    for e in mainw.descendants():
        t = e.window_text() or ""
        if not t:
            continue
        h = getattr(getattr(e, "element_info", None), "handle", None)
        if dlg and h:
            try:
                if h == dlg or ctypes.windll.user32.IsChild(dlg, h):
                    continue
            except Exception:
                pass
        parts.append(t)
    txts = " || ".join(parts)
    if "尚未添加" in txts:
        bad("队列仍显示尚未添加")
    else:
        ok("队列已加载")
    for img in IMGS:
        stem = os.path.splitext(os.path.basename(img))[0]
        if stem in txts:
            ok("队列含 %s" % stem)
        else:
            bad("队列缺 %s" % stem)

    # ---- stage3 设置 ----------------------------------------------------
    log("--- stage3 settings ---")
    if not fg(mainw):
        log("NOTE: stage3 前台抢不到")
    # 格式：按「目标格式」标签同行取 ComboBox（W56 稳取法；盲取 combos[0] 会错）
    fmt = None
    lbl_fmt = by_title(mainw, "目标格式")
    if lbl_fmt is not None:
        fmt = near_row_ctl(mainw, lbl_fmt, "ComboBox")
    if not fmt:
        fmt = near_row(mainw, "JPEG XL", min_x=300) or by_title(mainw, "JPEG XL")
    if not fmt:
        combos = [e for e in mainw.descendants(control_type="ComboBox")]
        fmt = combos[0] if combos else None
    if not fmt:
        bad("找不到格式选择")
    else:
        if not pick_combo_item(fmt, "JPEG XL"):
            bad("选 JPEG XL 失败")
        else:
            ok("格式 = JPEG XL")

    tgt = near_row(mainw, "压到指定大小", min_x=0)
    if not tgt:
        bad("找不到「压到指定大小」")
    else:
        if not fg(mainw):
            log("NOTE: 勾选前抢不到前台")
        if not chk_set(tgt, True):
            bad("勾「压到指定大小」失败")
        else:
            ok("已勾「压到指定大小」")
    time.sleep(0.6)
    spins = [e for e in mainw.descendants(control_type="Spinner")
             if e.element_info.class_name == "QDoubleSpinBox"]
    if not spins:
        spins = [e for e in mainw.descendants(control_type="Spinner")]
    if not spins:
        spins = [e for e in mainw.descendants()
                 if "DoubleSpinBox" in (e.element_info.class_name or "")]
    if not spins:
        bad("找不到目标体积输入")
    else:
        sp = spins[0]
        if not sp.is_enabled():
            bad("目标体积输入未启用（勾选未生效？）")
        elif not fg(mainw):
            bad("spin 输入前抢不到前台")
        elif not spin_set(sp, TARGET_MB):
            bad("目标体积设 %s 失败（读回 %s）" % (TARGET_MB, sp.window_text()))
        else:
            ok("目标体积 = %s MB" % TARGET_MB)

    mq = by_title(mainw, "最高画质（不降画质）")
    if not mq:
        bad("找不到「最高画质（不降画质）」")
    else:
        if not fg(mainw):
            log("NOTE: 勾最高画质前抢不到前台")
        if not chk_set(mq, True):
            bad("勾「最高画质」失败")
        else:
            ok("已勾「最高画质（不降画质）」")
    time.sleep(0.5)
    shot("stage3_settings.png")

    # ---- stage4 批处理 --------------------------------------------------
    log("--- stage4 batch (3 big PNG -> JXL 5MB max_quality) ---")
    before = snapshot_tree(SRC)
    go = by_title(mainw, "开始处理")
    if not go:
        bad("找不到「开始处理」")
        return finish(p, mainw)
    if not fg(mainw):
        log("NOTE: 开始处理前抢不到前台")
    try:
        go.click_input()
    except Exception:
        ButtonWrapper(go.element_info).click()
    outs, samples = wait_batch(p.pid, mainw, go, SRC, before, timeout=1800)

    # 修① 断言
    log("--- xiu1 progress bar ---")
    if not samples:
        bad("修① 进度条全程读不到值")
    else:
        phase1 = [v for (t, v, n) in samples if n == 0]
        distinct1 = sorted(set(phase1))
        log("phase1(首个产物前) 采样 %d 个，取值 %s" % (len(phase1), distinct1))
        if len(phase1) < 5:
            bad("修① phase1 采样不足: %d" % len(phase1))
        elif len(distinct1) >= 2 or (distinct1 and distinct1[0] > 0):
            ok("修① 处理期进度条在动（phase1 取值 %s，不再恒 0）" % distinct1)
        else:
            bad("修① 处理期进度条恒为 %s（心跳没跑？）" % distinct1)
        # 批末定格 100
        finals = []
        for _ in range(3):
            v, how = read_bar(mainw)
            finals.append(v)
            time.sleep(1.5)
        log("批末条值 %s" % finals)
        if finals and all(v == 100 for v in finals if v is not None) and \
                None not in finals:
            ok("修① 批末停表定格 100（连续 %d 次）" % len(finals))
        else:
            bad("修① 批末条未定格 100: %s" % finals)

    if outs is None:
        bad("批处理未在超时内完成")
        return finish(p, mainw)

    # 状态栏（软证据）
    allt = " || ".join(t for t in
                       [e.window_text() or "" for e in mainw.descendants()] if t)
    if "成功 3 张" in allt:
        ok("状态栏: 成功 3 张")
    else:
        log("NOTE: 状态栏未见「成功 3 张」")

    # ---- stage5 任务详情（修③ message） --------------------------------
    log("--- xiu3 task detail ---")
    table = None
    try:
        tbls = mainw.descendants(control_type="Table")
        table = tbls[0] if tbls else None
    except Exception:
        table = None
    if table is None:
        tbls = [e for e in mainw.descendants()
                if "Table" in (e.element_info.class_name or "")]
        table = tbls[0] if tbls else None
    detail = by_title(mainw, "任务详情")
    msg_text = None
    if table is None:
        bad("找不到队列表格")
    elif not detail:
        bad("找不到「任务详情」按钮")
    else:
        if not fg(mainw):
            log("NOTE: 详情点击前抢不到前台")
        r = table.rectangle()
        # 先用 UIA 行元素选中（坐标点行可能落表头/行缝 → currentRow=-1，
        # app.py _show_selected_detail 直接 return「请先选中一行」，W61 教训）
        row_picked = False
        try:
            rows = table.descendants(control_type="DataItem") or \
                table.descendants(control_type="Row")
        except Exception:
            rows = []
        for it in rows:
            try:
                it.click_input()
                row_picked = True
                log("选行(UIA): %s" % (it.window_text() or "")[:60])
                break
            except Exception:
                continue
        if not row_picked:
            log("NOTE: UIA 选行失败，退回坐标点行")
        opened = False
        for dy in (40, 56, 72, 88):
            if not row_picked:
                click_abs(r.left + 150, r.top + dy)
                time.sleep(0.3)
            try:
                detail.click_input()
            except Exception:
                ButtonWrapper(detail.element_info).click()
            time.sleep(1.2)
            dws = [w for w in (find_detail_dlg(p.pid, mainw),) if w]
            if dws:
                opened = True
                break
            # 没弹：看状态栏是不是「请先在队列里选中一行」（选行没生效的旁证）
            try:
                st = [e.window_text() for e in mainw.descendants()
                      if "请先在队列" in (e.window_text() or "")]
                if st:
                    log("NOTE: 状态栏提示未选行 → 本轮选行无效，下轮坐标兜底")
                    row_picked = False
            except Exception:
                pass
        if not opened:
            bad("任务详情对话框未弹出")
            dump_windows(p.pid, "nodetail")
        else:
            d = dws[0]

            def dlg_texts(d):
                out = []
                try:
                    out.append(d.window_text() or "")
                except Exception:
                    pass
                for e in d.descendants():
                    try:
                        t = e.window_text() or ""
                    except Exception:
                        continue
                    if t:
                        out.append(t)
                return "\n".join(out)

            time.sleep(0.5)
            got = dlg_texts(d)
            if NEEDLE_3 not in got:
                # 展开「详细信息」
                expanded = False
                fg(mainw)          # 详情对话框是主窗口的模态子窗，拉前台再点
                for b in d.descendants(control_type="Button"):
                    bt = b.window_text() or ""
                    if "详" in bt or "etail" in bt.lower() or "Detail" in bt:
                        try:
                            b.click_input()
                            expanded = True
                            time.sleep(0.8)
                            break
                        except Exception:
                            pass
                got2 = dlg_texts(d)
                got = got + "\n@@@\n" + got2
                log("detail dialog after expand:\n%s" % got[:1200])
            shot("stage5_detail.png")
            if NEEDLE_3 in got:
                msg_text = got
                ok("修③ message 含覆盖说明「%s」" % NEEDLE_3)
            else:
                bad("修③ message 未见覆盖说明；dialog 文本:\n%s" % got[:1500])
            # 关闭（防呆：d 兜底成 mainw 时，descendants 里也有主窗标题栏
            # 「关闭」——点它会关主窗；这种情况只认 QMessageBox 自己的 Close）
            closed = False
            d_is_main = (getattr(d, "handle", None) ==
                         getattr(mainw, "handle", None))
            for b in d.descendants(control_type="Button"):
                bt = (b.window_text() or "").strip()
                if bt in ("Close", "确定", "OK") or \
                   (bt == "关闭" and not d_is_main):
                    try:
                        b.click_input()
                        closed = True
                        break
                    except Exception:
                        pass
            if not closed:
                try:
                    d.type_keys("{ESC}")
                except Exception:
                    pass
            time.sleep(0.8)
            if find_detail_dlg(p.pid, mainw):
                log("NOTE: 详情对话框仍在，再 ESC")
                send_keys("{ESC}")
                time.sleep(0.6)

    # ---- stage6 产物断言 ------------------------------------------------
    log("--- outputs ---")
    finals = find_new_out((".jxl",), before, SRC)
    if len(finals) != 3:
        bad("产物数 %d != 3: %s" % (len(finals),
                                    [os.path.basename(f) for f in finals]))
    for f in finals:
        sz = os.path.getsize(f)
        magic = _jxl_magic_ok(f)
        line = "%s  %d bytes (%.2f MB)  magic=%s" % (
            os.path.basename(f), sz, sz / 1048576, "ok" if magic else "BAD")
        if sz <= TARGET_BYTES:
            ok(line + "  ≤5MB")
        else:
            bad(line + "  超 5MB")
        if not magic:
            bad("JXL 魔数非法: %s" % f)
    shot("stage6_final.png")

    return finish(p, mainw)


def finish(p, mainw):
    log("--- close ---")
    try:
        user32 = ctypes.windll.user32
        hwnd = mainw.handle
        user32.PostMessageW(hwnd, 0x0010, 0, 0)   # WM_CLOSE
    except Exception as e:
        log("close post fail: %r" % e)
    rc = None
    t0 = time.time()
    while time.time() - t0 < 20:
        try:
            rc = p.wait(timeout=1)
            break
        except Exception:
            # 可能有退出确认框
            dws = [w for w in tops(p.pid)
                   if w.class_name() and ("Dialog" in w.class_name()
                                          or "MessageBox" in w.class_name())]
            if dws:
                dump_windows(p.pid, "exitconfirm")
                for b in dws[0].descendants(control_type="Button"):
                    bt = (b.window_text() or "").strip()
                    if bt in ("确定", "退出", "是", "Yes", "OK"):
                        try:
                            b.click_input()
                        except Exception:
                            pass
                        break
            time.sleep(0.5)
    if rc is None:
        bad("未能干净退出，强杀")
        p.terminate()
        try:
            p.wait(timeout=5)
        except Exception:
            subprocess.run(["taskkill", "/F", "/PID", str(p.pid)],
                           capture_output=True)
        rc = "killed"
    else:
        if rc == 0:
            ok("干净退出 rc=0")
        else:
            bad("退出码 %s" % rc)

    log("")
    if fails:
        log("RESULT: FAILS(%d)" % len(fails))
        for f in fails:
            log("  - %s" % f)
        return 1
    log("RESULT: ALL PASS")
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except Exception as e:
        import traceback
        traceback.print_exc()
        log("EXCEPTION: %r" % e)
        code = 1
    sys.exit(code)

