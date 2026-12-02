# Oraya user guide

The native phone app is the main interface. Select English or French in Settings. Use phone accessibility settings to enable Android TalkBack or iOS VoiceOver. Actions are exposed as labeled native controls; camera aiming may still require physical testing and support.

## Core tasks

- **Read text:** Open Home, activate **Read text**, point the rear camera at a document and capture. Oraya runs supported on-device OCR and speaks the result. Review the recognized text; OCR can omit or misread text.
- **Describe the view / ask:** Use the scene description or question action to capture a still image. The backend and internet are required for Gemini. Its permission is off until explicitly enabled; selected images and questions leave the phone only for that request.
- **Check for visible obstacles:** Activate this labeled action or use the push-to-talk command “Check for obstacles” / “Vérifie s’il y a des obstacles”. Oraya captures one still and asks Gemini to describe visible objects that may obstruct walking, then speaks the result. The server, internet, and Gemini consent are required. It does not automatically monitor the scene, estimate distance, or tell you where it is clear to walk. Never rely on it for navigation.
- **Camera guidance:** Follow spoken/local guidance when offered. It is a capture aid only, not navigation or obstacle detection.
- **Stop / repeat:** Activate **Stop speaking** to interrupt Oraya. **Repeat last answer** replays the last available response. With a screen reader active, answer text is available to screen-reader focus instead of forcing overlapping speech.
- **Memory:** Enable the separately described memory option before saving. Backend and MySQL must be configured. Retrieve previous captures using supported history queries. Historical answers are evidence-limited; inspect referenced OCR and time when available. Stored content is private session data; use memory controls to clear it.
- **Language:** Choose English or French in Settings; push-to-talk recognition uses the selected language. Parser tests do not establish recognition accuracy on a phone.
- **Optional dashboard:** Connected demonstration mode opens the legacy browser phone path. Start the camera, then separately authorize live video sharing. Stop sharing or disconnect the dashboard at any time; normal phone OCR and speech should remain usable.

## Voice commands and permissions

Voice commands are optional and off by default. Enable them in Settings and grant microphone/speech-recognition permissions only if desired. Every utterance uses an explicit push-to-talk action and a bounded one-shot session. Oraya does not claim always-listening or background wake-word behavior. Recognition-provider availability, network use, language support and accuracy vary by device.

The mobile interface requires an Expo development/release build because native OCR and speech modules are absent from Expo Go. Installation prerequisites and Android/iOS steps are in [mobile-app/README.md](../mobile-app/README.md).

## Limits

OCR and AI answers can be wrong. An empty result is not proof that a document contains no text. Only supported commands/questions are routed. Historical answers must use stored evidence and can report insufficient evidence. Do not use Oraya for physical navigation, crossing, safety, medicine or person-identification decisions. See [known limitations](KNOWN_LIMITATIONS.md).
