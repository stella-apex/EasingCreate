@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\pyinstaller.exe" (
    echo [Error] .venv\Scripts\pyinstaller.exe not found.
    echo Run: .venv\Scripts\pip.exe install pyinstaller
    exit /b 1
)

echo Building EasingCreate.exe ...
".venv\Scripts\pyinstaller.exe" --noconfirm --clean EasingCreate.spec
if errorlevel 1 (
    echo [Error] Build failed.
    exit /b 1
)

copy /Y "dist\EasingCreate.exe" "EasingCreate.exe" >nul
echo Build complete: EasingCreate.exe
