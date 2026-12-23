# -*- coding: utf-8 -*-
"""W123 最终包产物校验（对 W122 打包目录 dist_w124）：

在 W121 的 8 项基础上追加 W122 专项：

9) app 符号：版本 1.3.2（且不再含 1.3.1）、W121 旧符号仍在（回归）；
10) viewer 符号：压缩已改后台线程——
    _CompressThread / _run_async / _LIVE_THREADS / _shutdown_threads /
    request_cancel / aboutToQuit / _cancel_event / _on_thread_finished；
11) core 符号：探测改内存会话——_ProbeSession / encode_size /
    _remap_progress / _buf_size / session=session；
12) 包内 README.txt 与 qss 规则不回归。

说明：W122 不覆盖线上 dist\\NkartImageEditor（用户实例正在占用该目录），
产物落在 dist_w124\\，安装包用 iscc /DSourceDir=dist_w124\\NkartImageEditor
/O dist_w124 生成到同目录。

输出逐行 OK/FAIL，退出码 = FAIL 数。
"""
import hashlib
import os
import re
import sys
import tempfile

REPO = r"C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool"
# W259：1.4.3 独立产物目录 dist_143（dist_141/142 旧包原样留档）
PKG_DIR = os.environ.get("QINGSHI_PKG_DIR") or os.path.join(REPO, "dist_143")
EXE_DIR = os.path.join(PKG_DIR, "QingshiImage")
EXE = os.path.join(EXE_DIR, "QingshiImage.exe")
SETUP = os.path.join(PKG_DIR, "QingshiSetup-1.4.3.exe")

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
    # W170 P1-2：关于页竖版定稿（2026-12-22 21:34 素材，560x724 透明底，
    # 图内含副标「图片批量处理器」；浅/深配对按主题选图）
    "lockup-v-light.png":
        "24d2b912720b30a5ffc1530c6730b16c78267d7f3f5deaf171f6a9f3b54a62f7",
    "lockup-v-dark.png":
        "12e9edd3d935bb77b6e920eee7c9c22f3783955518b89e79e6e4831c162195b4",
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


def file_version(path):
    """返回 (file_version, product_version) 四段元组；失败返回 (None, None)。"""
    import ctypes
    from ctypes import wintypes
    ver = ctypes.windll.version
    size = ver.GetFileVersionInfoSizeW(path, None)
    if not size:
        return None, None
    buf = ctypes.create_string_buffer(size)
    if not ver.GetFileVersionInfoW(path, 0, size, buf):
        return None, None
    ptr = ctypes.c_void_p()
    ln = wintypes.UINT()
    if not ver.VerQueryValueW(buf, "\\", ctypes.byref(ptr), ctypes.byref(ln)):
        return None, None
    if ln.value < 52:
        return None, None
    info = ctypes.cast(ptr, ctypes.POINTER(wintypes.DWORD * 13)).contents
    fms, fls = info[2], info[3]
    pms, pls = info[4], info[5]
    fv = ((fms >> 16) & 0xFFFF, fms & 0xFFFF, (fls >> 16) & 0xFFFF, fls & 0xFFFF)
    pv = ((pms >> 16) & 0xFFFF, pms & 0xFFFF, (pls >> 16) & 0xFFFF, pls & 0xFFFF)
    return fv, pv


