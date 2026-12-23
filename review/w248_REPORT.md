# W248 · 1.4.2 打包与门禁报告

基准：HEAD `a18e5bc`（产品码 `b6c5005` + 版本号全链升 1.4.2）

## 产物（dist_142，dist_141 旧包未动）

| 文件 | 字节数 | SHA256 |
| --- | ---: | --- |
| `dist_142\QingshiSetup-1.4.2.exe` | 102,451,212 | `1B9136DFDE2DA74C17E0B2A9637240267197BBF57E45A2101086C275951BC292` |
| `dist_142\QingshiImage\QingshiImage.exe` | 6,791,661 | `08FA2957DABFDE13D18890586F92B8FBC6AE624E57305F17EBDF924DC8CEE0F1` |

## 版本号全链（commit a18e5bc）

- `brand.py:21-22`：`VERSION="1.4.2"`、`VERSION_INFO="1.4.2.0"`
- `version_info.py`：filevers/prodvers (1,4,2,0)、FileVersion/ProductVersion "1.4.2.0"
- `installer.iss`：AppVer / VersionInfoVersion / ProductVersion 1.4.2.0、OutputBaseFilename `QingshiSetup-1.4.2`
- `image_tool.spec`：版本注释 1.4.2.0
- `test.py:1459-1474`：版本断言 1.4.2
- 产物版本资源复核：exe FileVersion/ProductVersion = (1,4,2,0)；安装器 ProductVersion 1.4.2.0（ctypes + PowerShell 双查）

## 门禁结果

| 门禁 | 结果 | 日志 |
| --- | --- | --- |
| PyInstaller | PYI_EXIT=0 | `w248_pyi.log` |
| Inno Setup | ISCC_EXIT=0 | `w248_iscc.log` |
| 包产物探针 `w248_exe_check.py` | FAILS=0（173 行逐项 OK：版本资源/品牌资源/符号含 1.4.2 不含 1.4.1/新增 W241/W242/W245 符号/包内 QSS/README） | `w248_exe_check.log` |
| 安装器静态核验 `w248_iss_static_check.py` | FAILS=0（TASKS=19、REG_HKCU=87、UNINSTALL_RUN=36、版本静态核验通过） | `w248_iss_static.log` |
| 真实启动 `w248_real_launch.py` | W248_REAL_SMOKE PASS（无参 9.4s 仅看图窗；带图 9.2s 仅看图窗；未注入键鼠、未抓屏） | `w248_real_launch.log` |
| 包内代码冒烟 `w248_pkg_smoke.py` | 17 个模块从包内载入（app 自 CArchive、其余自 PYZ），test_gui 48✔ / 0 失败，PKG_SMOKE_EXIT=0 | `w248_pkg_smoke3.log` |
| 版本改动回归 `test.py` | TEST_EXIT=0 | `w248_version_test.log` |

说明：与 1.4.1 同款门禁，未实际运行安装器（不改注册表/文件关联）；启动与功能验证用的是 dist_142 包内 exe 与包内字节码。

## 1.4.1 → 1.4.2 变更清单（供 RELEASE 页）

- 修复编辑页「模糊涂抹」工具无效（`d7db4de`）
- 看图悬浮条「⋯」鼠标悬停约 250ms 自动弹出菜单，移出收起（`be28410`）
- 看图放大/超过适应窗口后自动切手掌光标，可直接拖拽平移；空格临时平移保留（`be28410`）
- 批量页默认进入「简单」模式；不再恢复上次的高级模式（`be28410`）
- 图片信息面板固定 256px，修复鼠标在图右缘移动时整屏抖动（`be28410`）
- 图片信息面板增强（`bb814db`）：百万像素/长宽比等基础信息；JPEG 色度采样、渐进/基线、质量估计；PNG 位深/颜色类型/隔行及 gAMA/iCCP/文本块；GIF/WebP/TIFF/PDF 摘要；EXIF 拍摄信息（时间、相机/镜头、光圈/快门/ISO/焦距/GPS、Software 文本匹配）；ICC 配置名；alpha；主色调 top5；卡片分组、可滚动
- 裁剪比例成对切换（4:3↔3:4、3:2↔2:3、16:9↔9:16）（`bb814db`）
- 方案④改版与单画布动线（`98de397`）：
  - 顶栏撤掉「看图|编辑」分段槽，改为常驻主题切换胶囊（☀/🌙 + 品牌色滑块，0.22s 动画），批量/看图/编辑三页一致
  - 批量页顶栏统一：‹ 返回看图 / 批量处理 / 主题胶囊 / 关于 / 窗控；返回恢复离开前状态（看图或编辑、当前图、胶片条位置）
  - 看图悬浮条新增常驻「批量」「编辑」入口
  - 「● 已保存/未保存」chip 改为小圆角矩形（r=8）
  - 文字工具就地输入：选文字工具→点画布就地出现输入框→回车确认 / Esc 取消；双击已放文字可再编辑最后一条（修复双击重复放置）
  - 编辑/看图「⋯」菜单保留主题切换项
- W245 红牌整改（`b6c5005`）：编辑底栏新增「取消」钮（ghost 文字钮，位于「对比原图」分隔线右侧，底部操作区顺序 取消 → 另存为… → 完成；有未保存改动走保存/放弃/取消浮条，Esc 同义）；「● 已保存/未保存」chip 移到顶栏左区紧跟文件名（间距 8px）
- 版本号全链升 1.4.2（`a18e5bc`）

未含：A9 顶栏「主题」文字 label（不做）；「任意多条文字独立命中/编辑/删除」留 1.4.3。
