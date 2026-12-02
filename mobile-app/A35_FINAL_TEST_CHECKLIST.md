# Oraya — final Galaxy A35 test checklist

This is a blank physical-device protocol. Record the results on the Samsung Galaxy A35; do not fill in expected targets as if they were test results. Keep the phone stationary in a safe room during camera tests. Oraya is not a validated navigation or obstacle-avoidance system.

## Build and installation under test

- Package: `com.oraya.mobile`
- Version: `1.0.1` (`versionCode` 2)
- ABI: `arm64-v8a` (Galaxy A35)
- APK: `mobile-app/android/app/build/outputs/apk/release/app-release.apk`
- Signing: locally debug-signed; certificate SHA-256 is recorded in the final verification report. It can update a prior Oraya APK signed by this same key. The currently installed phone certificate could not be checked because no A35 was connected.

### Transfer without USB or ADB

**Quick Share:** On Windows, select the APK in File Explorer and choose Share → Quick Share. Make the A35 discoverable in Quick Share, select it on the PC, and accept the transfer on the phone. Open the received APK from the notification or My Files → Downloads.

**Google Drive:** Upload the APK to Drive from the PC. On the A35, open Drive with the same account, download the APK, then open it in My Files → Downloads.

If Android blocks the install, open Settings and search for **Install unknown apps**. Allow the source used for the transfer (Quick Share, My Files, Drive, or Chrome), then open the APK again. Samsung menu paths are usually Settings → Security and privacy → More security settings → Install unknown apps. Turn that source permission back off after installation if you prefer. Samsung's current guidance is [here](https://www.samsung.com/ae/support/mobile-devices/how-to-enable-permission-to-install-apps-from-unknown-source-on-my-samsung-phone/).

If Android offers **Update**, use it. The version code is now higher than the previous local 1.0.0 release. Do not uninstall the existing app just to bypass a signature warning; a different signing key means Android cannot perform an in-place update. Stop and check which build/key is installed first.

## Before recording results

1. Write down the A35 Android/One UI version, Oraya version, date, room, phone placement, approximate distance, and background noise.
2. Open Oraya and grant microphone permission. Keep Oraya visible, unlocked, and in the foreground. Background/locked-screen wake listening is unsupported.
3. In Settings, confirm automatic foreground hands-free listening is active. For the normal trials, leave Oraya untouched between commands; the accessible push-to-talk button and Pause/Resume control are fallbacks.
4. Use the optional Settings → Voice diagnostics panel for state, wake events and errors. For Test B only, explicitly enable **Show transcript text during this test**. The transcript view is temporary; disable diagnostics afterward to clear it. Never record room audio.
5. Keep model thresholds/settings constant throughout a trial set. Count success only when Oraya returns to wake monitoring between attempts.

## Test A — 20 first-attempt wake phrases

Say “Hey Oraya” once per row in a natural voice. Wait for the tone and spoken ready prompt; do not repeat a missed phrase. Count a success when the first utterance triggers within 3 seconds while the app was in `WAITING_FOR_WAKE_WORD`.

| Attempt | Distance/style | Detected first try? | Delay / notes |
|---:|---|---|---|
| 1 | 0.5–1 m, natural | ☐ | |
| 2 | 0.5–1 m, natural | ☐ | |
| 3 | 0.5–1 m, natural | ☐ | |
| 4 | 0.5–1 m, natural | ☐ | |
| 5 | 0.5–1 m, natural | ☐ | |
| 6 | 0.5–1 m, natural | ☐ | |
| 7 | 0.5–1 m, natural | ☐ | |
| 8 | 0.5–1 m, natural | ☐ | |
| 9 | 0.5–1 m, natural | ☐ | |
| 10 | 0.5–1 m, natural | ☐ | |
| 11 | 1 m, slightly slower | ☐ | |
| 12 | 1 m, slightly slower | ☐ | |
| 13 | 1 m, slightly slower | ☐ | |
| 14 | 1 m, slightly slower | ☐ | |
| 15 | 1 m, slightly slower | ☐ | |
| 16 | 1.5–2 m, natural | ☐ | |
| 17 | 1.5–2 m, natural | ☐ | |
| 18 | 1.5–2 m, natural | ☐ | |
| 19 | 1.5–2 m, natural | ☐ | |
| 20 | 1.5–2 m, natural | ☐ | |

Recall = first-try detections / valid attempts: ____ / 20 = ____%. Target: at least 18/20. Record tone-to-prompt delay and any detector errors. Do not count attempts during Oraya speech or before wake monitoring resumes.

## Test B — 20 multiword English questions (include pauses)

Enable temporary transcript display. After each wake prompt, speak one complete request. For the five marked “pause,” pause for about one second mid-sentence, then continue. Check the **final** transcript, not an interim partial. Mark correct only if the final transcript retains the complete intended request and Oraya routes/answers it. Visual/Gemini answer checks require the backend, internet, configured Gemini, and consent; record recognition separately if those services are unavailable.

