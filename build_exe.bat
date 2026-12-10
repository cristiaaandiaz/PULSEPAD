@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Primero ejecuta run.bat para crear el entorno.
    pause
    exit /b 1
)

if not exist "icon.ico" (
    ".venv\Scripts\python.exe" tools\make_icon.py
)

echo Instalando PyInstaller...
".venv\Scripts\python.exe" -m pip install --quiet --upgrade pyinstaller || (pause & exit /b 1)

echo Compilando PulsePad.exe ...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name PulsePad --icon icon.ico --hidden-import hid main.py

echo.
if exist "dist\PulsePad.exe" (
    echo Listo: dist\PulsePad.exe
) else (
    echo Fallo la compilacion, revisa los mensajes de arriba.
)
pause
