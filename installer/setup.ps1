# Run by the installer: builds the app's own Python inside its folder and fetches the face models.
# Safe to run again: what is already there is kept.
param([switch]$NoPause)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$log = "$root\install.log"
$uv = "$PSScriptRoot\uv.exe"
$python = "$root\.venv\Scripts\python.exe"
$model = "$root\models\inswapper_128.onnx"
$modelHash = 'e4a3f08c753cb72d04e10aa0f7dbe3deebbf39567d4ead6dce08e98aa49e16af'
$modelUrl = 'https://huggingface.co/ezioruan/inswapper_128.onnx/resolve/main/inswapper_128.onnx'
# everything stays in the app's folder, so uninstalling removes it
$env:UV_PYTHON_INSTALL_DIR = "$root\python"
$env:UV_CACHE_DIR = "$root\cache"

function Invoke-Step($text, [scriptblock]$command) {
    Write-Host "`n== $text" -ForegroundColor Yellow
    Add-Content $log "$(Get-Date -Format s)  $text"
    $global:LASTEXITCODE = 0
    # keep what the tool says, so a failure can be read in the log. Continue: PowerShell 5.1
    # would otherwise stop at the first line a tool writes to its error stream
    $ErrorActionPreference = 'Continue'
    & $command 2>&1 | ForEach-Object {
        $line = if ($_ -is [Management.Automation.ErrorRecord]) { $_.Exception.Message } else { "$_" }
        Write-Host $line
        Add-Content $log $line
    }
    if ($LASTEXITCODE) { throw "'$text' failed (code $LASTEXITCODE)." }
}

try {
    Set-Location $root
    Set-Content $log "Face Changer setup"
    if (-not (Get-CimInstance Win32_VideoController | Where-Object Name -match 'NVIDIA')) {
        throw 'Face Changer needs an NVIDIA graphics card, and none was found.'
    }
    Invoke-Step 'Getting Python 3.10' {
        & $uv venv --python 3.10 --managed-python --allow-existing .venv
    }
    Invoke-Step 'Downloading PyTorch with graphics card support (about 2.5 GB)' {
        & $uv pip install --python $python torch==2.4.1+cu121 --index-url https://download.pytorch.org/whl/cu121
    }
    Invoke-Step 'Downloading the other parts' {
        & $uv pip install --python $python -r requirements.txt -c installer\constraints.txt `
            --find-links installer\wheels --only-binary insightface
    }
    New-Item -ItemType Directory -Force "$root\models" | Out-Null
    if (-not ((Test-Path $model) -and (Get-FileHash $model).Hash -eq $modelHash)) {
        Invoke-Step 'Downloading the face swap model (about 530 MB)' {
            curl.exe -sS -L --fail --retry 5 -C - -o "$model.part" $modelUrl
        }
        if ((Get-FileHash "$model.part").Hash -ne $modelHash) {
            Remove-Item "$model.part"
            throw 'The face swap model did not download correctly. Please run setup again.'
        }
        Move-Item -Force "$model.part" $model
    }
    Invoke-Step 'Downloading the face finding models and testing the graphics card' {
        & $python -c "import sys; sys.path.insert(0, 'app'); import swap; swap.load()"
    }
    Remove-Item -Recurse -Force $env:UV_CACHE_DIR, "$root\models\models\buffalo_l.zip" -ErrorAction SilentlyContinue
    Add-Content $log 'Done.'
    exit 0
}
catch {
    Add-Content $log "FAILED: $_"
    Write-Host "`nSetup failed: $_" -ForegroundColor Red
    Write-Host "Log: $log"
    if (-not $NoPause) { Read-Host 'Press Enter to close' | Out-Null }
    exit 1
}
