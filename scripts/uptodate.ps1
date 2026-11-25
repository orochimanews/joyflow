# Returns exit code 0 when Target is up to date (newer than every file in
# Sources), exit code 1 when it is missing or stale. Used by deploy.bat to skip
# redundant frontend / PyInstaller builds.
#
# Sources may be passed either as an array or as one comma-separated string:
# when deploy.bat calls `powershell -File`, PowerShell joins the
# `"a","b","c"` tokens into the single argument `a,b,c`, so the script must
# split it back (batch files cannot pass real PS arrays through -File).
param(
    [Parameter(Mandatory = $true)][string]$Target,
    [Parameter(Mandatory = $true)][string[]]$Sources
)

if ($Sources.Count -eq 1) {
    $Sources = ($Sources[0] -split '[,;]') | Where-Object { $_.Trim() -ne '' }
}

if (-not (Test-Path $Target)) { exit 1 }
$targetTime = (Get-Item $Target).LastWriteTime

foreach ($source in $Sources) {
    if (-not (Test-Path $source)) { continue }
    $item = Get-Item $source
    $candidates = if ($item.PSIsContainer) {
        Get-ChildItem $item.FullName -Recurse -File -Force -ErrorAction SilentlyContinue
    } else {
        @($item)
    }
    $newest = $candidates | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($newest -and $newest.LastWriteTime -gt $targetTime) { exit 1 }
}

exit 0
