@echo off
chcp 65001 >nul
setlocal
set "HERE=%~dp0"
set "PS=%HERE%update_fields.ps1"
set "DOC=%~1"
if "%DOC%"=="" set "DOC=%HERE%..\蛋鸡饲喂试验科技报告（修订稿）.docx"
echo 正在用 Word 更新目录与页码...
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS%" -Path "%DOC%"
if errorlevel 1 (
  echo.
  echo 失败：请确认已安装 Word，且该文档未被其他窗口占用。
) else (
  echo 完成：目录、表录、图录页码已更新。
)
echo.
pause