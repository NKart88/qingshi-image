# -*- coding: utf-8 -*-
"""只读盘点 HKCU\\Software\\Classes 下 NkartImageEditor.* 残留（不写不改）。"""
import winreg

BASE = r"Software\Classes"


def subkeys(key):
    out, i = [], 0
    while True:
        try:
            name = winreg.EnumKey(key, i)
        except OSError:
            break
        out.append(name)
        i += 1
    return out


def values(key):
    out, i = [], 0
    while True:
        try:
            n, v, t = winreg.EnumValue(key, i)
        except OSError:
            break
        out.append((n, v, t))
        i += 1
    return out


def walk(path, depth=0, limit=3):
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path)
    except OSError as e:
        print("  (打不开 %s: %s)" % (path, e))
        return
    with k:
        vals = values(k)
        if vals:
            for n, v, t in vals:
                print("  %s%s = %r" % ("  " * depth, n, v))
        if depth < limit:
            for s in subkeys(k):
                print("  %s[%s]" % ("  " * depth, s))
                walk(path + "\\" + s, depth + 1, limit)


print("=== 1) 顶层 NkartImageEditor.* 键 ===")
root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, BASE)
names = subkeys(root)
root.Close()
hits = [n for n in names if n.lower().startswith("nkartimageeditor")]
print("命中 %d 个: %s" % (len(hits), sorted(hits)))
for n in sorted(hits):
    print("[%s]" % n)
    walk(BASE + "\\" + n)

print()
print("=== 2) .ext\\OpenWithProgids 中的 Nkart 值 ===")
owp = 0
root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, BASE)
exts = [n for n in subkeys(root) if n.startswith(".")]
root.Close()
for ext in exts:
    p = BASE + "\\" + ext + "\\OpenWithProgids"
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, p)
    except OSError:
        continue
    with k:
        for n, v, t in values(k):
            if n.lower().startswith("nkartimageeditor"):
                print("  %s\\OpenWithProgids :: %s = %r" % (ext, n, v))
                owp += 1
print("owp 命中 = %d" % owp)

print()
print("=== 3) Applications\\NkartImageEditor.exe ===")
try:
    k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, BASE + r"\Applications\NkartImageEditor.exe")
    with k:
        print("  存在，子键: %s，值: %s" % (subkeys(k), values(k)))
except OSError as e:
    print("  不存在 (%s)" % e)

print()
print("=== 4) 卸载项 ===")
u = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{7C2E9A64-5B1F-4E33-9A0D-NkartImageEditor01}_is1"
try:
    k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, u)
    with k:
        for n, v, t in values(k):
            if n in ("DisplayName", "DisplayVersion", "InstallDate", "Inno Setup: Selected Tasks",
                     "InstallLocation", "UninstallString"):
                print("  %s = %r" % (n, v))
except OSError as e:
    print("  不存在 (%s)" % e)
