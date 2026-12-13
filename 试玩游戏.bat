@echo off
chcp 65001 >nul
setlocal
set PYTHONIOENCODING=utf-8
cd /d "%~dp0corpus\demo\concordia-touhou\play"
python -c "import os, shutil; n='API\u914d\u7f6e.txt'; s=os.path.join('..','dist',n); (not os.path.exists(n) and os.path.exists(s)) and shutil.copyfile(s,n)"
python run_play.py %*
set "CODE=%errorlevel%"
if not "%CODE%"=="0" (
    echo.
    echo [Exit code %CODE%] Press any key to close...
    pause >nul
)
exit /b %CODE%
