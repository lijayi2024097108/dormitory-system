@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ========================================
echo   宿舍门禁管理系统 - 启动中...
echo ========================================

:: 启动 Flask（后台运行，隐藏窗口）
start /min "" pythonw app.py

:: 等待 Flask 启动
echo 等待 Flask 启动...
timeout /t 4 /nobreak >nul

:: 启动 ngrok
echo 启动 ngrok 隧道...
start /min "" ngrok.exe http 5000 --log=stdout

echo.
echo ========================================
echo   启动完成！
echo   公网地址请查看 ngrok 窗口
echo   或访问 http://127.0.0.1:4040 查看
echo ========================================
pause
