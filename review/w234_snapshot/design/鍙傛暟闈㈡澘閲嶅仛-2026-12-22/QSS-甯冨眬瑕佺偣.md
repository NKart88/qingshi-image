# QSS / 布局落地要点（给 Coder · #W174）

> 运行源：面板构建 `editor_ui.py`；样式 `design/theme_light.qss`（浅）与 `design/theme.qss`（深，令牌名 `@xxx`，由 `build_qss()` 替换）。两者结构对齐，改一处改两份。
> 原则：只动「面板布局 + 控件样式」，不碰 `core.py`/算法/撤销栈。滑杆数值、分组、色块都是**显示层**改造，绑定关系不变。

## §A 全局箭头黑方块 bug（P0，先修这个，一处修全 App 受益）
**现象**：文字面板「字体/字号/描边宽/对齐」的下拉与步进箭头渲染成**实心小黑方块**（见 `before-text.png`）。
**根因**：`theme_light.qss:315-321`（`QComboBox::down-arrow`）与 `:340-349`（`QSpinBox::up-arrow/down-arrow`）用 CSS 三角惯用法 `width:0;height:0;border-*:transparent;border-top/bottom:5px solid @fg-2`。Qt 的 `QStyleSheetStyle` 对**子控件箭头**优先走 `image:`，border 三角在部分 Qt 版本/样式下回退成默认字形 → 方块。
**修法（二选一，推荐 1）**：
1. **真 chevron 资源**：新增 `assets/brand/chevron-down.svg`（细线 V，stroke=`currentColor` 或两枚配色），QSS 改
   ```
   QComboBox::down-arrow { image: url(assets/brand/chevron-down.svg); width:12px; height:12px; margin-right:@sp-5; }
   QComboBox::down-arrow:disabled { /* 半透明或换灰版 */ }
   QSpinBox::up-arrow   { image: url(assets/brand/chevron-up.svg); width:10px; height:10px; }
   QSpinBox::down-arrow { image: url(assets/brand/chevron-down.svg); width:10px; height:10px; }
   QSpinBox::up-button, QSpinBox::down-button { width:16px; }
   ```
   深浅两版各给一枚（或 svg 用令牌色）。资源路径与现有 `nkart://icon/check` 同机制（见 theme_light.qss:362）。
2. 若坚持纯 QSS：把 `::down-arrow` 的 `width/height` 设成非 0（如 `width:8px;height:8px`）并仍用 border 三角——**实测不稳**，故列为备选。
**验证**：截图字体下拉、字号步进、描边宽步进、对齐下拉四处箭头均为正常三角。

## §B 调色面板（`_page_adjust` [editor_ui.py:1012](../../editor_ui.py)）
1. **标题去说明**：`g = QGroupBox("调色（-100 ~ 100，双击滑杆归零）")` [:1015](../../editor_ui.py) → `QGroupBox("调色")`；范围/双击归零改挂 ⓘ：给 groupbox 标题旁加一个 `QToolButton`（`ⓘ`，`setToolTip("范围 −100~100；双击滑杆归零；拖动实时预览，松手记一步撤销。")`），或 `g.setToolTip(...)`。
2. **分组**：把 8 行拆成 3 个 `QGroupBox`/带组名的小节：
   - 影调：亮度、对比度、高光、阴影
   - 色彩：饱和度、色温、色调
   - 细节：锐度
   组名用 12px `@fg-muted` 700 的 `QLabel`（或 QGroupBox 标题，去掉边框见 §D）。**保持 `self.adj_sliders[key]` 字典与信号连接不变**（[:1017-1027](../../editor_ui.py)），只换容器与顺序。
3. **数值列**：每行从 `form.addRow(name, s)` 改为 `form.addRow(name, rowWidget)`，`rowWidget` = `QWidget`+`QHBoxLayout`：`[QSlider 1fr][QLabel 数值 定宽40 右对齐]`。数值 `QLabel` 监听 `s.valueChanged`：`0`→文本 `0` 色 `@fg-2`；`>0`→`+N` 色 `@brand`；`<0`→`−N` 色 `@brand`。建议封装一个 `def _slider_row(name, key, lo, hi) -> (QSlider, QWidget)` 复用（画笔/马赛克/模糊/任意角度同样受益，见 §E）。
4. **滑杆细槽双极填充**：QSS `QSlider::groove:horizontal` 高 4px、`border-radius:2px`、底 `@line`（浅）/`@line`（深）；`::sub-page`（左段）与 `::add-page`（右段）——双极性（−100~100）需要「从中心填充」，原生 sub/add-page 只支持从左/从右，**纯 QSS 做不出中心锚定填充**。两条路：
   - (a) 自定义 `ZeroSlider` 已存在 [:72](../../editor_ui.py)，重写 `paintEvent` 画中心→手柄的品牌色填充段（推荐，最可控，手柄 hover/pressed 缩放也在这做）。
   - (b) 退而求其次：保留原生 sub-page 左填充（非双极观感），仅把 groove 改细、handle 改 16px 圆 + 卡片色描边环 + 轻投影。
   handle QSS：`QSlider::handle:horizontal { width:16px;height:16px;margin:-6px 0;border-radius:9px;background:@brand;border:2px solid @bg-card; }`（去白描边见 theme_light.qss:368 W157 注释口径）。
