# Lists running Joyflow instances (and optionally stops the extra ones).
#
# Usage:
#   powershell -File scripts\instances.ps1          # list
#   powershell -File scripts\instances.ps1 -Kill    # stop every instance
#
# Two instances at once = every button press is injected twice (double click).

param(
    [switch]$Kill
)

$ErrorActionPreference = "Stop"

# Match the module invocation or a packaged joyflow executable, NOT paths that
# merely contain "joyflow" (the venv folder, editor tools, etc.).
$matches_joyflow = {
    param($process)
    ($process.CommandLine -match "-m\s+joyflow") -or
    ($process.Name -like "joyflow*")
}

$instances = @(Get-CimInstance Win32_Process -Filter "Name like 'python%' or Name like 'joyflow%'" |
    Where-Object $matches_joyflow)

if ($instances.Count -eq 0) {
    Write-Host "Aucune instance Joyflow en cours." -ForegroundColor Green
    exit 0
}

Write-Host "$($instances.Count) instance(s) Joyflow en cours :" -ForegroundColor Yellow
foreach ($instance in $instances) {
    Write-Host ("  PID {0} : {1}" -f $instance.ProcessId, $instance.CommandLine)
}

if (-not $Kill) {
    if ($instances.Count -gt 1) {
        Write-Host "ATTENTION : plusieurs instances = double-clic sur chaque bouton." -ForegroundColor Red
        Write-Host "Arreter les surplus avec :  powershell -File scripts\instances.ps1 -Kill"
    }
    exit 0
}

foreach ($instance in $instances) {
    Stop-Process -Id $instance.ProcessId -Force
    Write-Host "Instance $($instance.ProcessId) arretee." -ForegroundColor Yellow
}
