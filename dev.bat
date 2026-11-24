@echo off
setlocal
cd /d "%~dp0"

rem Single terminal: Vite runs in this console, then the Joyflow window opens.
rem Closing the window stops Joyflow and Vite, and this console closes with them.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\dev.ps1"
set "code=%errorlevel%"

if not "%code%"=="0" (
  echo.
  echo [Joyflow] Echec du demarrage. Verifie les messages ci-dessus.
  pause
)

exit /b %code%
