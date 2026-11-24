@echo off
setlocal
cd /d "%~dp0"

if not exist ".env" (
  if exist ".env.example" copy ".env.example" ".env" >nul
)

echo [1/6] Dependances Python...
call uv sync
if errorlevel 1 goto fail

echo [2/6] Dependances frontend...
pushd frontend
if not exist "node_modules" (
  call pnpm install
  if errorlevel 1 goto fail_frontend
)
call pnpm build
if errorlevel 1 goto fail_frontend
popd

echo [3/6] Nettoyage...
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

echo [4/6] Build de l'executable...
call uv run pyinstaller --noconfirm --clean joyflow.spec
if errorlevel 1 goto fail

echo [5/6] Copie de l'executable...
copy /y "dist\Joyflow.exe" "Joyflow.exe" >nul
if errorlevel 1 goto fail

echo [6/6] Creation du raccourci...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\create_shortcut.ps1"
if errorlevel 1 goto fail

echo.
echo [Joyflow] Build termine : %~dp0Joyflow.exe
echo [Joyflow] Les donnees sont partagees dans %~dp0data
exit /b 0

:fail_frontend
popd
:fail
echo.
echo [Joyflow] Build interrompu. Lis les messages ci-dessus.
pause
exit /b 1
