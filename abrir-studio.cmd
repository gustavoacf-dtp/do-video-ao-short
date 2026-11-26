@echo off
cd /d "%~dp0"
echo Abra http://127.0.0.1:8765 no navegador.
python -B "%~dp0shorts_web.py" --abrir
if errorlevel 1 pause

