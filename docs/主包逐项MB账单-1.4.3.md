# 主包逐项 MB 账单 - 1.4.3（#W270 体积审计单 · A 方案原地瘦身施工图＋1.5.0 冲 45MB 底账）

| 项 | 值 |
|---|---|
| 对象 | `dist_142\QingshiImage`（1.4.2 现包）＋ `dist_142\QingshiSetup-1.4.2.exe` |
| 代码基线 | git archive 导出 HEAD=`2598d8c` 快照（17 个产品/测试文件），不读工作区业务码 |
| 口径 | MB=10^6（#W18 拍板）；数字全部脚本实测，脚本/CSV 见 §4 复核路径 |
| 作者 | 程序员（只审不改，产物落 review\ 与 docs\）；2026-12-23 |
| 关联 | #W251 体积实测逐项表（升级为本文档）；产品规划 §10-3（1.5.0 ≤45MB）；#W270 任务单 |

**总账（实测）**：包内载荷 329 文件 / **357,196,238 B**；安装包 **102,451,212 B**；折算比 3.488×（`build_w121_src\installer.iss`: `Compression=lzma2` + `SolidCompression=yes`）。

---

## §1 ffmpeg dll 无引用验证结论：**可安全剔除**（无需 stub 兜底）

对象：`_internal\cv2\opencv_videoio_ffmpeg510_64.dll`（41,171,968 B）。

**静态（HEAD=2598d8c 快照全量 grep）**
- 视频解码 API **零命中**：`VideoCapture|VideoWriter|readVideo|writeVideo|VideoIO|BackgroundSubtractor|optflow` 无一处；视频扩展名 `.mp4/.avi/.mov/.mkv/.webm/.flv/.wmv` 与「视频」字样零命中。
- 产品码 **零直接引用 cv2**：`import cv2|cv2\.` 零命中——cv2 全部是 `rapidocr_onnxruntime` 的传递依赖（`image_tool.spec:6-9` 注释：「rapidocr_onnxruntime 顶层 import cv2」）。
- ⚠ 易混淆点：产品码里 86 处「ffmpeg」全部指**外部 ffmpeg.exe**（JXL/JP2 编码后端）：`core.py:201 def find_ffmpeg()`、`core.py:1114-1283 _ffmpeg_encode()/run_ffmpeg()`、`app.py:119/3781/4330-4448`。它与 cv2 自带的 opencv_videoio_ffmpeg510_64.dll（视频**解码**器）毫无关系，剔后者不影响 JXL/JP2。

**动态（`review\w270_ffmpeg_probe.py`，跑【包内】模块 `_internal`，GetModuleHandleW 实证）**
| 检查 | dll 在位（BASELINE） | dll 改名（NO-FFMPEG） |
|---|---|---|
| `import cv2`（cv2.__version__=5.1.0） | OK；dll 加载位 **False** → import 不触发加载 | OK；不崩 |
| `cv2.VideoCapture(nonexistent)` | 之后加载位 **True** → 仅视频 API 惰性加载 | `.isOpened()=False`，无崩 |
| `imencode/cvtColor` 基础图处理 | OK | OK |
| 提取文字冒烟（RapidOCR→onnxruntime→cv2 预处理） | PASS，识别 `['青石图片压缩','2026']` | PASS，同文本 |
| test.py 全套核心测试（dll 移除态） | — | **TESTPY_EXIT=0** |

- 冻结 exe 启动冒烟**未完成**：`Start-Process` 启动 dist_142 exe 后进程未出现（疑似本机安全软件拦截进程创建），脚本挂起已 kill、dll 立即还原；该项不作依据。且启动路径本就不 import cv2（`viewer.py:2966-2976` `_ocr_extract()` 函数内惰性 `from rapidocr_onnxruntime import RapidOCR`）。
- 现场已还原校验：dll sha256=`939BB62C07DD6884FEF14D31BD423AEE1BE8F6A08CAC599593B73540B8E3C326`（41,171,968 B）。用户安装版实例（`AppData\Local\Programs\NkartImageEditor\QingshiImage.exe`，PID 32688）全程未触碰。
- **结论**：产品无任何视频解码场景，删该 dll 不损功能、不崩、不需 stub。放行给 Coder 施工（1.4.3 A 方案第一刀）。

