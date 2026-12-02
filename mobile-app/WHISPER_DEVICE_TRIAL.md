# Whisper trial on Galaxy A35

The Android release bundles multilingual Whisper Tiny and Base Q5_1. Voice diagnostics lets you select either model. Model files download at build time and are included in the APK. Install over the existing Oraya test build using My Files. Start with Tiny and keep Oraya in the foreground.

Wake and command capture use the same automatic end-of-speech pause. In **Settings → Voice diagnostics**, the default is 1.32 seconds. Try 1.5 seconds if you naturally pause longer. The microphone closes before standalone command transcription. Inline questions are decoded with the wake phrase from one completed segment. **Push to talk** is available as a fallback and also ends automatically. The header controls microphone privacy. **Stop speaking** appears on confirmed app speech playback and interrupts playback only.

To diagnose a failed attempt, look for **speech-start**, **speech-end**, **whisper-inference-start**, **wake-decoded** or **command-decoded**, then **command-understood** or **command-rejected**. A capture with an empty result shows `whisper_no_transcript`. The separate transcript checkbox can expose nearby speech from wake candidates, so leave it off outside a short test. Audio and temporary diagnostic text are not written to disk.

## Reproduce the desktop benchmark

From mobile-app, run `powershell -File scripts/prepare-whisper.ps1` and then `powershell -File tests/benchmarkWhisper.ps1`. The benchmark uses Windows SAPI voices, the same C++ decoding parameters as Android, four threads, and one reused model context per run. It prints model load and per-clip decode times. It bypasses the live Android microphone and measures decoder time only.

The benchmark also passes an English wake-plus-question clip with an 800 ms pause through the production VAD before decoding, and checks that both models return no transcript on a silent control. Pass `-FrenchPcm` with a mono 16 kHz PCM16 French test clip to exercise that language through the same VAD and decoder.

An Intel Core i7-11800H run accepted one of two standalone wakes for each model, accepted both inline questions, and rejected the two unrelated clips and silence. Standalone wake decoding took 115–116 ms for Tiny and 235–270 ms for Base. Over a separate run of all nine clips, Tiny used 1.48 CPU seconds and about 96 MiB of peak working set. Base used 2.80 CPU seconds and about 163 MiB. These figures are desktop measurements. A35 audio, accent coverage, recognition accuracy, latency, battery, and thermals still need measurement.

## Measure on the phone

For a release smoke test, open Oraya on the Read tab and grant microphone access if prompted. Wait for “Waiting for Hey Oraya.” Say “Hey Oraya, what can you see?” without touching the screen. Check that the full question is transcribed, answered aloud, and followed by “Waiting for Hey Oraya.” Repeat ten times and record the first stage that fails using Voice diagnostics. Include one wake followed by a question after the vibration, one natural pause in a sentence, a French question, a foreground return, and a privacy pause. While paused, confirm that talking does not resume recording. Test push-to-talk in Settings. It should finish automatically.

1. Open Settings → Voice diagnostics and enable it. Turn on temporary transcript text only if you want to score exact words.
2. For each model, run 20 first-attempt “Hey Oraya” trials and 10 wake-plus-question trials in one breath. Use the same voice, position, and room noise for both models. Review wake events and false activations during at least 10 minutes of unrelated conversation or TV.
3. Read the same 20 English and French multiword prompts for each model. Include a short natural pause, quiet speech, and the user's usual pronunciation. Count complete transcripts and record word errors separately from parser rejections. Use Read for commands that need the camera, then return to diagnostics.
4. Record median and slowest wake and command times. Use the wake-accepted and command-decoded timings together with the observed cue and transcription time. Timing includes a VAD estimate of the last speech frame and should be checked with an external timer.
5. Compare CPU and memory using Android Studio's profiler on a USB-connected device if available. For battery and heat, compare 30 minutes of wake monitoring, including typical background speech, for each model at the same screen brightness and charge. Record battery percentage change and any thermal throttling.
6. After a spoken answer, verify return to waiting. Test foreground return, denied permission, privacy pause, no follow-up after wake, and push-to-talk with wake paused.

If Whisper wake latency or power is unacceptable, compare a calibrated local keyword detector for wake with Whisper for command transcription. The keyword detector must pass the accent and false-activation trial before selecting that hybrid.
