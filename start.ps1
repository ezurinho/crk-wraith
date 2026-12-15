# CRK Wraith launcher — creates the venv on first run, installs deps when requirements change,
# starts the dashboard.
# Usage: .\start.ps1            (real device)
#        .\start.ps1 --demo     (synthetic screen, no emulator)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$venv = Join-Path $PSScriptRoot ".venv"
$py = Join-Path $venv "Scripts\python.exe"
$req = Join-Path $PSScriptRoot "requirements.txt"

if (-not (Test-Path -LiteralPath $py)) {
    Write-Host "creating venv..." -ForegroundColor DarkGray
    python -m venv $venv
}

# only reinstall when requirements.txt changed (offline launches keep working)
$stamp = Join-Path $venv ".req-hash"
$hash = (Get-FileHash -LiteralPath $req -Algorithm SHA256).Hash
$previous = if (Test-Path -LiteralPath $stamp) { Get-Content -LiteralPath $stamp -Raw } else { "" }
if ($previous.Trim() -ne $hash) {
    Write-Host "installing dependencies..." -ForegroundColor DarkGray
    & $py -m pip install --quiet --disable-pip-version-check -r $req
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Set-Content -LiteralPath $stamp -Value $hash -NoNewline
}

& $py -m crkwraith @args
exit $LASTEXITCODE
