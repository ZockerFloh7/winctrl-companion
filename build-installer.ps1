param(
    [switch]$SkipExeBuild
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
# Version nur in version.py pflegen, damit Weboberflaeche und Setup gleich sind.
$match = Select-String -Path 'version.py' -Pattern '^__version__\s*=\s*"([^"]+)"' | Select-Object -First 1
if (-not $match) { throw 'Version in version.py nicht gefunden.' }
$Version = $match.Matches[0].Groups[1].Value
if ($Version -notmatch '^\d+(\.\d+){1,3}$') { throw "Version in version.py muss numerisch sein, z. B. 1.0.0: $Version" }
Write-Host "Version: $Version"
if (-not $SkipExeBuild) {
    & (Join-Path $PSScriptRoot 'build-exe.ps1')
    Set-Location $PSScriptRoot
}
if (!(Test-Path 'dist\WinCtrl.exe' -PathType Leaf)) { throw 'dist\WinCtrl.exe fehlt. Zuerst build-exe.ps1 ausfuehren.' }
$iscc = (Get-Command iscc.exe -ErrorAction SilentlyContinue).Source
if (-not $iscc) {
    $iscc = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe'),
        (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'),
        (Join-Path $env:ProgramFiles 'Inno Setup 6\ISCC.exe')
    ) | Where-Object { Test-Path $_ -PathType Leaf } | Select-Object -First 1
}
if (-not $iscc) { throw 'Inno Setup 6 nicht gefunden. Installation: winget install JRSoftware.InnoSetup' }
& $iscc "/DMyAppVersion=$Version" (Join-Path $PSScriptRoot 'installer\WinCtrl.iss')
if ($LASTEXITCODE -ne 0) { throw 'Installer-Build fehlgeschlagen.' }
Write-Host "Installer erstellt: dist\WinCtrl-Setup-$Version.exe"
