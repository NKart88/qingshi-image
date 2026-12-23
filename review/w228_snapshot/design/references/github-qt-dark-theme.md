# GitHub 参考 · Qt/PySide6 深色主题设计

> 目的：为 image-tool 的 theme.qss 找**可直接借鉴**的成熟做法。筛掉纯网页/视频产物，只留 Qt Widgets + QSS 桌面项目。
> 检索日期 2026-12-14。

## 一、值得参考的仓库

| 仓库 | 定位 | 为什么相关 | 可借鉴点 |
|---|---|---|---|
| [ColinDuquesnoy/QDarkStyleSheet](https://github.com/ColinDuquesnoy/QDarkStyleSheet) | 最成熟的 Qt 深色 QSS（Qt4/5/6、PySide/PyQt 全兼容） | 和我们一样是「令牌→QSS」，且是事实标准 | **分层色阶**、**accent 5 档状态**、disabled 单色（见下 §二） |
| [bugcodex/qtshadcn](https://github.com/bugcodex/qtshadcn) | shadcn/ui 风格的 Qt 主题框架，XML 调色板→Jinja2→QSS | **架构与我们 tokens.py 几乎一致**（令牌→渲染→setStyleSheet） | shadcn 的 22 令牌命名法（background/foreground/card/popover/muted/border/ring/input/accent…），语义化命名可对齐 |
| [Wanderson-Magalhaes/Modern_GUI_PyDracula_PySide6_or_PyQt6](https://github.com/Wanderson-Magalhaes/Modern_GUI_PyDracula_PySide6_or_PyQt6) | 流行现代 GUI 模板（深紫调 + 圆角） | 结构清晰、观感「高级」，适合当审美参照 | 圆角节奏、标题栏/侧栏分区、hover 过渡思路 |
| [PyOneDark](https://github.com/Wanderson-Magalhaes/PyOneDark_Qt_Widgets_Modern_GUI) | One Dark（VS Code/Atom 配色）PyQt 实现 | 编辑器级层次 | 侧栏导航 + 顶栏的模块分区 |
| [qt-material](https://github.com/UN-GCPDS/qt-material) | Material Design 风格 QSS | 现成主题多 | Material 的 elevation 概念（但 Qt 仍无真阴影，靠色阶） |

## 二、QDarkStyle 实测色阶（关键启发）

从 `qdarkstyle/colorsystem.py` + `dark/palette.py` 取到的真实值：

**背景 6 档（Gray）**：`#19232D → #293544 → #37414F → #455364 → #54687A → #60798B`
→ 相邻档**每通道差约 10–16 灰阶**，肉眼一眼分得出层级。

**文本 4 档**：主 `#DFE1E2` / `#C0C4C8` / `#ACB1B6` / 次 `#9DA9B5`；disabled 单列 `#788D9C`。

**Accent 5 档（Blue，用于状态）**：`#26486B / #346792 / #1A72BB / #259AE9 / #37AEFE`
→ 一个主色拆成 5 级：边框 / 次 / 主 / hover / pressed，**不同状态用不同档**，不是同一个蓝硬套。

## 三、映射到我们的待办（P4 / P5 / 立体感）

### 3.1 为什么我们的立体感还偏「平」——根因找到了
QDarkStyle 背景相邻档差 ~10–16 级；我们 `bg-base #0e1016 → bg-card #14171e` 只差 **6 级**，`bg-card → bg-card-hi` 差 **12 级**（本轮已调大）。DESIGN.md §2.1 原规则「相邻 ≥ 4 灰阶」**定得太小**，应提到 **≥ 8–10**。
- **建议改法**：把卡片底相对窗口底再拉开一档（如 bg-card #14171e → #171b24，或窗口底 bg-base 再压暗到 #0b0d12），让「面板 vs 背景」对比接近 QDarkStyle 的档位差。改后跑 test_tokens 复核对比度仍达标。

### 3.2 P4 蓝色过载 → 学 QDarkStyle 的 accent 5 档拆分
现在 brand 一个值同时当：主按钮、勾选框、滑杆、选中行、sectionTitle 竖条、聚焦环、splitter、缩略图。
- **借鉴**：定义 `brand-1..5`（深→浅），**操作类**（主按钮/CTA）用中档，**状态类**（选中行/勾选/聚焦环）各用固定一档，禁用/悬停走相邻档。至少把「选中态」与「可点操作」分到不同档，视觉上不再一个蓝糊到底。

### 3.3 P5 卡片同级 → 学 shadcn 的 `card` vs `muted` 语义
shadcn 有 `card`（凸面板）和 `muted`（弱化区）两种容器令牌。
- **借鉴**：给右侧四卡分「主卡（bg-card-hi 渐变，本轮已做）/ 次卡（bg-card 平、边框更弱）」两级，或用一个 `#panel` 外层容器把「压缩相关」和「输出相关」分组，减少同级平铺感。

## 四、结论：要不要引入这些库？
- **不建议直接 pip 装 QDarkStyle/qtshadcn 替换我们的 theme.qss**——我们已有自己的 tokens.py 体系、几何锁 `_GEOM_LOCK`、30000×20000 大图约束，换库=推倒重来且会破坏既有验收。
- **建议只借「方法」**：色阶步长、accent 分档、容器语义命名。落地为 tokens.py 里新增几档 + theme.qss 接线，改动可控、可逐条核对。
