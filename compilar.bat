@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ========================================
echo   PoPrint V3 - Compilando para .exe
echo ========================================
echo.

if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
) else (
    set "PY=python"
)

echo [1/4] Gerando icone da tecla P (poprint_icon.ico)...
"%PY%" -c "from pathlib import Path; from meuprint.icons import render_app_icon; render_app_icon(256).save(Path('poprint_icon.ico'), format='ICO', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])"
if errorlevel 1 (
    echo [ERRO] Falha ao gerar o icone.
    pause
    exit /b 1
)

echo [2/4] Garantindo PyInstaller instalado...
"%PY%" -m PyInstaller --version >nul 2>nul
if errorlevel 1 (
    "%PY%" -m pip install pyinstaller
    if errorlevel 1 (
        echo [ERRO] Falha ao instalar PyInstaller.
        pause
        exit /b 1
    )
)

echo [3/4] Compilando PoPrint_V3.exe leve (sem OpenCV/NumPy)...
"%PY%" -m PyInstaller ^
    --noconfirm ^
    --onefile ^
    --windowed ^
    --name "PoPrint_V3" ^
    --icon "poprint_icon.ico" ^
    --workpath "%TEMP%\poprint_v1_lite" ^
    --exclude-module "cv2" ^
    --exclude-module "numpy" ^
    --exclude-module "scipy" ^
    --exclude-module "pandas" ^
    --exclude-module "matplotlib" ^
    --exclude-module "unittest" ^
    --exclude-module "pydoc" ^
    --hidden-import "pynput.keyboard._win32" ^
    --hidden-import "pynput.mouse._win32" ^
    "main.py"

if errorlevel 1 (
    echo [ERRO] Falha na compilacao.
    pause
    exit /b 1
)

echo.
echo [4/4] Concluido! Executavel independente gerado em:
echo        "%~dp0dist\PoPrint_V3.exe"
pause
