# ② 悬浮条截字 · DPI/字体根因报告（W157/W163 欠账 · 只诊不改）

日期：2026-12-22 06:05 ｜ 复现脚本：`pi_test\probe_dpi_clip.py`（v2，windows 平台，矩阵 3 缩放 × 2 字体 × 2 样式）｜ 证据截图：`pi_test\shot_dpi_*_{old,new}_*.png`

## 结论（根因）

**旧悬浮条按钮样式的"内容盒零余量"是截字根因，DPI/字体度量差是翻车触发器，offscreen 探针字体度量偏小造成了"探针全绿、实机翻车"的假象。**

量化（实测，行高固定 46 = 真实一行条高，钮区 32，上下边距 7）：

| 样式 | 钮高 | 内容盒 | 字体度量 fm.h | 余量 | 判定 |
|---|---|---|---|---|---|
| 旧（778bdcd 原文 `padding: 5px 9px`、无 min-height） | 27 | **17px** | 16px | **+1px** | 零余量，任何 +2px 度量差即 CLIP |
| 新（W157 `_bar_qss`：`min-height:32` + `padding:0 12` + `font-size:13`） | 32 | **32px** | 16~21px | **≥+11px** | 任意 DPI/字体安全 |

机制链：
1. 旧样式内容盒 = 27 − 2×5 = 17px，而 13px 字体行度量 16~17px —— 只剩 1px。真实环境里只要度量 +2px（下面任一因素），文字下半截即被垂直裁掉（用户截图「时针 9 / K平翻车」形态吻合）。
2. 触发 +2px 的真实环境因素（按证据强度排序）：
   - **真实字体替换**：探针环境缺 PySide6 字体目录（Qt 报 `Cannot find font directory …\PySide6\lib\fonts`，回退字体），而实机默认字体 Microsoft YaHei UI 行度量更大（同为 13px，bbox.h 实测 17 vs 16）；
   - **系统缩放置整**：本机 Qt 实见 `devicePixelRatio=2.0`，注册表 `PerMonitorSettings\… DpiValue=2` —— 本机即存在 200% 缩放路径；实机 125%/150% 下 QSS px 与字体 px 分别取整（13px→16.25→17），1~2px 差额从余量里扣；
   - offscreen 探针在 96dpi/无缩放/回退字体下度量恰好最小 → 矩阵全绿。
3. **W157 修复已结构性消除**：内容盒 32px vs 最坏度量 21px，余量 ≥11px；探针矩阵 6 组合（1.0/1.25/1.5 × default/YaHei UI）old/new 全部 ok，新样式在全部组合下无截字。

## 方法论备注（供后续探针复用）

- `QT_SCALE_FACTORS` 在本机 PySide6（offscreen 与 windows 两平台）实测**不生效**：`logicalDotsPerInch` 恒 96、`devicePixelRatio` 不随 1.25/1.5 变 —— 分数缩放维度无法在本机自动化直接复现，只能用「字体度量 + 内容盒余量」代理判定（本报告采用）。
- 探针必须用**真实 windows 平台 + 固定行高约束**（v1 offscreen 无布局约束，钮高自由生长，测不出边界）。

## 处置

- **无需改码**：W157 已确认稿样式（4ab25eb 已进 1.4.0 包）余量 ≥11px，结构性安全；本报告只诊不改。
- 若实机装机实测仍见截字，下一步查该机 `PerMonitorSettings` 与实际字体回退（`QApplication.font().family()`），届时才需要动码。
