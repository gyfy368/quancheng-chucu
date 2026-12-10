@echo off
rem 全城去处大赏 · 公开版发布导出（双击即可）
rem 等价命令（在项目根目录）：python 源码\发布\发布导出.py %*
chcp 65001 >nul
cd /d "%~dp0..\.."
where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 没有找到 python。请先安装 Python 并加进 PATH，或把本文件里的 python 改成你的 python.exe 全路径。
  pause
  exit /b 1
)
python -X utf8 "源码\发布\发布导出.py" %*
echo.
echo [退出码 %errorlevel%]
pause
