@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" "run_mote.py"
if errorlevel 1 (
    echo Mote failed to start. Check the Python environment and requirements.txt in the project folder.
    pause
    exit /b 1
)
