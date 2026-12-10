@echo off
rem 全城去处大赏 · 桌面版构建入口（双击即可重新出包）
rem 等价命令（在项目根目录）：python 源码\打包\build.py %*
chcp 65001 >nul
cd /d "%~dp0..\.."
where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 没有找到 python。请先装 Python 并加进 PATH，或把本文件里的 python 改成你的 python.exe 全路径。
  pause
  exit /b 1
)
python "源码\打包\build.py" %*
echo.
echo [退出码 %errorlevel%]
pause
