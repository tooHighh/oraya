$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$vendor = Join-Path $root 'android/whisper/vendor'
$assets = Join-Path $root 'android/app/src/main/assets/oraya-whisper'
New-Item -ItemType Directory -Path $vendor, $assets -Force | Out-Null

function Get-VerifiedFile($Url, $Destination, $SHA256) {
    if ((Test-Path -LiteralPath $Destination) -and (Get-FileHash -LiteralPath $Destination).Hash -eq $SHA256) { return }
    $partial = "$Destination.part"
    curl.exe --fail --location --retry 2 --silent --show-error $Url -o $partial
    if ($LASTEXITCODE -ne 0) { throw "Download failed for $Destination" }
    if ((Get-FileHash -LiteralPath $partial).Hash -ne $SHA256) { throw "Checksum mismatch for $Destination" }
    Move-Item -LiteralPath $partial -Destination $Destination -Force
}

$archive = Join-Path $vendor 'whisper-v1.8.2.tar.gz'
Get-VerifiedFile 'https://codeload.github.com/ggml-org/whisper.cpp/tar.gz/refs/tags/v1.8.2' $archive 'BCEE25589BB8052D9E155369F6759A05729A2022D2A8085C1AA4345108523077'
$source = Join-Path $vendor 'whisper.cpp-1.8.2'
if (!(Test-Path -LiteralPath (Join-Path $source 'include/whisper.h'))) {
    tar.exe -xf $archive -C $vendor
    if ($LASTEXITCODE -ne 0) { throw 'Unable to extract whisper.cpp.' }
}
Copy-Item -LiteralPath (Join-Path $source 'LICENSE') -Destination (Join-Path $assets 'whisper.cpp-LICENSE.txt') -Force

$models = @{
    tiny = '818710568DA3CA15689E31A743197B520007872FF9576237BDA97BD1B469C3D7'
    base = '422F1AE452ADE6F30A004D7E5C6A43195E4433BC370BF23FAC9CC591F01A8898'
}
foreach ($size in $models.Keys) {
    $name = "ggml-$size-q5_1.bin"
    Get-VerifiedFile "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/$name" (Join-Path $assets $name) $models[$size]
}
Write-Output 'Whisper v1.8.2 and both multilingual Q5_1 models are ready.'
