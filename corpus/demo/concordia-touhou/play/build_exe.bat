@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在打包 幻想乡日常.exe ...
python -m pip install --upgrade --quiet pyinstaller || goto :err
python -m PyInstaller --noconfirm --clean --onefile --console --runtime-tmpdir . ^
  --name "幻想乡日常" --paths . --hidden-import pygame --hidden-import core.events --hidden-import core.encounters --hidden-import core.routines --hidden-import core.scene --hidden-import combat.duel --hidden-import app_session ^
  --distpath ../dist --workpath ../build --specpath ../build ^
  --add-data "%~dp0playdata_world.json;." ^
  --add-data "%~dp0data\events;data\events" ^
  --add-data "%~dp0sidequest\templates.json;sidequest" ^
  --add-data "%~dp0sidequest\arcs;sidequest\arcs" ^
  --add-data "%~dp0combat\assets;combat\assets" run_play.py || goto :err
rem 首次打包时补一份配置模板；已有就绝不动它（升级不用重填 API）
if not exist "..\dist\API配置.txt" copy /y "API配置示例.txt" "..\dist\API配置.txt" >nul
echo.
echo 完成：%~dp0..\dist\幻想乡日常.exe
echo （同目录的 API配置.txt 填模型 / API地址 / 密钥；这个文件不会被升级覆盖）
pause
exit /b 0

:err
echo.
echo 打包失败：把上面的报错发给我。
pause
exit /b 1
