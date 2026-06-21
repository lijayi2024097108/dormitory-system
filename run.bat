@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================================
echo   宿舍门禁管理系统 - Dormitory Access Control System
echo   启动中...
echo ========================================================
python app.py
pause
