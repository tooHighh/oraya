# Samsung Galaxy A35 wake-word reliability trial

## Current report and limits

The user reports that “Hey Oraya” activated **1 out of 10 attempts** on a Samsung Galaxy A35, while push-to-talk recognized “Help” in 8 out of 10 attempts. This is an owner-reported observation, not a controlled test: distance, room noise, app state, build version, latency, and logs were not recorded. Treat it as a strong failure signal, not a measured baseline suitable for comparing tuning.

The bundled offline detector is sherpa-onnx 1.13.5 with the 3.3M English Zipformer/GigaSpeech model. Its keyword is BPE text `▁HE Y ▁OR A Y A` with per-keyword threshold `0.10`; the global acoustic threshold is `0.25`. This is a spelling/token sequence, not a user-accent-trained pronunciation model. Do not lower either threshold until the controlled recall and false-activation trials below are recorded. The model accepts 16 kHz mono PCM. The current Android pipeline requests 16 kHz mono PCM16, reads blocking 100 ms blocks, converts signed PCM16 to float by dividing by 32768, and passes those samples to sherpa at 16 kHz. Android's configured sample rate is now also reported in debug diagnostics.

Code review found the requested audio format and float scaling match sherpa's expected 16 kHz KWS input, and the stream now resets on detection as required by the sherpa API. No explicit resampling or channel conversion is done because AudioRecord is configured for mono at the model's 16 kHz rate. No source-side queue can drop frames; if inference takes longer than a block, read-start gaps and slow inference are now counted, but this does not prove the Android audio HAL never overruns. The `VOICE_RECOGNITION` audio source is selected, and the application does not configure AGC/noise-suppression effects itself.

One confirmed acoustic conflict was fixed: while wake listening was active, the English and French live status text itself spoke the phrase “Hey Oraya.” The live status now describes the listening state without saying the trigger phrase. sherpa's documented English GigaSpeech KWS model remains the installed model. Upstream also lists a newer Chinese-English KWS model, but its availability does not establish improved recognition for this speaker; it has not been integrated or evaluated on the A35. Thresholds were not changed because there is no measured false-activation set.

There is no Samsung Galaxy A35 attached to the development computer at the time this procedure was prepared. No physical microphone trial or 90% result is claimed.

## Before testing

1. Use a debug APK that includes the latest native diagnostics. This task did not rebuild or install an APK. Build/install only after the source changes have been reviewed.
2. On the A35, allow Oraya microphone permission. Keep the phone unlocked and Oraya visible in the foreground; background and locked-screen wake listening are unsupported.
3. Select English and explicitly enable hands-free wake listening. Confirm the UI says it is wake-listening before each attempt. Do not count command-listening, processing, speaking, starting, stopped, or error states.
4. Connect the phone by USB and verify ADB shows `device`:

   ```powershell
   $adb = Join-Path $env:LOCALAPPDATA 'Android\Sdk\platform-tools\adb.exe'
   & $adb devices -l
   ```

5. In a second PowerShell window, collect only Oraya wake diagnostics (no raw audio or transcript is emitted by this module):

   ```powershell
   $adb = Join-Path $env:LOCALAPPDATA 'Android\Sdk\platform-tools\adb.exe'
   & $adb logcat -c
   & $adb logcat -s OrayaWakeWord:I OrayaWakeWord:W OrayaWakeWord:E
   ```

   Debug diagnostics include active/start/stop/error events; requested and configured sample rate; channel count; PCM format; minimum and requested buffer sizes; read counts; partial/zero reads; aggregate RMS and peak; near-clipped sample count; maximum interval between read starts; maximum inference time; detections and elapsed time. They do not include sample values, a waveform, speech transcription, or saved audio. `AudioRecord` does not provide a reliable general dropped-frame counter through this pipeline, so gap and processing-time metrics are indicators rather than proof that no samples were dropped.

## Controlled recall trial: at least 20 utterances

Keep the phone in the same position and do not change model/threshold/settings during one set. For each attempt, wait until Oraya explicitly returns to wake-listening. Say “Hey Oraya” once in your natural voice. Do not repeat it if it misses. Mark detection only when the wake tone and command-listening state occur within 3 seconds.

| Set | Attempts | Distance | Speaking style |
| --- | ---: | --- | --- |
| A | 10 | 0.5–1 m | Normal, comfortable voice |
| B | 5 | 1 m | Slightly slower, still natural |
| C | 5 | 1.5–2 m | Normal voice |

Record every attempt, including misses. Recall is successful first attempts divided by valid attempts. Also record time to confirmation and whether microphone or processing diagnostics show errors, partial reads, low levels, clipping, large read gaps, or slow inference. Do not count attempts made while the user was speaking over Oraya, during its response, or before wake-listening was visibly restored.

Repeat the same 20-attempt procedure after any threshold, keyword, microphone source, or model change. Compare both recall and false activations; a recall improvement with frequent false triggers is not a fix.

## False-activation trial

Do not say “Hey Oraya.” Keep Oraya in wake-listening for:

1. 10 minutes of ordinary conversation that does not contain the wake phrase.
2. 10 minutes of typical household background noise with no deliberate speech.

Record each unexpected tone/activation and its timestamp. Do not record the room. Report false activations per hour separately for speech and background noise. Stop if false triggers make the app disruptive. A 20-minute sample is an initial screen, not proof of long-term reliability.

## Result record

Device/build: Samsung Galaxy A35 / ____________________  Date: ____________________

Room/noise and phone placement: __________________________________________________

Voice/accent and distance: _______________________________________________________

First-attempt detections: ____ / ____ = ____%  Typical confirmation delay: __________

Unrelated speech: ____ min; false activations: ____ (____ per hour)

Background noise: ____ min; false activations: ____ (____ per hour)

Diagnostic findings (sample rate, RMS/peak, partial reads, read gaps, inference time, errors):

______________________________________________________________________________

Changes between trial sets: ____________________________________________________

This procedure does not validate obstacle avoidance or safety-critical use. The current 1/10 user report must not be presented as 10% measured recall until the conditions are confirmed.

## Final verification APK pointer (30 November 2026)

Final A35 release candidate: `android/app/build/outputs/apk/release/app-release.apk`, version 1.0.1 (versionCode 2), arm64-v8a. SHA-256 `E8369C941AA11815A034B88B00C35AAA3AA0E94F6F9DD6E612F9CC7CC2885DDE`. Automated tests: 80/80; TypeScript and lint pass; release build succeeds. The APK uses the repository debug key. Its certificate matches the previous project APK, but the installed A35 signature was not checked (phone not connected). Use `A35_FINAL_TEST_CHECKLIST.md` for Quick Share/Drive installation and physical tests. No A35 wake or full-cycle result has been measured; targets remain pending.
