# Build the ShackClock installer: dist\ShackClock-Setup-<version>.exe
#
#   powershell -ExecutionPolicy Bypass -File .\build.ps1
#
# Steps: install build tools, draw the icon, run the tests, build the program folder
# with PyInstaller (dist\ShackClock\), then wrap it in an Inno Setup installer.
# Needs Inno Setup 6 (free): winget install JRSoftware.InnoSetup
$ErrorActionPreference = "Continue"   # pip writes notices to stderr; exit codes are checked
Set-Location $PSScriptRoot
$py = ".\.venv\Scripts\python.exe"

$version = & $py -c "from shackclock.config import APP_VERSION; print(APP_VERSION)"
"Building ShackClock $version"

& $py -m pip install --quiet -r requirements.txt pyinstaller
& $py tools\make_icon.py
& $py -m unittest discover -s tests -t .
if ($LASTEXITCODE -ne 0) { throw "Unit tests failed; not building." }

# Folder build (not --onefile): starts faster and trips fewer antivirus heuristics.
& $py -m PyInstaller --noconfirm --clean --onedir --windowed `
    --name ShackClock `
    --icon assets\shackclock.ico `
    --version-file tools\version_info.txt `
    --add-data "fonts;fonts" `
    --add-data "data;data" `
    --add-data "assets;assets" `
    --add-data "docs\manual;docs\manual" `
    --collect-data tzdata `
    --exclude-module tkinter `
    run.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 not found. Install it with: winget install JRSoftware.InnoSetup" }
& $iscc /Q "/DAppVersion=$version" installer\ShackClock.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed." }

$setup = Get-Item "dist\ShackClock-Setup-$version.exe"
"Built {0} ({1:N1} MB)" -f $setup.FullName, ($setup.Length / 1MB)
