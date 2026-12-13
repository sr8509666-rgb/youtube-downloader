@echo off
cd /d "%~dp0"

set "PY=py -3"
%PY% --version >nul 2>&1 || set "PY=python"
%PY% --version >nul 2>&1 || (
    echo Python is not installed. Download it from https://www.python.org/downloads/
    echo During installation, check "Add python.exe to PATH".
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo First run: setting up, this takes a few minutes...
    %PY% -m venv .venv || goto :failed
)
call ".venv\Scripts\activate.bat"

echo Checking for updates...
python -m pip install --quiet --upgrade -r requirements.txt
if errorlevel 1 echo Update failed, trying with the installed version.
python -c "import yt_dlp, imageio_ffmpeg, tkinter" || goto :failed

start "" pythonw app.py
exit /b 0

:failed
echo Setup failed. Check your internet connection, delete the .venv folder and try again.
pause
exit /b 1
