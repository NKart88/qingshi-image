# -*- coding: utf-8 -*-
"""W121 A1 探针：冻结 exe 侧 TEMP 写入确认。

启动**复制到 %TEMP% 的 dist 副本**（NKART_NO_SETTINGS=1，不动用户设置），
带小图参数 → 看图窗点「压缩」→ 压缩对话框点「压缩…」→ 记录：
  1) nkart_compress_* 新建目录落在哪（exe 目录 / %TEMP% / LOCALAPPDATA\\Nkart\\tmp）；
  2) 对话框结果文案（成功态 / QMessageBox「压缩失败」全文）；
  3) 该实例 nkart.log 尾部。
只管理本脚本启动的 PID。F: 探针目录写入单独阶段（A1b），本脚本不写 F:。
"""
import glob
import os
import shutil
import subprocess
import sys
import time

from pywinauto import Desktop

# A1 默认用 %TEMP% 复制副本；A2 传安装副本目录作 argv[1]（同 sha 对照）
EXE_DIR = (sys.argv[1] if len(sys.argv) > 1 else
           os.path.join(os.environ["TEMP"], "w121_dist", "NkartImageEditor"))
EXE = os.path.join(EXE_DIR, "NkartImageEditor.exe")
PNG = os.path.join(os.environ["TEMP"], "w121_probe", "small.png")
TEMP_ROOT = os.environ.get("TEMP", "")
LOCAL_TMP = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Nkart", "tmp")
LOGS = []

fails = []


def log(s):
    print(s, flush=True)
    LOGS.append(s)


def scan_tmp_dirs(tag):
    """找 nkart_compress_* 目录，按位置分组返回 {位置: [路径...]}。"""
    found = {}
    roots = [("exe_dir", EXE_DIR),
             ("temp_root", TEMP_ROOT),
             ("localapp_nkart_tmp", LOCAL_TMP),
             ("cwd", os.getcwd())]
    for name, root in roots:
        if not root or not os.path.isdir(root):
            continue
        hits = glob.glob(os.path.join(root, "nkart_compress_*"))
        if hits:
            found[name] = hits
    log("[%s] nkart_compress_* scan: %s" % (
        tag, {k: v for k, v in found.items()} or "NONE"))
    return found


def clear_old_tmp():
    """启动前清掉历史残留（本机自己的探针痕迹），保证 scan 只看本次新建。
    安装副本目录（A2）不许动——只清 TEMP 与 LOCALAPPDATA 下的。"""
    roots = [TEMP_ROOT, LOCAL_TMP]
    if EXE_DIR.lower().startswith(TEMP_ROOT.lower()):
        roots.insert(0, EXE_DIR)
    for root in roots:
        if not root:
            continue
        for d in glob.glob(os.path.join(root, "nkart_compress_*")):
            try:
                shutil.rmtree(d, ignore_errors=True)
                log("cleared old %s" % d)
            except Exception as e:  # noqa: BLE001
                log("clear fail %s: %r" % (d, e))


def read_instance_log():
    for p in (os.path.join(EXE_DIR, "logs", "nkart.log"),
              os.path.join(os.environ.get("LOCALAPPDATA", ""),
                           "Nkart", "logs", "nkart.log")):
        if os.path.isfile(p) and os.path.getmtime(p) > time.time() - 600:
            try:
                with open(p, encoding="utf-8", errors="replace") as f:
                    tail = f.readlines()[-12:]
                log("log %s尾部:" % p)
                for ln in tail:
                    log("  | " + ln.rstrip())
            except Exception as e:  # noqa: BLE001
                log("log read fail %s: %r" % (p, e))


def close_proc(p, grace=8.0):
    if p.poll() is not None:
        return "already_exit:%s" % p.poll()
    try:
        p.terminate()
        t0 = time.time()
        while p.poll() is None and time.time() - t0 < grace:
            time.sleep(0.3)
        if p.poll() is None:
            p.kill()
            time.sleep(1)
        return "killed" if p.poll() is None else "closed:%s" % p.poll()
    except Exception as e:  # noqa: BLE001
        return "close_err:%r" % e


