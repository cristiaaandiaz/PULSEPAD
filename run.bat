@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno virtual e instalando dependencias...
    where python >nul 2>nul
    if errorlevel 1 (
        echo.
        echo Python no esta instalado o no esta en el PATH.
        echo Instalalo con:  winget install -e --id Python.Python.3.12
        echo.
        pause
        exit /b 1
    )
    python -m venv .venv || (pause & exit /b 1)
    ".venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || (pause & exit /b 1)
)

set PYGAME_HIDE_SUPPORT_PROMPT=1
".venv\Scripts\python.exe" main.py %*
if errorlevel 1 pause