| # | Say this | Pause? | Full final transcript and route correct? |
|---:|---|---|---|
| 1 | What is in front of me? | No | ☐ |
| 2 | Describe my surroundings. | No | ☐ |
| 3 | Read this text. | No | ☐ |
| 4 | What objects can you see on the table? | Yes | ☐ |
| 5 | Is there a chair to my left? | No | ☐ |
| 6 | Please tell me what is written on this sign. | Yes | ☐ |
| 7 | What color is the bag in this picture? | No | ☐ |
| 8 | Can you describe the room around me? | No | ☐ |
| 9 | Read the largest text you can see. | Yes | ☐ |
| 10 | What is the person holding? | No | ☐ |
| 11 | Is there a door visible in the image? | No | ☐ |
| 12 | Tell me what is on the desk. | Yes | ☐ |
| 13 | What does the label say? | No | ☐ |
| 14 | Describe the objects near the center. | No | ☐ |
| 15 | Please repeat the last answer. | No | ☐ |
| 16 | Switch to French. | No | ☐ |
| 17 | Décris ce qui m’entoure. | No | ☐ |
| 18 | Qu’est-ce qui est écrit sur ce document ? | Yes | ☐ |
| 19 | Passe en anglais. | No | ☐ |
| 20 | What did I ask you to read? | No | ☐ |

Correct complete requests: ____ / 20 = ____%. For the English-only target, also report rows 1–15 and 20 separately: ____ / 16 = ____%. Target: at least 90% for clearly spoken requests. Record provider/network errors separately from transcript or routing errors. Disable transcript diagnostics after the trial; this clears the displayed transcript text.

## Test C — 10 consecutive wake → question → answer → wake cycles

Use “Help” as the question so this cycle tests the offline voice loop without relying on Gemini or the backend. Do not touch the phone between cycles. Each pass requires: wake tone, ready prompt, spoken Help response, and return to wake listening before the next phrase.

| Cycle | Wake detected | Full Help response spoken | Wake mode returned without tap |
|---:|---|---|---|
| 1 | ☐ | ☐ | ☐ |
| 2 | ☐ | ☐ | ☐ |
| 3 | ☐ | ☐ | ☐ |
| 4 | ☐ | ☐ | ☐ |
| 5 | ☐ | ☐ | ☐ |
| 6 | ☐ | ☐ | ☐ |
| 7 | ☐ | ☐ | ☐ |
| 8 | ☐ | ☐ | ☐ |
| 9 | ☐ | ☐ | ☐ |
| 10 | ☐ | ☐ | ☐ |

Full cycles passed: ____ / 10. Any touch, duplicated response, missed rearm or overlapping speech makes that cycle a failure; note it.

## Test D — false activations

Do not say the wake phrase. Keep Oraya visibly foregrounded and wake-ready. Run separate 10-minute samples for ordinary conversation and typical background noise. Do not record either sample. Note every tone/prompt or transition into command listening.

- Unrelated conversation: ____ minutes; false activations: ____; rate: ____ per hour.
- Ordinary background noise: ____ minutes; false activations: ____; rate: ____ per hour.
- Room, source of noise, phone distance: ________________________________________.

A short sample cannot establish long-term reliability. The target is low false activation; no measured result exists until this section is completed.

## Test E — foreground, navigation, recovery and privacy

- ☐ Force-close and reopen Oraya with microphone permission already allowed; wake monitoring starts automatically.
- ☐ First-run permission prompt is clear; deny it, confirm listening stays off and feedback explains recovery; grant permission in Settings, return and explicitly resume.
- ☐ Navigate Home → Memories → Settings → Home; wake monitoring remains active without a new tap.
- ☐ Interrupt the spoken ready prompt with Stop; command recognition does not start afterward.
- ☐ Let a command time out; hear a clear repeat request and confirm wake monitoring resumes.
- ☐ Cause a recoverable recognition/service error; hear recovery guidance and confirm automatic wake return when permission/app state allow it.
- ☐ Pause the microphone using the accessible control; confirm no wake tones during a 2-minute check. Resume it; confirm listening status returns.
- ☐ Open Android Settings and revoke Oraya microphone permission; return and confirm no silent microphone reactivation. Restore permission and resume intentionally.
- ☐ With diagnostics enabled, verify state, input level, language, wake events and recognition errors. Transcript contents remain hidden until the separate explicit toggle; turn diagnostics off and confirm entries clear.
- ☐ Enable Environmental Awareness while stationary; verify offline object detections and spoken labels/positions do not overlap voice responses. It must never say a route is safe or clear.
- ☐ Read a printed page aloud with on-device OCR.
- ☐ If backend services are configured: test a current-image Gemini question, memory save/retrieve with MySQL, and optional viewer connect/disconnect. Record unavailable dependencies instead of counting them as passed.
- ☐ Repeat selected interactions in French and confirm French recognition and French TTS; switch back and verify English.

## Results and unresolved items

Date / Android and One UI version: ______________________________________________
Build version / APK SHA-256: ___________________________________________________
A: ____ / 20; B English: ____ / 16; C: ____ / 10
D conversation: ____ false activations; D noise: ____ false activations
E failures / notes: ____________________________________________________________

Do not claim the 90% targets, low false activation, TalkBack success, or end-to-end independent use until recorded physical results support those claims. This protocol does not validate safe navigation or obstacle avoidance.
