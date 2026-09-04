@echo off
setlocal

where pio >nul 2>nul
if %errorlevel%==0 (
    set "PIO=pio"
) else (
    set "PIO=%USERPROFILE%\.platformio\penv\Scripts\platformio.exe"
)

if not exist "%PIO%" if not "%PIO%"=="pio" (
    echo PlatformIO CLI was not found.
    echo Install the PlatformIO IDE extension in VS Code first.
    exit /b 1
)

echo [1/3] Updating repository...
git pull --ff-only || exit /b 1

echo [2/3] Building and uploading...
"%PIO%" run -t upload || exit /b 1

echo [3/3] Opening serial monitor at 115200 baud...
"%PIO%" device monitor -b 115200
