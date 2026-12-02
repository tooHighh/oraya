# Oraya

Oraya is an assistive reading and visual question app for blind and low-vision users. The Expo mobile app captures text with the phone camera, recognizes it on-device, and reads it aloud. The interface supports English and French and is designed for TalkBack and VoiceOver.

## What you can do

- **Read text on the phone.** Capture a still image, run optical character recognition (OCR), and hear the result without connecting to a server.
- **Use voice commands.** Enable push-to-talk on Android or iOS. Android also supports foreground wake-word detection for “Hey Oraya.”
- **Ask about a scene or retrieve a saved observation.** Pair the app with the optional Python backend for Gemini visual questions and MySQL-backed memory. External AI and memory each require separate consent.
- **Share video for a demo.** The browser client includes an optional laptop dashboard. Video sharing starts when the phone user explicitly enables it.

## Run the Android app on Windows

Install Node.js 22.13 or newer, JDK 21, and the Android SDK. With the JDK and SDK configured, run these commands from the repository root in PowerShell.

```powershell
cd mobile-app
npm ci
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/prepare-whisper.ps1

if (!(Test-Path android/app/debug.keystore)) {
    & "$env:JAVA_HOME/bin/keytool.exe" -genkeypair -keystore android/app/debug.keystore -storepass android -alias androiddebugkey -keypass android -dname "CN=Android Debug,O=Android,C=US" -keyalg RSA -keysize 2048 -validity 10000
}

npx expo run:android
```

Connect an Android phone with USB debugging enabled to test camera capture and OCR. Oraya requires an Expo development build with its native modules. See the [mobile guide](mobile-app/README.md) for iOS builds, device setup, and accessibility testing.

## Run the optional backend

The [deployment guide](deploy/DEPLOYMENT.md) covers the loopback Docker Compose smoke test, HTTPS setup, and MySQL migrations. Install Git LFS and run `git lfs pull` before building the backend so the semantic model is available locally.

| Location | Contents |
| --- | --- |
| [mobile-app/](mobile-app/) | Expo mobile app and Android native modules |
| [live-demo/](live-demo/) | Python backend, browser client, and dashboard |
| [deploy/](deploy/) | Docker Compose and Caddy configuration |
| [docs/](docs/) | Architecture, user guide, and testing documentation |

For a walkthrough, see the [demo runbook](docs/DEMO.md). For known limits and verification scope, see the [limitations](docs/KNOWN_LIMITATIONS.md) and [verification report](docs/FINAL_VERIFICATION.md). Use Oraya for reading and scene information. Rely on established mobility aids and practices for navigation and safety decisions.
