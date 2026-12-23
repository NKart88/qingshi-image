# platform_utils.py API 设计稿（Mac M1 实施蓝图）——#W268 交付①

| 项 | 值 |
|---|---|
| 对象 | image-tool 主仓，核对时 master HEAD = `eec5f89`（2026-12-23 12:30 同步） |
| 核对方式 | 直接读产品码文件逐行核对（app.py / viewer.py / editor_ui.py / title_frame.py）；不改任何产品码 |
| 作者 | 程序员（文档与工具位，只审不改）；2026-12-23 |
| 实施方 | Coder（1.4.3 主线发包后接平台适配实施单） |
| 硬约束 | 零成本；不开账号；不动 Windows 产品码一行；不影响 1.4.3 主线。Windows 行为**零变化**是本设计的验收总纲 |
| 关联 | docs\Mac版规划-2026-12-23.md §52-59（本次逐处核对后补正见 §2）；#W268 任务单（Chief） |

---

## §1 四原语 API（platform_utils.py 新文件，平台原语唯一入口）

业务码从此禁止直触 `windll` / `SHFileOperationW` / `explorer` 子进程 / `GlobalMemoryStatusEx`。模块顶部**只 import stdlib**（`sys`、`os`）；一切平台相关 import 进各自分支惰性执行。

```python
# platform_utils.py —— 平台原语（Windows 行为逐行平移；mac 为新增分支）
# 红线：回收站语义绝不落 os.remove / os.unlink 永久删除（platform_utils 之
#       外的业务码也不得再出现该字面量于删除路径，见断言 A3）。

def recycle_to_trash(path: str) -> bool:
    """把文件/目录移到回收站（不落永久删除）。
    win32：平移 viewer.py:3098-3141 现逻辑——SHFileOperationW，
           fFlags = FOF_ALLOWUNDO|FOF_NOCONFIRMATION|FOF_SILENT|FOF_NOERRORUI
           (=0x04|0x80|0x800|0x400)，pFrom = abspath + "\0\0"，异常→False，
           仅当路径已不存在返回 True。
    darwin：优先 send2trash（第三方，requirements 里加环境标记
           `send2trash; sys_platform == "darwin"`，Windows 根本不安装、
           requirements.txt 一行不动）；备选零依赖 Finder AppleScript
           （tell app "Finder" to delete POSIX file）——二选一由实施单定，
           前者语义更准。失败返回 False，永不回落 os.remove。
    其他平台：返回 False（安全失败）。"""

def reveal_in_file_manager(path: str) -> bool:
    """在文件管理器中定位（选中）文件或目录。
    win32：文件→平移 viewer.py:3890 f'explorer /select,"{path}"'（Popen 字符串
           逐字节不变）；目录→平移 app.py:5279 ["explorer.exe", f"/select,{target}"]。
           两处现状参数形态不同（字符串 vs 列表），win32 分支须分别保持原样，
           不得"顺手统一"（断言 A5）。
    darwin：["open", "-R", path]。失败→False。"""

def available_memory_bytes() -> int:
    """可用物理内存字节数（批处理进度文案用）。
    win32：平移 app.py:696-715（_MS ctypes Structure + GlobalMemoryStatusEx
           → ullAvailPhys）。
    darwin/其他：沿用现有兜底 app.py:718-728（/proc/meminfo → sysconf
           "SC_AVPHYS_PAGES"×"SC_PAGE_SIZE"），mac 走 sysconf 分支天然可用。
    失败返回 0（现语义不变）。"""

def back_shortcut() -> str:
    """返回键 QKeySequence 字符串（注册快捷键用）。
    win32："Ctrl+Esc"（与 app.py:1414 现字符串逐字节相同）。
    darwin："Ctrl+[" —— Qt 默认 Ctrl↔⌘ 互换（见 §3 证据），渲染为 ⌘[，
            即 macOS 惯例返回键。真 ⌃(Control) 是 Qt::MetaModifier，勿混。"""

def back_shortcut_text() -> str:
    """tooltip/菜单文案（辅助原语，避免业务码拼平台文案）。
    win32："Ctrl+Esc"（与 app.py:1569 现 tooltip 一致）。
    darwin："⌘["。"""
```

**设计裁定**：原语 4 拆成 `back_shortcut()`（QKeySequence 用）+ `back_shortcut_text()`（文案用），因为注册值与展示值在 mac 上不是同一形态；tooltip 字符串 `返回看图 / 编辑（Ctrl+Esc）` 的括号内文案由 `back_shortcut_text()` 供给，前半句不动。

---

## §2 六处耦合点对照表（逐处核对；⚠ 并发现第 7 处平行实现）

