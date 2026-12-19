@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo MacroRadar 本地预览：http://127.0.0.1:8765/index.html
echo 按 Ctrl+C 停止服务
start "" "http://127.0.0.1:8765/index.html"
python -m http.server 8765 --directory "%~dp0site"
