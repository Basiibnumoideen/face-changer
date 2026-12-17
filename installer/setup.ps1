# Run by the installer: builds the app's own Python inside its folder and fetches the models.
# Safe to run again: what has finished downloading is kept.
# It talks to the installer in lines: "== step", "@@ progress 0-1000", "## detail".
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$log = "$root\install.log"
$uv = "$PSScriptRoot\uv.exe"
$python = "$root\.venv\Scripts\python.exe"
$downloads = "$root\download"
$torchUrl = 'https://download.pytorch.org/whl/cu121/torch-2.4.1%2Bcu121-cp310-cp310-win_amd64.whl'
$torchFile = "$downloads\torch-2.4.1+cu121-cp310-cp310-win_amd64.whl"
$torchHash = 'fe3bf682e86c08d6a8ec0ee30811732487fa688fc556d6e8f92d853d85507c0d'
$model = "$root\models\inswapper_128.onnx"
$modelUrl = 'https://huggingface.co/ezioruan/inswapper_128.onnx/resolve/main/inswapper_128.onnx'
$modelHash = 'e4a3f08c753cb72d04e10aa0f7dbe3deebbf39567d4ead6dce08e98aa49e16af'
$facesUrl = 'https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip'
$facesZip = "$downloads\buffalo_l.zip"
$facesDir = "$root\models\models\buffalo_l"
# everything stays in the app's folder, so uninstalling removes it
$env:UV_PYTHON_INSTALL_DIR = "$root\python"
$env:UV_CACHE_DIR = "$root\cache"

# The bar is filled by weight: roughly the megabytes each step takes (downloads) or its time (the rest)
$weight = [ordered]@{ python = 30; torch = 2445; unpack = 60; others = 506; model = 554; faces = 289; check = 80 }
$sum = 0
foreach ($w in $weight.Values) { $sum += $w }
$othersBytes = 506MB

function Show-Progress($unit, [double]$fraction) {
    $before = 0
    foreach ($key in $weight.Keys) { if ($key -eq $unit) { break }; $before += $weight[$key] }
    $fraction = [math]::Min(1.0, [math]::Max(0.0, $fraction))  # 1.0 and 0.0: whole numbers would make PowerShell round the fraction
    Write-Host ("@@ {0}" -f [int](1000 * ($before + $fraction * $weight[$unit]) / $sum))
}

function Format-Size($bytes) {
    if ($bytes -ge 1GB) { '{0:N1} GB' -f ($bytes / 1GB) } else { '{0:N0} MB' -f ($bytes / 1MB) }
}

function Say($text) {
    Write-Host "== $text"
    Add-Content $log "$(Get-Date -Format s)  $text"
}

# runs a tool; every line it prints goes to the log, and to $onLine
function Invoke-Step([scriptblock]$command, [scriptblock]$onLine = {}) {
    $global:LASTEXITCODE = 0
    # Continue: PowerShell 5.1 would otherwise stop at the first line a tool writes to its error stream
    $ErrorActionPreference = 'Continue'
    & $command 2>&1 | ForEach-Object {
        $line = if ($_ -is [Management.Automation.ErrorRecord]) { $_.Exception.Message } else { "$_" }
        Add-Content $log $line
        & $onLine $line
    }
    if ($LASTEXITCODE) { throw "A step failed (code $LASTEXITCODE). The log says why." }
}

# curl does the downloading (it resumes and retries); this watches the file grow
function Get-File($url, $file, $unit, $name, $hash) {
    $size = $null
    foreach ($line in (& curl.exe -sIL --fail --retry 5 $url)) {
        if ($line -match '^content-length:\s*(\d+)') { $size = [long]$Matches[1] }  # the last one is the file's
    }
    if (-not $size) { throw "Could not reach $url. Check your internet connection." }
    New-Item -ItemType Directory -Force (Split-Path $file) | Out-Null
    $part = "$file.part"
    if (-not ((Test-Path $file) -and (Get-Item $file).Length -eq $size)) {
        $have = if (Test-Path $part) { (Get-Item $part).Length } else { 0 }
        if ($have -ne $size) {
            $err = "$root\curl.err"
            $curl = Start-Process curl.exe -PassThru -WindowStyle Hidden -RedirectStandardError $err -ArgumentList `
                '-sS', '-L', '--fail', '--retry', '5', '--retry-delay', '3', '-C', '-', '-o', "`"$part`"", "`"$url`""
            while (-not $curl.HasExited) {
                $have = if (Test-Path $part) { (Get-Item $part).Length } else { 0 }
                Show-Progress $unit ($have / $size)
                Write-Host ("## {0}: {1} of {2}" -f $name, (Format-Size $have), (Format-Size $size))
                Start-Sleep -Milliseconds 700
            }
            $curl.WaitForExit()
            if ($curl.ExitCode) { throw "Downloading $name failed: $((Get-Content $err -ErrorAction SilentlyContinue) -join ' ')" }
        }
        if (-not (Test-Path $part) -or (Get-Item $part).Length -ne $size) {
            throw "$name did not download completely. Please run setup again."
        }
        Move-Item -Force $part $file
    }
    Show-Progress $unit 1
    if ($hash) {
        Write-Host "## Checking $name"
        if ((Get-FileHash $file).Hash -ne $hash) {
            Remove-Item $file
            throw "$name did not download correctly. Please run setup again."
        }
    }
}

