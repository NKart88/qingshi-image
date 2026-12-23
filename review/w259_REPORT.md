# W259 · 1.4.3 重打报告（样式基线收口 + 版本 1.4.3）

## 提交
- `e2b06cb`：产品代码 + 断言（`app.py`、`brand.py`、`editor_ui.py`、`viewer.py`、`design/titlebar.py`、`test_gui.py`）
- `3e43220`：版本号全链升 1.4.3（`brand.py`、`version_info.py`、`installer.iss`、`image_tool.spec`、`test.py`）
- 证据提交：本文件、`review/w259_*` 脚本/日志、`review/w259_shots/` 32 图

## 构建产物（dist_143，基于 HEAD 3e43220；dist_141/dist_142 未动）
- 安装包：`C:\Users\82389\Documents\deepseek-harness\default-workspace\image-tool\dist_143\QingshiSetup-1.4.3.exe`
  - 字节数 102,588,406
  - SHA256 `D8BC4BF512C67CAF90B8F72FD8DD737F340A88CCF617FB3249AC0A5AAD8E065E`
- 主程序：`dist_143\QingshiImage\QingshiImage.exe`，6,798,153 字节
  - SHA256 `1C1958E72489A8A40E889E80366FF0AE660666BD95C5B45D66690E73EB10DE38`
- PyInstaller PYI_EXIT=0（`review/w259_pyi.log`）、Inno Setup ISCC_EXIT=0（`review/w259_iscc.log`）

## 门禁
| 项 | 结果 | 日志 |
|---|---|---|
| 包产物探针 `w259_exe_check.py` | EXIT=0 FAILS=0（版本资源 1.4.3、brand 资源 sha、新符号含 design.titlebar/apply_titlebar_button/titlebar_button_qss/_InfoRows/setColumnMinimumWidth/aboutLockup/_style_title_bar） | `review/w259_exe_check.log` |
| 安装器静态核验 `w259_iss_static_check.py` | EXIT=0 FAILS=0（TASKS=19、REG_HKCU=87、UNINSTALL_RUN=36、版本静态核验 1.4.3） | `review/w259_iss_static.log` |
| 真实启动 `w259_real_launch.py` | REAL EXIT=0，A 8.4s / B 8.0s，viewer=True no_main=True，W259_REAL_SMOKE PASS | `review/w259_real_launch.log` |
| 包内字节码冒烟 `w259_pkg_smoke.py` | 见文末补充（在 CArchive/PYZ 内加载 18 个模块，跑 test_gui 52 条） | `review/w259_pkg_smoke.log` |
| 版本改动回归 `test.py`（快照 3e43220） | TEST EXIT=0 | `review/w259_v143_test.log` |
| 产品回归 `test.py`（快照 e2b06cb） | TEST EXIT=0 | `review/w259_wt_test.log` |
| 全量 `test_gui.py`（快照 e2b06cb，worktree image-tool-w205run） | RUN=1 EXIT=0 PASSMARKS=52 FAILWORDS=0 SECS=455.7 | `review/w259_gui.log` |
| 定向 10 项（W259/P1×6 相关） | SEL_SUMMARY 0 []（全部 PASS） | `review/w259_sel.log` |
| 取证截图 `w259_shots.py` | W259SHOTS PASS 32/32（浅/深 × 746/1280/1920：悬浮条看图态与编辑态、底栏、信息卡、顶栏胶囊、关于页） | `review/w259_shots.log`、`review/w259_shots/` |

## 交付范围（对应 1.4.3 派单 1–4）
1. **#W254**：看图悬浮条按钮顺序 `‹ › − 滑块 + 适应窗口 1:1 图片信息 提取文字 ⋯ | 批量(描边带图标) 编辑(实心主钮最右)`，编辑态悬浮条隐藏不变；主题胶囊 68×28（W254 已定，本单不动）；关于页主区 `bg-card`（浅白/深暗）+ 顶栏关于钮透明无白块。
2. **#W255 + #W260**：编辑底栏 6 钮同一外高 34、水平中心线一致（实测 0px 差）、不再顶边；信息卡 `标签:数值` 行改两列（`_InfoRows`），同卡标签列等宽、数值左缘一致、基线±2px。
3. **#W256 基线收口（P1×6）**：逐条见下。
4. **门禁/版本/出包**：见上。

