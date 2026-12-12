param(
    [switch]$Stop,
    [switch]$NoBrowser,
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repoRoot
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'

function Find-UsablePython([bool]$NeedPackages) {
    $candidates = @(
        (Join-Path $repoRoot 'backend\.venv\Scripts\python.exe'),
        (Join-Path $repoRoot 'backend\venv\Scripts\python.exe'),
        (Join-Path $repoRoot '.venv\Scripts\python.exe'),
        (Join-Path $repoRoot '.agentwork\design-system\p5-venv\Scripts\python.exe')
    )
    $globalPython = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($globalPython) { $candidates += $globalPython.Source }
    $probe = 'import sys; assert sys.version_info >= (3,11)'
    if ($NeedPackages) {
        $probe += '; import fastapi,uvicorn,sqlalchemy,alembic,pydantic_settings,jose,passlib,bcrypt,cv2,numpy,PIL,httpx,multipart,email_validator'
    }
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) {
            # A leftover python.exe without pyvenv.cfg must not be selected.
            $savedPreference = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            & $candidate -c $probe 1>$null 2>$null
            $result = $LASTEXITCODE
            $ErrorActionPreference = $savedPreference
            if ($result -eq 0) { return $candidate }
        }
    }
    return $null
}

try {
    $pythonPath = Find-UsablePython (-not $Stop)
    if ($Stop) {
        if (-not $pythonPath) { throw 'Python 3.11+ is required to contact the local demo supervisor.' }
        & $pythonPath (Join-Path $PSScriptRoot 'demo_launcher.py') stop
        exit $LASTEXITCODE
    }

    $nodeCommand = Get-Command node.exe -ErrorAction SilentlyContinue
    if (-not $nodeCommand) { throw 'Install Node.js 22.12+ or a newer LTS release, then run again.' }
    $nodeVersion = & $nodeCommand.Source -p 'process.versions.node'
    $parts = $nodeVersion.Split('.')
    if ([int]$parts[0] -lt 22 -or ([int]$parts[0] -eq 22 -and [int]$parts[1] -lt 12)) {
        throw "Node.js $nodeVersion is too old; Node.js 22.12+ is required."
    }

    if (-not $pythonPath) {
        $bootstrapPython = Find-UsablePython $false
        if (-not $bootstrapPython) { throw 'Install Python 3.11+ with PATH enabled, then run again.' }
        $venvDir = Join-Path $repoRoot 'backend\.venv'
        $pythonPath = Join-Path $venvDir 'Scripts\python.exe'
        if (-not (Test-Path -LiteralPath $pythonPath)) {
            if (Test-Path -LiteralPath $venvDir) { throw 'backend\.venv exists but is incomplete. Keep a backup and repair it before retrying.' }
            Write-Host '[setup] Creating backend\.venv ...'
            & $bootstrapPython -m venv $venvDir
            if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
        }
        Write-Host '[setup] Installing backend dependencies; the first run requires network access ...'
        & $pythonPath -m pip install -e (Join-Path $repoRoot 'backend')
        if ($LASTEXITCODE -ne 0) { throw 'Backend dependency installation failed.' }
    }

    $frontendRoot = Join-Path $repoRoot 'frontend'
    $manifest = Get-Content -LiteralPath (Join-Path $frontendRoot 'package.json') -Raw | ConvertFrom-Json
    $requiredPackages = @($manifest.dependencies.PSObject.Properties.Name) + @($manifest.devDependencies.PSObject.Properties.Name)
    $missing = @($requiredPackages | Where-Object { -not (Test-Path -LiteralPath (Join-Path $frontendRoot "node_modules\$_\package.json")) })
    if ($missing.Count -gt 0) {
        $npmCommand = Get-Command npm.cmd -ErrorAction SilentlyContinue
        if (-not $npmCommand) { throw 'npm.cmd was not found. Repair the Node.js installation.' }
        Write-Host '[setup] Installing frontend dependencies; the first run requires network access ...'
        Push-Location -LiteralPath $frontendRoot
        try {
            if (Test-Path -LiteralPath 'package-lock.json') {
                & $npmCommand.Source ci --no-audit --no-fund
            } else {
                & $npmCommand.Source install --no-audit --no-fund
            }
            if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
        } finally { Pop-Location }
    }

    $arguments = @((Join-Path $PSScriptRoot 'demo_launcher.py'), 'start', '--node', $nodeCommand.Source,
                   '--backend-port', $BackendPort, '--frontend-port', $FrontendPort)
    if ($NoBrowser) { $arguments += '--no-browser' }
    & $pythonPath @arguments
    exit $LASTEXITCODE
} catch {
    Write-Host "[ERROR] $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
