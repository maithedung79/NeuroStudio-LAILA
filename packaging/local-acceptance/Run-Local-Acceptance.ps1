# Native Windows PowerShell 5.1; ASCII source and no module autoload dependency.
$ErrorActionPreference = 'Stop'
$exitCode = 1
$manifest = $null
$owned = $false
$lock = $null
$reports = Join-Path $PSScriptRoot 'Reports'
try {
    $lock = [IO.File]::Open((Join-Path $PSScriptRoot '.acceptance.lock'), [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    $owned = $true
    [IO.Directory]::CreateDirectory($reports) | Out-Null
    [IO.File]::Delete((Join-Path $reports '.pending-launcher-report.json'))
    if (-not [Environment]::Is64BitProcess -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64') {
        throw 'Requires native Windows x64, not ARM or 32-bit Windows.'
    }
    $manifest = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'bundle.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $prefix = [IO.Path]::GetFullPath($PSScriptRoot) + [IO.Path]::DirectorySeparatorChar
    Write-Host 'LAILA Local: verifying the complete offline kit ...'
    foreach ($entry in $manifest.files.PSObject.Properties) {
        $path = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot $entry.Name))
        if (-not $path.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) { throw 'Unsafe kit path.' }
        $stream = [IO.File]::OpenRead($path)
        $sha = [Security.Cryptography.SHA256]::Create()
        try { $actual = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-', '').ToLowerInvariant() }
        finally { $stream.Dispose(); $sha.Dispose() }
        if ($actual -ne $entry.Value) { throw ('Damaged or missing file: ' + $entry.Name) }
    }
    & (Join-Path $PSScriptRoot 'python\python.exe') -I -B -X utf8 -u (Join-Path $PSScriptRoot 'bootstrap.py') @args
    $exitCode = $LASTEXITCODE
    if ($null -eq $exitCode) { throw 'Portable Python did not start.' }
} catch {
    Write-Host ('NOT_TESTED: ' + $_.Exception.Message) -ForegroundColor Red
    if ($owned) {
        try {
            $failure = Join-Path $reports ('launcher-' + [Guid]::NewGuid().ToString('N').Substring(0,8))
            [IO.Directory]::CreateDirectory($failure) | Out-Null
            $message = $_.Exception.Message.Replace($PSScriptRoot, '<kit>')
            $json = @{ schema = 1; status = 'NOT_TESTED'; stage = 'launcher'; message = $message } | ConvertTo-Json
            [IO.File]::WriteAllText((Join-Path $failure 'report.json'), $json, [Text.Encoding]::UTF8)
            [IO.File]::WriteAllText((Join-Path $failure 'report.html'), '<!doctype html><meta charset="utf-8"><h1>NOT_TESTED</h1><p>See report.json</p>', [Text.Encoding]::UTF8)
            Add-Type -AssemblyName System.IO.Compression.FileSystem
            [IO.Compression.ZipFile]::CreateFromDirectory($failure, $failure + '.zip')
            $handoff = @{ archive = [IO.Path]::GetFileName($failure + '.zip') } | ConvertTo-Json
            [IO.File]::WriteAllText((Join-Path $reports '.pending-launcher-report.json'), $handoff, [Text.Encoding]::UTF8)
        } catch { Write-Host 'Could not write failure report. Copy the console error.' }
    }
} finally {
    if ($owned -and $null -ne $manifest) {
        $errors = New-Object 'System.Collections.Generic.List[string]'
        $directories = New-Object 'System.Collections.Generic.HashSet[string]'
        foreach ($name in (@($manifest.files.PSObject.Properties.Name) + @('bundle.json', 'SHA256SUMS'))) {
            try {
                $path = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot $name))
                if (-not $path.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase) -or $path.StartsWith($reports + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Unsafe cleanup path refused' }
                $parent = [IO.Path]::GetDirectoryName($path)
                while ($parent.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
                    if ([IO.Directory]::Exists($parent) -and (([IO.File]::GetAttributes($parent) -band [IO.FileAttributes]::ReparsePoint) -ne 0)) { throw 'Cleanup through a junction refused' }
                    $directories.Add($parent) | Out-Null
                    $parent = [IO.Path]::GetDirectoryName($parent)
                }
                [IO.File]::Delete($path)
            } catch { $errors.Add('Could not remove sealed file: ' + $name) }
        }
        foreach ($directory in ($directories | Sort-Object Length -Descending)) {
            # Non-recursive: preserve any unlisted files added by the user.
            try { [IO.Directory]::Delete($directory, $false) } catch { }
        }
        $receipt = @{ sealed_files_deleted = ($errors.Count -eq 0); errors = @($errors.ToArray()); original_download_zip_deleted = $false; unlisted_user_files_deleted = $false; retained_launcher = 'Reports/launcher.cmd (small resident CMD, not included in the report ZIP)' } | ConvertTo-Json
        [IO.File]::WriteAllText((Join-Path $reports 'cleanup.json'), $receipt, [Text.Encoding]::UTF8)
        try {
            Add-Type -AssemblyName System.IO.Compression
            Add-Type -AssemblyName System.IO.Compression.FileSystem
            $pending = Join-Path $reports '.pending-launcher-report.json'
            if ([IO.File]::Exists($pending)) {
                $reportName = ([IO.File]::ReadAllText($pending) | ConvertFrom-Json).archive
                if ($reportName -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]{0,100}\.zip$') { throw 'Unsafe report handoff refused' }
                $zip = Join-Path $reports $reportName
                if (([IO.File]::GetAttributes($zip) -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw 'Report alias refused' }
                $archive = [IO.Compression.ZipFile]::Open($zip, [IO.Compression.ZipArchiveMode]::Update)
                try {
                    $entry = $archive.CreateEntry('launcher-cleanup.json')
                    $writer = [IO.StreamWriter]::new($entry.Open(), [Text.Encoding]::UTF8)
                    try { $writer.Write($receipt) } finally { $writer.Dispose() }
                } finally { $archive.Dispose() }
                [IO.File]::Delete($pending)
            }
        } catch { $exitCode = 1; Write-Host ('Could not attach cleanup receipt: ' + $_.Exception.Message) }
        if ($errors.Count -ne 0) { $exitCode = 1; Write-Host 'Cleanup incomplete; see Reports\cleanup.json.' }
        else { Write-Host 'Cleanup complete. Keep only Reports; the original downloaded ZIP is unchanged.' }
    }
    if ($null -ne $lock) { $lock.Dispose() }
    if ($owned) {
        try { [IO.File]::Delete((Join-Path $PSScriptRoot '.acceptance.lock')) } catch { }
        Write-Host ('SEND THE ZIP IN: ' + $reports)
        if ($env:LAILA_LOCAL_TEST_NO_PAUSE -ne '1') { Read-Host 'Press Enter to close' | Out-Null }
    }
}
exit $exitCode
