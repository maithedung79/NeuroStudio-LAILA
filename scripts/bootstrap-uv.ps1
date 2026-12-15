$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$tools = Join-Path $root '.tools'
$uv = Join-Path $tools 'uv.exe'
if (!(Test-Path -LiteralPath $uv)) {
    New-Item -ItemType Directory -Force -Path $tools | Out-Null
    $manifest = Get-Content -LiteralPath (Join-Path $root 'packaging/uv.json') -Raw | ConvertFrom-Json
    $asset = $manifest.files.'windows-x64'
    $stage = Join-Path $tools ([Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $stage | Out-Null
    try {
        $archive = Join-Path $stage 'uv.zip'
        Invoke-WebRequest -UseBasicParsing -Uri $asset.url -OutFile $archive
        # The PowerShell utility modules may be absent in a nested Windows shell.
        $algorithm = [System.Security.Cryptography.SHA256]::Create()
        $stream = [System.IO.File]::OpenRead($archive)
        try {
            $digest = [System.BitConverter]::ToString($algorithm.ComputeHash($stream)).Replace('-', '')
        } finally {
            $stream.Dispose()
            $algorithm.Dispose()
        }
        if ($digest -ine $asset.digests.sha256) { throw 'UV_CHECKSUM_MISMATCH' }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $expanded = Join-Path $stage 'unpack'
        [System.IO.Compression.ZipFile]::ExtractToDirectory($archive, $expanded)
        $binary = Get-ChildItem -LiteralPath $expanded -Filter uv.exe -Recurse | Select-Object -First 1
        if (!$binary) { throw 'UV_EXECUTABLE_MISSING' }
        [System.IO.File]::Move($binary.FullName, $uv)
    } finally {
        Remove-Item -LiteralPath $stage -Recurse -Force
    }
}
$env:NEUROSTUDIO_UV = $uv
& $uv run --no-project --python 3.12 (Join-Path $PSScriptRoot 'bootstrap.py') @args
exit $LASTEXITCODE
