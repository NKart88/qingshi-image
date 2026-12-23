# -*- coding: utf-8 -*-
r"""W234 探针：确认 1.4.1 包内 PYZ 的 editor_ui / viewer 是 HEAD 代码
（w134_exe_check 的 1.3.4 符号 add_dock_widget 在 W224 起已从 editor_ui 移到
viewer.py 的 ImageViewer，故那条断言过期；此处改用 W224/W229/W233 新符号核验）。
"""
import os
import sys
import tempfile

from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader

REPO = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
EXE = os.path.join(REPO, "dist_141", "QingshiImage", "QingshiImage.exe")

arch = CArchiveReader(EXE)
keys = [k for k in arch.toc if "PYZ" in str(k).upper()]
data = arch.extract(keys[0])
if isinstance(data, tuple):
    data = data[-1]
tmp = os.path.join(tempfile.gettempdir(), "w234_probe.pyz")
with open(tmp, "wb") as fh:
    fh.write(data)
pyz = ZlibArchiveReader(tmp)


def blob(mod):
    for name in (mod, mod.replace(".", os.sep)):
        try:
            return pyz.extract(name, raw=True)
        except Exception:  # noqa: BLE001
            continue
    data = arch.extract(mod)
    if isinstance(data, tuple):
        data = data[-1]
    return data


fails = []
checks = [
    ("editor_ui", ["btn_batch", "lbl_dirty", "_enter_batch",
                   "_restore_after_batch", "_PendingBar", "_done_edit",
                   "_strip_host", "save_then", "is_dirty"]),
    ("viewer", ["act_convert", "act_compress", "act_print",
                "open_pdf", "pagePointSize", "_build_more_menu",
                "add_dock_widget"]),
    ("app", ["_run_health_prepass"]),
]
for mod, want in checks:
    b = blob(mod)
    for s in want:
        ok = s.encode("utf-8") in b
        print("%-10s %-22s %s" % (mod, s, "OK" if ok else "MISSING"))
        if not ok:
            fails.append((mod, s))
print("W234 PROBE %s (%d missing)" % ("PASS" if not fails else "FAIL", len(fails)))
sys.exit(0 if not fails else 1)
