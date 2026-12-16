# Builds build\out\FaceChanger-Setup.exe.
# Needs a working app environment (to copy its compiled insightface), uv.exe and Inno Setup 6.
param(
    [string]$Python = "$PSScriptRoot\..\engine\FasterLivePortrait-windows\venv\python.exe",
    [string]$Uv = "$PSScriptRoot\..\downloads\tools\uv.exe",
    [string]$Iscc = "$PSScriptRoot\..\downloads\innosetup\ISCC.exe"
)
$ErrorActionPreference = 'Stop'
$build = "$PSScriptRoot\build"
New-Item -ItemType Directory -Force "$build\wheels" | Out-Null
Remove-Item "$build\wheels\*.whl" -ErrorAction SilentlyContinue
& $Python "$PSScriptRoot\make_wheel.py" "$build\wheels"
if ($LASTEXITCODE) { throw 'Could not pack insightface.' }
Copy-Item $Uv "$build\uv.exe"
& $Iscc /Q "$PSScriptRoot\setup.iss"
if ($LASTEXITCODE) { throw 'Inno Setup failed.' }
Get-Item "$build\out\FaceChanger-Setup.exe" | ForEach-Object { "$($_.FullName)  $([math]::Round($_.Length / 1MB, 1)) MB" }
