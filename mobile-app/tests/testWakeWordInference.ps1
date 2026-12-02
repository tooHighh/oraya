$ErrorActionPreference = 'Stop'

$tempDir = Join-Path $env:TEMP ("oraya-wake-test-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $tempDir | Out-Null
try {
    py -3.14 -c "import numpy, sherpa_onnx; print('sherpa-onnx', sherpa_onnx.__version__)"
    if ($LASTEXITCODE -ne 0) {
        throw 'Install test dependencies with: py -3.14 -m pip install sherpa-onnx==2.0.3 numpy'
    }

    Add-Type -AssemblyName System.Speech
    $phrases = @(
        @{ key = 'ORAYA_WAKE_TEST_DAVID'; voice = 'Microsoft David Desktop'; text = 'Hey Oraya'; file = 'wake-david.wav' },
        @{ key = 'ORAYA_WAKE_TEST_ZIRA'; voice = 'Microsoft Zira Desktop'; text = 'Hey Oraya'; file = 'wake-zira.wav' },
        @{ key = 'ORAYA_WAKE_TEST_QUESTION'; voice = 'Microsoft Zira Desktop'; text = 'What is in front of me'; file = 'question.wav' },
        @{ key = 'ORAYA_WAKE_TEST_HELP'; voice = 'Microsoft David Desktop'; text = 'Help'; file = 'help.wav' }
    )

    foreach ($sample in $phrases) {
        $path = Join-Path $tempDir $sample.file
        $synth = [System.Speech.Synthesis.SpeechSynthesizer]::new()
        try {
            $synth.SelectVoice($sample.voice)
            $synth.Rate = -1
            $synth.SetOutputToWaveFile($path)
            $synth.Speak($sample.text)
        } finally {
            $synth.Dispose()
        }
        [Environment]::SetEnvironmentVariable($sample.key, $path, 'Process')
    }

    py -3.14 tests\wakeModelInference.py
    if ($LASTEXITCODE -ne 0) { throw 'Real wake model inference test failed.' }
} finally {
    Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue
}