| # | 耦合点 | 现状（文件:行界·函数签名） | 关键行 | 迁移动作 | mac 分支行为 |
|---|---|---|---|---|---|
| 1 | 回收站删除 | `viewer.py:3098-3141` `def recycle_path(path: str) -> bool`（模块级） | `:3101` 红线注释；`:3132` `op.pFrom = ap + "\0\0"`；`:3134` fFlags 四旗；`:3136` `ctypes.windll.shell32.SHFileOperationW`；`:3137-3138` except→False；`:3141` `return not os.path.exists(ap)`；调用点 `viewer.py:4341` | 函数体平移进 `recycle_to_trash`；`recycle_path` 留同名薄包装（或调用点直改 import），删除语义不散落 | send2trash（或 Finder AppleScript）；永不 os.remove |
| 2 | 资源管理器定位（文件） | `viewer.py:3884-3890` `ImageViewer._reveal_in_folder()` | `:3888` `if os.name == "nt":`；`:3890` `subprocess.Popen(f'explorer /select,"{self.path}"')`；mac 现状=静默无操作 | 调用改 `reveal_in_file_manager(self.path)` | `open -R` |
| 3 | 资源管理器定位（批处理产物目录） | `app.py:5267-5283` `MainWindow._open_batch_outdir()` | `:5277` `if sub and sys.platform.startswith("win"):`；`:5279` `subprocess.Popen(["explorer.exe", f"/select,{target}"])`；`:5283` fallback `self._open_dir(target)`（`app.py:5475-5483` QDesktopServices，跨平台非耦合） | win 分支改 `reveal_in_file_manager(target)`；fallback `_open_dir` 保留不动 | `open -R`；无定位目标时仍走 `_open_dir` |
| 4 | 内存信息 | `app.py:696-728` `def _mem_available_bytes() -> int` | `:714` `GlobalMemoryStatusEx`；`:715` ullAvailPhys；`:718-723` /proc/meminfo 兜底；`:725-728` sysconf 兜底 | 整函数平移进 `available_memory_bytes`，原位置留薄包装 | 已有 sysconf 兜底天然覆盖 |
| 5 | 自绘标题栏（win32 整套） | **两套平行实现**：`app.py:4538-4624`（`_custom_frame_enabled:4538-4544` / `_apply_custom_frame:4546-4562` / `_hit_test:4564-4575` / `nativeEvent:4577-4593` / `showEvent:4595-4597` / `changeEvent:4599-4602` / `_on_theme_changed:4604-4624`）＋`editor_ui.py:2933-3021`（`_apply_custom_frame:2933-2951` / `_hit_test:2953-2970` / `nativeEvent:2972-2992` / `_on_theme_changed:2994-`，`:3022 _style_title_bar`） | app：`:4547` guard `if self._custom_frame or sys.platform != "win32": return`；`:4554/4582` 惰性 `import title_frame`；`:4558` `title_frame.enable(...)`；`:4573` `hit_test_rect`；`:4578-4579` nativeEvent guard；`:4584-4590` nccalc/hit-test；`:4615` `if self._custom_frame and sys.platform == "win32":`→`:4619-4622` `title_frame.set_colors`。editor_ui：`:2935` guard；`:2947` enable；`:2967` hit_test_rect；`:2973` guard；`:2976` `import ctypes.wintypes as wt`；`:2988` client_point；`:3011-3015` set_colors | **不搬 title_frame 本体**（win32 专用实现留在原地，含 W162 关于按钮名单 `editor_ui.py:2959-2962` 与 DPI 修复注释 `:2984-2987`，迁移不得回退）。只把「是否自绘」平台判定与快捷键映射收进 platform_utils | mac 不进 title_frame（模块顶部 `import ctypes.wintypes` `title_frame.py:13` 在 mac 会炸）；**mac 分支只 import 不执行**口径的既有样板 |
| 6 | 标题栏快捷键映射（返回键） | `app.py:1414-1415` `QShortcut(QKeySequence("Ctrl+Esc"), self)`→`_back_to_viewer`；tooltip `app.py:1569` `btn_back.setToolTip("返回看图 / 编辑（Ctrl+Esc）")` | 同左 | 改 `QKeySequence(back_shortcut())` / tooltip 括号内 `back_shortcut_text()` | 渲染 ⌘[ |

**⚠ 补正（"逐处核对给准"的产出）**：Mac版规划 §52 列 6 处，实际自绘标题栏在 **app.py 与 editor_ui.py 各有一套平行实现**（editor_ui 那套还带 W162/DPI 两段历史修复），实施单按 7 个文件处点位排，勿只迁 app.py 一套。

**标题栏 API 备忘（不迁移，仅对照）**：`title_frame.py`：`:4` docstring「纯 ctypes，无新依赖；非 Windows 平台全部是 no-op」（注：与其 `:12-14` 模块级 `import ctypes[.wintypes]` 实际行为不符，mac 导入即炸——所以 mac 必须不 import 它）；API `enable(hwnd:int, bg_hex:str="#161a22", dark:bool=True)->bool :77`、`set_colors :101`、`restore :117`、`hit_test_rect :133`、`nccalc_maximized :170`、`lparam_point :198`、`screen_to_client :205`、`client_point :218`。

---

## §3 迁移断言清单（Windows 行为零变化——每条给测试落点）

| 断言 | 内容 | 落点 |
|---|---|---|
| A1 | win32 分支代码逐行等价：回收站 fFlags=0x04\|0x80\|0x800\|0x400、`pFrom=abspath+"\0\0"`、异常→False、`not os.path.exists` 才 True，全不变 | review\ 脚本做迁移前后源码对照 + W193 断言复跑 |
| A2 | **mac 分支只 import 不执行**：platform_utils 模块顶部仅 stdlib；send2trash 等全部在 `sys.platform=="darwin"` 分支内惰性 import；Windows 构建/运行零新增 import | review\ 脚本 AST 扫 platform_utils 顶层 import 白名单={sys,os} |
| A3 | 断雷：全仓业务码删除路径零 `os.remove`/`os.unlink`/`shutil.rmtree` 字面量；`windll`/`SHFileOperationW`/`explorer`/`GlobalMemoryStatusEx` 字面量只许存在于 platform_utils.py | review\ grep 断言脚本（禁改共享基线文件） |
| A4 | tests 全量不变量：#W193 delete 断言、#W227（600 放大）delete 断言在迁移 HEAD 上原样全绿 = Windows 零变化黄金证据（tests 现 600 行、3070 断言；行界以实施时 HEAD 为准，本设计不写死） | Coder 执行；程序员以 git archive 快照复跑签字 |
| A5 | Popen 参数逐字节不变：`f'explorer /select,"{path}"'`（viewer 形态）与 `["explorer.exe", f"/select,{target}"]`（app 形态）各自保持，不得顺手统一 | review\ diff 断言 |
| A6 | QSettings 键不变：`QSettings("NkartImageEditor","NkartImageEditor")` / key `"viewer/custom_titlebar"` 默认 True；`title_frame.enable/set_colors` 参数顺序不变 | W193 断言集 |
| A7 | `back_shortcut()` win32 返回 `"Ctrl+Esc"` 字面量不变 → 快捷键注册与 tooltip 行为零变化；mac `"Ctrl+["` 渲染 ⌘[ | 断言脚本 + mac 实机抽验 |
| A8 | `available_memory_bytes()` win32 返回值语义不变（ullAvailPhys）；mac 走现 sysconf 兜底 | W227 进度文案断言集 |
| A9 | 迁移断言脚本一律落 review\，不进产品 tests\，避免动 Coder 测试面 | 本设计实施纪律 |
| A10 | 迁移方式=新文件 platform_utils.py + 6 处调用点改薄包装/直改 import；product 现有函数名（`recycle_path` 等）可留包装保调用面不动 | PR diff 只含调用点与新文件 |

**Qt 键位证据（A7 依据）**：Qt 默认把 macOS Command 重映射到 `Qt::ControlModifier`（"Ctrl+J"→⌘J），真 Control(⌃)=`Qt::MetaModifier`；见 [Qt 文档 Qt::AA_MacDontSwapCtrlAndMeta](https://doc.qt.io/archives/qt-6.6/qt.html#2)。故 `QKeySequence("Ctrl+[")` 在 mac 渲染 ⌘[，win 渲染 Ctrl+[（win 分支仍返回 "Ctrl+Esc"，不受影响）。

---

## §4 实施顺序与红线（给 Coder 的一页收口）

1. **顺序**：先落 platform_utils.py（含 A2 顶层 import 白名单）→ 逐处迁移 #1→#6（每处跑 A4）→ review\ 断言脚本复跑 A1-A10 → 程序员在 `git archive` 空口快照上复核（禁读工作区业务码）→ Chief 放行。
2. **红线**：不动 Windows 产品码行为一行（A1-A10 全绿是唯一放行口径）；title_frame.py 本体不动（W162/DPI 修复不得回退）；不新增 Windows 端依赖（send2trash 必须带 `; sys_platform=="darwin"` 环境标记）；mac 分支只 import 不执行；不影响 1.4.3 主线发包（实施在 1.4.3 后）。
3. **失败安全**：mac 分支任何异常→返回 False/0，绝不回落 `os.remove`；`reveal_in_file_manager` 失败可回落 `_open_dir`（目录场景现行为）。
