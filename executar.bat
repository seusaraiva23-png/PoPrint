@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "main.py"
    exit /b 0
)

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" "main.py"
    exit /b %errorlevel%
)

where pythonw >nul 2>nul
if not errorlevel 1 (
    start "" pythonw "main.py"
    exit /b 0
)

python "main.py"
if errorlevel 1 (
    echo [ERRO] Falha ao executar PoPrint. Rode criar_venv.bat primeiro.
    pause
    exit /b 1
)
