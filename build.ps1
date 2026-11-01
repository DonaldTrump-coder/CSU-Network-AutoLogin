param([switch]$NoOpen)

$ErrorActionPreference = 'Stop'

$name = 'csu_auto_connect'

$distPath = Join-Path $PSScriptRoot "dist"
$workPath = Join-Path $env:TEMP "pyinstaller-$name"
$specPath = Join-Path $PSScriptRoot "packaging\csu_auto_connect.spec"
$outDir = Join-Path $distPath $name
$outExe = Join-Path $outDir "$name.exe"
# Stop only this build's executable, preserving other installed copies.
Get-Process -Name $name -ErrorAction SilentlyContinue |
  Where-Object { $_.Path -eq $outExe } |
  Stop-Process -Force
$savedConfig = Join-Path $outDir "config.ini"
$configBackup = $null

# PyInstaller recreates the output directory. Preserve the local user's settings.
if (Test-Path -LiteralPath $savedConfig) {
  $configBackup = New-TemporaryFile
  Copy-Item -LiteralPath $savedConfig -Destination $configBackup.FullName -Force
}

$conda = Get-Command conda -ErrorAction SilentlyContinue

$pyinstallerArgs = @(
  "--clean",
  "--noconfirm",
  "--distpath", $distPath,
  "--workpath", $workPath,
  $specPath
)

try {
  $localPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
  if (Test-Path -LiteralPath $localPython) {
    & $localPython -m PyInstaller @pyinstallerArgs
  } elseif ($conda) {
    conda run -n csu_auto_connect pyinstaller @pyinstallerArgs
  } else {
    pyinstaller @pyinstallerArgs
  }

  if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller failed with exit code $LASTEXITCODE"
    exit $LASTEXITCODE
  }
} finally {
  if ($configBackup -and (Test-Path -LiteralPath $configBackup.FullName)) {
    if (Test-Path -LiteralPath $outDir) {
      Copy-Item -LiteralPath $configBackup.FullName -Destination $savedConfig -Force
    }
    Remove-Item -LiteralPath $configBackup.FullName -Force
  }
}

Write-Host ("Built: {0}" -f $outExe)
Write-Host "NOTE: Please run the EXE from dist\\. Do NOT run anything under build\\."
Write-Host "If you copy it elsewhere, copy the whole folder (including _internal\\), not just the .exe."

if (-not $NoOpen -and (Test-Path $outDir)) {
  Start-Process explorer.exe $outDir | Out-Null
}
