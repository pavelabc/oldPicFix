$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$source = Join-Path $root 'ddcolor_upstream'
$revision = '2adb63f2656ac41cbdf7b894cddd94121a3faf13'
$python = if ($env:DDCOLOR_PYTHON) { $env:DDCOLOR_PYTHON } else { Join-Path $root '.venv_models/Scripts/python.exe' }
if (-not (Test-Path $python)) { throw "Python not found: $python" }

if (-not (Test-Path $source)) {
    git clone https://github.com/piddnad/DDColor.git $source
    if ($LASTEXITCODE -ne 0) { throw 'DDColor source download failed.' }
    git -C $source checkout --detach $revision
    if ($LASTEXITCODE -ne 0) { throw 'Could not select the verified DDColor revision.' }
} elseif ((git -C $source rev-parse HEAD) -ne $revision) {
    throw "Existing DDColor checkout differs from verified revision $revision. Keep local changes and review it before switching."
}

& $python -c 'import torch, cv2, flask, requests, numpy'
if ($LASTEXITCODE -ne 0) { throw 'Install requirements_ddcolor.txt in your selected model environment first.' }
if (-not $env:HTTPS_PROXY) {
    $proxy = [System.Net.WebRequest]::GetSystemWebProxy().GetProxy([Uri]'https://hf-mirror.com/')
    if ($proxy.Host -ne 'hf-mirror.com') { $env:HTTPS_PROXY = $proxy.AbsoluteUri }
}

& $python -c "import sys; sys.path.insert(0, sys.argv[1]); import ddcolor_service; ddcolor_service._load_model(); print('DDColor Tiny source and checkpoint verified.')" $root
if ($LASTEXITCODE -ne 0) { throw 'DDColor setup verification failed.' }
