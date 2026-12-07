param(
    [Parameter(Mandatory=$true)][string]$Installer,
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{64}$')][string]$ExpectedSha256,
    [Parameter(Mandatory=$true)][int]$ParentPid
)
$ErrorActionPreference = 'Stop'
try {
    $target = Get-Item -LiteralPath $Installer
    if ($target.Extension -ne '.exe') { throw 'Ungültiges Updatepaket.' }
    # Resolve before waiting; no files from the application directory are removed.
    $process = Get-Process -Id $ParentPid -ErrorAction SilentlyContinue
    if ($process) { $process | Wait-Process -Timeout 120 -ErrorAction Stop }
    if ((Get-FileHash -LiteralPath $target.FullName -Algorithm SHA256).Hash.ToLowerInvariant() -ne $ExpectedSha256) {
        throw 'Die Prüfsumme des Updatepakets stimmt nicht mehr überein.'
    }
    $result = Start-Process -FilePath $target.FullName -ArgumentList @('/SILENT', '/NORESTART', '/UPDATE=1') -Wait -PassThru
    if ($result.ExitCode -ne 0) { throw "Der Installer wurde mit Code $($result.ExitCode) beendet. Paket: $($target.FullName)" }
} catch {
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show($_.Exception.Message, 'PDF-Werk: Update nicht abgeschlossen') | Out-Null
    exit 1
}
