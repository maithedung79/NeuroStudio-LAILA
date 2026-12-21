# Called only after a Torch DLL load failure; the official installer may request UAC.
param([Parameter(Mandatory=$true)][string]$Installer, [switch]$VerifyOnly)
$ErrorActionPreference = 'Stop'
try {
    Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1')
    $signature = Get-AuthenticodeSignature -LiteralPath $Installer
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation,') {
        throw 'Microsoft Visual C++ installer signature could not be verified.'
    }
    if ($VerifyOnly) { Write-Host 'Verified Microsoft Visual C++ installer signature.'; exit 0 }
    $process = Start-Process -FilePath $Installer -ArgumentList '/install', '/quiet', '/norestart' -Verb RunAs -Wait -PassThru
    exit $process.ExitCode
} catch {
    Write-Host $_.Exception.Message
    exit 1
}