---

## §2 逐项 MB 账单表（=1.4.3 施工图 ＋ 1.5.0 底账）

### 2.1 巨石件（前 18 位，合计 ≈311MB / 载荷 87%）
| 文件 | 字节 | 谁依赖 | 可剔? | 可 UPX? | 砍了损什么 |
|---|--:|---|---|---|---|
| `cv2\cv2.pyd` | 90,035,200 | rapidocr 图像预处理（产品零直接引用） | 否（A 方案） | 可（§3） | 剔=OCR 全废。**1.5.0 主杠杆**：换裁剪版 opencv（仅 imgproc/imgcodecs/dnn），估 -40~55MB |
| `cv2\opencv_videoio_ffmpeg510_64.dll` | 41,171,968 | 仅 cv2 视频解码（产品零用） | **✅ 已证可剔** | 不必 | 无损（§1） |
| `PySide6\opengl32sw.dll` | 20,639,544 | Qt 软件 OpenGL 光栅器（GPU 驱动异常时兜底） | 风险项（产品零 `QOpenGL` 引用） | 可 | 无 GPU 驱动/远程桌面机器渲染可能异常；剔前需目标机型冒烟 |
| `numpy.libs\…openblas64_….dll` | 20,405,760 | numpy/cv2/onnxruntime 线性代数 | 否 | 可 | 计算性能直落 |
| `onnxruntime\capi\onnxruntime_pybind11_state.pyd` | 18,748,728 | OCR 推理 | 否 | 可 | OCR 全废（A 方案 OCR 单包不拆） |
| `onnxruntime\capi\onnxruntime.dll` | 18,093,408 | 同上 | 否 | 可 | 同上 |
| `rapidocr\models\ch_PP-OCRv3_rec_infer.onnx` | 10,690,752 | OCR 识别模型 | 否 | 否（已压） | 识别率直落 |
| `PySide6\Qt6Core.dll` | 10,501,944 | UI 骨架 | 否 | 可 | 启动即崩 |
| `PySide6\Qt6Gui.dll` | 9,795,896 | UI | 否 | 可 | 启动即崩 |
| `PIL\_avif.cp314-win_amd64.pyd` | 7,890,432 | AVIF 读写（`batch.py:31`、`core.py:99/194`、`viewer.py:51/4451`） | 取舍项 | 可 | 删=产品不再支持 AVIF 输入/输出 |
| `QingshiImage.exe` | 6,791,661 | 入口 | 否 | 可 | — |
| `python314.dll` | 6,778,592 | Python 运行时 | 否 | 不建议 | 启动即崩 |
| `PySide6\Qt6Quick.dll` | 6,717,240 | **产品零 Qt Quick 引用**（`image_tool.spec:55-58` 已 exclude 模块，DLL 仍被 hooks 收集） | **✅ 候选剔** | 可 | 无损（需冒烟） |
| `PySide6\Qt6Widgets.dll` | 6,488,376 | UI | 否 | 可 | 启动即崩 |
| `libcrypto-3.dll` | 6,242,552 | hashlib（`viewer.py:2149` `hashlib.sha1`）、ssl | 否 | 可 | 崩 |
| `PySide6\Qt6Qml.dll` | 5,369,144 | 同 Qt6Quick | **✅ 候选剔** | 可 | 无损（需冒烟） |
| `PySide6\QtWidgets.pyd` | 4,910,904 | PySide6 绑定 | 否 | 可 | 崩 |
| `PySide6\Qt6Pdf.dll` | 4,621,624 | **PDF 查看**（`viewer.py:4143-4157` `from PySide6.QtPdf import QPdfDocument`、`viewer.py:63/3156`） | **❌ 不能剔** | 可 | 剔=PDF 打开全废 |
| `PySide6\QtGui.pyd` / `QtCore.pyd` | 3,940,664 / 3,518,776 | 绑定 | 否 | 可 | 崩 |
| `Shapely.libs\geos-….dll` | 2,627,584 | rapidocr 后处理 | 否 | 可 | OCR 崩 |
| `PIL\_imaging` / `\_imagingft` | 2,627,072 / 2,171,392 | 图片核心 / 文字渲染 | 否 | 可 | 崩 |