def main():
    if not os.path.isfile(EXE):
        log("MISSING exe: %s" % EXE)
        return 2
    clear_old_tmp()

    env = dict(os.environ)
    env["NKART_NO_SETTINGS"] = "1"
    p = subprocess.Popen([EXE, PNG], cwd=EXE_DIR, env=env)
    log("launched pid=%d exe=%s" % (p.pid, EXE))
    d = Desktop(backend="uia")

    # 1) 等看图窗
    vw = None
    deadline = time.time() + 90
    while time.time() < deadline:
        if p.poll() is not None:
            log("FAIL exe早期退出 code=%s" % p.poll())
            fails.append("exe early exit")
            return 1
        for w in d.windows():
            try:
                if w.process_id() == p.pid and "看图" in (w.window_text() or ""):
                    vw = w
                    break
            except Exception:  # noqa: BLE001
                continue
        if vw:
            break
        time.sleep(0.5)
    if vw is None:
        log("FAIL 看图窗未出现(90s)")
        fails.append("viewer no show")
        return 1
    log("viewer: %s" % vw.window_text())
    time.sleep(1.5)

    # 2) 点「压缩」→ 压缩对话框（UIAWrapper 无 child_window，用 descendants 过滤）
    btn = None
    for b in vw.descendants(control_type="Button"):
        if (b.window_text() or "").strip() == "压缩":
            btn = b
            break
    if btn is None:
        log("FAIL 找不到「压缩」按钮: %s" % [
            (x.window_text() or "") for x in vw.descendants(control_type="Button")])
        fails.append("compress button not found")
        return 1
    btn.click_input()
    log("clicked 压缩")

    # Qt 把带 parent 的 QDialog 暴露成主窗 UIA 子树（w61 教训），top-level
    # 枚举看不到「图片压缩」——在看图窗 descendants 里找。
    def find_go():
        for el in vw.descendants():
            try:
                if (el.window_text() or "").strip() == "压缩…":
                    return el
            except Exception:  # noqa: BLE001
                continue
        return None

    go = None
    dlg = None
    deadline = time.time() + 30
    while time.time() < deadline and go is None:
        go = find_go()
        if go is None:
            time.sleep(0.5)
    if go is None:
        # 顶层再兜一轮（万一 Qt 版本把它当独立窗）
        for i in range(4):
            for w in d.windows():
                try:
                    if w.process_id() == p.pid and \
                            (w.window_text() or "") == "图片压缩":
                        dlg = w
                        break
                except Exception:  # noqa: BLE001
                    continue
            if dlg:
                break
            time.sleep(1)
    log("go found=%s dlg=%s" % (go is not None, dlg is not None))
    if go is None and dlg is None:
        # 诊断：列出看图窗内所有 Button/Window 文本
        try:
            log("vw buttons: %s" % [
                (x.window_text() or "") for x in
                vw.descendants(control_type="Button")])
            log("vw windows: %s" % [
                (x.window_text() or "") for x in
                vw.descendants(control_type="Window")])
        except Exception as e:  # noqa: BLE001
            log("diag err %r" % e)
        fails.append("compress dialog not found")
        return 1

    if dlg is None:
        # 对话框挂在看图窗 UIA 子树：包一层同源取按钮（前面已找到 go）
        log("dialog via viewer subtree, go=%r" % (go.window_text() if go else None))
    else:
        log("dialog: %s" % dlg.window_text())
    time.sleep(0.5)

    # 3) 点「压缩…」执行（同步跑，跑完按钮变「导出」或弹失败框）
    # 容器：独立对话框窗 or 看图窗 UIA 子树（Qt QDialog 挂 parent 时）
    cont = dlg if dlg is not None else vw
    if go is None:
        for b in cont.descendants(control_type="Button"):
            if (b.window_text() or "").strip() == "压缩…":
                go = b
                break
    if go is None:
        log("FAIL 找不到「压缩…」按钮: %s" % [
            (x.window_text() or "") for x in cont.descendants(control_type="Button")])
        fails.append("go button not found")
        return 1
    go.click_input()
    log("clicked 压缩…")

    outcome = None
    detail = ""
    deadline = time.time() + 120
    while time.time() < deadline:
        # 失败 QMessageBox（标题「压缩失败」）——同样可能在子树里
        for holder in (d.windows(), vw.descendants(control_type="Window")):
            for w in holder:
                try:
                    t = w.window_text() or ""
                    if "压缩失败" in t:
                        body = ""
                        try:
                            edits = w.descendants(control_type="Text")
                            body = " || ".join(
                                (e.window_text() or "") for e in edits
                                if (e.window_text() or "").strip())
                        except Exception:  # noqa: BLE001
                            pass
                        outcome, detail = "FAILED_MSGBOX", body or t
                        break
                except Exception:  # noqa: BLE001
                    continue
            if outcome:
                break
        if outcome:
            break
        # 成功态：主按钮变「导出」
        try:
            has_export = any(
                (x.window_text() or "").strip() == "导出"
                for x in cont.descendants(control_type="Button"))
            if has_export:
                try:
                    lbls = cont.descendants(control_type="Text")
                    detail = " || ".join(
                        (x.window_text() or "") for x in lbls
                        if (x.window_text() or "").strip())
                except Exception:  # noqa: BLE001
                    pass
                outcome = "SUCCESS"
                break
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.5)
    if outcome is None:
        outcome, detail = "TIMEOUT", ""
    log("outcome=%s detail=%s" % (outcome, detail))
    if outcome != "SUCCESS":
        fails.append("compress:%s" % outcome)

    # 4) 关键证据：nkart_compress_* 落点（趁对话框还开着、目录未清理）
    found = scan_tmp_dirs("after_run")
    if outcome == "SUCCESS":
        if not found:
            fails.append("temp dir not found after success")
        else:
            locs = sorted(found.keys())
            log("TEMP_LOCATION=%s" % locs)
            if locs == ["temp_root"]:
                log("结论：TEMP 可写（nkart_compress_* 落系统 TEMP 根）")
            elif "exe_dir" in locs:
                log("结论：系统 TEMP 对该 exe 不可写，回退到了 exe 目录"
                    "（与用户现场 probe.bin 落 dist 目录一致）")
    read_instance_log()

    # 5) 清理：关对话框（ESC）→ 关看图窗 → 只杀本脚本的 PID
    try:
        cont.set_focus()
        from pywinauto.keyboard import send_keys
        send_keys("{ESC}")
        time.sleep(1)
    except Exception as e:  # noqa: BLE001
        log("dialog close note: %r" % e)
    log("cleanup -> %s" % close_proc(p))
    time.sleep(1)
    # 对话框关闭会 _cleanup_tmp，确认无残留
    leftover = scan_tmp_dirs("final")

    print("\n".join(LOGS))
    print("A1_FAILS=%d %s" % (len(fails), fails))
    print("W121_A1 %s" % ("PASS" if not fails else "FAIL"))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
