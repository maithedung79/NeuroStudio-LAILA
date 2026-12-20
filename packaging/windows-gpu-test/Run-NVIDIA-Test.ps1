# Windows PowerShell 5.1. ASCII source: does not depend on console codepage.
$ErrorActionPreference = 'Stop'
$exitCode = 1
try {
    if (-not [Environment]::Is64BitProcess -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') {
        throw 'This bundle requires native Windows x64 (Intel/AMD), not ARM or 32-bit Windows.'
    }
    Write-Host 'LAILA NVIDIA test: verifying portable files ...'
    $manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'bundle.json') -Raw | ConvertFrom-Json
    $prefix = [IO.Path]::GetFullPath($PSScriptRoot) + [IO.Path]::DirectorySeparatorChar
    foreach ($entry in $manifest.files.PSObject.Properties) {
        $path = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot $entry.Name))
        if (-not $path.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) { throw 'Unsafe bundle path.' }
        $stream = [IO.File]::OpenRead($path)
        $sha = [Security.Cryptography.SHA256]::Create()
        try {
            $actual = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '').ToLowerInvariant()
        } finally { $stream.Dispose(); $sha.Dispose() }
        if ($actual -ne $entry.Value) { throw ('Damaged or changed file: ' + $entry.Name + '. Extract the complete ZIP again.') }
    }
    $python = Join-Path $PSScriptRoot 'python\python.exe'
    # ZIP timestamps can invalidate the shipped .pyc files. Never rewrite sealed
    # bootstrap files; the separate installed runtime may manage its own caches.
    & $python -I -B -X utf8 -u (Join-Path $PSScriptRoot 'bootstrap.py') @args
    $exitCode = $LASTEXITCODE
    if ($null -eq $exitCode) { throw 'Portable Python did not start.' }
} catch {
    $message = 'NOT_TESTED: ' + $_.Exception.Message
    Write-Host $message -ForegroundColor Red
    try {
        $reports = Join-Path $PSScriptRoot 'Reports'
        [IO.Directory]::CreateDirectory($reports) | Out-Null
        [IO.File]::WriteAllText((Join-Path $reports 'launcher-error.txt'), $message, [Text.Encoding]::UTF8)
        $failureDir = Join-Path $reports ('launcher-' + [DateTime]::Now.ToString('yyyyMMdd-HHmmss') + '-' + [Guid]::NewGuid().ToString('N').Substring(0,6))
        [IO.Directory]::CreateDirectory($failureDir) | Out-Null
        $json = @{ schema = 1; status = 'NOT_TESTED'; message = $message; stage = 'launcher' } | ConvertTo-Json
        [IO.File]::WriteAllText((Join-Path $failureDir 'report.json'), $json, [Text.Encoding]::UTF8)
        $html = '<!doctype html><meta charset="utf-8"><h1>LAILA NVIDIA: NOT_TESTED</h1><pre>' + [Security.SecurityElement]::Escape($message) + '</pre>'
        [IO.File]::WriteAllText((Join-Path $failureDir 'report.html'), $html, [Text.Encoding]::UTF8)
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::CreateFromDirectory($failureDir, $failureDir + '.zip')
        Write-Host ('SEND THIS REPORT ZIP: ' + $failureDir + '.zip')
    } catch { Write-Host 'Report folder is not writable. Copy the console error and use a writable folder.' }
}
exit $exitCode
