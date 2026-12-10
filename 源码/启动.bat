@echo off
rem 全城去处大赏 · 本地问答服务（开发形态）
rem 双击启动；用完关掉这个窗口即可。成品用户请双击 服务\全城去处\全城去处.exe，不用看这个文件。
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1

where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 没有找到 python。
  echo 请先安装 Python 3.8 以上版本并把它加进 PATH，或者把本文件里的 python 改成你的 python.exe 全路径。
  pause
  exit /b 1
)

python -X utf8 "%~dp0server.py" %*
echo.
echo [退出码 %errorlevel%] 按任意键关闭这个窗口。
pause >nul