### P1×6 before → after
| 项 | before | after | 断言 |
|---|---|---|---|
| P1-1 悬浮条钮 | 钮 32 高 / r8 / fs13 / padding 0 12，滑块 160×32，文字钮窄窗裁切 | 条内钮 30 高 / r6 / fs12 / padding 0 10（`viewer.py:_bar_qss`），`ctl_bar`/`tool_bar` 统一 32 高，圆钮 30×30，`sld_zoom` 140×20，两行对齐 | `test_w259_style_baseline`：顺序、样式串、钮⊂行⊂容器、上下对称留白、三档×浅深 |
| P1-2 编辑底栏高度族 | 取消/另存为/完成 34，撤销/重做/对比原图 30，QSS `editBtn` 28 → 三档并存 | 整排 34：`#editBtn` 内容高 28→32（+2 border=34，`theme.qss`/`theme_light.qss` 同步并重跑 `build_theme.py`），`btn_undo/redo/compare` fixed 34；取消钮 ghost padding `0 14px`、minWidth 56 | `test_w255_bar_baseline`：6 钮高=34、中心差≤1、顺序/间距/不越界；`test_w259_style_baseline` 主按钮 34 |
| P1-3 关于页 | dlg 无显式底色/autoFill，margins 32/28/32/24，lockup 自动撑满，版本胶囊 r13 | dlg `WA_StyledBackground+autoFill+palette Window=bg-card`（`brand.py:76-80`），margins 20（`:85`），lockup 固定 176 高透明 12px 圆角且水平居中（`:97-109`），版本胶囊 `border-radius:999px`（`:170`） | `test_w259_style_baseline`：lockup 176 居中≤2px、抓帧四角==bg-card、无白块；抓帧浅深各一 |
| P1-4 顶栏按钮同源 | app.py 批量顶栏与 editor_ui 编辑顶栏各写内联 QSS（padding 0 11 vs 0 10、`#e81123` 字面量两处） | 新 `design/titlebar.py`：`titlebar_button_qss(object_name, col, role)`（ghost/win/close，ghost 实高 30、r6、fs13、padding 0 10、透明底；close hover 走 danger token）+ `apply_titlebar_button`；`app.py:1664-1673`、`editor_ui.py:3072-3083` 改用 | 断言三处 ghost QSS 归一化相等、高 30 居中、win/close 同源、无 `#e81123` 字面量；exe 探针确认 `design.titlebar` 模块在包内 |
| P1-5 主按钮 34 | 批量开始 34 / 编辑完成 34 / 悬浮条编辑 32 / theme `#cta` 36 四档 | `app.py:797 QPushButton#cta[tall="true"]{min-height:16px;}`（16+16+2=34）；悬浮条主钮按 P1-1 组件内统一 30（不跟跨页 34 档）；跨页主行动同屏统一 34 | `test_w259_style_baseline` 主按钮 34；`test_w254_float_capsule_about` 悬浮条内 30 |
| P1-6 pending 条按钮 | 待应用裁剪条按钮与相邻 ghost 不同高 | 已统一 30（`_PendingBar` 内按钮 setFixedHeight(30)），无进一步改动 | 原有断言保持通过；W259 定向 10 项全绿 |

### P2×10 处置
| 项 | 处置 |
|---|---|
| P2-1 内联 QSS 字面量 40+ 处 | 挂 1.4.4（本批只新建 `design/titlebar.py` 一处收口） |
| P2-2 四层样式源无优先级约束 | 挂 1.4.4（本批用公共函数收口顶栏，不改分层规则） |
| P2-3 圆角值孤例 | 本批修 aboutVer 胶囊 r13→999；其余（hint 6、dirtyChip 8、toggle 11 等）挂 1.4.4 |
| P2-4 QSlider 几何双源 | 挂 1.4.4（本批 P1-1 只收紧悬浮条 sld_zoom 140×20；theme 与内联双源未并） |
| P2-5 字号混用 | 本批修悬浮条 fs13→12（P1-1 派生）；其余挂 1.4.4 |
| P2-6 editBtn 28 vs rotate/pending + strip_host 68 魔数 | 本批修 editBtn 28→32 对齐底栏 34；`strip_host` 魔数未动，挂 1.4.4 |
| P2-7 预设 chip 60/62 | 挂 1.4.4 |
| P2-8 禁用态色字面量 | 挂 1.4.4 |
| P2-9 tooltip/menu 两种实现 | 挂 1.4.4 |
| P2-10 深浅 focus 环 2px/1px | 挂 1.4.4 |

## 断言总数
- `test_gui.py` 全量 52 条 PASS（含新增 `test_w259_style_baseline`，注册于 `test_gui.py:6523`）。
- 定向 10 项 PASS；截图 32/32；包探针 0 失败；安装器静态 0 失败；真实启动 PASS。

## 取证截图（`review/w259_shots/`，共 32 张）
- 悬浮条：`w259-悬浮条-看图-{746,1280,1920}-{浅,深}.png`、`w259-悬浮条-编辑态-{746,1280,1920}-{浅,深}.png`
- 底栏：`w259-底栏-{746,1280,1920}-{浅,深}.png`
- 信息卡：`w259-信息卡-{746,1280,1920}-{浅,深}.png`
- 顶栏胶囊：`w259-顶栏胶囊-{746,1280,1920}-{浅,深}.png`
- 关于页：`w259-关于页-{浅,深}.png`

## 包内冒烟补充
- `review/w259_pkg_smoke.log`：`PKG_SMOKE_EXIT=0`、`PKG_SMOKE_DONE`，18 个模块从包内载入（design.tokens/…/design.titlebar/brand/…），包内跑 test_gui 52 条全部「通过 ✔」（52 个通过标记，无 Traceback/AssertionError）。

## 未做
- 1.5.0 规划功能（素材库/设置窗/水印模板等）未动；P2 系统性项挂 1.4.4。

## 风险 / 说明
- 全量 test_gui 跑在快照 e2b06cb（产品码）；其后 `3e43220` 仅版本号与断言文案（`test.py` 已回归 EXIT=0），未改 GUI 代码。
- 安装器与 1.4.1/1.4.2 同口径：未在本机实际运行安装器（不改注册表/文件关联），启动用 dist_143 包内 exe。
