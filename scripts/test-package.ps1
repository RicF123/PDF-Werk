$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$version = (& python -c 'from version import APP_VERSION; print(APP_VERSION)').Trim()
$check = Join-Path $env:RUNNER_TEMP "pdf-werk-check-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Force $check | Out-Null
function Test-App([string]$Executable, [string]$Folder) {
    New-Item -ItemType Directory -Force $Folder | Out-Null
    $process = Start-Process -FilePath $Executable -ArgumentList @('--smoke-test', "`"$Folder`"") -PassThru -WindowStyle Hidden
    if (-not $process.WaitForExit(60000)) { Stop-Process -Id $process.Id; throw 'App smoke test timed out' }
    if ($process.ExitCode -ne 0 -or -not (Test-Path (Join-Path $Folder 'exe-test-ok.txt'))) { throw 'App smoke test failed' }
}
Test-App (Join-Path $PWD 'dist/PDF-Werk/PDF-Werk.exe') (Join-Path $check 'portable')
$install = Join-Path $check 'installed'
$installer = Join-Path $PWD "release/PDF-Werk-Setup-$version.exe"
$process = Start-Process -FilePath $installer -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/NOICONS', "/DIR=`"$install`"") -Wait -PassThru -WindowStyle Hidden
if ($process.ExitCode -ne 0) { throw 'Installer failed' }
Test-App (Join-Path $install 'PDF-Werk.exe') (Join-Path $check 'installed-check')
# An upgrade must preserve documents in the application folder as well.
$document = Join-Path $install 'meine-datei.pdf'
[IO.File]::WriteAllText($document, 'preserve-user-document')
$process = Start-Process -FilePath $installer -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/NOICONS', "/DIR=`"$install`"") -Wait -PassThru -WindowStyle Hidden
if ($process.ExitCode -ne 0 -or (Get-Content -Raw -LiteralPath $document) -ne 'preserve-user-document') { throw 'Upgrade failed or modified a user document' }
Write-Host 'Packaged EXE, installer and in-place upgrade passed.'