5. **底部提示**：删 tip 第二行 [:1035](../../editor_ui.py)，只留「拖动实时预览，松手记一步撤销。」一行 `@fg-muted` 12px。
6. **全部归零降级**：`b = QPushButton("全部归零")` [:1031](../../editor_ui.py) 整行大按钮 → 移到标题行右侧的 ghost 文字按钮「重置全部」：`b.setObjectName("ghost")`（或新增 `#linkBtn` 样式：透明底、`@brand` 文字、hover `@bg-raise`），点击仍连 `self._adj_reset` [:1032](../../editor_ui.py)。

## §C 文字面板（`_page_text` [editor_ui.py:1100](../../editor_ui.py)）
1. **网格对齐**：`f = QFormLayout(g)` [:1104](../../editor_ui.py) 设 `f.setLabelAlignment(Qt.AlignLeft|AlignVCenter)`、`f.setFormAlignment(Qt.AlignLeft|AlignTop)`、`f.setHorizontalSpacing(@sp-4 12)`、`f.setVerticalSpacing(@sp-4 12)`，并给标签列固定宽（`f.setContentsMargins` + 每个 label `setMinimumWidth(72)` 或统一 `QFormLayout` field growth policy = `AllFields`）。
2. **粗体孤行**：`f.addRow("", self.chk_bold)` [:1125](../../editor_ui.py) → `f.addRow("样式", self.chk_bold)`（给标签，不再空缩进）。
3. **颜色/描边色改色块控件**：`btn = QPushButton("颜色…")` [:1119](../../editor_ui.py)（及 `btn2` [:1131](../../editor_ui.py)）→ 自定义 `ColorField`：`QPushButton` 设 `setText("颜色")` + 左侧 `icon` 为当前色的小方块（`QPixmap(16,16)` 填充当前色 + 1px 描边），并 `setObjectName("fieldBtn")`（次级 field 底/描边，非实心白胶囊）。`_pick_color()` [:1185](../../editor_ui.py) 选完色后**重绘该 icon**（现逻辑只改文本，需加 `btn.setIcon(newSwatchIcon)`）。
4. **对齐改分段控件**：`self.cmb_align = QComboBox()` [:1134](../../editor_ui.py) 三选项 → 一组互斥 `QPushButton`（checkable，`QButtonGroup`）或复用现有分段样式（顶栏分段规范）。选中段实心 `@brand`/`@ink`。**保持写回 `p["text_align"]` 不变**，把 `currentIndexChanged` 换成 `buttonGroup.idToggled`。若改动面太大，可暂留 QComboBox 但必须先修 §A 箭头。
5. **字号/描边宽**：QSpinBox [:1114/:1126](../../editor_ui.py) 修 §A 后即正常；可加 `setButtonSymbols(QSpinBox.UpDownArrows)` 保持右侧步进。
6. **底部提示**：同 §B.5，收进 ⓘ tooltip，留一行极简「点击画布放置，按住拖动调位置。」

## §D 面板容器统一（影响所有右侧面板）
- 现各面板用 `QGroupBox` 带默认边框 + 标题（如「画笔 / 橡皮擦」「马赛克」）。建议：面板容器**去 GroupBox 硬边框**，改「组名 QLabel + 留白」分区（与调色 3 组一致），视觉更轻、更贴卡片风格。若保留 QGroupBox，统一 `border:1px solid @line; border-radius:@r-card; padding:@sp-6`，标题 `@fg-2 13px 600`。
- 统一 `QFormLayout` 的 `HorizontalSpacing/VerticalSpacing` 与标签列宽，杜绝逐页手调。

## §E 同批整改清单（其余右侧面板，同类问题）
> 本次只出调色+文字两稿；下列面板**复用同一套修法**（§B 滑杆数值+分组、§C 色块/对齐、§A 箭头、§D 容器），建议同批或紧随其后做。行号为运行源 `editor_ui.py`。

| 面板 | 函数:行 | 同类问题 | 套用 |
|---|---|---|---|
| 裁剪 | `_page_crop` :886 | QGroupBox 标题；滑杆/数值无统一；主按钮需 `#primary` | §B §D |
| 旋转/翻转 + 任意角度 | `_page_rotate` :973（任意角度 QGroupBox :997） | 角度滑杆无当前值显示；角度数值应可见 | §B.3 §B.4 |
| 画笔/橡皮擦 | `_page_brush` :1041 | 大小/硬度/不透明度滑杆**无数值**(:1046-1055)；「颜色…」白胶囊(:1056)；`addRow("", chk_erase)` 孤行(:1062)；两行灰字 tip(:1064) | §B.3 §C.2 §C.3 §B.5 |
| 马赛克 | `_page_mosaic` :1070 | 块大小滑杆无数值(:1075)；tip 一行(:1079) | §B.3 |
| 模糊涂抹 | `_page_blur` :1085 | 笔刷大小滑杆无数值(:1090)；tip(:1094) | §B.3 |
| 形状 | `_page_shape` :1149 | 类型 QComboBox(:1154) 箭头黑方块；线宽 QSpinBox(:1161) 箭头；「颜色…」白胶囊(:1167)；`addRow("", chk_fill)` 孤行(:1173) | §A §C.2 §C.3 |

**优先级**：§A 箭头（P0，全局）→ 调色 + 文字（P0，用户点名）→ 画笔/形状（P1，含白胶囊+孤行+箭头）→ 旋转/马赛克/模糊（P1，仅滑杆数值）→ 裁剪（P2）。

## 一句话给 Coder
先修 §A 一处 QSS 箭头（全 App 下拉/步进都恢复正常三角），再按 §B/§C 把调色、文字两面板做成分组+数值列+细槽双极滑杆+色块控件+分段对齐+ⓘ说明，其余面板套 §E 同批跟进。全程不碰算法与撤销逻辑。
