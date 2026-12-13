# Build a standalone Windows bundle with PyInstaller.
# Run from PowerShell in the project root:  .\build\windows.ps1
$ErrorActionPreference = "Stop"

$ProjectDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $ProjectDir

$Venv = Join-Path $ProjectDir ".venv-win"
$Py = Join-Path $Venv "Scripts\python.exe"

if (-not (Test-Path $Py)) {
    Write-Host "• Membuat virtualenv Windows…"
    py -3 -m venv $Venv
}

& $Py -c "import PySide6" 2>$null
if ($LASTEXITCODE -ne 0) { & $Py -m pip install --upgrade pip; & $Py -m pip install PySide6 }
& $Py -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) { & $Py -m pip install pyinstaller pillow }

& $Py build\make_icons.py
& $Py build\make_splash.py

if (Test-Path dist) { Remove-Item -Recurse -Force dist }
if (Test-Path build\pyinstaller) { Remove-Item -Recurse -Force build\pyinstaller }

& (Join-Path $Venv "Scripts\pyinstaller.exe") `
    --noconfirm `
    --paths core-viewer `
    --paths shared `
    --paths mendeley-bridge/src `
    --hidden-import server `
    --hidden-import citation_types `
    --hidden-import bibtex_importer `
    --hidden-import mendeley_scanner `
    --hidden-import http.server `
    --hidden-import socketserver `
    --hidden-import urllib.request `
    --hidden-import sqlite3 `
    --name jejak-sitasi `
    --windowed `
    --icon desktop_app\assets\icon.ico `
    --add-data "core-viewer\server.py;core-viewer" `
    --add-data "core-viewer\public;core-viewer\public" `
    --add-data "core-viewer\citations_db.json;core-viewer" `
    --add-data "word-addin\src;word-addin\src" `
    --add-data "shared;shared" `
    --add-data "mendeley-bridge\src;mendeley-bridge\src" `
    --add-data "desktop_app\assets;desktop_app\assets" `
    --distpath dist `
    --workpath build\pyinstaller `
    desktop_app\app.py

Write-Host ""
Write-Host "✅ Bundle siap: dist\jejak-sitasi\jejak-sitasi.exe" -ForegroundColor Green
Write-Host "   Uji cepat: .\dist\jejak-sitasi\jejak-sitasi.exe --smoke-test --no-embedded-viewer"

# Optional: build the installer when Inno Setup is installed
$Iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (Test-Path $Iscc) {
    Write-Host "• Membuat installer dengan Inno Setup…"
    & $Iscc "build\windows_installer.iss"
    Write-Host "✅ Installer: dist\JejakSitasi-Setup.exe" -ForegroundColor Green
} else {
    Write-Host "ℹ Inno Setup tidak ditemukan — installer .exe dilewati." -ForegroundColor Yellow
    Write-Host "  Unduh: https://jrsoftware.org/isdl.php"
}
