@echo off
setlocal
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\ZERO7_Pico\venv\Scripts\python.exe"
if not exist "%PY%" (
 python -m venv "%LOCALAPPDATA%\ZERO7_Pico\venv"
 if errorlevel 1 goto fail
)
"%PY%" -c "import numpy,PIL,serial,mpremote" >nul 2>&1
if errorlevel 1 (
 "%PY%" -m pip install numpy pillow pyserial mpremote==1.29.0
 if errorlevel 1 goto fail
)
"%PY%" -B demo\server.py --open
if not errorlevel 1 exit /b
:fail
echo Check Python and port 8765. If already running, open http://127.0.0.1:8765
pause
