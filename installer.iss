; ============================================================
; 轻识图片批量处理器（QingshiImage） — Inno Setup 安装脚本（W73-B，W134 rev5 改按格式勾选）
; W164 NKart 清零：用户可见名全换「轻识图片批量处理器」；产物 QingshiSetup-1.4.3.exe、
; 程序 exe QingshiImage.exe；AppId/DefaultDirName/ProgID 键名保持不变（保覆盖安装与关联接管）。
; 生成安装包（默认取仓库 dist\QingshiImage）：
;   iscc installer.iss
; 指定别的程序目录（默认即上面的 dist\QingshiImage，一般无需覆盖）：
;   iscc /DSourceDir=其他目录\QingshiImage installer.iss
; 产物：dist\QingshiSetup-1.4.3.exe（OutputDir 可用 /O 覆盖，文件名可用 /F 覆盖）
; 脚本留在仓库，可随时重复生成；W71 界面重做已落地，按最终版打包。
;
; W134 rev5（用户：「安装的时候可选勾选图片格式是否覆盖」）：
;   原来只有一个「关联图片文件到本程序」勾选项（associmg），现在拆成按格式逐项勾选：
;     · 附加任务组：associmg = 一键关联全部 17 种（保留旧任务名，老的静默参数 /TASKS=associmg 继续可用）
;     · 常见组（6 种）：png / jpg / jpeg / webp / gif / bmp
;     · 更多格式组（11 种）：avif / tif / tiff / jxl / jp2 / j2k / ppm / pgm / pbm / dib / ico
;   每个格式的注册表四件套 + SupportedTypes 行只挂自己的任务（外加 associmg 一键全选），
;   所以「只勾其中几种」时只会写这几种的键；卸载仍全清（见 [UninstallRun] 兜底）。
;   默认全部不勾（opt-in，保持"用户可控"传统）；若要让常见组默认勾上，去掉对应行的 `Flags: unchecked`。
;   静默安装示例：QingshiSetup-1.4.3.exe /VERYSILENT /TASKS="assoc_png,assoc_jpg"   （只关联 .png/.jpg）
;                 QingshiSetup-1.4.3.exe /VERYSILENT /TASKS="associmg"              （全部 17 种）
;                 QingshiSetup-1.4.3.exe /VERYSILENT /TASKS=""                     （一个都不关联）
;
; 语法注意（Inno Setup 6.7.3 实测）：Tasks/Components 现在按布尔表达式解析，
;   逗号列表会报 `Invalid token ',' found`；"任一满足"必须写成 `Tasks: "a or b"`。
;   单个任务名（`Tasks: desktopicon`）两种写法都可用。
;
; 冒烟专用开关（正式打包不要传）：
;   /DAppId=<另一个 AppId>      —— 避免覆盖本机真实安装的卸载项
;   /DClassesRoot=<假根>        —— 把注册表写到假根（如 Software\ClassesSmokeW134），不碰真实关联
;   /DSmokeNoIcons              —— 整段跳过 [Icons]，冒烟不在真实开始菜单/桌面留快捷方式
;   例：iscc /DAppId={{5A0B1C2D-3E4F-4A5B-8C9D-0E1F2A3B4C5D} /DClassesRoot=Software\ClassesSmokeW134 /DSmokeNoIcons /O<tmp> /FNkartSetup_smoke installer.iss
; ============================================================

#ifndef SourceDir
  #define SourceDir "dist\QingshiImage"
#endif
#ifndef AppVer
  #define AppVer "1.4.3"
#endif
; W134 rev5：以下两个开关仅供静默冒烟隔离用，默认值即正式值
#ifndef AppId
  #define AppId "{{7C2E9A64-5B1F-4E33-9A0D-NkartImageEditor01}"
#endif
#ifndef ClassesRoot
  #define ClassesRoot "Software\Classes"
#endif

[Setup]
AppId={#AppId}
AppName=轻识图片批量处理器
AppVersion={#AppVer}
AppPublisher=NK
; W148 品牌最小集：主页/支持/联系方式（与 brand.py 单一来源同步维护）
AppPublisherURL=https://yjiw7bbxzs2c.meoo.run
AppSupportURL=https://yjiw7bbxzs2c.meoo.run
AppContact=82389890@qq.com
; W148：安装程序版本资源（右键属性可见；版本号与 brand.py VERSION 同步）
VersionInfoVersion=1.4.3.0
VersionInfoProductVersion=1.4.3.0
VersionInfoProductName=轻识图片批量处理器
VersionInfoCompany=NK
VersionInfoDescription=轻识图片批量处理器 安装程序
VersionInfoCopyright=© NK
DefaultDirName={autopf}\NkartImageEditor
DefaultGroupName=轻识图片批量处理器
DisableProgramGroupPage=yes
OutputBaseFilename=QingshiSetup-1.4.3
OutputDir=dist
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayName=轻识图片批量处理器
UninstallDisplayIcon={app}\QingshiImage.exe
SetupIconFile=icon.ico
; 用户可自由改安装目录（DefaultDirName 之上不锁死）
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式(&D)"; GroupDescription: "附加任务："
; W98：图片格式关联（仅当前用户，HKCU）——扩展清单与 core.INPUT_EXTS 对齐
; （读取白名单，别注册程序打不开的格式）；默认不勾，保持用户可控。
; W134 rev5：associmg 改为「一键全选 17 种」，细项见下面两个分组；默认仍不勾。
Name: "associmg"; Description: "关联全部图片格式（17 种，仅当前用户）"; GroupDescription: "附加任务："; Flags: unchecked
; ---- 常见格式（6 种）----
Name: "assoc_png"; Description: "PNG 图像 (*.png)"; GroupDescription: "关联图片格式（常见，可逐项勾选）："; Flags: unchecked
Name: "assoc_jpg"; Description: "JPEG 图像 (*.jpg)"; GroupDescription: "关联图片格式（常见，可逐项勾选）："; Flags: unchecked
Name: "assoc_jpeg"; Description: "JPEG 图像 (*.jpeg)"; GroupDescription: "关联图片格式（常见，可逐项勾选）："; Flags: unchecked
Name: "assoc_webp"; Description: "WebP 图像 (*.webp)"; GroupDescription: "关联图片格式（常见，可逐项勾选）："; Flags: unchecked
Name: "assoc_gif"; Description: "GIF 图像 (*.gif)"; GroupDescription: "关联图片格式（常见，可逐项勾选）："; Flags: unchecked
Name: "assoc_bmp"; Description: "BMP 位图 (*.bmp)"; GroupDescription: "关联图片格式（常见，可逐项勾选）："; Flags: unchecked
; ---- 更多格式（11 种）----
Name: "assoc_avif"; Description: "AVIF 图像 (*.avif)"; GroupDescription: "关联图片格式（更多格式）："; Flags: unchecked
Name: "assoc_tif"; Description: "TIFF 图像 (*.tif)"; GroupDescription: "关联图片格式（更多格式）："; Flags: unchecked
Name: "assoc_tiff"; Description: "TIFF 图像 (*.tiff)"; GroupDescription: "关联图片格式（更多格式）："; Flags: unchecked
Name: "assoc_jxl"; Description: "JPEG XL 图像 (*.jxl)"; GroupDescription: "关联图片格式（更多格式）："; Flags: unchecked
Name: "assoc_jp2"; Description: "JPEG 2000 图像 (*.jp2)"; GroupDescription: "关联图片格式（更多格式）："; Flags: unchecked
Name: "assoc_j2k"; Description: "JPEG 2000 码流 (*.j2k)"; GroupDescription: "关联图片格式（更多格式）："; Flags: unchecked
Name: "assoc_ppm"; Description: "PPM 位图 (*.ppm)"; GroupDescription: "关联图片格式（更多格式）："; Flags: unchecked
Name: "assoc_pgm"; Description: "PGM 灰度图 (*.pgm)"; GroupDescription: "关联图片格式（更多格式）："; Flags: unchecked
Name: "assoc_pbm"; Description: "PBM 位图 (*.pbm)"; GroupDescription: "关联图片格式（更多格式）："; Flags: unchecked
Name: "assoc_dib"; Description: "DIB 位图 (*.dib)"; GroupDescription: "关联图片格式（更多格式）："; Flags: unchecked
Name: "assoc_ico"; Description: "ICO 图标 (*.ico)"; GroupDescription: "关联图片格式（更多格式）："; Flags: unchecked

[Files]
; exe + _internal + README 全打进包（递归含全部子目录）
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[InstallDelete]
; W164 NKart 清零：升级安装先清旧版残留（文件/快捷方式不存在时 Inno 静默跳过）
Type: files; Name: "{app}\NkartImageEditor.exe"
Type: files; Name: "{group}\NKart Image.lnk"
Type: files; Name: "{autodesktop}\NKart Image.lnk"
Type: files; Name: "{group}\Nkart 图片批量处理器.lnk"
Type: files; Name: "{autodesktop}\Nkart 图片批量处理器.lnk"

; W134 rev5 冒烟开关：传 /DSmokeNoIcons 时整段跳过 [Icons]，
; 免得静默冒烟在真实开始菜单/桌面留下快捷方式。正式打包不传此开关，行为与原来完全一致。
#ifndef SmokeNoIcons
[Icons]
Name: "{group}\轻识图片批量处理器"; Filename: "{app}\QingshiImage.exe"
Name: "{group}\卸载 轻识图片批量处理器"; Filename: "{uninstallexe}"
Name: "{autodesktop}\轻识图片批量处理器"; Filename: "{app}\QingshiImage.exe"; Tasks: desktopicon
#endif

[Registry]
; ---- W98：关联图片扩展（仅当前用户 HKCU，卸载全清）----
; 每个扩展四件套：OpenWithProgids（让「打开方式」列出本程序）+ ProgID
; （显示名 + 图标 + 打开命令）。扩展取 core.INPUT_EXTS 全部 17 个：
; .png .jpg .jpeg .webp .avif .bmp .tif .tiff .gif .jxl .jp2 .j2k
; .ppm .pgm .pbm .dib .ico
; W134 rev5：每条只挂自己的格式任务（+ associmg 一键全选），没勾的格式不写键。
; .png 沿用旧 associatepng 任务的同名 ProgID（NkartImageEditor.png），
; 老安装升级后键被新条目接管，不残留两套。
; .png
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.png\OpenWithProgids"; ValueName: "NkartImageEditor.png"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_png or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.png"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_png or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.png\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_png or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.png\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_png or associmg"
; .jpg
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.jpg\OpenWithProgids"; ValueName: "NkartImageEditor.jpg"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_jpg or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.jpg"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_jpg or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.jpg\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_jpg or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.jpg\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_jpg or associmg"
; .jpeg
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.jpeg\OpenWithProgids"; ValueName: "NkartImageEditor.jpeg"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_jpeg or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.jpeg"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_jpeg or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.jpeg\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_jpeg or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.jpeg\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_jpeg or associmg"
; .webp
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.webp\OpenWithProgids"; ValueName: "NkartImageEditor.webp"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_webp or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.webp"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_webp or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.webp\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_webp or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.webp\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_webp or associmg"
; .avif
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.avif\OpenWithProgids"; ValueName: "NkartImageEditor.avif"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_avif or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.avif"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_avif or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.avif\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_avif or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.avif\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_avif or associmg"
; .bmp
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.bmp\OpenWithProgids"; ValueName: "NkartImageEditor.bmp"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_bmp or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.bmp"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_bmp or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.bmp\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_bmp or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.bmp\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_bmp or associmg"
; .tif
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.tif\OpenWithProgids"; ValueName: "NkartImageEditor.tif"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_tif or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.tif"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_tif or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.tif\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_tif or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.tif\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_tif or associmg"
; .tiff
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.tiff\OpenWithProgids"; ValueName: "NkartImageEditor.tiff"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_tiff or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.tiff"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_tiff or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.tiff\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_tiff or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.tiff\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_tiff or associmg"
; .gif
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.gif\OpenWithProgids"; ValueName: "NkartImageEditor.gif"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_gif or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.gif"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_gif or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.gif\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_gif or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.gif\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_gif or associmg"
; .jxl
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.jxl\OpenWithProgids"; ValueName: "NkartImageEditor.jxl"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_jxl or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.jxl"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_jxl or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.jxl\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_jxl or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.jxl\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_jxl or associmg"
; .jp2
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.jp2\OpenWithProgids"; ValueName: "NkartImageEditor.jp2"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_jp2 or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.jp2"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_jp2 or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.jp2\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_jp2 or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.jp2\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_jp2 or associmg"
; .j2k
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.j2k\OpenWithProgids"; ValueName: "NkartImageEditor.j2k"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_j2k or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.j2k"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_j2k or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.j2k\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_j2k or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.j2k\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_j2k or associmg"
; .ppm
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.ppm\OpenWithProgids"; ValueName: "NkartImageEditor.ppm"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_ppm or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.ppm"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_ppm or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.ppm\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_ppm or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.ppm\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_ppm or associmg"
; .pgm
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.pgm\OpenWithProgids"; ValueName: "NkartImageEditor.pgm"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_pgm or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.pgm"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_pgm or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.pgm\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_pgm or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.pgm\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_pgm or associmg"
; .pbm
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.pbm\OpenWithProgids"; ValueName: "NkartImageEditor.pbm"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_pbm or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.pbm"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_pbm or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.pbm\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_pbm or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.pbm\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_pbm or associmg"
; .dib
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.dib\OpenWithProgids"; ValueName: "NkartImageEditor.dib"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_dib or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.dib"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_dib or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.dib\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_dib or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.dib\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_dib or associmg"
; .ico
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\.ico\OpenWithProgids"; ValueName: "NkartImageEditor.ico"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_ico or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.ico"; ValueName: ""; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_ico or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.ico\DefaultIcon"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"",0"; Flags: uninsdeletekey; Tasks: "assoc_ico or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\NkartImageEditor.ico\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_ico or associmg"
; ---- Applications\QingshiImage.exe：保证 Win11「打开方式」列表能列出本程序
; 只要勾了任意一种格式就写（17 个格式任务 or 一键全选）
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe"; ValueName: "FriendlyAppName"; ValueData: "轻识图片批量处理器"; Flags: uninsdeletekey; Tasks: "assoc_png or assoc_jpg or assoc_jpeg or assoc_webp or assoc_gif or assoc_bmp or assoc_avif or assoc_tif or assoc_tiff or assoc_jxl or assoc_jp2 or assoc_j2k or assoc_ppm or assoc_pgm or assoc_pbm or assoc_dib or assoc_ico or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\shell\open\command"; ValueName: ""; ValueData: """{app}\QingshiImage.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: "assoc_png or assoc_jpg or assoc_jpeg or assoc_webp or assoc_gif or assoc_bmp or assoc_avif or assoc_tif or assoc_tiff or assoc_jxl or assoc_jp2 or assoc_j2k or assoc_ppm or assoc_pgm or assoc_pbm or assoc_dib or assoc_ico or associmg"
; SupportedTypes：声明本程序能开的类型（资源管理器据此优选「打开方式」），每行挂自己的格式任务
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".png"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_png or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".jpg"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_jpg or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".jpeg"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_jpeg or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".webp"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_webp or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".avif"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_avif or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".bmp"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_bmp or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".tif"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_tif or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".tiff"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_tiff or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".gif"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_gif or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".jxl"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_jxl or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".jp2"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_jp2 or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".j2k"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_j2k or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".ppm"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_ppm or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".pgm"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_pgm or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".pbm"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_pbm or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".dib"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_dib or associmg"
Root: HKCU; ValueType: string; Subkey: "{#ClassesRoot}\Applications\QingshiImage.exe\SupportedTypes"; ValueName: ".ico"; ValueData: ""; Flags: uninsdeletevalue; Tasks: "assoc_ico or associmg"

[Run]
Filename: "{app}\QingshiImage.exe"; Description: "启动 轻识图片批量处理器"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; W134 rev5：卸载全清兜底。
; [Registry] 的 uninsdeletekey/uninsdeletevalue 只管"本次安装写过的键"；从旧版（单勾选
; associmg）升级上来、又只勾了部分格式时，旧版写的其余键不在新卸载日志里，会留孤儿键。
; 这里不管本次勾了什么，卸载时把本程序可能写过的关联键全删一遍（键/值不存在时 reg 报错
; 即忽略，幂等）。只删本程序自己的 ProgID 键、自己的 OpenWithProgids 值、自己的 Applications 键。
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.png"" /f"; Flags: runhidden; RunOnceId: "DelProgId_png"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.png\OpenWithProgids"" /v ""NkartImageEditor.png"" /f"; Flags: runhidden; RunOnceId: "DelOwP_png"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.jpg"" /f"; Flags: runhidden; RunOnceId: "DelProgId_jpg"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.jpg\OpenWithProgids"" /v ""NkartImageEditor.jpg"" /f"; Flags: runhidden; RunOnceId: "DelOwP_jpg"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.jpeg"" /f"; Flags: runhidden; RunOnceId: "DelProgId_jpeg"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.jpeg\OpenWithProgids"" /v ""NkartImageEditor.jpeg"" /f"; Flags: runhidden; RunOnceId: "DelOwP_jpeg"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.webp"" /f"; Flags: runhidden; RunOnceId: "DelProgId_webp"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.webp\OpenWithProgids"" /v ""NkartImageEditor.webp"" /f"; Flags: runhidden; RunOnceId: "DelOwP_webp"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.avif"" /f"; Flags: runhidden; RunOnceId: "DelProgId_avif"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.avif\OpenWithProgids"" /v ""NkartImageEditor.avif"" /f"; Flags: runhidden; RunOnceId: "DelOwP_avif"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.bmp"" /f"; Flags: runhidden; RunOnceId: "DelProgId_bmp"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.bmp\OpenWithProgids"" /v ""NkartImageEditor.bmp"" /f"; Flags: runhidden; RunOnceId: "DelOwP_bmp"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.tif"" /f"; Flags: runhidden; RunOnceId: "DelProgId_tif"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.tif\OpenWithProgids"" /v ""NkartImageEditor.tif"" /f"; Flags: runhidden; RunOnceId: "DelOwP_tif"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.tiff"" /f"; Flags: runhidden; RunOnceId: "DelProgId_tiff"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.tiff\OpenWithProgids"" /v ""NkartImageEditor.tiff"" /f"; Flags: runhidden; RunOnceId: "DelOwP_tiff"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.gif"" /f"; Flags: runhidden; RunOnceId: "DelProgId_gif"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.gif\OpenWithProgids"" /v ""NkartImageEditor.gif"" /f"; Flags: runhidden; RunOnceId: "DelOwP_gif"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.jxl"" /f"; Flags: runhidden; RunOnceId: "DelProgId_jxl"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.jxl\OpenWithProgids"" /v ""NkartImageEditor.jxl"" /f"; Flags: runhidden; RunOnceId: "DelOwP_jxl"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.jp2"" /f"; Flags: runhidden; RunOnceId: "DelProgId_jp2"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.jp2\OpenWithProgids"" /v ""NkartImageEditor.jp2"" /f"; Flags: runhidden; RunOnceId: "DelOwP_jp2"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.j2k"" /f"; Flags: runhidden; RunOnceId: "DelProgId_j2k"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.j2k\OpenWithProgids"" /v ""NkartImageEditor.j2k"" /f"; Flags: runhidden; RunOnceId: "DelOwP_j2k"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.ppm"" /f"; Flags: runhidden; RunOnceId: "DelProgId_ppm"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.ppm\OpenWithProgids"" /v ""NkartImageEditor.ppm"" /f"; Flags: runhidden; RunOnceId: "DelOwP_ppm"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.pgm"" /f"; Flags: runhidden; RunOnceId: "DelProgId_pgm"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.pgm\OpenWithProgids"" /v ""NkartImageEditor.pgm"" /f"; Flags: runhidden; RunOnceId: "DelOwP_pgm"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.pbm"" /f"; Flags: runhidden; RunOnceId: "DelProgId_pbm"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.pbm\OpenWithProgids"" /v ""NkartImageEditor.pbm"" /f"; Flags: runhidden; RunOnceId: "DelOwP_pbm"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.dib"" /f"; Flags: runhidden; RunOnceId: "DelProgId_dib"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.dib\OpenWithProgids"" /v ""NkartImageEditor.dib"" /f"; Flags: runhidden; RunOnceId: "DelOwP_dib"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\NkartImageEditor.ico"" /f"; Flags: runhidden; RunOnceId: "DelProgId_ico"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\.ico\OpenWithProgids"" /v ""NkartImageEditor.ico"" /f"; Flags: runhidden; RunOnceId: "DelOwP_ico"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\Applications\QingshiImage.exe"" /f"; Flags: runhidden; RunOnceId: "DelApplications"
Filename: "{sys}\reg.exe"; Parameters: "delete ""HKCU\{#ClassesRoot}\Applications\NkartImageEditor.exe"" /f"; Flags: runhidden; RunOnceId: "DelApplicationsLegacy"

[UninstallDelete]
; 卸载干净：运行期产生的日志/缓存（exe 旁 logs\、临时探测目录）
Type: filesandordirs; Name: "{app}\logs"
Type: filesandordirs; Name: "{app}\*.log"
