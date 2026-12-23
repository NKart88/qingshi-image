# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：生成 Windows 可分发程序（NKart Image）。"""

import os

# W159：OCR 进包 —— rapidocr_onnxruntime 顶层 import cv2（api/utils/检测/
# 识别/分类 6 处硬依赖），故 onnxruntime+cv2 会随 import 链自动收集；
# 这里显式收集 rapidocr 的全部子模块与数据文件（models\*.onnx 不在 import
# 链上，漏收会 Runtime:模型路径不存在）。
from PyInstaller.utils.hooks import collect_submodules, collect_data_files
_ocr_hidden = collect_submodules("rapidocr_onnxruntime")
_ocr_datas = collect_data_files("rapidocr_onnxruntime")

block_cipher = None

_HERE = os.path.abspath(os.getcwd())
_ICON = os.path.join(_HERE, "icon.ico")
if not os.path.exists(_ICON):
    _ICON = None

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=[],
    # W92：design 主题资源进包（此前 exe 里没有 qss，apply_global_theme 只剩
    # PYZ 里的 tokens 模块、读不到 theme.qss → 冻结 exe 没有全局样式）。
    # 目标路径 design/ 与运行时 THEME_DIR=dirname(__file__) 对齐（_internal\design）。
    datas=[(os.path.join(_HERE, n), ".")
           for n in ("icon.ico", "README.txt", "logo.png")
           if os.path.exists(os.path.join(_HERE, n))]
        # W112 §1.9：官方品牌资源（≥512 原图阶梯 + svg + 官方 ico）进冻结包，
        # 与运行时 _brand_logo_pixmap 的 _internal\assets\brand 路径对齐。
        + ([(os.path.join(_HERE, "assets", "brand"), "assets/brand")]
           if os.path.isdir(os.path.join(_HERE, "assets", "brand")) else [])
        # W170 §5 停用 logo_nk_final.png（关于页改用 assets/brand 竖版定稿
        # lockup-v-light/dark.png，随 assets/brand 整目录进包）——原 W148 行已删
        + [(os.path.join(_HERE, "design", n), "design")
           for n in ("theme.qss", "theme_light.qss",
                     "theme.generated.qss", "theme_light.generated.qss")
           if os.path.exists(os.path.join(_HERE, "design", n))]
        + [(os.path.join(_HERE, "design", "icons", n), "design/icons")
           for n in ("check.svg", "check_2x.svg",
                     # W174 §A：下拉/步进 chevron（浅/深各两枚）
                     "chevron-down-light.svg", "chevron-up-light.svg",
                     "chevron-down-dark.svg", "chevron-up-dark.svg")
           if os.path.exists(os.path.join(_HERE, "design", "icons", n))]
        + _ocr_datas,
    hiddenimports=["PIL._webp", "PIL._avif", "PIL._imaging"] + _ocr_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # 明确剔除用不到的重型模块，显著缩小体积
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineQuick", "PySide6.QtWebEngine",
        "PySide6.QtQuick", "PySide6.QtQuick3D", "PySide6.QtQml",
        "PySide6.QtQmlModels", "PySide6.QtQmlWorkerScript",
        "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
        "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtCharts",
        "PySide6.QtDataVisualization", "PySide6.QtDesigner",
        "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtPositioning",
        "PySide6.QtSerialPort", "PySide6.QtWebSockets",
        "PySide6.QtWebChannel", "PySide6.QtSql", "PySide6.QtTest",
        "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtSvg",
        "PySide6.QtVirtualKeyboard", "PySide6.QtOpenGL",
        "tkinter", "unittest", "pydoc_data",
        # numpy 不排除：fit.py 顶层 import numpy（W56 冒烟在 exe 里踩响的老雷，
        # 排除会让批处理计划阶段 ModuleNotFoundError 静默卡死）——见 W56 裁定 A。
        "matplotlib", "scipy", "pandas",
        # W159：onnxruntime.transformers/quantization 含 104 处函数级
        # `import torch`，PyInstaller 静态分析会把 4.3GB CUDA torch 栈整个
        # 拉进包（1.76GB 安装包事故根因）；OCR 推理只走 InferenceSession，
        # 这些模块运行时永不触达 → 明确剔除 torch 全家。
        "torch", "torchvision", "torchaudio",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# W271（1.4.3 瘦身 A 方案 S4，2026-12-23 Chief 12:58 定档）：excludes 只管
# 纯 Python 模块，PySide6 hook 仍把未用 Qt DLL/插件/翻译收进 a.binaries/a.datas，
# 这里按产物相对路径做二次裁剪。UPX 不上（LZMA 实测对安装包口径反效果+管家误报）。
_W271_DROP_BIN = {
    # ① cv2 自带视频解码 dll（产品零视频 API；W270 §1 静态+动态+OCR 冒烟实证）
    "cv2/opencv_videoio_ffmpeg510_64.dll",
    # ② Qt Quick/Qml/VirtualKeyboard 未用组（产品零引用）
    "pyside6/qt6quick.dll", "pyside6/qt6qml.dll", "pyside6/qt6qmlmodels.dll",
    "pyside6/qt6qmlmeta.dll", "pyside6/qt6qmlworkerscript.dll",
    "pyside6/qt6virtualkeyboard.dll",
    "pyside6/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll",
    # ③ QtNetwork 的 Python 绑定/插件（Qt6Network.dll 本身保留：Qt6Pdf.dll 导入它，
    #    W271 PE 依赖扫描发现；剔了会废掉 PDF 查看）
    "pyside6/qtnetwork.pyd",
    "pyside6/plugins/tls/qopensslbackend.dll",
    "pyside6/plugins/tls/qschannelbackend.dll",
    "pyside6/plugins/tls/qcertonlybackend.dll",
    "pyside6/plugins/networkinformation/qnetworklistmanager.dll",
    # ⑤ 杂项：非默认平台/触屏/冷门图片格式插件
    "pyside6/plugins/platforms/qdirect2d.dll",
    "pyside6/plugins/platforms/qminimal.dll",
    "pyside6/plugins/generic/qtuiotouchplugin.dll",
    "pyside6/plugins/imageformats/qtga.dll",
    "pyside6/plugins/imageformats/qwbmp.dll",
}


def _w271_norm(name):
    return name.replace("\\", "/").lower()


def _w271_keep_bin(item):
    dest = _w271_norm(item[0])
    return dest not in _W271_DROP_BIN


def _w271_keep_data(item):
    dest = _w271_norm(item[0])
    # ④ PySide6 翻译只留简体中文 qtbase（其余语言/help 全裁）
    if dest.startswith("pyside6/translations/"):
        return dest == "pyside6/translations/qtbase_zh_cn.qm"
    return True


a.binaries = [x for x in a.binaries if _w271_keep_bin(x)]
a.datas = [x for x in a.datas if _w271_keep_data(x)]

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="QingshiImage",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=_ICON,
    # W148：exe 版本资源（ProductName=NKart Image / © NK / 1.4.3.0）
    version=os.path.join(_HERE, "version_info.py")
    if os.path.exists(os.path.join(_HERE, "version_info.py")) else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="QingshiImage",
)

# 说明文件再放一份到产物根目录：datas 只会进 _internal，
# 用户打开 dist\NkartImageEditor\ 时要能直接看到 README.txt。
try:
    import shutil
    _dst_dir = os.path.join(DISTPATH, "QingshiImage")
    _src_txt = os.path.join(_HERE, "README.txt")
    if os.path.isdir(_dst_dir) and os.path.exists(_src_txt):
        shutil.copy2(_src_txt, os.path.join(_dst_dir, "README.txt"))
except Exception:
    pass
