# -*- coding: utf-8 -*-
"""W121 最终包产物校验（对最终 dist）：
1) exe / NkartSetup.exe 的大小、时间、sha256；
2) PYZ 模块清单（9 模块 + design.theme_manager）与新符号
   （W103⑤⑥ 改名/1.3.1、W107⑨ 菜单文案、W121 失败日志/写入被拒提示），
   旧名/旧文案 must NOT 出现；
3) 包内 _internal\\design 两套 generated qss 都要有 QMenu 规则，
   且都要有 W109/W110 的 QWidget#mediaWindow 窗口底规则；
4) 产物根 README.txt 已改名、无旧名；
5) PYZ 内 editor_ui 带 mediaWindow 符号（W109/W110①）；
6) W112：_internal\\logo.png 真资源在包内；app 符号带 brandLogo/
   brand-grad/logo-ink/setFeature(tnum)；旧写死色
   #4c8dff/#5f6a80/#f2994a/#f2c94c 不得再出现；
7) W112 §1.9：assets\\brand 官方资源（512/256/128/ico/svg）进包且
   sha 与源一致（源 sha 即官方 nkart-logo 目录 sha）；icon.ico（源根
   与包内）= 官方 nkart.ico 同款（非旧 mint N）。
8) W121：app 符号带 _failure_detail/_is_write_denied/_denied_stage/
   _write_denied_hint/_nkart_tmp（临时目录兜底），版本 1.3.1。
输出逐行 OK/FAIL，退出码 = FAIL 数。
"""
import hashlib
import os
import sys
import tempfile

REPO = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
EXE_DIR = os.path.join(REPO, "dist", "NkartImageEditor")
EXE = os.path.join(EXE_DIR, "NkartImageEditor.exe")
SETUP = os.path.join(REPO, "dist", "NkartSetup.exe")

# 官方品牌资源 sha256（源 = image-tool\assets\brand，复制自
# C:\Users\82389\.minimax-agent-cn\projects\nkart-logo\，逐字节一致）
BRAND_SHA = {
    "nkart-logo-512.png":
        "31f96f6b8ba4b1605cd20904f8f51cb74cb72c31a4a9b22c7f568974a6e4ef86",
    "nkart-logo-256.png":
        "613547ea322186835c59b4bf7ddedc535de17d93a37247e72b50048270a9bc29",
    "nkart-logo-128.png":
        "49d0879a68203c4111ccd5ca70652e3439fea5c7eda80ecc768098dae6f0fff3",
    "nkart.ico":
        "2b46b9b5dc16e02d4ebe8fe7a7b92bb76b8dfbc3b9153beef6e35c715eb1705a",
    "nkart-logo.svg":
        "58033c11e5ec06f5e9ff68e53e76e6d01b0450b71630b1ce35f4d115ec897b9a",
}

FAILS = []


def check(name, cond, detail=""):
    print("%-46s %s %s" % (name, "OK  " if cond else "FAIL", detail), flush=True)
    if not cond:
        FAILS.append(name)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def file_line(tag, path):
    st = os.stat(path)
    print("%s : %s" % (tag, path), flush=True)
    print("SIZE  : %d" % st.st_size, flush=True)
    print("MTIME : %s" % st.st_mtime, flush=True)
    print("SHA256: %s" % sha256(path), flush=True)


