# Called only after a Torch DLL load failure; the official installer may request UAC.
param([Parameter(Mandatory=$true)][string]$Installer)
$ErrorActionPreference = 'Stop'
try {
    $signature = Get-AuthenticodeSignature -LiteralPath $Installer
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation,') {
        throw 'Microsoft Visual C++ installer signature could not be verified.'
    }
    $process = Start-Process -FilePath $Installer -ArgumentList '/install', '/quiet', '/norestart' -Verb RunAs -Wait -PassThru
    exit $process.ExitCode
} catch {
    Write-Host $_.Exception.Message
    exit 1
}