def main():
    file_line("EXE", EXE)
    file_line("SETUP", SETUP)

    # --- W248：版本资源 1.4.3.0 ---
    try:
        fv, pv = file_version(EXE)
        check("exe FileVersion == 1.4.3.0", fv == (1, 4, 3, 0), str(fv))
        check("exe ProductVersion == 1.4.3.0", pv == (1, 4, 3, 0), str(pv))
        sfv, spv = file_version(SETUP)
        check("安装器 ProductVersion == 1.4.3.0", spv == (1, 4, 3, 0), str(spv))
    except Exception as exc:  # noqa: BLE001
        check("版本资源读取", False, repr(exc))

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
        # W157（用户确认稿·悬浮条整改稿）：滑杆手柄 16×16 圆角 8 实心 brand、
        # border:none（去白描边），禁 999px 胶囊与白描边回潮
        m = re.search(r"QSlider::handle:horizontal\s*\{([^}]*)\}", body)
        blk = m.group(1) if m else ""
        check("qss 滑杆手柄实心圆点(16px/r8/无白描边): " + qss_name,
              bool(m) and "border-radius: 8px" in blk
              and "background: #" in blk and "999" not in blk
              and "border: none" in blk and "#ffffff" not in blk,
              blk.strip().replace("\n", " ")[:120])

    readme = os.path.join(EXE_DIR, "README.txt")
    try:
        rbody = open(readme, encoding="utf-8", errors="replace").read()
        # W164 起分发说明以品牌名「轻识图片批量处理器」为新名，NKart 清零
        check("README.txt 新名", "轻识图片批量处理器" in rbody)
        check("README.txt 无旧名", "图像编辑器" not in rbody
              and "NKart" not in rbody)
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
        tmp = os.path.join(tempfile.gettempdir(), "w134_pyz_extract.pyz")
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

        def to_bytes(b):
            return b if isinstance(b, (bytes, bytearray)) else bytes(b)

        app_blob = to_bytes(blob("app"))
        core_blob = to_bytes(blob("core"))
        v_blob = to_bytes(blob("viewer"))
        eui_blob = to_bytes(blob("editor_ui"))

        def in_blob(b, s):
            u8 = s.encode("utf-8")
            u16 = s.encode("utf-16-le")
            return (u8 in b) or (u16 in b)

        # --- W122-9：版本号（W148 起单一来源在 brand.py，app 只 import）---
        brand_blob = to_bytes(blob("brand"))
        check("brand 符号含「1.4.3」", in_blob(brand_blob, "1.4.3"))
        check("brand 符号不含「1.4.2」", not in_blob(brand_blob, "1.4.2"))
        check("brand 符号不含「1.3.4」", not in_blob(brand_blob, "1.3.4"))
        check("brand 符号不含「NKart Image」（W164 清零）",
              not in_blob(brand_blob, "NKart Image"))
        check("brand 符号含「轻识图片批量处理器」",
              in_blob(brand_blob, "轻识图片批量处理器"))

        # --- W121 回归：旧符号仍在 ---
        wants_true = [
            "切换深色主题",
            "切换浅色主题",
            "_failure_detail",
            "_is_write_denied",
            "_denied_stage",
            "_write_denied_hint",
            "批量处理",
            "打开输出目录",
            "锁定比例",
            # W241：顶栏改版后品牌标（brandLogo/logo-ink/logo-sub）随旧顶栏移除，
            # 由主题胶囊取代；保留的样式令牌与 logo 资源仍核验。
            "brand-grad",
            "nkart-logo-512.png",
            "setFeature",
        ]
        wants_false = [
            "Nkart 图像编辑器",
            "点击切到 深色",
            "点击切到 浅色",
            "#4c8dff",
            "#5f6a80",
            "#f2994a",
            "#f2c94c",
        ]
        for s in wants_true:
            check("app 符号含「%s」" % s, in_blob(app_blob, s))
        for s in wants_false:
            check("app 符号不含「%s」" % s, not in_blob(app_blob, s))

        # --- W122-10：viewer 压缩改后台线程 ---
        viewer_wants = [
            "_CompressThread",     # 后台线程类
            "_run_async",          # 界面走的后台路径
            "_LIVE_THREADS",       # 防运行中被 GC
            "_shutdown_threads",   # 退出前收线程
            "request_cancel",      # 跨线程取消
            "_cancel_event",       # threading.Event 取消旗标
            "_on_thread_finished",
            "aboutToQuit",         # 退出钩子
        ]
        for s in viewer_wants:
            check("viewer 符号含「%s」" % s, in_blob(v_blob, s))

        # --- W122-11：core 探测改内存会话 ---
        core_wants = [
            "_ProbeSession",       # 探测会话（解码一次 + 缩放缓存）
            "encode_size",         # 内存编码取字节数
            "_remap_progress",     # 子进度映射
            "_buf_size",           # 缓冲字节数
        ]
        for s in core_wants:
            check("core 符号含「%s」" % s, in_blob(core_blob, s))


        # --- W126 / 1.3.3：① 记住设置 + 三层预设 ---
        app_133 = [
            "remember_last", "my_presets", "保存当前为预设",
            "恢复默认设置", "记住上次设置",
        ]
        for s in app_133:
            check("app 1.3.3 符号含「%s」" % s, in_blob(app_blob, s))
        # --- W126 / 1.3.3：② 拖入即处理 / 磁贴 / Ctrl+V ---
        app_133b = [
            "PresetTile", "presetDropped", "presetClicked",
            "queueStack", "presetTiles", "_paste_from_clipboard",
            "clipboard_", "_save_clipboard_image",
        ]
        for s in app_133b:
            check("app 1.3.3 符号含「%s」" % s, in_blob(app_blob, s))
        # --- W126 / 1.3.3：③ 结果摘要条 ---
        app_133c = [
            "summaryBar", "_stat_totals", "_update_summary_bar",
            "_failure_reason_advice", "_export_manifest", "导出清单",
            "_retry_failed", "_failed_only",
        ]
        for s in app_133c:
            check("app 1.3.3 符号含「%s」" % s, in_blob(app_blob, s))
        # --- W126 / 1.3.3：④ 看图异步打开 / 胶片条 / 预缩放缓存 ---
        viewer_133 = [
            "_OpenThread", "wait_loaded", "_load_gen", "_on_open_loaded",
            "_paint_cache", "_ensure_paint_cache", "thumbProgress",
            "_cache_put", "paste_image", "%Y%m%d_%H%M%S",
        ]
        for s in viewer_133:
            check("viewer 1.3.3 符号含「%s」" % s, in_blob(v_blob, s))
        # --- W126 / 1.3.3：⑤ 尺寸阶梯二分 / ⑥ 内存并发 ---
        check("core 1.3.3 符号含 size_ladder", in_blob(core_blob, "size_ladder"))
        app_133d = [
            "_mem_available_bytes", "_mem_task_estimate", "_mem_need",
            "_mem_budget", "_mem_reserved", "_pump_queue",
        ]
        for s in app_133d:
            check("app 1.3.3 符号含「%s」" % s, in_blob(app_blob, s))


        # --- W134 / 1.3.4 ---
        viewer_134 = ["_ViewerFloatDock", "floatDock", "_NavButton",
                      "_toggle_dock", "_dock_hide_ms", "_pause_thumbs",
                      "_gen_box", "_visible_pending", "_tick_shimmer",
                      # W234 门禁归位：add_dock_widget 一直是 viewer.py 的定义
                      # （1.3.4 时 editor_ui 只是调用方 self.viewer.add_dock_widget(
                      # self.btn_batch)）；W224（018f48e）按方案③把批量入口移到
                      # 顶栏、删掉这处调用，符号本体仍在 viewer.py。断言从
                      # editor_ui 挪回定义所在的 viewer，覆盖不减。
                      "add_dock_widget"]
        for s in viewer_134:
            check("viewer 1.3.4 符号含「%s」" % s, in_blob(v_blob, s))
        # W241：编辑顶栏方案③的 btn_batch 与分段槽一并移除，批量/编辑入口
        # 挪到看图悬浮条；此处改核 1.4.2 的真实入口符号，覆盖不减。
        eui_134 = ["titleBar", "_TitleLabel"]
        for s in eui_134:
            check("editor_ui 1.3.4 符号含「%s」" % s, in_blob(eui_blob, s))
        for s in ["floatBatch", "floatEdit", "btn_float_batch", "btn_float_edit"]:
            check("viewer 1.4.2 悬浮条符号含「%s」" % s, in_blob(v_blob, s))
        # W134 rev5：旋转/翻转按钮按文字像素兜底最小宽
        check("editor_ui rev5 符号含 _fit_btn_text",
              in_blob(eui_blob, "_fit_btn_text"))
        try:
            tf = to_bytes(blob("title_frame"))
            check("title_frame 模块在包内", len(tf) > 100, "%d bytes" % len(tf))
        except Exception as exc:
            check("title_frame 模块在包内", False, repr(exc))
        # --- 5) W109/W110①：editor_ui 带 mediaWindow objectName ---
        check("editor_ui 符号含 mediaWindow", in_blob(eui_blob, "mediaWindow"))
        check("viewer 符号含 _on_theme_changed", in_blob(v_blob, "_on_theme_changed"))
        check("viewer 符号含 _make_compress_tmp", in_blob(v_blob, "_make_compress_tmp"))

        # --- W248 / 1.4.2：本轮（W238/W241/W242/W245）新增符号核验 ---
        eui_142 = [
            "btn_cancel", "cancelClicked", "_cancel_edit",   # W245 底栏取消钮
            "_InlineTextEdit",                              # W238 文字就地输入
            "CROP_PAIR_RATIOS", "_sync_crop_ratio_controls",  # W242 裁剪成对比例
            "lbl_dirty", "btn_saveas", "btn_done",          # W245 三钮
            "theme_switch",                                 # W241 主题胶囊
            "_ask_save_guard",
        ]
        for s in eui_142:
            check("editor_ui 1.4.2 符号含「%s」" % s, in_blob(eui_blob, s))
        v_142 = [
            "_InfoRows",                                    # W259 信息卡两列行对齐
            "setColumnMinimumWidth",                        # W259 标签列同宽
            "_is_pannable", "_update_pan_cursor",           # W237 放大自动手掌
            "InfoPanel", "_exif_summary", "_png_details",   # W242 信息面板增强
            "_estimate_jpeg_quality", "_icc_name", "_palette_from_pil",
            "_build_more_menu",
        ]
        for s in v_142:
            check("viewer 1.4.2 符号含「%s」" % s, in_blob(v_blob, s))
        app_142 = ["_back_to_viewer", "batchTopBar", "_toggle_theme", "theme_switch"]
        for s in app_142:
            check("app 1.4.2 符号含「%s」" % s, in_blob(app_blob, s))
        try:
            ts_blob = to_bytes(blob("design.theme_switch"))
            check("design.theme_switch 模块在包内", len(ts_blob) > 100,
                  "%d bytes" % len(ts_blob))
            check("ThemeSwitch 符号在包内", in_blob(ts_blob, "ThemeSwitch")
                  and in_blob(ts_blob, "QPropertyAnimation"))
        except Exception as exc:  # noqa: BLE001
            check("design.theme_switch 模块在包内", False, repr(exc))
        # --- W259（1.4.3）：样式基线收口新增符号 ---
        try:
            tb_blob = to_bytes(blob("design.titlebar"))
            check("design.titlebar 模块在包内", len(tb_blob) > 100,
                  "%d bytes" % len(tb_blob))
            check("titlebar 符号含 apply_titlebar_button",
                  in_blob(tb_blob, "apply_titlebar_button")
                  and in_blob(tb_blob, "titlebar_button_qss"))
        except Exception as exc:  # noqa: BLE001
            check("design.titlebar 模块在包内", False, repr(exc))
        w259_eui = ["apply_titlebar_button", "_style_title_bar"]
        for s in w259_eui:
            check("editor_ui 1.4.3 符号含「%s」" % s, in_blob(eui_blob, s))
        for s in ["_InfoRows", "setColumnMinimumWidth", "aboutLockup"]:
            check("viewer/brand 1.4.3 符号含「%s」" % s,
                  in_blob(v_blob, s) or in_blob(to_bytes(blob("brand")), s))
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
