@echo off
rem 启动 Nkart 图像编辑器（无黑窗口）
cd /d "%~dp0"
if exist "dist\NkartImageEditor\NkartImageEditor.exe" (
    start "" "dist\NkartImageEditor\NkartImageEditor.exe"
) else (
    rem 没打包过则用源码方式启动
    py -3 app.py
)
