param([switch]$SkipInstaller)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$version = (& python -c "from version import APP_VERSION; from update_core import version_tuple; version_tuple(APP_VERSION); print(APP_VERSION)").Trim()
if ($LASTEXITCODE -ne 0) { throw 'Ungültige Versionsnummer.' }
& python -m PyInstaller --noconfirm --clean --windowed --name PDF-Werk --icon assets/app-icon.ico --add-data 'assets;assets' --add-data 'apply_update.ps1;.' --exclude-module pandas --exclude-module numpy --exclude-module matplotlib --exclude-module scipy --exclude-module IPython --exclude-module openpyxl --exclude-module sympy app.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller-Build fehlgeschlagen.' }
Copy-Item LICENSE.txt, ANLEITUNG.txt -Destination dist/PDF-Werk
Copy-Item Lizenzen -Destination dist/PDF-Werk -Recurse -Force
New-Item -ItemType Directory -Force release | Out-Null
Compress-Archive -Path dist/PDF-Werk -DestinationPath "release/PDF-Werk-Portable-$version-win-x64.zip" -Force
if (-not $SkipInstaller) {
    $compiler = 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
    if (-not (Test-Path -LiteralPath $compiler)) {
        $compiler = (Get-Command ISCC.exe -ErrorAction Stop).Source
    }
    & $compiler "/DMyVersion=$version" installer.iss
    if ($LASTEXITCODE -ne 0) { throw 'Installer-Build fehlgeschlagen.' }
}
$files = @("release/PDF-Werk-Portable-$version-win-x64.zip")
if (-not $SkipInstaller) { $files += "release/PDF-Werk-Setup-$version.exe" }
$checksums = foreach ($file in $files) {
    $hash = (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $(Split-Path -Leaf $file)"
}
[IO.File]::WriteAllLines((Join-Path $PWD 'release/SHA256SUMS.txt'), $checksums, [Text.UTF8Encoding]::new($false))
if (-not $SkipInstaller) {
    & python scripts/write-update-manifest.py
    if ($LASTEXITCODE -ne 0) { throw 'Updatekatalog konnte nicht erstellt werden.' }
}