try {
    Set-Location $root
    Set-Content $log 'Face Changer setup'
    Set-Content "$root\setup.pid" $PID  # for the installer's Cancel button
    # check the card first, so nobody waits for 4 GB of downloads that cannot work
    $card = Get-CimInstance Win32_VideoController | Where-Object Name -match 'NVIDIA' | Select-Object -First 1
    if (-not $card) { throw 'Face Changer needs an NVIDIA graphics card, and this PC does not have one.' }
    if ($card.Name -match 'RTX 50\d\d') { throw "The $($card.Name) is too new: RTX 50 cards are not supported yet." }
    $smi = Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue
    if ($smi) {
        try { $driver = [version](& $smi.Source --query-gpu=driver_version --format=csv,noheader | Select-Object -First 1).Trim() }
        catch { $driver = $null }
        if ($driver -and $driver -lt [version]'527.41') {
            throw "The NVIDIA driver ($driver) is too old. Update it at nvidia.com/drivers, restart, then run setup again."
        }
    }
    Add-Content $log "Graphics card: $($card.Name)"

    Say 'Getting Python 3.10'
    Show-Progress 'python' 0
    Invoke-Step { & $uv venv --python 3.10 --managed-python --allow-existing .venv }
    Show-Progress 'python' 1

    Say 'Downloading PyTorch with graphics card support'
    Get-File $torchUrl $torchFile 'torch' 'PyTorch' $torchHash
    Say 'Installing PyTorch'
    Write-Host '## This takes a minute'
    Show-Progress 'unpack' 0
    Invoke-Step { & $uv pip install --python $python $torchFile --index-url https://download.pytorch.org/whl/cu121 }
    Show-Progress 'unpack' 1

    Say 'Downloading the other parts'
    $sizes = @{}
    $script:got = 0
    Invoke-Step {
        & $uv pip install --python $python -r requirements.txt -c installer\constraints.txt `
            --find-links installer\wheels --only-binary insightface
    } {
        param($line)
        # uv names each big package as it starts and finishes it
        if ($line -match '^\s*Downloading (\S+) \(([\d.]+)(KiB|MiB|GiB)\)') {
            $sizes[$Matches[1]] = [double]$Matches[2] * @{ KiB = 1KB; MiB = 1MB; GiB = 1GB }[$Matches[3]]
        }
        elseif ($line -match '^\s*Downloaded (\S+)') {
            $script:got += $sizes[$Matches[1]]
            Show-Progress 'others' ([math]::Min(0.95, $script:got / $othersBytes))
            Write-Host ("## Other parts: {0} of about {1}" -f (Format-Size $script:got), (Format-Size $othersBytes))
        }
    }
    Show-Progress 'others' 1

    Say 'Downloading the face swap model'
    New-Item -ItemType Directory -Force "$root\models" | Out-Null
    if (-not ((Test-Path $model) -and (Get-FileHash $model).Hash -eq $modelHash)) {
        Get-File $modelUrl "$model.download" 'model' 'Face swap model' $modelHash
        Move-Item -Force "$model.download" $model
    }
    Show-Progress 'model' 1

    Say 'Downloading the face finding models'
    if (-not ((Test-Path "$facesDir\det_10g.onnx") -and (Test-Path "$facesDir\w600k_r50.onnx"))) {
        Get-File $facesUrl $facesZip 'faces' 'Face finding models' $null
        Write-Host '## Unpacking'
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        if (Test-Path $facesDir) { Remove-Item -Recurse -Force $facesDir }
        [IO.Compression.ZipFile]::ExtractToDirectory($facesZip, $facesDir)
    }
    Show-Progress 'faces' 1

    Say 'Testing the graphics card'
    Write-Host '## Loading the models for the first time'
    Show-Progress 'check' 0
    Invoke-Step { & $python -c "import sys; sys.path.insert(0, 'app'); import swap; swap.load()" }
    Show-Progress 'check' 1

    Remove-Item -Recurse -Force $env:UV_CACHE_DIR, $downloads -ErrorAction SilentlyContinue
    Add-Content $log 'Done.'
    exit 0
}
catch {
    Add-Content $log "FAILED: $_"
    Write-Host "Setup failed: $_"
    exit 1
}
