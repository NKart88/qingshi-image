# W135 ③ 安装向导勾选页取证记录（含一次失败的安装尝试与残留）

时间：2026-12-21 12:32–12:45（+08:00）
产物：`dist_w124\NkartSetup.exe`（rev5b，bytes=48529076，sha256=8c7bec52fde67f13064cb68e3ede7ccbbb54aa90cd3bdd7d677258ec3401c375）

## 1. 截图（交付物）

| 文件 | 内容 |
| --- | --- |
| `w135_wizard_tasks_page.png` | 「Select Additional Tasks」页顶部：附加任务 2 项（创建桌面快捷方式、关联全部图片格式）已勾选；常见组 6 项（png/jpg/jpeg/webp/gif/bmp）全部未勾选 |
| `w135_wizard_tasks_page_scroll03.png` / `_scroll06.png` | 列表滚动中段 |
| `w135_wizard_tasks_page_scroll12.png` | 更多格式组 11 项（avif/tif/tiff/jxl/jp2/j2k/ppm/pgm/pbm/dib/ico）全部未勾选 |
| `w135_wizard_tasks_page_scroll15.png` / `_scroll18.png` | 列表尾部 |
| `w135_wizard_tasks_page_flag0.png` | 同页 PrintWindow flag=0 版本（对照用） |

脚本：`review\w135_wizard_capture.py`（默认桌面启动 → 10ms 轮询按**映像路径**枚举所有安装器进程窗口 → 一出现即 `SW_HIDE` 并移到 (-4000,-4000) → 到勾选页即停，**点击次数=0** → DPI 感知后 `PrintWindow` 截整窗 → 只 kill 安装器进程）。
取证前提：向导窗口属于 SetupLdr 的 `/SL5=` **子进程**；向导是 DPI-aware，截图进程必须 `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)`，否则只截到左上角（649x497 → 实际 1298x993，200% 缩放）。

## 2. 一次失败的安装尝试（不是本脚本点的）

12:32:16 起的某次运行中，向导被**第三方（用户或其他人）在默认桌面上手动点到了「安装」**（本脚本记录 `点击次数=0`）。安装器日志（`w135_inno_tmp\wizard.log`，已被后续运行覆盖，此处摘录关键行）：

```
12:31:52.290  Setup version: Inno Setup 6.7.3  (Windows 10.0.26300)
             User privileges: None / Administrative install mode: No
             Install mode root key: HKEY_CURRENT_USER / 64-bit install mode: Yes
12:32:23.769  Starting the installation process.
             Directory for uninstall files: C:\Users\82389\AppData\Local\Programs\NkartImageEditor
             Creating new uninstall log: ...\unins000.dat
             Fatal exception during installation process (Exception):
             CreateFile failed; code 5. 拒绝访问。
             User chose OK. / User chose OK.
             Rolling back changes.
             Starting the uninstallation process. / Uninstallation process succeeded.
12:32:27.464  Log closed.
```

原因：我的 shell 无法写入用户安装目录（code 5），且当时该目录里的 `NkartImageEditor.exe` 可能仍被占用；安装失败后回滚，但**卸载日志 unins000.dat 没建成，回滚无可回滚项**，注册表写入全部留下。

## 3. 残留现状（`review\w135_reg_residue.py` 只读盘点，12:44）

- `HKCU\Software\Classes\NkartImageEditor.<ext>` × **17**（avif/bmp/dib/gif/ico/j2k/jp2/jpeg/jpg/jxl/pbm/pgm/png/ppm/tif/tiff/webp），**值齐全**：默认值 `Nkart 图片批量处理器`、`DefaultIcon`、`shell\open\command` 指向 `C:\Users\82389\AppData\Local\Programs\NkartImageEditor\NkartImageEditor.exe "%1"`。
- `HKCU\Software\Classes\.<ext>\OpenWithProgids` 中 `NkartImageEditor.<ext>` × **17**。
- `HKCU\Software\Classes\Applications\NkartImageEditor.exe`（`FriendlyAppName` + `shell` + `SupportedTypes`）。
- 卸载项 `{7C2E9A64-5B1F-4E33-9A0D-NkartImageEditor01}_is1`：`DisplayVersion=1.3.4`、`InstallDate=20261221`、`Inno Setup: Selected Tasks = desktopicon,associmg`、`UninstallString` 指向 **不存在的** `unins000.exe`（安装目录里没有该文件）。

即：**文件关联现在是可用的**（双击/打开方式能拉起安装目录里的 rev5b 程序），但**卸载入口是坏的**。

## 4. 结论与建议

- rev5b 的 `[Registry]` 写入在真实安装流程中**确实生效**（值齐全，验证了此前「缺 `ValueType: string` 只建键不写值」的修复）。
- 向导界面是英文：`installer.iss` 第 68–69 行 `Name: "chinesesimplified"; MessagesFile: "compiler:Default.isl"`，而本机 Inno 6 安装里 `Languages\` 目录**没有任何中文 .isl**，无法用内置文件改中文（需自备 .isl，另议）。
- 建议：让用户**关闭正在运行的程序后自行运行一次 rev5b 安装器**完成安装（可生成 unins000.exe、修好卸载入口）；或由我按指令清掉上述 17+17+1 项残留。**在得到明确指示前我没有删除任何注册表项。**
- 真实 `/TASKS=` 冒烟无法在本 shell 完成：安装到用户目录会 code 5 失败；若改 `/DIR=` 到临时目录，会改写用户机器上的卸载项与关联，需先裁决。
