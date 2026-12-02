"""Real CPU inference over local Windows SAPI speech samples. No microphone/network input."""
import os
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from sherpa_onnx import KeywordSpotter

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "android" / "app" / "src" / "main" / "assets" / "oraya-kws-en"
GAIN_SOURCE = ROOT / "android" / "app" / "src" / "main" / "java" / "com" / "oraya" / "mobile" / "WakeInputGain.java"
SAMPLE_RATE = 16000
WAKE_CLIPS = ("ORAYA_WAKE_TEST_DAVID", "ORAYA_WAKE_TEST_ZIRA")
NEGATIVE_CLIPS = ("ORAYA_WAKE_TEST_QUESTION", "ORAYA_WAKE_TEST_HELP")

kws = KeywordSpotter(
    tokens=str(MODEL / "tokens.txt"),
    encoder=str(MODEL / "encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx"),
    decoder=str(MODEL / "decoder-epoch-12-avg-2-chunk-16-left-64.onnx"),
    joiner=str(MODEL / "joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx"),
    keywords_file=str(MODEL / "keywords.txt"),
    num_threads=1,
    keywords_score=1.5,
    provider="cpu",
)


def load_pcm(path: str) -> tuple[int, np.ndarray]:
    with wave.open(path, "rb") as audio:
        rate = audio.getframerate()
        pcm = np.frombuffer(audio.readframes(audio.getnframes()), dtype="<i2")
    return rate, pcm


def gains_for(classes: str, levels: list[tuple[float, int]]) -> list[float]:
    process = subprocess.run(
        ["java", "-cp", classes, "com.oraya.mobile.WakeInputGainProbe"],
        input="".join(f"{rms} {peak}\n" for rms, peak in levels),
        text=True, capture_output=True, check=True,
    )
    gains = [float(value) for value in process.stdout.split()]
    assert len(gains) == len(levels)
    return gains


def amplify(rate: int, pcm: np.ndarray, classes: str) -> np.ndarray:
    chunk = rate // 10
    blocks = [pcm[i:i + chunk].astype(np.float32) for i in range(0, len(pcm), chunk)]
    levels = [(float(np.sqrt(np.mean(block * block))), int(np.max(np.abs(block)))) for block in blocks]
    gains = gains_for(classes, levels)
    return np.concatenate([block * (gain / 32768.0) for block, gain in zip(blocks, gains, strict=True)])


def detect(rate: int, samples: np.ndarray) -> list[str]:
    stream = kws.create_stream()
    stream.accept_waveform(rate, samples)
    stream.accept_waveform(rate, np.zeros(int(0.66 * rate), dtype=np.float32))
    stream.input_finished()
    results = []
    while kws.is_ready(stream):
        kws.decode_stream(stream)
        result = kws.get_result(stream)
        if result:
            results.append(result)
            kws.reset_stream(stream)
    return results


with tempfile.TemporaryDirectory(prefix="oraya-wake-gain-") as classes:
    subprocess.run(
        ["javac", "-d", classes, str(GAIN_SOURCE), str(Path(__file__).with_name("WakeInputGainProbe.java"))],
        check=True,
    )
    assert gains_for(classes, [(0, 0), (2, 8), (10, 40), (1200, 4000), (10, 40)]) == [1, 1, 5, 1, 1]
    gains = gains_for(classes, [(20, 300), (20, 20), (20, 20)])
    assert 1 < gains[0] < gains[1] < gains[2] < 5

    failures = []
    for decibels in (0, -12, -24, -36, -42, -48):
        for key in WAKE_CLIPS + NEGATIVE_CLIPS:
            rate, pcm = load_pcm(os.environ[key])
            quiet_pcm = np.rint(pcm * 10 ** (decibels / 20)).astype(np.int16)
            raw = "HEY_ORAYA" in detect(rate, quiet_pcm.astype(np.float32) / 32768.0)
            boosted = "HEY_ORAYA" in detect(rate, amplify(rate, quiet_pcm, classes))
            print(f"{key} {decibels:+} dB: raw={raw}, boosted={boosted}")
            if key in NEGATIVE_CLIPS and boosted:
                failures.append(f"False activation on {key} at {decibels} dB")
            elif key in WAKE_CLIPS and (raw or decibels in (0, -36)) and not boosted:
                failures.append(f"The wake model missed {key} at {decibels} dB")

    for pcm in (np.zeros(SAMPLE_RATE, dtype=np.int16), np.random.default_rng(321).integers(-35, 36, SAMPLE_RATE, dtype=np.int16)):
        assert "HEY_ORAYA" not in detect(SAMPLE_RATE, amplify(SAMPLE_RATE, pcm, classes))
    assert not failures, "; ".join(failures)

print("PASS: gain bounds and wake inference on normal and quiet synthetic speech, silence, and noise")