### 2.2 可剔/裁剪项汇总（1.4.3 A 方案刀口）
| 刀口 | 字节 | 证据 | 风险 |
|---|--:|---|---|
| ① ffmpeg dll | 41,171,968 | §1 全套证据 | 无 |
| ② Qt 未用组：Qt6Quick 6,717,240＋Qt6Qml 5,369,144＋Qt6QmlModels 1,013,560＋Qt6VirtualKeyboard 417,080＋qtvirtualkeyboardplugin 36,664 | 13,553,692 | 产品码零 `QtQuick/QtQml/QVirtualKeyboard` 命中 | 低（需冒烟） |
| ③ Qt6Network 组：Qt6Network 1,753,912＋QtNetwork.pyd 1,040,184＋tls 插件 663,101＋qnetworklistmanager 79,160 | 3,536,357 | 产品码零 `QNetwork` 命中（产品无联网） | 低（需冒烟） |
| ④ 翻译裁剪：`PySide6\translations` 99 个 .qm 共 7,125,049，留 qtbase_zh_CN 等 ≈0.5MB | ≈省 6,600,000 | 只影响 Qt 内置对话框按钮的非中文语言 | 极低 |
| ⑤ 杂项小剔：qdirect2d 1,083,704＋qtuiotouchplugin 101,176＋qminimal 62,264＋qwbmp 36,664＋qtga 38,712 | ≈1,322,520 | 非默认平台/触屏/冷门格式 | 低 |
| ⑥（风险项）opengl32sw.dll | 20,639,544 | 产品零 `QOpenGL` 引用 | 中：无 GPU/远程桌面渲染兜底 |
| **A 方案合计（①-⑤）** | **≈66.2MB 未压缩** | | |
| **A 方案＋⑥** | **≈86.8MB 未压缩** | | |

### 2.3 安装包口径折算（÷3.488，折算预估；真值=Coder 施工重建包后我复测）
| 场景 | 剔除 | 预估安装包 |
|---|---|--:|
| S0 现状 | — | 102.5MB（实测 102,451,212 B） |
| S1 | ① | ≈90.7MB |
| S2 | ①+② | ≈86.8MB |
| S3 | ①+②+③ | ≈85.8MB |
| S4 | ①-④ | **≈83.9MB** |
| S5 | ①-⑥ | ≈78.0MB |
| S6 | ①-⑥＋杂项⑤ | ≈77.6MB |

**逐项理由（为何到不了 Chief 预估 65-75MB）**：A 方案不动的三块巨石——cv2.pyd 90.0MB（rapidocr 传递依赖）、onnxruntime 36.9MB＋OCR 模型 13.7MB（OCR 单包不拆的代价）、openblas 20.4MB——合计 ≈161MB，占载荷 45%，按 3.488× 折算就是 ≈46MB 安装包硬底。要达 65-75MB 只能再动：(a) 裁剪版 opencv 构建（cv2.pyd 90→约 35-50MB，需 Coder 换构建，估再省 12-16MB 安装包）；(b) OCR 模型换 mobile det/rec（-7MB，识别率代价）；(c) UPX——对安装包口径**反效果**（§3）。建议 1.4.3 目标定 S4≈84MB（零风险刀口全上）或 S6≈78MB（含 opengl32sw 冒烟），(a)(c) 放 1.5.0。

