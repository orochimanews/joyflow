$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root "Joyflow.exe"
if (-not (Test-Path $exe)) {
    Write-Error "Joyflow.exe introuvable a la racine du projet."
    exit 1
}
$shortcutPath = Join-Path $root "Joyflow.lnk"
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $exe
$shortcut.WorkingDirectory = $root
$shortcut.IconLocation = "$exe,0"
$shortcut.Description = "Joyflow - controle de l'ordinateur a la manette"
$shortcut.Save()
Write-Host "Raccourci cree : $shortcutPath"
