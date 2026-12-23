; ============================================================
; Nkart 图片批量处理器 — Inno Setup 安装脚本（W73-B）
; 生成安装包（默认取仓库 dist\NkartImageEditor）：
;   iscc installer.iss
; 指定别的程序目录（默认即上面的 dist\NkartImageEditor，一般无需覆盖）：
;   iscc /DSourceDir=其他目录\NkartImageEditor installer.iss
; 产物：dist\NkartSetup.exe（OutputDir 可用 /O 覆盖）
; 脚本留在仓库，可随时重复生成；W71 界面重做已落地，按最终版打包。
; ============================================================

#ifndef SourceDir
  #define SourceDir "dist\NkartImageEditor"
#endif
#ifndef AppVer
  #define AppVer "1.3.4"
#endif

[Setup]
AppId={{7C2E9A64-5B1F-4E33-9A0D-NkartImageEditor01}
AppName=Nkart 图片批量处理器
AppVersion={#AppVer}
AppPublisher=Nkart
DefaultDirName={autopf}\NkartImageEditor
DefaultGroupName=Nkart 图片批量处理器
DisableProgramGroupPage=yes
OutputBaseFilename=NkartSetup
OutputDir=dist
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayName=Nkart 图片批量处理器
UninstallDisplayIcon={app}\NkartImageEditor.exe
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
Name: "associmg"; Description: "关联图片文件到本程序（仅当前用户）"; GroupDescription: "附加任务："; Flags: unchecked

[Files]
; exe + _internal + README 全打进包（递归含全部子目录）
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\Nkart 图片批量处理器"; Filename: "{app}\NkartImageEditor.exe"
Name: "{group}\卸载 Nkart 图片批量处理器"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Nkart 图片批量处理器"; Filename: "{app}\NkartImageEditor.exe"; Tasks: desktopicon

[Registry]
; ---- W98：关联图片扩展（仅当前用户 HKCU，卸载全清）----
; 每个扩展四件套：OpenWithProgids（让「打开方式」列出本程序）+ ProgID
; （显示名 + 图标 + 打开命令）。扩展取 core.INPUT_EXTS 全部 17 个：
; .png .jpg .jpeg .webp .avif .bmp .tif .tiff .gif .jxl .jp2 .j2k
; .ppm .pgm .pbm .dib .ico
; .png 沿用旧 associatepng 任务的同名 ProgID（NkartImageEditor.png），
; 老安装升级后键被新条目接管，不残留两套。
; .png
Root: HKCU; Subkey: "Software\Classes\.png\OpenWithProgids"; ValueName: "NkartImageEditor.png"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.png"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.png\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.png\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .jpg
Root: HKCU; Subkey: "Software\Classes\.jpg\OpenWithProgids"; ValueName: "NkartImageEditor.jpg"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.jpg"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.jpg\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.jpg\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .jpeg
Root: HKCU; Subkey: "Software\Classes\.jpeg\OpenWithProgids"; ValueName: "NkartImageEditor.jpeg"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.jpeg"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.jpeg\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.jpeg\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .webp
Root: HKCU; Subkey: "Software\Classes\.webp\OpenWithProgids"; ValueName: "NkartImageEditor.webp"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.webp"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.webp\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.webp\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .avif
Root: HKCU; Subkey: "Software\Classes\.avif\OpenWithProgids"; ValueName: "NkartImageEditor.avif"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.avif"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.avif\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.avif\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .bmp
Root: HKCU; Subkey: "Software\Classes\.bmp\OpenWithProgids"; ValueName: "NkartImageEditor.bmp"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.bmp"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.bmp\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.bmp\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .tif
Root: HKCU; Subkey: "Software\Classes\.tif\OpenWithProgids"; ValueName: "NkartImageEditor.tif"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.tif"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.tif\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.tif\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .tiff
Root: HKCU; Subkey: "Software\Classes\.tiff\OpenWithProgids"; ValueName: "NkartImageEditor.tiff"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.tiff"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.tiff\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.tiff\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .gif
Root: HKCU; Subkey: "Software\Classes\.gif\OpenWithProgids"; ValueName: "NkartImageEditor.gif"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.gif"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.gif\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.gif\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .jxl
Root: HKCU; Subkey: "Software\Classes\.jxl\OpenWithProgids"; ValueName: "NkartImageEditor.jxl"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.jxl"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.jxl\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.jxl\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .jp2
Root: HKCU; Subkey: "Software\Classes\.jp2\OpenWithProgids"; ValueName: "NkartImageEditor.jp2"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.jp2"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.jp2\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.jp2\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .j2k
Root: HKCU; Subkey: "Software\Classes\.j2k\OpenWithProgids"; ValueName: "NkartImageEditor.j2k"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.j2k"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.j2k\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.j2k\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .ppm
Root: HKCU; Subkey: "Software\Classes\.ppm\OpenWithProgids"; ValueName: "NkartImageEditor.ppm"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.ppm"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.ppm\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.ppm\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .pgm
Root: HKCU; Subkey: "Software\Classes\.pgm\OpenWithProgids"; ValueName: "NkartImageEditor.pgm"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.pgm"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.pgm\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.pgm\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .pbm
Root: HKCU; Subkey: "Software\Classes\.pbm\OpenWithProgids"; ValueName: "NkartImageEditor.pbm"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.pbm"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.pbm\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.pbm\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .dib
Root: HKCU; Subkey: "Software\Classes\.dib\OpenWithProgids"; ValueName: "NkartImageEditor.dib"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.dib"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.dib\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.dib\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; .ico
Root: HKCU; Subkey: "Software\Classes\.ico\OpenWithProgids"; ValueName: "NkartImageEditor.ico"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.ico"; ValueName: ""; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.ico\DefaultIcon"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"",0"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\NkartImageEditor.ico\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; ---- Applications\NkartImageEditor.exe：保证 Win11「打开方式」列表能列出本程序
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe"; ValueName: "FriendlyAppName"; ValueData: "Nkart 图片批量处理器"; Flags: uninsdeletekey; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\shell\open\command"; ValueName: ""; ValueData: """{app}\NkartImageEditor.exe"" ""%1"""; Flags: uninsdeletekey; Tasks: associmg
; SupportedTypes：声明本程序能开的类型（资源管理器据此优选「打开方式」）
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".png"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".jpg"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".jpeg"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".webp"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".avif"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".bmp"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".tif"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".tiff"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".gif"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".jxl"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".jp2"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".j2k"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".ppm"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".pgm"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".pbm"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".dib"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg
Root: HKCU; Subkey: "Software\Classes\Applications\NkartImageEditor.exe\SupportedTypes"; ValueName: ".ico"; ValueData: ""; Flags: uninsdeletevalue; Tasks: associmg

[Run]
Filename: "{app}\NkartImageEditor.exe"; Description: "启动 Nkart 图片批量处理器"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 卸载干净：运行期产生的日志/缓存（exe 旁 logs\、临时探测目录）
Type: filesandordirs; Name: "{app}\logs"
Type: filesandordirs; Name: "{app}\*.log"
