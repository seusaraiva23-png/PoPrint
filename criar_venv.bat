@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ========================================
echo   PoPrint - Criando ambiente virtual
echo ========================================
echo.

if exist ".venv\Scripts\python.exe" (
    echo [INFO] O ambiente virtual .venv ja existe.
) else (
    echo [1/3] Criando .venv...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERRO] Falha ao criar o ambiente virtual. Verifique se o Python esta no PATH.
        pause
        exit /b 1
    )
)

echo [2/3] Atualizando pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
    echo [AVISO] Nao foi possivel atualizar o pip. Continuando...
)

echo [3/3] Instalando dependencias de requirements.txt...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERRO] Falha ao instalar dependencias.
    pause
    exit /b 1
)

echo.
echo [OK] Ambiente virtual pronto em "%~dp0.venv"
pause
