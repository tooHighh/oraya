#Requires -Version 7.5
param(
    [Parameter(Mandatory=$true)][string]$LanIP,
    [string]$OutputDirectory = (Join-Path $PSScriptRoot 'certs')
)
$ErrorActionPreference = 'Stop'
$address = [System.Net.IPAddress]::Parse($LanIP)
if ($address.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork) {
    throw 'Use the laptop IPv4 address on the same Wi-Fi as the phone.'
}
$directory = [IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath $directory) { throw "Refusing to replace existing certificates: $directory. Use a new -OutputDirectory for a changed IP." }
New-Item -ItemType Directory -Path $directory | Out-Null
$rootKey = [Security.Cryptography.RSA]::Create(2048)
$serverKey = [Security.Cryptography.RSA]::Create(2048)
try {
    $hash = [Security.Cryptography.HashAlgorithmName]::SHA256
    $padding = [Security.Cryptography.RSASignaturePadding]::Pkcs1
    $rootRequest = [Security.Cryptography.X509Certificates.CertificateRequest]::new('CN=Oraya local camera demo CA', $rootKey, $hash, $padding)
    $rootRequest.CertificateExtensions.Add([Security.Cryptography.X509Certificates.X509BasicConstraintsExtension]::new($true, $true, 0, $true))
    $rootRequest.CertificateExtensions.Add([Security.Cryptography.X509Certificates.X509KeyUsageExtension]::new([Security.Cryptography.X509Certificates.X509KeyUsageFlags]::KeyCertSign, $true))
    $rootIdentifier = [Security.Cryptography.X509Certificates.X509SubjectKeyIdentifierExtension]::new($rootRequest.PublicKey, $false)
    $rootRequest.CertificateExtensions.Add($rootIdentifier)
    $rootRequest.CertificateExtensions.Add([Security.Cryptography.X509Certificates.X509AuthorityKeyIdentifierExtension]::CreateFromSubjectKeyIdentifier($rootIdentifier))
    $start = [DateTimeOffset]::UtcNow.AddMinutes(-5)
    $rootCertificate = $rootRequest.CreateSelfSigned($start, $start.AddYears(1))

    $request = [Security.Cryptography.X509Certificates.CertificateRequest]::new("CN=$LanIP", $serverKey, $hash, $padding)
    $request.CertificateExtensions.Add([Security.Cryptography.X509Certificates.X509BasicConstraintsExtension]::new($false, $false, 0, $true))
    $request.CertificateExtensions.Add([Security.Cryptography.X509Certificates.X509KeyUsageExtension]::new([Security.Cryptography.X509Certificates.X509KeyUsageFlags]::DigitalSignature -bor [Security.Cryptography.X509Certificates.X509KeyUsageFlags]::KeyEncipherment, $true))
    $usage = [Security.Cryptography.OidCollection]::new()
    $usage.Add([Security.Cryptography.Oid]::new('1.3.6.1.5.5.7.3.1')) | Out-Null
    $request.CertificateExtensions.Add([Security.Cryptography.X509Certificates.X509EnhancedKeyUsageExtension]::new($usage, $false))
    $request.CertificateExtensions.Add([Security.Cryptography.X509Certificates.X509SubjectKeyIdentifierExtension]::new($request.PublicKey, $false))
    $request.CertificateExtensions.Add([Security.Cryptography.X509Certificates.X509AuthorityKeyIdentifierExtension]::CreateFromCertificate($rootCertificate, $true, $false))
    $names = [Security.Cryptography.X509Certificates.SubjectAlternativeNameBuilder]::new()
    $names.AddIpAddress($address)
    $names.AddIpAddress([Net.IPAddress]::Parse('127.0.0.1'))
    $names.AddDnsName('localhost')
    $request.CertificateExtensions.Add($names.Build())
    $serial = [Security.Cryptography.RandomNumberGenerator]::GetBytes(16)
    $serverCertificate = $request.Create($rootCertificate, $start, $start.AddDays(30), $serial)
    [IO.File]::WriteAllText((Join-Path $directory 'server.pem'), $serverCertificate.ExportCertificatePem(), [Text.Encoding]::ASCII)
    [IO.File]::WriteAllText((Join-Path $directory 'server-key.pem'), $serverKey.ExportPkcs8PrivateKeyPem(), [Text.Encoding]::ASCII)
    [IO.File]::WriteAllBytes((Join-Path $directory 'oraya-local-ca.crt'), $rootCertificate.Export([Security.Cryptography.X509Certificates.X509ContentType]::Cert))
    Write-Output "Created HTTPS certificate for $LanIP, 127.0.0.1, and localhost. Valid for 30 days."
    Write-Output "Public CA to transfer to phone: $(Join-Path $directory 'oraya-local-ca.crt')"
    Write-Output "CA SHA-256: $([Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($rootCertificate.RawData)))"
    Write-Output 'No trust stores or firewall settings were changed. The CA private key is not saved.'
} finally {
    $rootKey.Dispose()
    $serverKey.Dispose()
    if ($rootCertificate) { $rootCertificate.Dispose() }
    if ($serverCertificate) { $serverCertificate.Dispose() }
}
