# Single-console development launcher: Vite and Joyflow share one terminal.
# Vite is started in the background but keeps this console, and is stopped as
# soon as the Joyflow window closes.

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Write-Info([string]$message) {
    Write-Host "[Joyflow] $message" -ForegroundColor Cyan
}

function Stop-WithError([string]$message) {
    Write-Host "[Joyflow] $message" -ForegroundColor Red
    exit 1
}

function Test-DevUrl([string]$url) {
    try {
        $request = [System.Net.WebRequest]::Create($url)
        $request.Method = "GET"
        $request.Timeout = 500
        $response = $request.GetResponse()
        $status = [int]$response.StatusCode
        $response.Close()
        return $status -lt 500
    } catch {
        return $false
    }
}

if (-not (Get-Command pnpm -ErrorAction SilentlyContinue)) {
    Stop-WithError "pnpm est introuvable. Installe Node.js puis relance."
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Stop-WithError "uv est introuvable. Installe uv puis relance."
}

if (-not (Test-Path ".env") -and (Test-Path ".env.example")) {
    Copy-Item ".env.example" ".env"
}

if (-not (Test-Path ".venv")) {
    Write-Info "Premier lancement : installation des dependances Python..."
    & uv sync
    if ($LASTEXITCODE -ne 0) {
        Stop-WithError "uv sync a echoue."
    }
}

if (-not (Test-Path "frontend\node_modules")) {
    Write-Info "Installation des dependances frontend..."
    & pnpm --dir frontend install
    if ($LASTEXITCODE -ne 0) {
        Stop-WithError "pnpm install a echoue."
    }
}

$devUrl = "http://127.0.0.1:5173/"
if (Test-Path ".env") {
    foreach ($line in Get-Content ".env") {
        if ($line -match '^\s*JOYFLOW_DEV_URL\s*=\s*"?([^"\s]+)"?\s*$') {
            $devUrl = $Matches[1].TrimEnd("/") + "/"
        }
    }
}

$vite = $null
if (Test-DevUrl $devUrl) {
    Write-Info "Vite deja actif sur $devUrl."
} else {
    Write-Info "Demarrage de Vite..."
    $vite = Start-Process -FilePath "cmd.exe" `
        -ArgumentList "/c", "pnpm --dir frontend dev --clearScreen false" `
        -NoNewWindow -PassThru
    $deadline = [DateTime]::UtcNow.AddSeconds(20)
    while (-not (Test-DevUrl $devUrl)) {
        if ($vite.HasExited) {
            Stop-WithError "Vite s'est arrete. Lis les messages ci-dessus (port 5173 deja utilise ?)."
        }
        if ([DateTime]::UtcNow -gt $deadline) {
            Stop-WithError "Vite ne repond pas sur $devUrl."
        }
        Start-Sleep -Milliseconds 150
    }
    Write-Info "Vite pret sur $devUrl."
}

$python = Join-Path $root ".venv\Scripts\python.exe"
$exitCode = 0
try {
    Write-Info "Demarrage de Joyflow..."
    if (Test-Path $python) {
        & $python -m joyflow --dev
    } else {
        & uv run python -m joyflow --dev
    }
    $exitCode = $LASTEXITCODE
} finally {
    if ($vite -and -not $vite.HasExited) {
        & taskkill /PID $vite.Id /T /F 2>$null | Out-Null
    }
}

exit $exitCode
