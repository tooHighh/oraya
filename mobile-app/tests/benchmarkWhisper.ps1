param([string] $FrenchPcm)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$build = Join-Path $root 'android/whisper/vendor/host-build'
cmake -S (Join-Path $root 'android/whisper') -B $build -G Ninja -DCMAKE_BUILD_TYPE=Release '-DGGML_WIN_VER=0x0601'
if ($LASTEXITCODE -ne 0) { throw 'Whisper benchmark configuration failed.' }
cmake --build $build --target oraya-whisper-bench --parallel 6
if ($LASTEXITCODE -ne 0) { throw 'Whisper benchmark build failed.' }

Add-Type -AssemblyName System.Speech
$format = [System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(
    16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono
)
$fixtures = Join-Path $build 'synthetic-fixtures'
New-Item -ItemType Directory -Path $fixtures -Force | Out-Null
$clips = @(
    @('wake-david', 'David', 'Hey Oraya'),
    @('wake-zira', 'Zira', 'Hey Oraya'),
    @('inline-david', 'David', 'Hey Oraya, what can you see in front of me?'),
    @('inline-zira', 'Zira', 'Hey Oraya, what can you see in front of me?'),
    @('inline-tail', 'David', 'Describe what is in front of me.'),
    @('command-david', 'David', 'Could you please read the words on this page?'),
    @('command-zira', 'Zira', 'What did you see earlier?'),
    @('negative-david', 'David', 'Hey, are you ready for dinner?'),
    @('negative-zira', 'Zira', 'I asked Oraya to read the page.')
)
$argsForClips = @()
foreach ($clip in $clips) {
    $wav = Join-Path $fixtures ($clip[0] + '.wav')
    $raw = Join-Path $fixtures ($clip[0] + '.pcm')
    $speaker = [System.Speech.Synthesis.SpeechSynthesizer]::new()
    try {
        $speaker.SelectVoice("Microsoft " + $clip[1] + " Desktop")
        $speaker.SetOutputToWaveFile($wav, $format)
        $speaker.Speak($clip[2])
    } finally { $speaker.Dispose() }
    py -3.14 -c "import sys,wave; w=wave.open(sys.argv[1]); data=w.readframes(w.getnframes()); open(sys.argv[2],'wb').write(bytes(6400)+data+bytes(5760))" $wav $raw
    if ($LASTEXITCODE -ne 0) { throw 'Synthetic PCM preparation failed.' }
    if ($clip[0] -ne 'inline-tail') { $argsForClips += @('en', $raw) }
}
$classes = Join-Path $build 'vad-classes'
New-Item -ItemType Directory -Path $classes -Force | Out-Null
$voiceSources = Join-Path $root 'android/app/src/main/java/com/oraya/mobile'
javac -encoding UTF-8 -d $classes (Join-Path $voiceSources 'VoiceEndpoint.java') (Join-Path $voiceSources 'WakePhrase.java') (Join-Path $PSScriptRoot 'WhisperPipelineProbe.java')
if ($LASTEXITCODE -ne 0) { throw 'VAD probe build failed.' }

$pausedSpeech = Join-Path $fixtures 'inline-with-pause.pcm'
$capturedPause = Join-Path $fixtures 'vad-inline-with-pause.pcm'
$joinSpeech = @'
import sys
import numpy as np
pieces = []
for filename in sys.argv[1:3]:
    samples = np.fromfile(filename, dtype='<i2')
    voiced = np.flatnonzero(np.abs(samples.astype(np.int32)) > 100)
    pieces.append(samples[max(0, voiced[0] - 640):voiced[-1] + 641])
np.concatenate((np.zeros(3200, dtype='<i2'), pieces[0], np.zeros(12800, dtype='<i2'), pieces[1])).tofile(sys.argv[3])
'@
$joinSpeech | py -3.14 - (Join-Path $fixtures 'wake-david.pcm') (Join-Path $fixtures 'inline-tail.pcm') $pausedSpeech
if ($LASTEXITCODE -ne 0) { throw 'Synthetic paused question preparation failed.' }
java -cp $classes com.oraya.mobile.WhisperPipelineProbe $pausedSpeech $capturedPause 1320
if ($LASTEXITCODE -ne 0) { throw 'VAD split the paused inline question.' }
$argsForClips += @('en', $capturedPause)
if ($FrenchPcm) {
    $capturedFrench = Join-Path $fixtures 'vad-french.pcm'
    java -cp $classes com.oraya.mobile.WhisperPipelineProbe (Resolve-Path -LiteralPath $FrenchPcm).Path $capturedFrench 1320
    if ($LASTEXITCODE -ne 0) { throw 'VAD did not isolate the French speech.' }
    $argsForClips += @('fr', $capturedFrench)
}
$silence = Join-Path $fixtures 'silence.pcm'
[IO.File]::WriteAllBytes($silence, [byte[]]::new(32000))
$argsForClips += @('en', $silence)
foreach ($size in @('tiny', 'base')) {
    Write-Output "MODEL $size Q5_1"
    $model = Join-Path $root "android/app/src/main/assets/oraya-whisper/ggml-$size-q5_1.bin"
    $result = & (Join-Path $build 'oraya-whisper-bench.exe') $model @argsForClips
    if ($LASTEXITCODE -ne 0) { throw "Whisper $size benchmark failed." }
    $result | Write-Output
    $silentResult = @($result | Where-Object { $_ -match '\tsilence\.pcm\t' })
    if ($silentResult.Count -ne 1 -or (($silentResult[0] -split "`t", 3)[2].Trim()).Length -ne 0) {
        throw "Whisper $size produced a transcript on silence."
    }
}
