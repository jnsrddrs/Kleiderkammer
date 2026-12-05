<#
  Baut Kleiderkammer.exe (PyInstaller) und daraus den Installer (Inno Setup).
  Aufruf:  .\build.ps1
  Optional: .\build.ps1 -IsccPath "D:\Pfad\zu\ISCC.exe"
#>
param(
    [string]$IsccPath = ""
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# Version aus main.py lesen (Single Source of Truth)
$match = Select-String -Path "main.py" -Pattern '^VERSION\s*=\s*"([^"]+)"'
if (-not $match) { throw "VERSION in main.py nicht gefunden." }
$version = $match.Matches[0].Groups[1].Value
Write-Host "Version: $version"

# PyInstaller bereitstellen
python -m pip install --quiet -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { throw "pip install fehlgeschlagen." }

# Anwendung bauen (Ordner-Variante, startet schneller als --onefile)
python -m PyInstaller --noconfirm --clean --windowed `
    --name Kleiderkammer `
    --icon icon.ico `
    --add-data "icon.ico;." `
    --add-data "LICENSE;." `
    --hidden-import migration `
    main.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller fehlgeschlagen." }

# Inno Setup finden
if (-not $IsccPath) {
    $candidates = foreach ($v in 7, 6) {
        "$env:LOCALAPPDATA\Programs\Inno Setup $v\ISCC.exe"
        "${env:ProgramFiles(x86)}\Inno Setup $v\ISCC.exe"
        "$env:ProgramFiles\Inno Setup $v\ISCC.exe"
    }
    $IsccPath = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $IsccPath) {
        $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
        if ($cmd) { $IsccPath = $cmd.Source }
    }
}
if (-not $IsccPath -or -not (Test-Path $IsccPath)) {
    throw "ISCC.exe nicht gefunden. Pfad mit -IsccPath angeben."
}

& $IsccPath "/DAppVersion=$version" "installer.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup fehlgeschlagen." }

Write-Host "Fertig: dist_installer\Kleiderkammer_Setup_$version.exe"
