param(
    [Parameter(Mandatory=$true)][string]$Archive,
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9A-Fa-f]{64}$')][string]$CertificateSha256
)
$ErrorActionPreference = 'Stop'
$package = Get-Item -LiteralPath $Archive
if ($package.Name -cnotmatch '^Chuanxu-Desktop-Community-[a-zA-Z0-9._-]+-windows-x86_64\.zip$') { throw 'Wrong package' }
$certificatePath = Join-Path $package.DirectoryName 'Chuanxu-Desktop.cer'
$certificateBytes = [IO.File]::ReadAllBytes($certificatePath)
$sha = [Security.Cryptography.SHA256]::Create()
try {
    $pin = [BitConverter]::ToString($sha.ComputeHash($certificateBytes)).Replace('-','')
    if ($pin -ne $CertificateSha256) { throw 'Untrusted certificate' }
} finally { $sha.Dispose() }
$certificate = [Security.Cryptography.X509Certificates.X509Certificate2]::new($certificateBytes)
$key = [Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPublicKey($certificate)
try {
    $hash = (Get-FileHash -LiteralPath $package.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    $expected = $hash + '  ' + $package.Name + [char]10
    $record = [IO.File]::ReadAllBytes($package.FullName + '.sha256')
    if ([Text.Encoding]::ASCII.GetString($record) -cne $expected) { throw 'Checksum mismatch' }
    $signature = [IO.File]::ReadAllBytes($package.FullName + '.sig')
    if ($key.KeySize -ne 3072 -or !$key.VerifyData($record, $signature,
        [Security.Cryptography.HashAlgorithmName]::SHA256, [Security.Cryptography.RSASignaturePadding]::Pss)) {
        throw 'Invalid Desktop signature'
    }
    $exe = Join-Path $package.DirectoryName 'ChuanxuDesktop.exe'
    if (Test-Path -LiteralPath $exe) {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $zip = [IO.Compression.ZipFile]::OpenRead($package.FullName)
        try {
            foreach ($name in 'ChuanxuDesktop.exe') {
                $stream = $zip.GetEntry($name).Open()
                $sha = [Security.Cryptography.SHA256]::Create()
                try { $expected = [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-','') }
                finally { $stream.Dispose(); $sha.Dispose() }
                $path = Join-Path $package.DirectoryName $name
                if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $expected) {
                    throw 'Portable application differs from signed archive'
                }
            }
        } finally { $zip.Dispose() }
    }
    Write-Output 'Verified Desktop archive'
} finally { $key.Dispose(); $certificate.Dispose() }
