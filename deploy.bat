@echo off
setlocal
cd /d "%~dp0"

if not exist ".env" (
  if exist ".env.example" copy ".env.example" ".env" >nul
)

rem Incremental build by default: the PyInstaller step is skipped when the
rem sources are older than the exe. "deploy.bat full" forces a complete
rem rebuild (clean PyInstaller cache).
if /i "%~1"=="full" goto full_mode

echo [1/3] Dependances Python...
call uv sync
if errorlevel 1 goto fail

echo [2/3] Executable...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\uptodate.ps1" -Target "Joyflow.exe" -Sources "src","assets","joyflow.spec","run_joyflow.py","pyproject.toml","uv.lock"
if errorlevel 1 goto build_exe
echo   Exe deja a jour, PyInstaller ignore.
goto copy_exe

:build_exe
call uv run --no-sync pyinstaller --noconfirm joyflow.spec
if errorlevel 1 goto fail
goto copy_exe

:full_mode
echo [Joyflow] Mode full : nettoyage complet et rebuild force.
echo [1/3] Dependances Python...
call uv sync
if errorlevel 1 goto fail

echo [2/3] Executable...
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

:fail
echo.
echo [Joyflow] Build interrompu. Lis les messages ci-dessus.
pause
exit /b 1
