轻识图片批量处理器 —— 分发说明
=============================

这个目录是可直接运行的程序（绿色版，免安装）。
完整目录结构（运行要求都写在里面，源码、OCR 模型都在其中）：

  QingshiImage\
    QingshiImage.exe         ← 双击启动（看图 · 编辑 · 批量处理，绿色免安装）
    _internal\               ← 全部依赖与资源
      OCR\                   ← 本地文字识别模型与识别引擎（RapidOCR + onnxruntime，离线可用）
    README.txt               ← 本说明文件（已包含在 _internal）

把整个 QingshiImage 文件夹一起拷贝
------------------------------
请把整个 QingshiImage 文件夹一起拷贝，不要只复制 QingshiImage.exe。
只把 QingshiImage.exe 单独复制出去会无法启动。

依赖要求
--------
Windows 10/11（64 位）。无需额外安装运行库或 Python。

常见问题
--------
1. 双击 exe 后闪一下没有界面？
   → 是杀毒软件（Windows Defender、360 等）拦了它。把 QingshiImage.exe
     加入信任区，或先解除对该文件的隔离，再重新双击。

2. 打开图片或批量处理时报错/打不开？
   → 看图支持 JPG / PNG / GIF / BMP / WebP / TIFF / ICO；批量处理支持
     JPG / PNG / WebP / BMP；转换支持 HEIC / AVIF / PDF（按需另装）。
     先把要处理的文件按格式放好再试。

3. 图片里的文字识别在哪？
   → 看图页工具栏「提取文字」按钮，或图片上右键「提取文字」；
     结果里可一键复制、存为 txt。

源码与运行要求
--------------
源码与运行要求在 README.md（仓库根），不随包分发。