### 2.4 其余全量（329 文件逐项见 `review\w270_dist142_files.csv`）
python 运行时 stdlib pyds（unicodedata 759,008、_decimal 290,528、pyexpat 222,944、_ssl 190,688、_lzma 160,992、_ctypes 142,560、_elementtree 138,624、_socket/_bz2/_asyncio/_hashlib/_overlapped/_wmi/_multiprocessing/_queue/select 各 3-9 万）＋vcruntime/msvcp/ucrtbase/api-ms-win-* 全家 ≈4.6MB＝必需；shapely 455,168＋pyclipper 225,280（rapidocr 后处理）＝必需；yaml 258,560（rapidocr config）；charset_normalizer 317,440；win32 248,832＋pywin32_system32 136,704＋psutil 70,656；design 129,102＋assets 464,415＋icon/README/logo ≈73,000＝产品资源；imageformats（qtiff 991,544、qjpeg 592,184、qwebp 565,048 等）＝输入格式支持，保留；platforms qwindows 1,004,344 必需、qoffscreen 111,416（冒烟用）；styles qmodernwindowsstyle 240,440；**tkinter/tcl/tk 全部 ABSENT**（spec excludes 生效）。

**LZMA 抽样（preset=3，`review\w270_lzma_ratio.py`）**：cv2.pyd 4.03×、ffmpeg dll 2.91×、opengl32sw 3.44×、Qt6Core 3.66×、Qt6Quick 2.57×、onnxruntime.dll 3.69×——未压 dll 皆有 3-4× 可压余量，此为 §3 UPX 判断的量化依据。

---

## §3 UPX 三档建议

**事实**：`Get-Command upx` → UPX_NOT_FOUND；仓库浅查无 upx*.exe。按 #W270 指令**未安装**（pip 不装）→ **需 Chief 决定是否引入**。压缩率/首启耗时实测缺位，引入后按 §3 补测清单补齐。

**机理（为什么 UPX 对安装包口径收益有限）**：LZMA 抽样证明未压 dll 还有 2.9-4.0× 可压余量；UPX 压缩后文件熵已高，Inno solid lzma2 对其几乎不再压缩。同一文件在安装包里的贡献：现状 ≈size/3.5，UPX 后 ≈size×0.55（UPX 典型压缩率）→ **反而变大**。UPX 只对「安装后占用/绿色目录版」有效。

| 档 | 范围 | 建议 | 理由 |
|---|---|---|---|
| ① 不上 UPX | — | **推荐** | 冲安装包口径靠剔内容（§2.2）；用户机有腾讯电脑管家，UPX 壳是误报高发面；另有首启解压耗时 |
| ② 仅大文件 UPX | cv2.pyd 90MB＋opengl32sw 20.6MB | 仅绿色目录版场景 | 对安装包口径无效；需实测杀软误报 |
| ③ 全量 UPX | 所有 dll/pyd | 不建议 | 安装包口径反效果＋误报面最大化＋首启最慢 |

**引入 UPX 后的补测清单**（数字到位才可终判）：`upx --best` 压 cv2.pyd/Qt6Core→压缩率；`upx -t` 解压校验；首启耗时对比（probe 冷启动计时）；腾讯电脑管家全盘扫描误报抽测。

---

## §4 复核路径（全部脚本实测可复核）
| 产物 | 内容 |
|---|---|
| `review\w270_dist142_files.csv` | 329 文件逐项体积全量表 |
| `review\w270_ffmpeg_probe.py` / `.log` | §1 动态探针（基线/移除态双跑，GetModuleHandle 实证＋OCR 冒烟） |
| `review\w270_lzma_ratio.py` | LZMA 抽样压缩余量 |
| `review\w270_noffmpeg_smoke.ps1` / `.log` | dll 移除态 test.py（TESTPY_EXIT=0）＋exe 启动冒烟（未完成，见 §1） |
| `w270_snap\`（bot 工作区） | git archive HEAD=2598d8c 静态 grep 快照 |
| 复核命令 | `git archive --format=tar --output=… HEAD -- <产品码>`；`python -X utf8 review\w270_ffmpeg_probe.py [--no-ffmpeg]`；`python -X utf8 review\w270_lzma_ratio.py` |
