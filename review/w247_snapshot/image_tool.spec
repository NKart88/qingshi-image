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
    # W148：exe 版本资源（ProductName=NKart Image / © NK / 1.4.0.0）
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
