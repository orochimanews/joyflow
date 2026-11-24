@echo off
setlocal
cd /d "%~dp0"

if not exist ".env" (
  if exist ".env.example" copy ".env.example" ".env" >nul
)

if not exist ".venv" (
  echo [Joyflow] Premier lancement : installation des dependances Python...
  call uv sync
  if errorlevel 1 goto fail
)

if not exist "frontend\node_modules" (
  echo [Joyflow] Installation des dependances frontend...
  pushd frontend
  call pnpm install
  if errorlevel 1 goto fail_frontend
  popd
)

echo [Joyflow] Demarrage de Vite...
start "Joyflow UI" /D "%~dp0frontend" cmd /c "pnpm dev"

echo [Joyflow] Demarrage de l'application...
uv run python -m joyflow --dev
if errorlevel 1 goto fail

exit /b 0

:fail_frontend
popd
:fail
echo.
echo [Joyflow] Echec du demarrage. Verifie les messages ci-dessus.
pause
exit /b 1
