$ErrorActionPreference = 'Stop'
$destination = Join-Path $env:LOCALAPPDATA 'Programs\CXPortal'
$shortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'Chuanxu Community Desktop.lnk'
if (Get-Process -Name ChuanxuDesktop -ErrorAction SilentlyContinue) { throw 'Close Chuanxu Community Desktop first' }
if (Test-Path -LiteralPath $shortcut) { Remove-Item -LiteralPath $shortcut }
if (Test-Path -LiteralPath $destination) {
    if ((Get-Item -LiteralPath $destination).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Unexpected install path' }
    $file = Join-Path $destination 'ChuanxuDesktop.exe'
    if (Test-Path -LiteralPath $file -PathType Leaf) { Remove-Item -LiteralPath $file }
    $profile = Join-Path $destination 'Desktop.profile'
    if (Test-Path -LiteralPath $profile -PathType Leaf) { Remove-Item -LiteralPath $profile }
    if (!(Get-ChildItem -LiteralPath $destination -Force)) { Remove-Item -LiteralPath $destination }
}
