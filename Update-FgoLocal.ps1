[CmdletBinding()]
param([switch]$CheckOnly)

$ErrorActionPreference = 'Stop'
$repo = $PSScriptRoot
$branch = 'local/ocr-fix'
$pythonCandidates = @(
    (Join-Path (Split-Path $repo -Parent) 'Python311\python.exe'),
    (Join-Path (Split-Path $repo -Parent) 'FGO-py-portable\Python311\python.exe')
)
$python = $pythonCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $python) { throw 'Cannot locate the portable Python311 runtime.' }
$python = (Resolve-Path -LiteralPath $python).Path
$null = Get-Command git -ErrorAction Stop

function Invoke-Git([string[]]$GitArgs) {
    & git -C $repo @GitArgs
    if ($LASTEXITCODE -ne 0) {
        throw "git $($GitArgs -join ' ') failed (exit $LASTEXITCODE)."
    }
}

function Test-StageOcr {
    Push-Location (Join-Path $repo 'FGO-py')
    try {
        & $python -m unittest discover -s ..\tests -p 'test_*.py' -q
        if ($LASTEXITCODE -ne 0) { throw 'FGO local regression tests failed.' }
    }
    finally { Pop-Location }
}

$activeBranch = (& git -C $repo branch --show-current).Trim()
if ($LASTEXITCODE -ne 0 -or $activeBranch -ne $branch) {
    throw "Expected branch $branch but found '$activeBranch'. No changes made."
}
$dirty = @(& git -C $repo status --porcelain=v1)
if ($LASTEXITCODE -ne 0 -or $dirty.Count -ne 0) {
    throw 'Working tree is not clean; commit or preserve local changes first. No changes made.'
}

if ($CheckOnly) {
    Write-Host "Checking $branch at $repo (no fetch/rebase)."
    Test-StageOcr
    Write-Host 'OCR tests passed; no repository changes made.'
    exit 0
}

# Rebase changes code files. Never touch the working tree while FGO-py is running.
$running = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe' OR Name='FGO-py.exe'" |
    Where-Object {
        $_.Name -ieq 'FGO-py.exe' -or (
            $_.ExecutablePath -ieq $python -and
            $_.CommandLine -match '(?i)(?:^|\s)fgo\.py(?:\s|$)'
        )
    })
if ($running.Count -gt 0) {
    throw "FGO-py is running (PID: $(($running.ProcessId) -join ', ')). Exit FGO-py before updating."
}

Invoke-Git -GitArgs @('fetch', 'origin')
& git -C $repo merge-base --is-ancestor origin/master HEAD
if ($LASTEXITCODE -eq 0) {
    Write-Host 'Already contains current origin/master; running regression tests.'
    Test-StageOcr
    Write-Host 'No update needed.'
    exit 0
}
if ($LASTEXITCODE -ne 1) { throw 'Could not determine the update relationship.' }

# A named backup keeps the original commit reachable even after rebase.
$backup = 'backup/ocr-fix-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
Invoke-Git -GitArgs @('branch', $backup, 'HEAD')
Write-Host "Created rollback branch: $backup"
$rebased = $false
try {
    Invoke-Git -GitArgs @('rebase', '--no-autostash', 'origin/master')
    $rebased = $true
    Test-StageOcr
    Write-Host "Updated $branch with origin/master; tests passed."
    Write-Host "Rollback reference: $backup"
}
catch {
    if ($rebased) {
        # Safe because we checked for a clean worktree before starting.
        & git -C $repo reset --hard $backup
    }
    else {
        & git -C $repo rebase --abort 2>$null
    }
    Write-Warning "Update did not pass. Previous code restored where possible; backup is $backup."
    throw
}