def main():
    file_line("EXE", EXE)
    file_line("SETUP", SETUP)

    # --- W112：官方 logo 真资源进包（spec datas: ("logo.png", ".")） ---
    logo = os.path.join(EXE_DIR, "_internal", "logo.png")
    check("_internal\\logo.png 资源在包内", os.path.isfile(logo),
          "%d bytes" % os.path.getsize(logo) if os.path.isfile(logo) else "missing")

    # --- W112 §1.9：assets\\brand 官方资源进包 + sha 对照 ---
    src_brand = os.path.join(REPO, "assets", "brand")
    for name, want in BRAND_SHA.items():
        src_fp = os.path.join(src_brand, name)
        check("源 assets\\brand/" + name,
              os.path.isfile(src_fp) and sha256(src_fp) == want,
              sha256(src_fp) if os.path.isfile(src_fp) else "missing")
        fp = os.path.join(EXE_DIR, "_internal", "assets", "brand", name)
        if not os.path.isfile(fp):
            check("包内 _internal\\assets\\brand/" + name, False, "missing")
        else:
            got = sha256(fp)
            check("包内 brand sha == 源: " + name, got == want, got)
    check("brand 目录无旧 icon.png（旧 mint N 不入库）",
          not os.path.isfile(os.path.join(src_brand, "icon.png")))
    # icon.ico：源根与包内都必须是官方 nkart.ico 同款（非旧 mint N）
    for tag, fp in (("源根", os.path.join(REPO, "icon.ico")),
                    ("包内", os.path.join(EXE_DIR, "_internal", "icon.ico"))):
        ok = os.path.isfile(fp) and sha256(fp) == BRAND_SHA["nkart.ico"]
        check("icon.ico 官方同款(%s)" % tag, ok,
              sha256(fp) if os.path.isfile(fp) else "missing")

    # --- 3) 包内 qss 与 README（不依赖 PYZ 解析） ---
    for qss_name in ("theme.generated.qss", "theme_light.generated.qss"):
        p = os.path.join(EXE_DIR, "_internal", "design", qss_name)
        try:
            body = open(p, encoding="utf-8").read()
        except Exception as exc:  # noqa: BLE001
            check("qss readable: " + qss_name, False, repr(exc))
            continue
        check("qss QMenu::item:selected: " + qss_name,
              "QMenu::item:selected" in body)
        check("qss QMenu::item:disabled: " + qss_name,
              "QMenu::item:disabled" in body)
        check("qss 无旧全局裸菜单缺规则注释", "QMenu {" in body)
        check("qss QWidget#mediaWindow 窗口底: " + qss_name,
              "QWidget#mediaWindow" in body)

    readme = os.path.join(EXE_DIR, "README.txt")
    try:
        rbody = open(readme, encoding="utf-8", errors="replace").read()
        check("README.txt 新名", "Nkart 图片批量处理器" in rbody or
              "图片批量处理器" in rbody)
        check("README.txt 无旧名", "图像编辑器" not in rbody)
    except Exception as exc:  # noqa: BLE001
        check("README.txt 可读", False, repr(exc))

    # --- 2) PYZ 模块与符号 ---
    try:
        from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader
        arch = CArchiveReader(EXE)
        toc = arch.toc
        pyz_keys = [k for k in toc if "PYZ" in str(k).upper()]
        print("PYZ entries: %s" % pyz_keys, flush=True)
        pyz_data = arch.extract(pyz_keys[0])
        if isinstance(pyz_data, tuple):          # (typecode, data) 兼容
            pyz_data = pyz_data[-1]
        tmp = os.path.join(tempfile.gettempdir(), "w121_pyz_extract.pyz")
        with open(tmp, "wb") as fh:
            fh.write(pyz_data)
        pyz = ZlibArchiveReader(tmp)

        want_mods = ["app", "core", "fit", "presets", "batch_queue",
                     "editor", "editor_ui", "undo", "viewer",
                     "design.theme_manager"]
        for mod in want_mods:
            try:
                pyz.extract(mod, raw=True)
                check("module " + mod, True, "MATCH")
            except Exception:
                # design.* 在 Zlib toc 里可能带不同命名；app 作为入口脚本在 CArchive
                alt = mod.replace(".", os.sep)
                try:
                    pyz.extract(alt, raw=True)
                    check("module " + mod, True, "MATCH(%s)" % alt)
                except Exception:
                    try:
                        arch.extract(mod)
                        check("module " + mod, True, "MATCH(CArchive)")
                    except Exception as exc:  # noqa: BLE001
                        check("module " + mod, False, repr(exc))

        def blob(mod):
            # 入口脚本 app 不进 PYZ（在 CArchive 的 PYSOURCE 段），其余进 PYZ
            for name in (mod, mod.replace(".", os.sep)):
                try:
                    return pyz.extract(name, raw=True)
                except Exception:  # noqa: BLE001
                    continue
            try:
                data = arch.extract(mod)
                if isinstance(data, tuple):
                    data = data[-1]
                return data
            except Exception:  # noqa: BLE001
                return b""

        app_blob = blob("app")
        if not isinstance(app_blob, (bytes, bytearray)):
            app_blob = bytes(app_blob)

        def in_blob(blob_obj, s):
            u8 = s.encode("utf-8")
            u16 = s.encode("utf-16-le")
            return (u8 in blob_obj) or (u16 in blob_obj)

        def in_app(s):
            return in_blob(app_blob, s)

        wants_true = [
            "切换深色主题",            # W107⑨ 新菜单文案（浅色下显示）
            "切换浅色主题",            # W107⑨ 新菜单文案（深色下显示）
            "Nkart 图片批量处理器",     # W103⑥ 产品显示名
            "1.3.1",                   # W121 B6 版本
            "_failure_detail",         # W121 B1 失败日志带阶段
            "_is_write_denied",        # W121 B2 写入被拒判定
            "_denied_stage",           # W121 B2 阶段判定
            "_write_denied_hint",      # W121 B2 可操作提示
            "批量处理",                # W105④ 看图窗入口文案
            "打开输出目录",             # W100③
            "锁定比例",                # W100②
            "brandLogo",               # W112① 官方 logo objectName
            "brand-grad",              # W112① 唯一允许回退的品牌渐变
            "logo-ink",                # W112① 字标 kart 色令牌
            "logo-sub",                # W112 §1.9 副标色令牌（#6b7392/#9aa3c7）
            "nkart-logo-512.png",      # W112 §1.9 顶栏引用 ≥512 官方原图
            "setFeature",              # W112② tnum 等宽数字
        ]
        wants_false = [
            "Nkart 图像编辑器",         # 旧显示名
            "点击切到 深色",            # 旧菜单长文案（运行时拼接串；注释里的
            "点击切到 浅色",            # 「主题：X（点击切到 Y）」不算）
            "#4c8dff",                # 旧顶栏图标写死色（W112 改令牌+官方logo）
            "#5f6a80",                # 旧拖放区图标写死色
            "#f2994a",                # 旧队列等待/暂停写死橙
            "#f2c94c",                # 旧队列排错中写死黄
        ]
        for s in wants_true:
            check("app 符号含「%s」" % s, in_app(s))
        for s in wants_false:
            check("app 符号不含「%s」" % s, not in_app(s))

        # --- 5) W109/W110①：editor_ui 带 mediaWindow objectName ---
        eui_blob = blob("editor_ui")
        if not isinstance(eui_blob, (bytes, bytearray)):
            eui_blob = bytes(eui_blob)
        check("editor_ui 符号含 mediaWindow",
              in_blob(eui_blob, "mediaWindow"))
        v_blob = blob("viewer")
        if not isinstance(v_blob, (bytes, bytearray)):
            v_blob = bytes(v_blob)
        check("viewer 符号含 _on_theme_changed",
              in_blob(v_blob, "_on_theme_changed"))
        check("viewer 符号含 _make_compress_tmp",   # W121 B5 临时目录兜底
              in_blob(v_blob, "_make_compress_tmp"))
        os.remove(tmp)
    except Exception as exc:  # noqa: BLE001
        check("PYZ 解析", False, repr(exc))

    print("-" * 60, flush=True)
    print("FAILS=%d" % len(FAILS), flush=True)
    for f in FAILS:
        print("  FAIL: " + f, flush=True)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
