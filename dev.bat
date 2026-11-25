@echo off
setlocal
cd /d "%~dp0"

rem Single terminal: Joyflow starts with its control window. Closing the
rem window stops Joyflow and this console closes with it.
call uv sync
if errorlevel 1 goto fail

uv run python -m joyflow %*
set "code=%errorlevel%"
if not "%code%"=="0" (
  echo.
  echo [Joyflow] Echec du demarrage. Verifie les messages ci-dessus.
  pause
)
exit /b %code%

:fail
echo.
echo [Joyflow] Echec de la synchronisation des dependances.
pause
exit /b 1
