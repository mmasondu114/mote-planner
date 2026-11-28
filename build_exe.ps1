$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    throw "Virtual environment not found at $py"
}

Write-Host "[1/3] Generating MotePlanner icon..."
& $py "scripts\generate_icon.py"

Write-Host "[2/3] Ensuring PyInstaller is installed..."
& $py -m pip show pyinstaller *> $null
if ($LASTEXITCODE -ne 0) {
    & $py -m pip install pyinstaller -q
}

Write-Host "[3/3] Building standalone dist\MotePlanner.exe..."
& $py -m PyInstaller --noconfirm --clean "MotePlanner.spec"

$exe = Join-Path $PSScriptRoot "dist\MotePlanner.exe"
if (-not (Test-Path $exe)) {
    throw "Build finished without creating $exe"
}
$sizeMB = [math]::Round((Get-Item $exe).Length / 1MB, 2)
Write-Host "Build complete: $exe ($sizeMB MB)"
