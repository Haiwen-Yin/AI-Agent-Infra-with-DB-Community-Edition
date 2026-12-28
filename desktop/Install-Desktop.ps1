param([string]$Site, [string]$ProfilePath, [string]$Fingerprint)
$ErrorActionPreference = 'Stop'
if ([Environment]::GetEnvironmentVariable('PROCESSOR_ARCHITECTURE','Machine') -ne 'AMD64') {
    throw 'Windows x86-64 required'
}
if ($Site -and $Site -cnotmatch '^https://[a-z0-9.-]+(:[1-9][0-9]{0,4})?\z') { throw 'Use an HTTPS origin without a path' }
if ($Fingerprint) {
    if ($Fingerprint -cnotmatch '^[a-f0-9]{64}\z' -or $Site -cnotmatch '^https://([0-9]{1,3}\.){3}[0-9]{1,3}(:[1-9][0-9]{0,4})?\z') {
        throw 'Expected an IPv4 HTTPS site and lowercase SHA-256 fingerprint'
    }
    $Site = $Site + '#sha256=' + $Fingerprint
}
if ($ProfilePath) {
    $profileValue = [IO.File]::ReadAllText((Resolve-Path -LiteralPath $ProfilePath).Path).TrimEnd([char[]]"`r`n")
    if ($Site -cne $profileValue) { throw 'The profile does not match the independently confirmed site and fingerprint.' }
}
$destination = Join-Path $env:LOCALAPPDATA 'Programs\CXPortal'
New-Item -ItemType Directory -Force -Path $destination | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'ChuanxuDesktop.exe') -Destination $destination -Force
if (!(Test-Path -LiteralPath (Join-Path $destination 'Desktop.profile')) -and
    (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'Desktop.profile'))) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Desktop.profile') -Destination $destination -Force
}
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Programs')) 'Chuanxu Community Desktop.lnk'))
$shortcut.TargetPath = Join-Path $destination 'ChuanxuDesktop.exe'
$shortcut.WorkingDirectory = $destination
if ($Site) { $shortcut.Arguments = $Site }
$shortcut.Save()
