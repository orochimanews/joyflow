@echo off
setlocal
cd /d "%~dp0"

if not exist ".env" (
  if exist ".env.example" copy ".env.example" ".env" >nul
)

rem Incremental build by default: frontend and PyInstaller steps are skipped
rem when their inputs are older than their output. "deploy.bat full" forces a
rem complete rebuild (clean PyInstaller cache, like the old behaviour).
if /i "%~1"=="full" goto full_mode

echo [1/4] Dependances Python...
call uv sync
if errorlevel 1 goto fail

echo [2/4] Dependances frontend...
pushd frontend
if exist "node_modules" goto check_frontend
call pnpm install
if errorlevel 1 goto fail_frontend

:check_frontend
echo [3/4] Frontend...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\uptodate.ps1" -Target "dist\index.html" -Sources "src","public","index.html","package.json","vite.config.js"
if errorlevel 1 goto build_frontend
echo   Frontend deja a jour, build ignore.
goto run_pyinstaller

:build_frontend
call pnpm build
if errorlevel 1 goto fail_frontend

:run_pyinstaller
popd
echo [4/4] Executable...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\uptodate.ps1" -Target "Joyflow.exe" -Sources "src","assets","frontend\dist","joyflow.spec","run_joyflow.py","pyproject.toml","uv.lock"
if errorlevel 1 goto build_exe
echo   Exe deja a jour, PyInstaller ignore.
goto copy_exe

:build_exe
call uv run --no-sync pyinstaller --noconfirm joyflow.spec
if errorlevel 1 goto fail
goto copy_exe

:full_mode
echo [Joyflow] Mode full : nettoyage complet et rebuild force.
echo [1/4] Dependances Python...
call uv sync
if errorlevel 1 goto fail

echo [2/4] Dependances frontend...
pushd frontend
if exist "node_modules" goto frontend_full
call pnpm install
if errorlevel 1 goto fail_frontend

:frontend_full
echo [3/4] Frontend...
call pnpm build
if errorlevel 1 goto fail_frontend
popd

echo [4/4] Executable...
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"
call uv run --no-sync pyinstaller --noconfirm --clean joyflow.spec
if errorlevel 1 goto fail

:copy_exe
echo Copie de l'executable...
copy /y "dist\Joyflow.exe" "Joyflow.exe" >nul
if errorlevel 1 goto fail

echo Creation du raccourci...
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
