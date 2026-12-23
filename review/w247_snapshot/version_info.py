# W148：exe 版本资源（PyInstaller EXE(version=...) 引用）。
# 注意：PyInstaller 该文件只反序列化 VSVersionInfo(...) 纯表达式，
# 不能写 import —— 名字由其加载器注入命名空间。
# 字段与 brand.py / installer.iss 的 VersionInfo* 同步：
# ProductName / CompanyName / LegalCopyright / FileVersion / ProductVersion。
VSVersionInfo(
    ffi=FixedFileInfo(
        filevers=(1, 4, 0, 0),
        prodvers=(1, 4, 0, 0),
        mask=0x3F,
        flags=0x0,
        OS=0x40004,
        fileType=0x1,
        subtype=0x0,
        date=(0, 0),
    ),
    kids=[
        StringFileInfo([
            StringTable(
                "040904B0",
                [
                    StringStruct("CompanyName", "NK"),
                    StringStruct("FileDescription", "轻识图片批量处理器"),
                    StringStruct("FileVersion", "1.4.1.0"),
                    StringStruct("InternalName", "QingshiImage.exe"),
                    StringStruct("LegalCopyright", "\u00a9 NK"),
                    StringStruct("OriginalFilename",
                                 "QingshiImage.exe"),
                    StringStruct("ProductName", "轻识图片批量处理器"),
                    StringStruct("ProductVersion", "1.4.1.0"),
                ]),
        ]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)
