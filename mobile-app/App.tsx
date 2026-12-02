import { useCallback, useEffect, useRef, useState } from 'react';
import type { ElementRef } from 'react';
import { AccessibilityInfo, ActivityIndicator, AppState, findNodeHandle, Pressable, ScrollView, StyleSheet, Text, View, Vibration, Platform, PermissionsAndroid, StatusBar as NativeStatusBar, TextInput, Linking, NativeEventEmitter, NativeModules } from 'react-native';
import { CameraView, useCameraPermissions, type CameraCapturedPicture, type CameraView as CameraViewType, type EnvironmentalObjectDetection, type EnvironmentalObjectsDetectedEvent } from 'expo-camera';
import { File } from 'expo-file-system';
import { ImageManipulator as NativeImageManipulator, SaveFormat } from 'expo-image-manipulator';
import { decode as decodeJpeg } from 'jpeg-js';
import * as Speech from 'expo-speech';
import { optionsForLanguage } from './speechVoice.cjs';
import { ExpoSpeechRecognitionModule } from 'expo-speech-recognition';
import { StatusBar as ExpoStatusBar } from 'expo-status-bar';
import { recognizeText, type OcrResult } from 'expo-ocr-kit';
import { loadConnectionSettings, newRequestId, normalizeBaseUrl, OrayaClient, OrayaRequestError, saveConnectionSettings, type ConnectionSettings } from './orayaClient';
import { initialPhoneMode, selectPhoneMode } from './phoneModes';
import { initialVoiceState, routeVoiceCommand, transitionVoiceState } from './voiceInteraction.cjs';
import { createWakePermissionGate, initialHandsFreeState, createVoiceSessionController, shouldPauseEnvironmentalAnnouncement, shouldResumeWake, transitionHandsFree, wakeRecoveryDelay } from './handsFreeInteraction.cjs';
import { FINAL_RESULT_FALLBACK_MS, SEGMENT_PAUSE_MS, VOICE_LISTENING_LIMIT_MS, VOICE_READY_LIMIT_MS, appendFinalSegment, createRecognitionOptions, selectFinalTranscript, summarizeRecognitionResult } from './speechCapture.cjs';
import { assessDocument, automaticCaptureState, measurePixels } from './cameraQuality.cjs';
import { recoveryMessage } from './failureRecovery.cjs';
import { createEnvironmentalTracker, mapDetectionBoxToPreview, trackEnvironmentalDetections } from './environmentalTracking.cjs';
import { cancelEnvironmentalNotifications, createEnvironmentalNotificationState, decideEnvironmentalNotifications, formatEnvironmentalNotification, markEnvironmentalNotificationDelivered } from './environmentalNotifications.cjs';

const AUTO_SAMPLE_LIMIT = 6;
const AUTO_SAMPLE_PAUSE_MS = 650;
const AUTO_CAPTURE_COOLDOWN_MS = 4500;
const AUTO_GUIDANCE_REPEAT_MS = 3500;
const QUALITY_SAMPLE_MAX_WIDTH = 320;
const QUALITY_SAMPLE_MAX_HEIGHT = 480;
const BASE64_ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
const monotonicNow = () => Date.now();

function logSpeechDiagnostic(event: string, details: Record<string, string | number | boolean | null> = {}) {
  if (!__DEV__) return;
  console.info('[OrayaSpeech]', JSON.stringify({ event, ...details, transcriptRedacted: true, audioSaved: false }));
}

function base64Bytes(value: string) {
  const encoded = value.replace(/\s+/g, '').replace(/^data:image\/[^;]+;base64,/iu, '');
  const padding = encoded.endsWith('==') ? 2 : encoded.endsWith('=') ? 1 : 0;
  const bytes = new Uint8Array(Math.max(0, Math.floor(encoded.length * 3 / 4) - padding));
  for (let source = 0, target = 0; source < encoded.length; source += 4) {
    const a = BASE64_ALPHABET.indexOf(encoded[source] || 'A');
    const b = BASE64_ALPHABET.indexOf(encoded[source + 1] || 'A');
    const c = BASE64_ALPHABET.indexOf(encoded[source + 2] || 'A');
    const d = BASE64_ALPHABET.indexOf(encoded[source + 3] || 'A');
    const bits = ((a & 63) << 18) | ((b & 63) << 12) | ((c & 63) << 6) | (d & 63);
    if (target < bytes.length) bytes[target++] = (bits >> 16) & 255;
    if (target < bytes.length) bytes[target++] = (bits >> 8) & 255;
    if (target < bytes.length) bytes[target++] = bits & 255;
  }
  return bytes;
}

async function inspectImagePixels(uri: string) {
  let sampleUri = '';
  try {
    const image = await NativeImageManipulator.manipulate(uri, { maxWidth: QUALITY_SAMPLE_MAX_WIDTH, maxHeight: QUALITY_SAMPLE_MAX_HEIGHT }).renderAsync();
    const sample = await image.saveAsync({ format: SaveFormat.JPEG, compress: 0.8, base64: true });
    sampleUri = sample.uri;
    if (!sample.base64) return null;
    const decoded = decodeJpeg(base64Bytes(sample.base64), { useTArray: true, maxResolutionInMP: 0.2, maxMemoryUsageInMB: 8 });
    return measurePixels(decoded.data, decoded.width, decoded.height);
  } catch { return null; }
  finally { if (sampleUri.startsWith('file://')) { try { new File(sampleUri).delete(); } catch { /* Cache cleanup is best effort. */ } } }
}

async function prepareUploadImage(uri: string): Promise<Blob> {
  let uploadUri = '';
  try {
    const resized = await NativeImageManipulator.manipulate(uri, { maxWidth: 1600, maxHeight: 1600 }).renderAsync();
    const saved = await resized.saveAsync({ format: SaveFormat.JPEG, compress: 0.78 });
    uploadUri = saved.uri;
    return await (await fetch(saved.uri)).blob();
  } finally { if (uploadUri.startsWith('file://')) removeTemporaryCapture(uploadUri); }
}

function removeTemporaryCapture(uri?: string) {
  if (uri?.startsWith('file://')) { try { new File(uri).delete(); } catch { /* Cache cleanup is best effort. */ } }
}

function withTimeout<T>(promise: Promise<T>, timeoutMs: number, message: string): Promise<T> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(Object.assign(new Error(message), { code: 'timeout' })), timeoutMs);
    promise.then((value) => { clearTimeout(timer); resolve(value); }, (error) => { clearTimeout(timer); reject(error); });
  });
}

type Language = 'en' | 'fr';
type WhisperModel = 'tiny' | 'base';
type NativeVoiceEvent = { sessionId: number; type: string; message?: string; transcript?: string; rms?: number; peak?: number; samplesReceived?: number };
const offlineWhisper = Platform.OS === 'android' ? NativeModules.OrayaWhisper : undefined;
const nativeWakeDetector = offlineWhisper || NativeModules.OrayaWakeWord;
type PreparedDocumentCapture = { photo: CameraCapturedPicture; capturedAt: string; local: OcrResult; metrics: ReturnType<typeof measurePixels> | null; assessment: ReturnType<typeof assessDocument> };
type TrackedEnvironmentalObject = EnvironmentalObjectDetection & { trackId: number; stableFrames: number; firstSeenAt: number; lastSeenAt: number };

const copy = {
  en: {
    subtitle: 'Oraya assistive tools', camera: 'Camera', permission: 'Oraya uses the camera to read text, describe the current view, or check one photo for visible obstacles. The photo stays on this phone for on-device reading.',
    grant: 'Allow camera', start: 'Read text', again: 'Read text again', busy: 'Working. Please wait.', reading: 'Reading text.', asking: 'Sending your question for an answer.', describing: 'Describing your surroundings.', checkingObstacles: 'Checking one image for visible obstacles. This is not a live warning.', searching: 'Searching saved memories.', connecting: 'Connecting to Oraya services.',
    readComplete: 'Text reading complete.', answerComplete: 'Answer ready.', memoriesComplete: 'Memory search complete.', connectComplete: 'Connected to Oraya services.', disconnectComplete: 'Disconnected. Phone reading and speech still work.', memoryEnabled: 'Saving captures is on.', memoryDisabled: 'Saving captures is off.', geminiAllowed: 'Gemini image questions are allowed.', geminiWithdrawn: 'Gemini image questions are not allowed.',
    result: 'Recognized text', empty: 'No text found. Try moving closer and keeping the page steady.',
    speak: 'Read text aloud', stop: 'Stop speaking', repeatAnswer: 'Repeat the last answer', describe: 'Describe surroundings', describePrompt: 'Describe the surroundings in this image, including nearby objects and any visible text.', obstacleCheck: 'Check for visible obstacles', obstaclePrompt: 'Describe visible objects in this image that may obstruct walking, and where they appear in the image. Only report what the photo supports. Do not estimate distance, describe anything outside the frame, or advise whether or where to move. Say when uncertain.', retrieve: 'Retrieve memories', questionAction: 'Ask a question', answerReady: 'Last answer', permissionRequest: 'Camera permission request opened.', permissionGranted: 'Camera access allowed.', permissionDenied: 'Camera access was not allowed. Use Settings to allow camera access, then return to Oraya.',
    languageAction: 'Switch language to French', languageFrenchAction: 'Passer en anglais', languageFrenchSelected: 'French selected.', languageEnglishSelected: 'English selected.', returnedToOraya: 'Returned to Oraya. Focus restored.', openPhoneSettings: 'Open phone camera settings', phoneSettingsOpened: 'Opening phone settings.', phoneOnly: 'Return to phone only', phoneOnlySelected: 'Independent phone mode selected.', geminiConsentRequired: 'Allow Gemini in Settings before asking a question.', questionRequired: 'Enter a question before asking Oraya.', answerError: 'Oraya could not answer that image question.', openingViewer: 'Opening the connected phone camera page.', viewerOpened: 'Connected camera page opened.', viewerOpenError: 'Could not open the connected Oraya phone page.', speakingText: 'Reading recognized text aloud.', repeatingAnswer: 'Repeating the last answer.', speechStopped: 'Speech stopped.',
    waiting: 'Allow camera access, then choose Read text or Describe surroundings.',
    offline: 'On-device OCR · Works offline', optional: 'Independent mode works without a viewer. Backend features connect to the Oraya server you configure.',
    cameraError: 'Camera is not ready yet. Please try again.', ocrError: 'Could not read this image. Please try another scan.', microphoneDenied: 'Microphone permission was denied. Enable it in phone Settings, then retry voice commands.', microphoneSettings: 'Open microphone and speech recognition settings',
    independent: 'Independent', connectedMode: 'Connected', read: 'Home', memories: 'Memories', settings: 'Settings',
    modeIndependent: 'Phone only', modeConnected: 'Laptop viewer', server: 'Oraya HTTPS server address', room: 'Pairing code', connect: 'Connect to Oraya services', disconnect: 'Disconnect',
    serverConnected: 'Phone connected to Oraya services. No viewer is required.', serverDisconnected: 'Not connected. On-device OCR and speech still work.',
    memorySaveFailed: 'Text was read on this phone, but Oraya could not save this capture.', memoriesUnavailable: 'Connect to Oraya services in Settings to retrieve memories.', saveVisual: 'Save this observation', visualSaved: 'Visual observation saved with this capture.',
    memoryTitle: 'Session memory', memoryEnable: 'Enable saving captures', memoryDisable: 'Pause saving', memorySearch: 'Search saved text', memorySearchButton: 'Search memories', memoryEmpty: 'No saved matches.',
    semanticSearchButton: 'Search by meaning', semanticLabel: 'Similarity ranks saved text; it is not a fact or certainty.', similarity: 'Similarity',
    question: 'Ask about this image', askPlaceholder: 'What is in front of me?', ask: 'Ask Oraya', geminiConsent: 'Allow Gemini to receive selected image questions',
    geminiNotice: 'When enabled, the selected photo and question are sent to Google/Gemini and cannot be recalled after transmission. This permission is separate from memory saving.', memoryNotice: 'When enabled, captured images and OCR text are stored in your Oraya server MySQL session until its configured retention expires.',
    noProvider: 'Gemini is not configured on the Oraya server.', answer: 'Answer', modeHelp: 'Independent mode is on by default. Live video is optional and only starts from the connected browser after you authorize the camera.',
    openVideo: 'Open assignment streaming workflow', viewerHelp: 'Assignment workflow: open the browser camera page, start the camera, then explicitly allow live video to the laptop dashboard. Turn on Automatic capture there to select useful frames for server-side OCR. Enable session memory separately to save selected frames and text. Ask by voice or type a question for a current image; Gemini requires its own permission. Save a visual observation only after reviewing it. The browser selects frames; video is not sent to Gemini continuously.',
    connectError: 'Could not connect. Check the Oraya HTTPS address, pairing code, network, and trusted certificate.', saved: 'Saved captures are available from your Oraya server session.',
    voiceTitle: 'Voice commands', voiceEnable: 'Enable voice commands', voiceDisable: 'Disable voice commands', voiceStart: 'Start voice command', voiceCancel: 'Cancel listening', voiceReady: 'Push the large voice button to speak one command. The microphone opens only for that short session.', voiceStarting: 'Starting the microphone. Please wait.', voiceListening: 'Listening for one command. Speak now.', voiceProcessing: 'Understanding your command.', voiceCancelled: 'Voice command cancelled.', voiceNoSpeech: 'I did not hear a complete question. Please say it again.', voiceUnclear: 'I did not understand that. Please repeat your question.', voiceRetry: 'Speech stopped before I understood. Please repeat your question, or use the voice button to try again.', voiceError: 'Voice recognition is unavailable. Check microphone and speech recognition permissions in phone Settings.', voicePermission: 'Push to talk uses the phone speech recognition service, which may use the network. Local wake detection runs only while Oraya stays in the foreground. Oraya does not save voice recordings.', voiceHelpText: 'With hands-free enabled, say Hey Oraya, then ask: What is in front of me, Describe my surroundings, Read this text, What did I see earlier, Save this, Repeat that, Stop speaking, Start or Stop environmental awareness, Help, Switch to French, or Switch to English.', voiceUnavailable: 'Voice commands are unavailable on this device.', voiceSavingOff: 'To save this capture, connect to Oraya services and enable saving captures in Settings first.', voiceSaved: 'This capture is saved in memory.', voiceNothingToSave: 'There is no recent text capture to save.', voiceNoHistory: 'There is no earlier saved capture in this session.', voiceRecallUnavailable: 'Connect to Oraya services and enable session memory to retrieve earlier captures.', voiceCurrentLanguage: 'Language changed to English.', voiceFrenchChanged: 'Language changed to French.',
    handsFreeEnable: 'Resume local wake listening', handsFreeDisable: 'Pause local wake listening', handsFreeStatusOn: 'Listening', handsFreeStatusOff: 'Paused', handsFreeStatusStarting: 'Starting', handsFreeUntilPaused: 'Until I pause it', handsFreeReady: 'Local wake listening starts automatically after microphone permission is granted. It only runs while Oraya is open and in the foreground. Wake audio is not sent or saved.', handsFreeStarting: 'Starting local wake phrase detection.', handsFreeListening: 'Hands-free listening is ready. Local detection is active while Oraya is open.', handsFreeWake: 'I’m listening. Ask your question now.', handsFreePaused: 'Wake listening pauses when Oraya leaves the foreground and resumes when it returns, unless you pause it.', handsFreeOff: 'Local wake listening paused.', handsFreeTimeout: 'The hands-free listening time limit was reached. Enable it again to continue.', handsFreeTimeoutSetting: 'Hands-free listening time limit', handsFreeTimeoutHint: 'Choose an optional time limit. By default, listening stays on until you pause it.', handsFree5Min: '5 minutes', handsFree15Min: '15 minutes', handsFree30Min: '30 minutes', handsFreeUnsupported: 'Hands-free wake detection is available on Android only. Use push to talk on this device.', handsFreeFailure: 'I could not start hands-free listening. Check microphone permission or use the voice button. You can try resuming listening in Settings.',
    voiceDiagnosticsTitle: 'Voice diagnostics', voiceDiagnosticsEnable: 'Enable temporary voice diagnostics', voiceDiagnosticsDisable: 'Disable voice diagnostics', voiceDiagnosticsPrivacy: 'Diagnostics stay temporarily in app memory and clear when disabled or Oraya closes. Audio is never stored. Transcript text stays hidden unless you turn on the separate test option.', voiceDiagnosticsTranscript: 'Show transcript text during this test', voiceDiagnosticsState: 'Voice state and microphone owner', voiceDiagnosticsLevel: 'Wake microphone level', voiceDiagnosticsLevelUnavailable: 'No wake microphone level yet. It appears while wake listening is active.', voiceDiagnosticsLanguage: 'Recognition language', voiceDiagnosticsEvents: 'Recent voice events', voiceDiagnosticsEmpty: 'No voice events yet.', voiceDiagnosticsPartial: 'Partial recognition result', voiceDiagnosticsFinal: 'Final recognition result', voiceDiagnosticsError: 'Recognition error', voiceDiagnosticsWake: 'Wake phrase detected', voiceDiagnosticsListening: 'Microphone level is only available for local wake listening; the command recognizer does not expose a live level.',
    documentAuto: 'Start automatic document capture', documentAutoCancel: 'Cancel automatic capture', documentAutoIdle: 'Automatic document capture is off. Start it only while aiming at a document.', documentAutoSearching: 'Checking the document. Hold the phone over it.', documentCaptured: 'Image captured successfully. Reading the text now.', documentReady: 'Text detected.', documentHoldSteady: 'The text position is changing. Hold the phone steady.', documentMoveCloser: 'The text looks small in the image. Move the phone closer.', documentLowLight: 'There is not enough light. Move to a brighter place.', documentWashedOut: 'The image may be washed out. Adjust the phone angle or lighting.', documentBlur: 'The image may be blurry. Hold the phone steady and try again.', documentEdge: 'Text reaches the edge of the image. Reposition the document within the frame.', documentNoText: 'No text detected. Aim at the document and try again.', documentUnavailable: 'Image quality could not be checked. Use Read text for a manual capture.', documentCooldown: 'Please wait a moment before starting automatic capture again.', documentCancelled: 'Automatic document capture cancelled.', documentHelp: 'Automatic capture is for reading documents only. It is not navigation or obstacle detection.',
    environmentalStart: 'Start Environmental Awareness', environmentalStop: 'Stop Environmental Awareness', environmentalOn: 'Environmental Awareness is on. Object recognition runs on this phone.', environmentalOff: 'Environmental Awareness is off.', environmentalStarting: 'Starting on-device object detection.', environmentalFailure: 'Object detection is unavailable. Camera capture is still available.', environmentalAndroidOnly: 'Continuous on-device object detection is currently available on Android only.', environmentalDebug: 'Show object boxes and confidence scores (developer view)', environmentalHint: 'Uses the rear camera continuously while this control is on. Processing stays on this phone; no internet or laptop is needed. It describes image contents and does not measure distance or provide safe-navigation warnings.', environmentalDetected: 'Objects in view', environmentalNone: 'No supported objects recognized in the current camera view.', environmentFramePosition: 'in the camera view', environmentPosLeft: 'on the left', environmentPosCenter: 'in the center', environmentPosRight: 'on the right', environmentPosUpper: 'upper', environmentPosMiddle: 'middle', environmentPosLower: 'lower', environmentalMultiple: 'Multiple objects detected', environmentalPossibleObstacle: 'Possible obstacle in the camera view', environmentalSettings: 'Environmental awareness settings', environmentalCooldownLabel: 'Environmental announcement cooldown', environmentalCooldownHint: 'Choose how long Oraya waits before repeating the same object label.', environmentalSpeech: 'Speech', environmentalSpeechIdle: 'Idle', environmentalSpeechQueued: 'Notification queued', environmentalSpeechSpeaking: 'Speaking', environmentalDebugDecisions: 'Recent notification decisions', environmentalSuppressed: 'suppressed', environmentalQueued: 'queued', environmentalCooldown5: '5 seconds', environmentalCooldown10: '10 seconds', environmentalCooldown20: '20 seconds',
  },
  fr: {
    subtitle: 'Outils d’assistance Oraya', camera: 'Caméra', permission: 'Oraya utilise la caméra pour lire le texte, décrire la vue ou vérifier une photo pour repérer des obstacles visibles. Pour la lecture sur le téléphone, la photo y reste.',
    grant: 'Autoriser la caméra', start: 'Lire le texte', again: 'Lire le texte à nouveau', busy: 'Opération en cours. Veuillez patienter.', reading: 'Lecture du texte.', asking: 'Envoi de votre question pour obtenir une réponse.', describing: 'Description de ce qui vous entoure.', checkingObstacles: 'Vérification d’une photo pour repérer des obstacles visibles. Ce n’est pas une alerte en direct.', searching: 'Recherche dans les souvenirs enregistrés.', connecting: 'Connexion aux services Oraya.',
    readComplete: 'Lecture du texte terminée.', answerComplete: 'Réponse prête.', memoriesComplete: 'Recherche des souvenirs terminée.', connectComplete: 'Connecté aux services Oraya.', disconnectComplete: 'Déconnecté. La lecture et la voix restent disponibles sur le téléphone.', memoryEnabled: 'Enregistrement des captures activé.', memoryDisabled: 'Enregistrement des captures désactivé.', geminiAllowed: 'Questions d’image autorisées pour Gemini.', geminiWithdrawn: 'Questions d’image non autorisées pour Gemini.',
    result: 'Texte reconnu', empty: 'Aucun texte trouvé. Rapprochez-vous et gardez la page immobile.',
    speak: 'Lire le texte à voix haute', stop: 'Arrêter la lecture vocale', repeatAnswer: 'Répéter la dernière réponse', describe: 'Décrire ce qui m’entoure', describePrompt: 'Décris cette image, y compris les objets proches et le texte visible.', obstacleCheck: 'Vérifier les obstacles visibles', obstaclePrompt: 'Décris cette image en indiquant les objets visibles qui pourraient gêner la marche et leur position dans l’image. Signale uniquement ce que la photo permet de voir. N’estime pas la distance, ne décris rien hors cadre et ne conseille pas où aller. Dis-le si tu as un doute.', retrieve: 'Retrouver des souvenirs', questionAction: 'Poser une question', answerReady: 'Dernière réponse', permissionRequest: 'La demande d’autorisation de la caméra est ouverte.', permissionGranted: 'Accès à la caméra autorisé.', permissionDenied: 'Accès à la caméra refusé. Autorisez la caméra dans les réglages, puis revenez dans Oraya.',
    settings: 'Réglages', languageAction: 'Passer en français', languageFrenchAction: 'Passer en anglais', languageFrenchSelected: 'Français sélectionné.', languageEnglishSelected: 'Anglais sélectionné.', returnedToOraya: 'Retour dans Oraya. Le focus est rétabli.', openPhoneSettings: 'Ouvrir les réglages de caméra du téléphone', phoneSettingsOpened: 'Ouverture des réglages du téléphone.', phoneOnly: 'Revenir au mode téléphone uniquement', phoneOnlySelected: 'Mode autonome sélectionné.', geminiConsentRequired: 'Autorisez Gemini dans les réglages avant de poser une question.', questionRequired: 'Saisissez une question avant de demander une réponse à Oraya.', answerError: 'Oraya n’a pas pu répondre à cette question sur l’image.', openingViewer: 'Ouverture de la page de caméra connectée.', viewerOpened: 'Page de caméra connectée ouverte.', viewerOpenError: 'Impossible d’ouvrir la page téléphone Oraya.', speakingText: 'Lecture vocale du texte reconnu.', repeatingAnswer: 'Répétition de la dernière réponse.', speechStopped: 'Lecture vocale arrêtée.',
    waiting: 'Autorisez la caméra, puis choisissez Lire le texte ou Décrire ce qui m’entoure.',
    offline: 'OCR sur l’appareil · Fonctionne hors ligne', optional: 'Le mode autonome fonctionne sans tableau de bord. Les fonctions serveur se connectent au serveur Oraya configuré.',
    cameraError: 'La caméra n’est pas encore prête. Réessayez.', ocrError: 'Impossible de lire cette image. Essayez un autre scan.', microphoneDenied: 'Accès au microphone refusé. Autorisez-le dans les réglages, puis réessayez les commandes vocales.', microphoneSettings: 'Ouvrir les réglages du microphone et de la reconnaissance vocale',
    independent: 'Autonome', connectedMode: 'Connecté', read: 'Accueil', memories: 'Souvenirs', server: 'Adresse HTTPS d’Oraya', room: 'Code de jumelage', connect: 'Connecter aux services', disconnect: 'Déconnecter',
    serverConnected: 'Téléphone connecté aux services Oraya. Aucun tableau de bord requis.', serverDisconnected: 'Non connecté. L’OCR et la voix restent disponibles.',
    memorySaveFailed: 'Le texte a été lu sur le téléphone, mais Oraya n’a pas pu enregistrer cette capture.', memoriesUnavailable: 'Connectez-vous aux services Oraya dans les réglages pour retrouver des souvenirs.', saveVisual: 'Enregistrer cette observation', visualSaved: 'Description visuelle enregistrée avec cette capture.',
    memoryTitle: 'Mémoire de session', memoryEnable: 'Enregistrer les captures', memoryDisable: 'Suspendre l’enregistrement', memorySearch: 'Rechercher le texte', memorySearchButton: 'Rechercher', memoryEmpty: 'Aucun résultat enregistré.',
    semanticSearchButton: 'Recherche par sens', semanticLabel: 'La similarité classe les textes, sans garantir leur exactitude.', similarity: 'Similarité',
    question: 'Questionner cette image', askPlaceholder: 'Que voyez-vous devant moi ?', ask: 'Demander à Oraya', geminiConsent: 'Autoriser Gemini à recevoir les questions sur les images',
    geminiNotice: 'Une fois activé, la photo et la question sont envoyées à Google/Gemini et ne peuvent plus être retirées. Cette autorisation est distincte de la mémoire.', memoryNotice: 'Les images et textes reconnus sont stockés dans la session MySQL du serveur Oraya jusqu’à l’expiration prévue.',
    noProvider: 'Gemini n’est pas configuré sur le serveur.', answer: 'Réponse', modeHelp: 'Le mode autonome est activé par défaut. La vidéo est facultative et ne démarre dans le navigateur connecté qu’après autorisation de la caméra.',
    openVideo: 'Ouvrir le flux vidéo du projet', viewerHelp: 'Flux du projet : ouvrez la page caméra dans le navigateur, démarrez la caméra, puis autorisez explicitement la vidéo en direct vers le tableau de bord. Activez Capture automatique pour sélectionner des images et les envoyer au serveur pour l’OCR. Activez séparément la mémoire pour enregistrer les images sélectionnées et le texte. Posez une question vocale ou écrite sur l’image actuelle ; Gemini demande une autorisation distincte. Vérifiez une observation visuelle avant de l’enregistrer. Le navigateur sélectionne les images ; la vidéo n’est pas envoyée en continu à Gemini.',
    connectError: 'Connexion impossible. Vérifiez l’adresse HTTPS, le code, le réseau et le certificat.', saved: 'Les captures sont enregistrées dans votre session sur le serveur Oraya.',
    voiceTitle: 'Commandes vocales', voiceEnable: 'Activer les commandes vocales', voiceDisable: 'Désactiver les commandes vocales', voiceStart: 'Lancer une commande vocale', voiceCancel: 'Annuler l’écoute', voiceReady: 'Appuyez sur le grand bouton vocal pour dire une commande. Le microphone ne s’ouvre que pendant cette courte session.', voiceStarting: 'Démarrage du microphone. Patientez.', voiceListening: 'Écoute en cours. Parlez maintenant.', voiceProcessing: 'Compréhension de votre commande.', voiceCancelled: 'Commande vocale annulée.', voiceNoSpeech: 'Je n’ai pas entendu de question complète. Répétez-la, s’il vous plaît.', voiceUnclear: 'Je n’ai pas compris. Répétez votre question, s’il vous plaît.', voiceRetry: 'La reconnaissance s’est arrêtée avant que je comprenne. Répétez votre question ou utilisez le bouton vocal.', voiceError: 'La reconnaissance vocale est indisponible. Vérifiez les autorisations du microphone et de la reconnaissance vocale dans les réglages du téléphone.', voicePermission: 'Le bouton vocal utilise le service de reconnaissance du téléphone, qui peut utiliser internet. La détection locale du mot-clé fonctionne uniquement lorsque Oraya reste au premier plan. Oraya n’enregistre pas la voix.', voiceHelpText: 'Lorsque le mode mains libres est activé, dites Hey Oraya, puis demandez : Qu’est-ce qu’il y a devant moi, Décris ce qui m’entoure, Lis ce texte, Qu’est-ce que j’ai vu tout à l’heure, Enregistre ça, Répète ça, Arrête de parler, Démarre ou arrête la détection de l’environnement, Aide-moi, Passe en français ou Passe en anglais.', voiceUnavailable: 'Les commandes vocales sont indisponibles sur cet appareil.', voiceSavingOff: 'Pour enregistrer cette capture, connectez-vous aux services Oraya et activez d’abord l’enregistrement dans les réglages.', voiceSaved: 'Cette capture est enregistrée dans la mémoire.', voiceNothingToSave: 'Aucun texte récent à enregistrer.', voiceNoHistory: 'Aucune capture enregistrée plus tôt dans cette session.', voiceRecallUnavailable: 'Connectez-vous aux services Oraya et activez la mémoire de session pour retrouver les captures.', voiceCurrentLanguage: 'Langue changée en anglais.', voiceFrenchChanged: 'Langue changée en français.',
    handsFreeEnable: 'Reprendre l’écoute locale du mot-clé', handsFreeDisable: 'Mettre en pause l’écoute locale', handsFreeStatusOn: 'Écoute active', handsFreeStatusOff: 'En pause', handsFreeStatusStarting: 'Démarrage', handsFreeUntilPaused: 'Jusqu’à ma mise en pause', handsFreeReady: 'L’écoute locale démarre après l’autorisation du microphone. Elle fonctionne uniquement lorsque Oraya est ouverte et au premier plan. L’audio du mot-clé n’est ni envoyé ni enregistré.', handsFreeStarting: 'Démarrage de la détection locale du mot-clé.', handsFreeListening: 'Mode mains libres activé. La détection locale fonctionne lorsque Oraya reste ouverte.', handsFreeWake: 'Je vous écoute. Posez votre question.', handsFreePaused: 'L’écoute se met en pause quand Oraya quitte le premier plan et reprend à son retour, sauf si vous l’avez mise en pause.', handsFreeOff: 'Écoute locale du mot-clé en pause.', handsFreeTimeout: 'La durée limite d’écoute mains libres est atteinte. Réactivez le mode pour continuer.', handsFreeTimeoutSetting: 'Durée limite d’écoute mains libres', handsFreeTimeoutHint: 'Choisissez une durée facultative. Par défaut, l’écoute reste active jusqu’à sa mise en pause.', handsFree5Min: '5 minutes', handsFree15Min: '15 minutes', handsFree30Min: '30 minutes', handsFreeUnsupported: 'La détection mains libres est disponible uniquement sur Android. Utilisez le bouton vocal sur cet appareil.', handsFreeFailure: 'Impossible de démarrer l’écoute mains libres. Vérifiez l’autorisation du microphone ou utilisez le bouton vocal. Réessayez ensuite dans les réglages.',
    voiceDiagnosticsTitle: 'Diagnostic vocal', voiceDiagnosticsEnable: 'Activer le diagnostic vocal temporaire', voiceDiagnosticsDisable: 'Désactiver le diagnostic vocal', voiceDiagnosticsPrivacy: 'Le diagnostic est gardé temporairement en mémoire, puis effacé après désactivation ou fermeture de l’application. Aucun audio conservé. Les transcriptions sont masquées sauf lorsque la fonction de test est activée.', voiceDiagnosticsTranscript: 'Afficher le texte des transcriptions pendant ce test', voiceDiagnosticsState: 'État vocal et propriétaire du microphone', voiceDiagnosticsLevel: 'Niveau du microphone de détection', voiceDiagnosticsLevelUnavailable: 'Aucun niveau disponible. Il apparaît pendant l’écoute locale du mot-clé.', voiceDiagnosticsLanguage: 'Langue de reconnaissance', voiceDiagnosticsEvents: 'Événements vocaux récents', voiceDiagnosticsEmpty: 'Aucun événement vocal pour le moment.', voiceDiagnosticsPartial: 'Résultat partiel de reconnaissance', voiceDiagnosticsFinal: 'Résultat final de reconnaissance', voiceDiagnosticsError: 'Erreur de reconnaissance', voiceDiagnosticsWake: 'Mot-clé détecté', voiceDiagnosticsListening: 'Le niveau est disponible uniquement pour la détection locale du mot-clé. Le service de commande n’expose pas son niveau en direct.',
    documentAuto: 'Lancer la capture automatique de documents', documentAutoCancel: 'Annuler la capture automatique', documentAutoIdle: 'La capture automatique est désactivée. Lancez-la uniquement en visant un document.', documentAutoSearching: 'Analyse du document. Maintenez le téléphone au-dessus.', documentCaptured: 'Image capturée. Lecture du texte.', documentReady: 'Texte détecté.', documentHoldSteady: 'La position du texte change. Maintenez le téléphone immobile.', documentMoveCloser: 'Le texte paraît petit dans l’image. Rapprochez le téléphone.', documentLowLight: 'La lumière est insuffisante. Placez-vous dans un endroit plus éclairé.', documentWashedOut: 'L’image semble surexposée. Changez légèrement l’angle ou la lumière.', documentBlur: 'L’image semble floue. Maintenez le téléphone immobile et réessayez.', documentEdge: 'Le texte atteint le bord de l’image. Replacez le document dans le cadre.', documentNoText: 'Aucun texte détecté. Visez le document et réessayez.', documentUnavailable: 'La qualité de l’image n’a pas pu être vérifiée. Utilisez Lire le texte pour une capture manuelle.', documentCooldown: 'Patientez un instant avant de relancer la capture automatique.', documentCancelled: 'Capture automatique annulée.', documentHelp: 'La capture automatique sert uniquement à lire des documents. Ce n’est pas un système de navigation ou de détection des obstacles.',
    environmentalStart: 'Démarrer la détection de l’environnement', environmentalStop: 'Arrêter la détection de l’environnement', environmentalOn: 'La détection de l’environnement est activée. La reconnaissance fonctionne sur ce téléphone.', environmentalOff: 'La détection de l’environnement est désactivée.', environmentalStarting: 'Démarrage de la reconnaissance locale des objets.', environmentalFailure: 'Détection des objets indisponible. La capture photo reste disponible.', environmentalAndroidOnly: 'La détection continue sur l’appareil est actuellement disponible uniquement sur Android.', environmentalDebug: 'Afficher les cadres et les scores de confiance (vue développeur)', environmentalHint: 'Utilise la caméra arrière en continu tant que cette commande est activée. Le traitement reste sur ce téléphone, sans internet ni ordinateur portable. Décrit le contenu de l’image sans mesurer la distance ni avertir des dangers pour se déplacer.', environmentalDetected: 'Objets dans l’image', environmentalNone: 'Aucun objet reconnu dans l’image actuelle.', environmentFramePosition: 'dans le champ de la caméra', environmentPosLeft: 'à gauche', environmentPosCenter: 'au centre', environmentPosRight: 'à droite', environmentPosUpper: 'en haut', environmentPosMiddle: 'au milieu', environmentalMultiple: 'Plusieurs objets détectés', environmentalPossibleObstacle: 'Obstacle possible dans le champ de la caméra', environmentalSettings: 'Réglages de détection de l’environnement', environmentalCooldownLabel: 'Délai entre les annonces d’objets', environmentalCooldownHint: 'Choisissez le délai avant qu’Oraya répète la même catégorie d’objet.', environmentalSpeech: 'Voix', environmentalSpeechIdle: 'En attente', environmentalSpeechQueued: 'Annonce en attente', environmentalSpeechSpeaking: 'Lecture en cours', environmentalDebugDecisions: 'Décisions récentes de notification', environmentalSuppressed: 'ignorée', environmentalQueued: 'en attente', environmentalCooldown5: '5 secondes', environmentalCooldown10: '10 secondes', environmentalCooldown20: '20 secondes', environmentPosLower: 'en bas',
  },
} as const;

export default function App() {
  const camera = useRef<CameraViewType>(null);
  const api = useRef(new OrayaClient());
  const operationInFlight = useRef(false);
  const automaticDocumentCapture = useRef(false);
  const automaticCaptureStartedAt = useRef(0);
  const lastCameraGuidance = useRef({ key: '', spokenAt: 0 });
  const cameraSpeechGeneration = useRef(0);
  const cameraReadyRef = useRef(false);
  const voiceSessionActive = useRef(false);
  const offlineVoiceSession = useRef<number | null>(null);
  const offlineVoiceEventRef = useRef<(event: NativeVoiceEvent) => void>(() => {});
  const voiceStartInFlight = useRef(false);
  const voiceStartCancelled = useRef(false);
  const appForegroundRef = useRef(AppState.currentState === 'active');
  const voiceFinalizing = useRef(false);
  const voiceCancelled = useRef(false);
  const voiceFailureAfterRelease = useRef('');
  const voiceDiagnosticsEnabledRef = useRef(false);
  const voiceTranscriptDiagnosticsRef = useRef(false);
  const voiceTranscript = useRef('');
  const voiceRecognitionMetrics = useRef({ session: 0, requestedAt: 0, readyAt: 0, audioStartedAt: 0, speechStartedAt: 0, partialCount: 0, lastPartialLogAt: 0, finalReceivedAt: 0, sawSegment: false, speaking: false, stopReason: '' });
  const voiceTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const voiceReadyTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const voiceSegmentTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const voiceFinalizeTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const voiceCommandRef = useRef<(transcript: string) => Promise<void>>(async () => {});
  const completeVoiceRef = useRef<() => Promise<void>>(async () => {});
  const voiceStateSetterRef = useRef<(next: typeof voiceState.state, message?: string, announceStatus?: boolean) => void>(() => {});
  const handsFreeStateRef = useRef(initialHandsFreeState());
  const handsFreeEnabledRef = useRef(false);
  const handsFreeUserPaused = useRef(false);
  const [voiceController] = useState(createVoiceSessionController);
  const wakePermissionRetry = useRef(false);
  const wakePermission = useRef(createWakePermissionGate({
    check: () => PermissionsAndroid.check(PermissionsAndroid.PERMISSIONS.RECORD_AUDIO),
    request: () => PermissionsAndroid.request(PermissionsAndroid.PERMISSIONS.RECORD_AUDIO),
    onMissing: () => console.info('[OrayaWakeWord] permission-missing code=wake_permission_required audio_saved=false'),
  })).current;
  const handsFreeRecoveryAttempts = useRef(0);
  const wakeResumeRef = useRef<() => Promise<void>>(async () => {});
  const wakeEventHandlerRef = useRef<(event: NativeVoiceEvent) => Promise<void>>(async () => {});
  const voiceCommandStartRef = useRef<(permissionJustGranted?: boolean, fromWake?: boolean) => Promise<void>>(async () => {});
  const requestCameraAccessRef = useRef<() => Promise<void>>(async () => {});
  const wakeStartInFlight = useRef(false);
  const voiceNoSpeechRef = useRef('');
  const voiceRetryRef = useRef('');
  const voiceListeningMessageRef = useRef('');
  const voiceFeedbackRef = useRef<(message: string) => Promise<void>>(async () => {});
  const voiceErrorRef = useRef('');
  const voiceUnavailableRef = useRef('');
  const voiceStateRef = useRef(initialVoiceState());
  const speechToken = useRef(0);
  const nextPlaybackId = useRef(0);
  const activePlaybackId = useRef<number | null>(null);
  const pendingPlayback = useRef(new Map<number, ReturnType<typeof setTimeout>>());
  const suppressNextSpeech = useRef(false);
  const lastCapture = useRef<{ uri: string; capturedAt: string; observation: string | null; saved: boolean } | null>(null);
  const lastVisualObservation = useRef<{ observation: string; description: string; objects: { object: string; location: string; evidence: string }[]; saved: boolean } | null>(null);
  const permissionRequestInFlight = useRef(false);
  const navigationFocusPending = useRef(false);
  const readButtonRef = useRef<ElementRef<typeof Pressable>>(null);
  const resultRef = useRef<ElementRef<typeof Text>>(null);
  const answerRef = useRef<ElementRef<typeof Text>>(null);
  const memoryHeadingRef = useRef<ElementRef<typeof Text>>(null);
  const settingsHeadingRef = useRef<ElementRef<typeof Text>>(null);
  const diagnosticsHeadingRef = useRef<ElementRef<typeof Text>>(null);
  const serviceStatusRef = useRef<ElementRef<typeof Text>>(null);
  const languageButtonRef = useRef<ElementRef<typeof Pressable>>(null);
  const permissionButtonRef = useRef<ElementRef<typeof Pressable>>(null);
  const viewerButtonRef = useRef<ElementRef<typeof Pressable>>(null);
  const memoryConsentButtonRef = useRef<ElementRef<typeof Pressable>>(null);
  const geminiConsentButtonRef = useRef<ElementRef<typeof Pressable>>(null);
  const restoreForegroundFocus = useRef<{ current: unknown } | null>(null);
  const [permission, requestPermission] = useCameraPermissions();
  const [appActive, setAppActive] = useState(AppState.currentState === 'active');
  const [language, setLanguage] = useState<Language>('en');
  const [englishRecognitionLocale, setEnglishRecognitionLocale] = useState<'en-US' | 'en-GB'>('en-US');
  const [whisperModel, setWhisperModel] = useState<WhisperModel>('tiny');
  const [whisperSilenceMs, setWhisperSilenceMs] = useState(1320);
  const [offlineRecognitionLocales, setOfflineRecognitionLocales] = useState<string[] | null>(null);
  const [checkingOfflineRecognition, setCheckingOfflineRecognition] = useState(false);
  const [tab, setTab] = useState<'read' | 'memories' | 'settings' | 'diagnostics'>('read');
  const [phoneMode, setPhoneMode] = useState(initialPhoneMode);
  const mode = phoneMode.mode;
  const [text, setText] = useState('');
  const [hasReadText, setHasReadText] = useState(false);
  const [busy, setBusy] = useState(false);
  const [autoGuidanceStatus, setAutoGuidanceStatus] = useState<'idle' | 'searching' | 'captured' | 'cancelled' | 'error'>('idle');
  const [autoGuidanceMessage, setAutoGuidanceMessage] = useState('');
  const [voiceEnabled, setVoiceEnabled] = useState(false);
  const [microphoneSettingsRequired, setMicrophoneSettingsRequired] = useState(false);
  const [voiceState, setVoiceState] = useState(initialVoiceState());
  const [voiceDiagnosticsEnabled, setVoiceDiagnosticsEnabled] = useState(false);
  const [quietWakeGainEnabled, setQuietWakeGainEnabled] = useState(true);
  const [voiceTranscriptDiagnostics, setVoiceTranscriptDiagnostics] = useState(false);
  const [voiceDiagnosticEvents, setVoiceDiagnosticEvents] = useState<{ at: string; kind: string; detail: string; transcript?: string }[]>([]);
  const [microphoneLevel, setMicrophoneLevel] = useState<{ rms: number; peak: number; samplesReceived: number } | null>(null);
  const [commandAudio, setCommandAudio] = useState<'waiting' | 'ready' | 'signal' | 'samples' | 'closed'>('closed');
  const [manualCommand, setManualCommand] = useState(false);
  const [ttsPlaying, setTtsPlaying] = useState(false);
  const [handsFreeState, setHandsFreeState] = useState(initialHandsFreeState());
  const [handsFreeTimeoutMs, setHandsFreeTimeoutMs] = useState(0);
  const [permissionBusy, setPermissionBusy] = useState(false);
  const [error, setError] = useState('');
  const [serverUrl, setServerUrl] = useState('');
  const [roomToken, setRoomToken] = useState('');
  const [serviceStatus, setServiceStatus] = useState('');
  const [serviceConnected, setServiceConnected] = useState(false);
  const [hasSettings, setHasSettings] = useState(false);
  const [memoryEnabled, setMemoryEnabled] = useState(false);
  const [memoryGeneration, setMemoryGeneration] = useState<number | null>(null);
  const [memoryQuery, setMemoryQuery] = useState('');
  const [memories, setMemories] = useState<{ raw_ocr_text?: string; matching_text?: string; scene_description?: string | null; visual_objects?: { object: string; location: string; evidence: string }[]; observation_identity: string; browser_capture_at_utc?: string; semantic?: { similarity: number } }[]>([]);
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState('');
  const [geminiAllowed, setGeminiAllowed] = useState(false);
  const [geminiConfigured, setGeminiConfigured] = useState(false);
  const [environmentalAwarenessEnabled, setEnvironmentalAwarenessEnabled] = useState(false);
  const [environmentalDetections, setEnvironmentalDetections] = useState<TrackedEnvironmentalObject[]>([]);
  const [environmentalFrameSize, setEnvironmentalFrameSize] = useState({ width: 0, height: 0 });
  const [environmentalPreviewSize, setEnvironmentalPreviewSize] = useState({ width: 0, height: 0 });
  const [environmentalInferenceMs, setEnvironmentalInferenceMs] = useState(0);
  const [environmentalStatus, setEnvironmentalStatus] = useState('');
  const [environmentalDebugEnabled, setEnvironmentalDebugEnabled] = useState(false);
  const [environmentalCooldownMs, setEnvironmentalCooldownMs] = useState(10000);
  const [environmentalDecisions, setEnvironmentalDecisions] = useState<{ label:string; reason:string; confidence:number; priority:number }[]>([]);
  const [environmentalSpeechStatus, setEnvironmentalSpeechStatus] = useState('');
  const environmentalTracker = useRef(createEnvironmentalTracker());
  const environmentalAnnouncementPending = useRef(false);
  const environmentalSpeechActive = useRef(false);
  const environmentalNotificationState = useRef(createEnvironmentalNotificationState());
  const environmentalLastAnnouncement = useRef('');
  const environmentalFirstFrame = useRef(false);
  const environmentalPausedInBackground = useRef(false);
  const t = copy[language];
  const recognitionLocale = language === 'fr' ? 'fr-FR' : englishRecognitionLocale;
  const offlineLanguageUnavailable = language === 'fr'
    ? 'La langue de reconnaissance sélectionnée n’est pas disponible hors ligne sur cet appareil.'
    : 'The selected recognition language is unavailable offline on this device.';
  const activeLanguage = useRef(language);
  const speechVoices = useRef<Awaited<ReturnType<typeof Speech.getAvailableVoicesAsync>>>([]);
  const englishVoiceWarning = useRef(false);
  useEffect(() => { Speech.getAvailableVoicesAsync().then((voices) => { speechVoices.current = voices; }).catch(() => {}); }, []);
  useEffect(() => { activeLanguage.current = language; }, [language]);
  const isAutoCapturing = autoGuidanceStatus === 'searching';

  const recordVoiceDiagnostic = useCallback((kind: string, detail: string, transcript = '') => {
    if (!voiceDiagnosticsEnabledRef.current) return;
    const entry: { at: string; kind: string; detail: string; transcript?: string } = { at: new Date().toLocaleTimeString(), kind, detail };
    if (transcript && voiceTranscriptDiagnosticsRef.current) entry.transcript = transcript;
    setVoiceDiagnosticEvents((events) => [...events.slice(-49), entry]);
  }, []);

  const clearTrackedPlayback = useCallback((updateState = true) => {
    for (const timer of pendingPlayback.current.values()) clearTimeout(timer);
    pendingPlayback.current.clear();
    activePlaybackId.current = null;
    if (updateState) setTtsPlaying(false);
  }, []);

  const clearVoiceTimers = useCallback(() => {
    for (const timer of [voiceTimer, voiceReadyTimer, voiceSegmentTimer, voiceFinalizeTimer]) {
      if (timer.current) clearTimeout(timer.current);
      timer.current = null;
    }
  }, []);

  const watchVoiceFinalization = useCallback(() => {
    if (voiceFinalizeTimer.current) return;
    const session = voiceRecognitionMetrics.current.session;
    voiceFinalizeTimer.current = setTimeout(() => {
      if (!voiceSessionActive.current || voiceRecognitionMetrics.current.session !== session) return;
      voiceRecognitionMetrics.current.stopReason = 'final-result-timeout';
      voiceFailureAfterRelease.current = voiceRetryRef.current;
      recordVoiceDiagnostic('timeout', 'Provider did not finish or release the microphone.');
      logSpeechDiagnostic('recognition_end_timeout', { session });
      ExpoSpeechRecognitionModule.abort();
    }, FINAL_RESULT_FALLBACK_MS);
  }, [recordVoiceDiagnostic]);

  const requestVoiceStop = useCallback((reason: string) => {
    const metrics = voiceRecognitionMetrics.current;
    if (!voiceSessionActive.current || metrics.stopReason) return;
    metrics.stopReason = reason;
    recordVoiceDiagnostic('recognition-stop', reason);
    if (offlineVoiceSession.current !== null) return;
    logSpeechDiagnostic('recognition_stop_requested', { session: metrics.session, reason, elapsedMs: Date.now() - metrics.requestedAt });
    ExpoSpeechRecognitionModule.stop();
    watchVoiceFinalization();
  }, [recordVoiceDiagnostic, watchVoiceFinalization]);

  const setVoiceDiagnostics = (enabled: boolean) => {
    voiceDiagnosticsEnabledRef.current = enabled;
    setVoiceDiagnosticsEnabled(enabled);
    voiceTranscriptDiagnosticsRef.current = false;
    setVoiceTranscriptDiagnostics(false);
    setVoiceDiagnosticEvents([]);
    setMicrophoneLevel(null);
    try { nativeWakeDetector?.setDiagnosticsEnabled(enabled); } catch { /* Diagnostics are optional. */ }
    if (enabled) recordVoiceDiagnostic('diagnostics', 'Enabled for this screen session; no audio is saved.');
  };

  const setVoiceTranscriptDiagnosticsConsent = (enabled: boolean) => {
    voiceTranscriptDiagnosticsRef.current = enabled;
    setVoiceTranscriptDiagnostics(enabled);
    offlineWhisper?.setTranscriptDiagnosticsEnabled(enabled);
    if (!enabled) setVoiceDiagnosticEvents((events) => events.map((event) => ({ ...event, transcript: undefined })));
    else recordVoiceDiagnostic('transcripts', 'Transcript text is visible temporarily for this test.');
  };

  const toggleOfflineRecognition = async () => {
    if (offlineRecognitionLocales) {
      setOfflineRecognitionLocales(null);
      recordVoiceDiagnostic('recognizer-provider', 'System recognizer selected. The provider may use the network.');
      return;
    }
    setCheckingOfflineRecognition(true);
    try {
      if (!ExpoSpeechRecognitionModule.supportsOnDeviceRecognition()) throw new Error('unavailable');
      const { installedLocales } = await withTimeout(ExpoSpeechRecognitionModule.getSupportedLocales({}), 4000, 'Offline language check timed out');
      if (!appForegroundRef.current || !voiceDiagnosticsEnabledRef.current) return;
      const locales = installedLocales.map((locale) => locale.replace(/_/gu, '-').toLowerCase());
      if (!locales.includes(recognitionLocale.toLowerCase())) throw new Error('locale-not-installed');
      setOfflineRecognitionLocales(locales);
      recordVoiceDiagnostic('recognizer-provider', 'On-device speech recognition selected.');
    } catch {
      recordVoiceDiagnostic('error', offlineLanguageUnavailable);
      if (appForegroundRef.current) AccessibilityInfo.announceForAccessibility(offlineLanguageUnavailable);
    } finally { setCheckingOfflineRecognition(false); }
  };

  const setVoiceInteractionState = (next: typeof voiceState.state, message = '', announceStatus = true) => {
    try {
      const changed = transitionVoiceState(voiceStateRef.current, next, message);
      voiceStateRef.current = changed;
      setVoiceState(changed);
      if (message && announceStatus) AccessibilityInfo.announceForAccessibility(message);
    } catch {
      const reset = transitionVoiceState(initialVoiceState(), next, message);
      voiceStateRef.current = reset;
      setVoiceState(reset);
      if (message && announceStatus) AccessibilityInfo.announceForAccessibility(message);
    }
  };

  const transitionHandsFreeState = useCallback((event: { type: string; message?: string; cooldownMs?: number }) => {
    const previous = handsFreeStateRef.current;
    const changed = transitionHandsFree(previous, event);
    handsFreeStateRef.current = changed;
    setHandsFreeState(changed);
    if (previous.micOwner === 'wake-detector' && changed.micOwner !== 'wake-detector') setMicrophoneLevel(null);
    if (changed !== previous) recordVoiceDiagnostic('state', `${changed.state}; microphone: ${changed.micOwner}`);
    return changed;
  }, [recordVoiceDiagnostic]);

  const stopWakeCapture = useCallback(() => voiceController.release(() => nativeWakeDetector?.stop() ?? Promise.resolve()), [voiceController]);

  const canResumeWake = useCallback(() => handsFreeEnabledRef.current && appForegroundRef.current && !handsFreeUserPaused.current
    && !wakeStartInFlight.current && !voiceStartInFlight.current && !operationInFlight.current
    && !voiceSessionActive.current && !voiceFinalizing.current && pendingPlayback.current.size === 0
    && shouldResumeWake(handsFreeStateRef.current, { appForeground: true, permissionGranted: true, explicitConsent: true }), []);

  const scheduleWakeResume = useCallback((message = '', estimatedA11ySpeech = false) => {
    if (!handsFreeEnabledRef.current || !appForegroundRef.current) return;
    const estimatedMs = Math.min(30000, Math.max(1800, message.trim().split(/\s+/u).length * 430 + 900));
    voiceController.requestWake(estimatedA11ySpeech ? estimatedMs : 240, canResumeWake, () => { void wakeResumeRef.current(); });
  }, [canResumeWake, voiceController]);

  const speakLocalized = (message: string, spokenLanguage: Language, options: Speech.SpeechOptions = {}) => {
    const voice = optionsForLanguage(spokenLanguage, speechVoices.current, options);
    if (spokenLanguage === 'en' && !voice.voice && !englishVoiceWarning.current) {
      englishVoiceWarning.current = true;
      AccessibilityInfo.announceForAccessibility('No English text-to-speech voice is installed. Install an English voice in Android text-to-speech settings.');
    }
    const id = ++nextPlaybackId.current;
    const finish = (outcome: 'done' | 'stopped' | 'error', error?: Error) => {
      const timer = pendingPlayback.current.get(id);
      if (!timer) return;
      clearTimeout(timer);
      pendingPlayback.current.delete(id);
      if (activePlaybackId.current === id) {
        activePlaybackId.current = null;
        setTtsPlaying(false);
      }
      recordVoiceDiagnostic(outcome === 'error' ? 'tts-error' : 'tts-complete', outcome === 'error' ? 'tts_playback_failed' : outcome);
      if (outcome === 'done') options.onDone?.();
      else if (outcome === 'stopped') options.onStopped?.();
      else options.onError?.(error || new Error('Text-to-speech was unavailable'));
      if (pendingPlayback.current.size === 0 && handsFreeStateRef.current.state === 'SPEAKING_RESPONSE' && !voiceController.hasWakeRequest()) scheduleWakeResume();
      voiceController.pump();
    };
    const checkPlayback = async () => {
      if (!pendingPlayback.current.has(id)) return;
      const stillPlaying = await Speech.isSpeakingAsync().catch(() => false);
      if (!pendingPlayback.current.has(id)) return;
      if (stillPlaying) pendingPlayback.current.set(id, setTimeout(() => { void checkPlayback(); }, 1500));
      else finish(activePlaybackId.current === id ? 'done' : 'error');
    };
    pendingPlayback.current.set(id, setTimeout(() => { void checkPlayback(); },
      Math.min(120000, Math.max(6000, message.trim().split(/\s+/u).length * 650 + 4500))));
    try {
      Speech.speak(message, {
        ...voice,
        onStart: () => {
          if (!pendingPlayback.current.has(id)) return;
          activePlaybackId.current = id;
          setTtsPlaying(true);
          recordVoiceDiagnostic('tts-start', spokenLanguage);
          options.onStart?.();
        },
        onDone: () => finish('done'),
        onStopped: () => finish('stopped'),
        onError: (error: Error) => finish('error', error),
      });
    } catch (error) { finish('error', error instanceof Error ? error : undefined); }
  };
  const speakForLanguage = (message: string, options: Speech.SpeechOptions = {}) => {
    const spokenLanguage: Language = options.language?.toLowerCase().startsWith('fr') ? 'fr' : 'en';
    speakLocalized(message, spokenLanguage, options);
  };

  const wakeResumeAfterPlayback = () => {
    const generation = voiceController.generation;
    const resume = () => { if (generation === voiceController.generation) scheduleWakeResume(); };
    return { onDone: resume, onStopped: resume, onError: resume };
  };

  const scheduleWakeRecovery = useCallback((reason: string) => {
    if (!handsFreeEnabledRef.current || handsFreeUserPaused.current || !appForegroundRef.current || voiceController.hasWakeRequest()) return;
    const attempt = handsFreeRecoveryAttempts.current;
    handsFreeRecoveryAttempts.current += 1;
    const delay = attempt >= 3 ? 30000 : wakeRecoveryDelay(attempt);
    transitionHandsFreeState({ type: 'wake-released' });
    transitionHandsFreeState({ type: 'recoverable-error', message: reason });
    recordVoiceDiagnostic('wake-recovery', reason + ' · retry ' + (attempt + 1) + ' in ' + delay + ' ms');
    logSpeechDiagnostic('wake_recovery_scheduled', { attempt: attempt + 1, delayMs: delay, reason });
    voiceController.requestWake(delay, canResumeWake, () => { void wakeResumeRef.current(); });
  }, [canResumeWake, recordVoiceDiagnostic, transitionHandsFreeState, voiceController]);

  const pauseWakeForSpeech = async () => {
    if (voiceSessionActive.current || handsFreeStateRef.current.micOwner === 'command-recognizer') return false;
    voiceController.cancelWake();
    const needsStop = wakeStartInFlight.current || handsFreeStateRef.current.micOwner === 'wake-detector' || voiceController.phase === 'release-failed';
    const stopping = needsStop ? stopWakeCapture() : voiceController.stopping;
    const generation = voiceController.generation;
    try { await stopping; }
    catch {
      if (generation === voiceController.generation) scheduleWakeRecovery('wake-microphone-release-failed');
      return false;
    }
    if (generation !== voiceController.generation || !appForegroundRef.current) return false;
    voiceController.cancelWake();
    transitionHandsFreeState({ type: 'wake-released' });
    transitionHandsFreeState({ type: 'speaking' });
    return true;
  };

  const focusElement = useCallback((target: { current: unknown } | null) => {
    requestAnimationFrame(() => {
      const handle = target?.current ? findNodeHandle(target.current as never) : null;
      if (typeof handle === 'number') AccessibilityInfo.setAccessibilityFocus(handle);
    });
  }, []);
  const announce = useCallback((message: string, target: { current: unknown } | null = null) => {
    AccessibilityInfo.announceForAccessibility(message);
    if (target) focusElement(target);
  }, [focusElement]);
  const beginOperation = (message: string) => {
    if (operationInFlight.current || automaticDocumentCapture.current) return false;
    operationInFlight.current = true;
    suppressNextSpeech.current = false;
    setBusy(true);
    setError('');
    announce(message);
    return true;
  };
  const finishOperation = (message?: string, target: { current: unknown } | null = null) => {
    operationInFlight.current = false;
    setBusy(false);
    if (message) announce(message, target);
    if (['INITIALIZING', 'SUSPENDED'].includes(handsFreeStateRef.current.state) && !voiceController.hasWakeRequest()) scheduleWakeResume();
    voiceController.pump();
  };

  const recoveryError = (err: unknown, fallback: string) => recoveryMessage(err, language) || (err instanceof Error ? err.message : fallback);

  const speakVoiceText = async (message: string, spokenLanguage: Language = language) => {
    if (suppressNextSpeech.current) {
      suppressNextSpeech.current = false;
      setVoiceInteractionState('idle');
      recordVoiceDiagnostic('response-end', 'Playback suppressed.');
      return;
    }
    if (!await pauseWakeForSpeech()) return;
    const generation = voiceController.generation;
    const screenReaderEnabled = await AccessibilityInfo.isScreenReaderEnabled().catch(() => false);
    if (generation !== voiceController.generation || !appForegroundRef.current) return;
    if (screenReaderEnabled) {
      if (handsFreeEnabledRef.current) transitionHandsFreeState({ type: 'speaking' });
      announce(message);
      recordVoiceDiagnostic('response-start', 'Sent to the screen reader.');
      setVoiceInteractionState('idle');
      scheduleWakeResume(message, true);
      return;
    }
    const token = ++speechToken.current;
    await Speech.stop().catch(() => {});
    if (token !== speechToken.current || generation !== voiceController.generation || !appForegroundRef.current) return;
    if (handsFreeEnabledRef.current) transitionHandsFreeState({ type: 'speaking' });
    setVoiceInteractionState('speaking');
    speakForLanguage(message, {
      language: spokenLanguage === 'fr' ? 'fr-FR' : 'en-US', rate: 0.9,
      onDone: () => { if (speechToken.current === token) { recordVoiceDiagnostic('response-end', 'Playback finished.'); setVoiceInteractionState('idle'); if (generation === voiceController.generation) scheduleWakeResume(); } },
      onStopped: () => { if (speechToken.current === token) { recordVoiceDiagnostic('response-end', 'Playback stopped.'); setVoiceInteractionState('idle'); if (generation === voiceController.generation) scheduleWakeResume(); } },
      onError: () => { if (speechToken.current === token) { recordVoiceDiagnostic('error', 'Text-to-speech playback failed.'); setVoiceInteractionState('error', t.voiceError); if (generation === voiceController.generation) scheduleWakeResume(); } },
    });
  };
  useEffect(() => { voiceFeedbackRef.current = speakVoiceText; });

  const documentGuidanceText = (issue: string) => ({
    lowLight: t.documentLowLight, washedOut: t.documentWashedOut, blur: t.documentBlur,
    smallText: t.documentMoveCloser, edgeText: t.documentEdge, noText: t.documentNoText,
    holdSteady: t.documentHoldSteady, moving: t.documentHoldSteady, unavailable: t.documentUnavailable,
    textDetected: t.documentReady,
  }[issue] || t.documentUnavailable);

  const announceEnvironmentalMessage = async (message: string): Promise<boolean> => {
    if (!environmentalAwarenessEnabled || environmentalAnnouncementPending.current) return false;
    environmentalAnnouncementPending.current = true;
    let playbackStarted = false;
    let completed = false;
    let releaseTimer: ReturnType<typeof setTimeout> | undefined;
    const release = () => {
      if (completed) return;
      completed = true;
      if (releaseTimer) clearTimeout(releaseTimer);
      environmentalAnnouncementPending.current = false;
    };
    try {
      const screenReaderEnabled = await AccessibilityInfo.isScreenReaderEnabled().catch(() => false);
      if (!environmentalAwarenessEnabled || voiceStateRef.current.state === 'listening' || shouldPauseEnvironmentalAnnouncement(handsFreeStateRef.current)) { setEnvironmentalSpeechStatus(t.environmentalSpeechQueued); return false; }
      if (screenReaderEnabled) {
        if (!await pauseWakeForSpeech()) { release(); return false; }
        announce(message);
        setEnvironmentalSpeechStatus(t.environmentalSpeechSpeaking);
        setTimeout(() => { setEnvironmentalSpeechStatus(t.environmentalSpeechIdle); scheduleWakeResume(message, true); }, 2500);
        return true;
      }
      if (await Speech.isSpeakingAsync().catch(() => false)) { setEnvironmentalSpeechStatus(t.environmentalSpeechQueued); return false; }
      if (!await pauseWakeForSpeech()) { release(); return false; }
      releaseTimer = setTimeout(release, 12000);
      setEnvironmentalSpeechStatus(t.environmentalSpeechSpeaking);
      environmentalSpeechActive.current = true;
      speakForLanguage(message, {
        language: language === 'fr' ? 'fr-FR' : 'en-US',
        rate: 0.88,
        onDone: () => { environmentalSpeechActive.current = false; setEnvironmentalSpeechStatus(t.environmentalSpeechIdle); release(); scheduleWakeResume(); },
        onStopped: () => { environmentalSpeechActive.current = false; setEnvironmentalSpeechStatus(t.environmentalSpeechIdle); release(); scheduleWakeResume(); },
        onError: () => { environmentalSpeechActive.current = false; setEnvironmentalSpeechStatus(t.environmentalSpeechIdle); release(); scheduleWakeResume(); },
      });
      playbackStarted = true;
      return true;
    } catch {
      return false;
    } finally {
      if (!playbackStarted) release();
    }
  };

  const environmentalObjectLabel = (label: string) => {
    if (language === 'en') return label;
    const french: Record<string, string> = {
      person: 'personne', bicycle: 'vélo', car: 'voiture', motorcycle: 'moto', airplane: 'avion', bus: 'bus', train: 'train', truck: 'camion', boat: 'bateau',
      'traffic light': 'feu de circulation', 'stop sign': 'panneau stop', bench: 'banc', bird: 'oiseau', cat: 'chat', dog: 'chien', horse: 'cheval', sheep: 'mouton', cow: 'vache', elephant: 'éléphant', bear: 'ours', zebra: 'zèbre', giraffe: 'girafe',
      backpack: 'sac à dos', umbrella: 'parapluie', handbag: 'sac à main', suitcase: 'valise', 'sports ball': 'ballon', bottle: 'bouteille', 'wine glass': 'verre à vin', cup: 'tasse', fork: 'fourchette', knife: 'couteau', spoon: 'cuillère', bowl: 'bol',
      banana: 'banane', apple: 'pomme', sandwich: 'sandwich', orange: 'orange', broccoli: 'brocoli', carrot: 'carotte', pizza: 'pizza', donut: 'beignet', cake: 'gâteau', chair: 'chaise', couch: 'canapé', 'dining table': 'table', bed: 'lit', toilet: 'toilettes',
      tv: 'téléviseur', laptop: 'ordinateur portable', mouse: 'souris', remote: 'télécommande', keyboard: 'clavier', 'cell phone': 'téléphone', microwave: 'micro-ondes', oven: 'four', toaster: 'grille-pain', sink: 'évier', refrigerator: 'réfrigérateur', book: 'livre', clock: 'horloge', vase: 'vase', scissors: 'ciseaux', 'teddy bear': 'ours en peluche', toothbrush: 'brosse à dents',
    };
    return french[label.toLowerCase()] || 'objet';
  };

  const handleEnvironmentalDetections = (event: EnvironmentalObjectsDetectedEvent) => {
    if (!environmentalAwarenessEnabled) return;
    const now = monotonicNow();
    const update = trackEnvironmentalDetections(environmentalTracker.current, event.detections, now);
    environmentalTracker.current = update.state;
    setEnvironmentalDetections(update.detections);
    setEnvironmentalFrameSize({ width: event.frameWidth, height: event.frameHeight });
    setEnvironmentalInferenceMs(event.inferenceMs);
    setEnvironmentalStatus(t.environmentalOn);

    if (!environmentalFirstFrame.current) {
      environmentalFirstFrame.current = true;
      if (event.detections.length === 0) void announceEnvironmentalMessage(t.environmentalNone);
    }

    const plan = decideEnvironmentalNotifications(environmentalNotificationState.current, update.detections, now, { cooldownMs: environmentalCooldownMs });
    environmentalNotificationState.current = plan.state;
    setEnvironmentalDecisions(plan.decisions.slice(0, 8));
    if (!plan.notification) return;
    const message = formatEnvironmentalNotification(plan.notification, {
      labels: Object.fromEntries([...new Set(plan.notification.items.map((item) => item.label))].map((label) => [label, environmentalObjectLabel(label)])),
      positions: { left: t.environmentPosLeft, center: t.environmentPosCenter, right: t.environmentPosRight },
      framePosition: t.environmentFramePosition, multiple: t.environmentalMultiple,
      possibleObstacle: t.environmentalPossibleObstacle, detected: t.environmentalDetected,
    });
    void announceEnvironmentalMessage(message).then((announced) => {
      if (!announced) return;
      environmentalLastAnnouncement.current = message;
      markEnvironmentalNotificationDelivered(environmentalNotificationState.current, plan.notification!, monotonicNow());
      if (environmentalNotificationState.current.pending.length) setEnvironmentalSpeechStatus(t.environmentalSpeechQueued);
      else setEnvironmentalSpeechStatus(t.environmentalSpeechSpeaking);
    });
  };

  const startEnvironmentalAwareness = () => {
    if (Platform.OS !== 'android') { announce(t.environmentalAndroidOnly); return; }
    if (!permission?.granted) { void requestCameraAccessRef.current(); return; }
    environmentalTracker.current = createEnvironmentalTracker();
    environmentalNotificationState.current = createEnvironmentalNotificationState();
    environmentalFirstFrame.current = false;
    setEnvironmentalDetections([]);
    environmentalNotificationState.current = cancelEnvironmentalNotifications(environmentalNotificationState.current);
    setEnvironmentalSpeechStatus(t.environmentalSpeechIdle);
    setEnvironmentalStatus(t.environmentalStarting);
    setEnvironmentalAwarenessEnabled(true);
    announce(t.environmentalStarting);
  };

  const stopEnvironmentalAwareness = () => {
    setEnvironmentalAwarenessEnabled(false);
    environmentalTracker.current = createEnvironmentalTracker();
    environmentalFirstFrame.current = false;
    setEnvironmentalDetections([]);
    environmentalNotificationState.current = cancelEnvironmentalNotifications(environmentalNotificationState.current);
    if (environmentalSpeechActive.current) Speech.stop();
    setEnvironmentalSpeechStatus(t.environmentalSpeechIdle);
    setEnvironmentalStatus(t.environmentalOff);
    announce(t.environmentalOff);
  };

  const speakCameraGuidance = async (message: string) => {
    const generation = ++cameraSpeechGeneration.current;
    if (!await pauseWakeForSpeech()) return;
    Speech.stop();
    for (let attempt = 0; attempt < 12 && await Speech.isSpeakingAsync().catch(() => false); attempt += 1) await new Promise((resolve) => setTimeout(resolve, 70));
    if (generation !== cameraSpeechGeneration.current) return;
    const screenReaderEnabled = await AccessibilityInfo.isScreenReaderEnabled().catch(() => false);
    if (screenReaderEnabled) { announce(message); scheduleWakeResume(message, true); return; }
    await new Promise<void>((resolve) => {
      let finished = false;
      const complete = () => { if (!finished) { finished = true; clearTimeout(timer); resolve(); } };
      const timer = setTimeout(complete, 5000);
      try { speakForLanguage(message, { language: language === 'fr' ? 'fr-FR' : 'en-US', rate: 0.88, onDone: complete, onStopped: complete, onError: complete }); }
      catch { complete(); }
    });
    scheduleWakeResume();
  };

  const announceCameraGuidance = async (key: string, message: string, force = false) => {
    const now = monotonicNow();
    if (!force && lastCameraGuidance.current.key === key && now - lastCameraGuidance.current.spokenAt < AUTO_GUIDANCE_REPEAT_MS) return;
    lastCameraGuidance.current = { key, spokenAt: now };
    setAutoGuidanceMessage(message);
    await speakCameraGuidance(message);
  };

  useEffect(() => {
    if (!error) return;
    if (!appActive || voiceStateRef.current.state === 'listening') {
      AccessibilityInfo.announceForAccessibility(error);
      return;
    }
    void voiceFeedbackRef.current(error.slice(0, 240));
  }, [error, appActive]);

  useEffect(() => () => {
    api.current.cancelPending();
    clearVoiceTimers();
    try { ExpoSpeechRecognitionModule.abort(); } catch { /* Native module may already be released. */ }
    void stopWakeCapture().catch(() => {});
    handsFreeEnabledRef.current = false;
    voiceController.cancelWake();
    clearTrackedPlayback(false);
    Speech.stop();
    automaticDocumentCapture.current = false;
    removeTemporaryCapture(lastCapture.current?.uri);
  }, [clearTrackedPlayback, clearVoiceTimers, stopWakeCapture, voiceController]);

  const navigate = (next: typeof tab) => {
    if (next !== 'read') cameraReadyRef.current = false;
    if (next !== 'read' && environmentalAwarenessEnabled) stopEnvironmentalAwareness();
    if (automaticDocumentCapture.current) {
      automaticDocumentCapture.current = false;
      automaticCaptureStartedAt.current = monotonicNow();
      cameraSpeechGeneration.current += 1;
      Speech.stop();
      setAutoGuidanceStatus('cancelled');
    }
    navigationFocusPending.current = true;
    setTab(next);
  };

  useEffect(() => {
    if (!navigationFocusPending.current) return;
    navigationFocusPending.current = false;
    focusElement(tab === 'memories' ? memoryHeadingRef : tab === 'diagnostics' ? diagnosticsHeadingRef : tab === 'settings' ? settingsHeadingRef : readButtonRef);
  }, [focusElement, tab]);

  useEffect(() => {
    loadConnectionSettings().then((saved) => {
      if (saved) { setServerUrl(saved.baseUrl); setRoomToken(saved.roomToken); setHasSettings(true); api.current.configure(saved).catch(() => {}); }
    }).catch(() => setServiceStatus(''));
  }, []);

  useEffect(() => {
    if (Platform.OS !== 'android' || !nativeWakeDetector) return;
    const emitter = new NativeEventEmitter(nativeWakeDetector);
    const prefix = offlineWhisper ? 'OrayaWhisper' : 'OrayaWakeWord';
    const subscription = emitter.addListener(prefix + 'Event', (payload) => {
      const event = payload as NativeVoiceEvent;
      if (event.sessionId !== voiceController.generation) return;
      if (event.type === 'wake-transcript') {
        if (voiceTranscriptDiagnosticsRef.current) {
          recordVoiceDiagnostic('wake-transcript', event.transcript ? 'Wake candidate' : 'Audio captured, Whisper returned empty.', event.transcript);
        }
        return;
      }
      if (event.type === 'level') {
        if (voiceDiagnosticsEnabledRef.current && typeof event.rms === 'number' && typeof event.peak === 'number' && typeof event.samplesReceived === 'number') {
          setMicrophoneLevel({ rms: event.rms, peak: event.peak, samplesReceived: event.samplesReceived });
        }
        return;
      }
      void wakeEventHandlerRef.current(event);
    });
    const status = emitter.addListener(prefix + 'Status', (payload) => {
      const event = payload as { sessionId: number; type: string; engine?: string; code?: string; elapsedMs?: number; endpointMs?: number; captureMs?: number; voicedMs?: number };
      if (event.sessionId === voiceController.generation) {
        const timing = typeof event.elapsedMs === 'number' ? [event.elapsedMs + ' ms inference'] : [];
        if (typeof event.endpointMs === 'number') timing.push(event.endpointMs + ' ms since last detected speech');
        if (typeof event.captureMs === 'number') timing.push(event.captureMs + ' ms captured');
        if (typeof event.voicedMs === 'number') timing.push(event.voicedMs + ' ms voiced');
        recordVoiceDiagnostic(event.type, [event.engine, event.code, ...timing].filter(Boolean).join(' · '));
      }
    });
    return () => { subscription.remove(); status.remove(); };
  }, [recordVoiceDiagnostic, voiceController]);

  const connectServices = async () => {
    if (!beginOperation(t.connecting)) return;
    setServiceStatus('');
    let connected = false;
    try {
      const settings: ConnectionSettings = { baseUrl: normalizeBaseUrl(serverUrl), roomToken: roomToken.trim() };
      await saveConnectionSettings(settings);
      setHasSettings(true);
      await api.current.configure(settings);
      await api.current.join();
      setServiceConnected(true);
      setServiceStatus(t.serverConnected);
      connected = true;
      try {
        const restored = await api.current.json<{ generation: number }>('/api/memory/recover', {});
        setMemoryGeneration(restored.generation);
      } catch {
        setMemoryGeneration(null);
      }
      try {
        const hosted = await api.current.json<{ configured?: boolean; consent?: boolean; provider?: string }>('/api/visual-config', {});
        setGeminiConfigured(!!hosted.configured && hosted.provider === 'Gemini');
        setGeminiAllowed(!!hosted.consent);
      } catch {
        setGeminiConfigured(false); setGeminiAllowed(false);
      }
    } catch {
      setServiceConnected(false);
      setServiceStatus(t.serverDisconnected); setError(t.connectError);
    } finally { finishOperation(connected ? t.connectComplete : undefined, serviceStatusRef); }
  };

  const disconnectServices = async () => {
    if (!beginOperation(t.busy)) return;
    try {
      await api.current.leave();
      setServiceConnected(false);
      setServiceStatus(t.serverDisconnected); setMemoryEnabled(false); setMemoryGeneration(null); setGeminiAllowed(false);
      finishOperation(t.disconnectComplete, serviceStatusRef);
    } catch (err) {
      setError(recoveryError(err, t.connectError));
      finishOperation();
    }
  };

  const setMemoryConsent = async (enabled: boolean) => {
    if (!api.current.connected) { setError(t.serverDisconnected); return; }
    if (!beginOperation(t.busy)) return;
    try {
      const result = await api.current.json<{ enabled: boolean; generation: number }>('/api/memory/control', { enabled });
      setMemoryEnabled(result.enabled); setMemoryGeneration(result.generation);
      finishOperation(result.enabled ? t.memoryEnabled : t.memoryDisabled, memoryConsentButtonRef);
    } catch (err) { setError(recoveryError(err, t.serverDisconnected)); }
    finally { finishOperation(); }
  };

  const setGeminiConsent = async (enabled: boolean) => {
    if (!api.current.connected) { setError(t.serverDisconnected); return; }
    if (!beginOperation(t.busy)) return;
    try {
      const result = await api.current.json<{ configured?: boolean; consent?: boolean; provider?: string }>('/api/visual-consent', { enabled, provider: 'Gemini' });
      setGeminiConfigured(!!result.configured && result.provider === 'Gemini'); setGeminiAllowed(!!result.consent && result.provider === 'Gemini');
      finishOperation(result.consent ? t.geminiAllowed : t.geminiWithdrawn, geminiConsentButtonRef);
    } catch (err) { setError(recoveryError(err, t.noProvider)); }
    finally { finishOperation(); }
  };

  const searchMemories = async () => {
    if (!api.current.connected) { setError(t.serverDisconnected); return; }
    if (!beginOperation(t.searching)) return;
    try {
      const result = await api.current.json<{ entries: typeof memories }>('/api/memory/retrieve', {
        mode: 'search', keyword: memoryQuery, start: null, end: null, anchor: null, cursor: null,
      });
      setMemories(result.entries || []);
      finishOperation(t.memoriesComplete, memoryHeadingRef);
    } catch (err) { setError(recoveryError(err, t.serverDisconnected)); }
    finally { finishOperation(); }
  };

  const searchSemantic = async () => {
    if (!api.current.connected) { setError(t.serverDisconnected); return; }
    if (!beginOperation(t.searching)) return;
    try {
      const result = await api.current.json<{ entries: typeof memories }>('/api/semantic/search', {
        query: memoryQuery, start: null, end: null, anchor: null, cursor: null,
      });
      setMemories(result.entries || []);
      finishOperation(t.memoriesComplete, memoryHeadingRef);
    } catch (err) { setError(recoveryError(err, t.serverDisconnected)); }
    finally { finishOperation(); }
  };

  const captureAndAsk = async (prompt = question.trim(), describe = false, statusMessage?: string, spokenRequest = false) => {
    if (!beginOperation(statusMessage || (describe ? t.describing : t.asking))) {
      if (spokenRequest) await speakVoiceText(t.busy);
      return false;
    }
    let complete = false;
    let screenReaderEnabled = false;
    let failureStage = 'camera';
    try {
      if (!permission?.granted) throw new Error(t.permission);
      if (!camera.current) throw new Error(t.cameraError);
      failureStage = 'backend';
      if (!api.current.connected) throw new Error(t.serverDisconnected);
      if (!geminiAllowed) throw new Error(geminiConfigured ? t.geminiConsentRequired : t.noProvider);
      failureStage = 'command';
      if (!prompt.trim()) throw new Error(t.questionRequired);
      failureStage = 'camera';
      setAnswer('');
      const photo = await withTimeout(camera.current.takePictureAsync({ quality: 0.9, exif: false }), 10000, t.cameraError);
      if (!photo?.uri) throw new Error(t.cameraError);
      const image = await prepareUploadImage(photo.uri);
      const observation = newRequestId();
      const capturedAt = new Date().toISOString();
      removeTemporaryCapture(lastCapture.current?.uri);
      lastCapture.current = { uri: photo.uri, capturedAt, observation, saved: false };
      lastVisualObservation.current = null;
      failureStage = 'backend';
      const result = await api.current.upload<{ answer: string; status: string; visual_observations?: { object: string; location: string; evidence: string }[] }>('/api/visual-answer', image, {
        'Content-Type': image.type || 'image/jpeg', 'X-Oraya-Request': observation,
        'X-Oraya-Captured-At': capturedAt, 'X-Oraya-Question': encodeURIComponent(prompt.trim()),
        'X-Oraya-Language': language,
      });
      if (result.status !== 'answered' || !result.answer) throw new Error(t.answerError);
      lastVisualObservation.current = { observation, description: result.answer, objects: result.visual_observations || [], saved: false };
      setAnswer(result.answer);
      screenReaderEnabled = await AccessibilityInfo.isScreenReaderEnabled().catch(() => false);
      if (spokenRequest) await speakVoiceText(result.answer);
      else if (!screenReaderEnabled) {
        if (await pauseWakeForSpeech()) {
          Speech.stop();
          if (handsFreeEnabledRef.current) transitionHandsFreeState({ type: 'speaking' });
          speakForLanguage(result.answer, { language: language === 'fr' ? 'fr-FR' : 'en-US', rate: 0.9, ...wakeResumeAfterPlayback() });
        }
      } else if (handsFreeEnabledRef.current) {
        if (!await pauseWakeForSpeech()) return false;
        transitionHandsFreeState({ type: 'speaking' });
        scheduleWakeResume(result.answer, true);
      }
      complete = true;
    } catch (err) {
      const message = recoveryError(err, t.noProvider);
      if (spokenRequest) {
        const code = err instanceof OrayaRequestError && /^[a-z0-9_-]{1,64}$/i.test(err.code) ? err.code : failureStage + '_request_failed';
        recordVoiceDiagnostic(failureStage + '-error', code);
        await speakVoiceText(message);
      } else setError(message);
    }
    finally { finishOperation(complete && !spokenRequest ? t.answerComplete : undefined, complete && screenReaderEnabled && !spokenRequest ? answerRef : null); }
    return complete;
  };

  const scan = async (speakResult = false, preparedCapture?: PreparedDocumentCapture & { automatic?: boolean }) => {
    if (!beginOperation(t.reading)) return false;
    let complete = false;
    try {
      if (!permission?.granted) throw new Error(t.permission);
      if (!camera.current) throw new Error(t.cameraError);
      setText('');
      setHasReadText(false);
      const photo = preparedCapture?.photo || await camera.current.takePictureAsync({ quality: 0.9, exif: false });
      if (!photo?.uri) throw new Error('No captured image');
      const capturedAt = preparedCapture?.capturedAt || new Date().toISOString();
      removeTemporaryCapture(lastCapture.current?.uri);
      const captured = { uri: photo.uri, capturedAt, observation: null as string | null, saved: false };
      lastCapture.current = captured;
      let local: OcrResult;
      let qualityMetrics: ReturnType<typeof measurePixels> | null;
      if (preparedCapture) { local = preparedCapture.local; qualityMetrics = preparedCapture.metrics; }
      else [local, qualityMetrics] = await withTimeout(Promise.all([recognizeText(photo.uri), inspectImagePixels(photo.uri)]), 20000, t.ocrError);
      const assessment = preparedCapture?.assessment || assessDocument({ metrics: qualityMetrics, text: local.text, blocks: local.blocks, imageWidth: photo.width, imageHeight: photo.height });
      let recognized = local.text.trim();
      if (api.current.connected && memoryEnabled && memoryGeneration !== null) {
        try {
          const image = await prepareUploadImage(photo.uri);
          const observation = newRequestId();
          captured.observation = observation;
          const stored = await api.current.upload<{ raw_text: string; status: string; memory?: { status: string } }>('/api/read-text', image, {
            'Content-Type': image.type || 'image/jpeg', 'X-Oraya-Request': observation,
            'X-Oraya-Captured-At': capturedAt, 'X-Oraya-Memory-Generation': String(memoryGeneration),
          });
          recognized = stored.raw_text?.trim() || recognized;
          if (stored.memory?.status === 'ready') {
            await api.current.json('/api/memory/save', { observation, generation: memoryGeneration });
            captured.saved = true;
          } else setError(t.memorySaveFailed);
        } catch (err) {
          setError(recoveryError(err, t.memorySaveFailed));
        }
      }
      setText(recognized);
      setHasReadText(true);
      await announceCameraGuidance(preparedCapture?.automatic ? 'captured' : assessment.issue, preparedCapture?.automatic ? t.documentCaptured : documentGuidanceText(assessment.issue), true);
      if (speakResult && recognized) {
        const screenReaderEnabled = await AccessibilityInfo.isScreenReaderEnabled().catch(() => false);
        if (screenReaderEnabled) {
          if (!await pauseWakeForSpeech()) return false;
          announce(recognized, resultRef);
          scheduleWakeResume(recognized, true);
        }
        else await speakVoiceText(recognized);
      } else if (speakResult) {
        await speakVoiceText(t.empty);
      }
      complete = true;
    } catch (err) { setError(recoveryError(err, t.ocrError)); }
    finally { finishOperation(complete ? t.readComplete : undefined, complete ? resultRef : null); }
    return complete;
  };

  const cancelAutomaticDocumentCapture = async (announceCancellation = true) => {
    if (!automaticDocumentCapture.current) return;
    automaticDocumentCapture.current = false;
    automaticCaptureStartedAt.current = monotonicNow();
    setAutoGuidanceStatus('cancelled');
    if (announceCancellation) await announceCameraGuidance('cancelled', t.documentCancelled, true);
  };

  const startAutomaticDocumentCapture = async () => {
    if (automaticDocumentCapture.current || operationInFlight.current) return;
    const now = monotonicNow();
    if (now - automaticCaptureStartedAt.current < AUTO_CAPTURE_COOLDOWN_MS) {
      await announceCameraGuidance('cooldown', t.documentCooldown, true);
      return;
    }
    if (!permission?.granted) { await requestCameraAccess(); return; }
    if (!camera.current || !cameraReadyRef.current) {
      await announceCameraGuidance('unavailable', t.cameraError, true);
      return;
    }

    automaticCaptureStartedAt.current = now;
    automaticDocumentCapture.current = true;
    setAutoGuidanceStatus('searching');
    await announceCameraGuidance('searching', t.documentAutoSearching, true);
    let previousAssessment: ReturnType<typeof assessDocument> | null = null;
    let stableSamples = 0;
    let lastIssue = 'noText';

    for (let sampleIndex = 0; sampleIndex < AUTO_SAMPLE_LIMIT && automaticDocumentCapture.current; sampleIndex += 1) {
      let photo: CameraCapturedPicture | null = null;
      let retained = false;
      try {
        photo = await withTimeout(camera.current.takePictureAsync({ quality: 0.9, exif: false }), 10000, t.cameraError);
        if (!photo?.uri) throw new Error(t.cameraError);
        const capturedAt = new Date().toISOString();
        const [local, metrics] = await withTimeout(Promise.all([recognizeText(photo.uri), inspectImagePixels(photo.uri)]), 20000, t.ocrError);
        if (!automaticDocumentCapture.current) break;
        const assessment = assessDocument({ metrics, text: local.text, blocks: local.blocks, imageWidth: photo.width, imageHeight: photo.height });
        if (!assessment.captureReady) {
          lastIssue = assessment.issue;
          previousAssessment = null;
          stableSamples = 0;
          await announceCameraGuidance(lastIssue, documentGuidanceText(lastIssue));
        } else {
          const readiness = automaticCaptureState(previousAssessment, assessment, stableSamples);
          previousAssessment = assessment;
          stableSamples = readiness.stableSamples;
          if (readiness.issue === 'moving' || readiness.issue === 'holdSteady') {
            lastIssue = 'holdSteady';
            await announceCameraGuidance(lastIssue, documentGuidanceText(lastIssue));
          } else if (stableSamples === 1) {
            lastIssue = 'textDetected';
            await announceCameraGuidance(lastIssue, documentGuidanceText(lastIssue));
          }
          if (readiness.capture) {
            automaticDocumentCapture.current = false;
            automaticCaptureStartedAt.current = monotonicNow();
            setAutoGuidanceStatus('captured');
            retained = true;
            const completed = await scan(true, { photo, capturedAt, local, metrics, assessment, automatic: true });
            if (!completed) {
              removeTemporaryCapture(photo.uri);
              setAutoGuidanceStatus('error');
            }
            return;
          }
        }
      } catch {
        if (automaticDocumentCapture.current) {
          lastIssue = 'unavailable';
          await announceCameraGuidance(lastIssue, documentGuidanceText(lastIssue));
        }
      } finally {
        if (!retained && photo?.uri) removeTemporaryCapture(photo.uri);
      }
      if (automaticDocumentCapture.current) await new Promise((resolve) => setTimeout(resolve, AUTO_SAMPLE_PAUSE_MS));
    }

    if (automaticDocumentCapture.current) {
      automaticDocumentCapture.current = false;
      automaticCaptureStartedAt.current = monotonicNow();
      setAutoGuidanceStatus('error');
      await announceCameraGuidance(lastIssue, documentGuidanceText(lastIssue));
    }
  };

  const startConnectedDemo = async () => {
    if (!api.current.hasSettings) { setError(t.serverDisconnected); navigate('settings'); return; }
    if (!beginOperation(t.openingViewer)) return;
    try {
      setPhoneMode((current) => selectPhoneMode(current, 'connected'));
      await api.current.leave();
      setServiceConnected(false);
      const base = normalizeBaseUrl(serverUrl);
      restoreForegroundFocus.current = viewerButtonRef;
      await Linking.openURL(`${base}/phone?room=${encodeURIComponent(roomToken.trim())}&simple=1`);
      finishOperation(t.viewerOpened);
    } catch { restoreForegroundFocus.current = null; setError(t.viewerOpenError); finishOperation(); }
  };

  const speak = async () => {
    if (!text) return;
    if (await AccessibilityInfo.isScreenReaderEnabled().catch(() => false)) {
      if (!await pauseWakeForSpeech()) return;
      announce(t.speakingText, resultRef);
      scheduleWakeResume(text, true);
      return;
    }
    if (!await pauseWakeForSpeech()) return;
    Speech.stop();
    transitionHandsFreeState({ type: 'speaking' });
    speakForLanguage(text, { language: language === 'fr' ? 'fr-FR' : 'en-US', rate: 0.9, ...wakeResumeAfterPlayback() });
    announce(t.speakingText);
  };

  const repeatLastAnswer = async () => {
    const repeatText = answer || environmentalLastAnnouncement.current;
    if (!repeatText) return;
    if (await AccessibilityInfo.isScreenReaderEnabled().catch(() => false)) {
      if (!await pauseWakeForSpeech()) return;
      announce(answer ? t.repeatingAnswer : repeatText, answer ? answerRef : null);
      scheduleWakeResume(repeatText, true);
      return;
    }
    if (!await pauseWakeForSpeech()) return;
    Speech.stop();
    transitionHandsFreeState({ type: 'speaking' });
    speakForLanguage(repeatText, { language: language === 'fr' ? 'fr-FR' : 'en-US', rate: 0.9, ...wakeResumeAfterPlayback() });
    announce(answer ? t.repeatingAnswer : repeatText);
  };

  const stopSpeaking = async () => {
    if (activePlaybackId.current === null) return;
    await Speech.stop().catch(() => {});
    if (await Speech.isSpeakingAsync().catch(() => false)) return;
    clearTrackedPlayback();
    environmentalNotificationState.current = cancelEnvironmentalNotifications(environmentalNotificationState.current);
    setEnvironmentalSpeechStatus(t.environmentalSpeechIdle);
    if (voiceStateRef.current.state === 'speaking') setVoiceInteractionState('cancelled');
    announce(t.speechStopped);
    scheduleWakeResume();
  };

  const cancelVoiceCommand = (reason = 'user-cancelled') => {
    if (!voiceSessionActive.current) return;
    const metrics = voiceRecognitionMetrics.current;
    logSpeechDiagnostic('recognition_cancel_requested', { session: metrics.session, elapsedMs: metrics.requestedAt ? Date.now() - metrics.requestedAt : 0 });
    metrics.stopReason = reason;
    voiceTranscript.current = '';
    voiceCancelled.current = true;
    voiceSessionActive.current = false;
    setManualCommand(false);
    clearVoiceTimers();
    if (offlineVoiceSession.current !== null) {
      offlineVoiceSession.current = null;
      const stopping = stopWakeCapture();
      const generation = voiceController.generation;
      void stopping.then(() => {
        if (generation !== voiceController.generation) return;
        setCommandAudio('closed');
        transitionHandsFreeState({ type: 'command-ended' });
        scheduleWakeResume();
      }).catch(() => {
        if (generation !== voiceController.generation) return;
        setCommandAudio('closed');
        transitionHandsFreeState({ type: 'command-ended' });
        transitionHandsFreeState({ type: 'recoverable-error', message: 'whisper_microphone_release_timeout' });
        scheduleWakeRecovery('whisper_microphone_release_timeout');
      });
    } else ExpoSpeechRecognitionModule.abort();
    setVoiceInteractionState('cancelled', t.voiceCancelled);
  };

  const startWakeListening = async (announceReady = false) => {
    if (Platform.OS !== 'android' || !nativeWakeDetector || wakeStartInFlight.current || !handsFreeEnabledRef.current || !appForegroundRef.current || voiceController.hasWakeRequest()) return;
    if (!shouldResumeWake(handsFreeStateRef.current, { appForeground: true, permissionGranted: true, explicitConsent: handsFreeEnabledRef.current })) return;
    if (!canResumeWake()) {
      scheduleWakeResume();
      return;
    }
    wakeStartInFlight.current = true;
    const sessionId = voiceController.begin(false);
    const isCurrent = () => sessionId === voiceController.generation && handsFreeEnabledRef.current && appForegroundRef.current;
    transitionHandsFreeState({ type: 'prepare' });
    let errorCode = 'wake_permission_check_failed';
    try {
      const permission = await wakePermission(isCurrent, wakePermissionRetry.current);
      if (!isCurrent()) return;
      wakePermissionRetry.current = false;
      if (permission === 'deferred') return;
      if (permission !== PermissionsAndroid.RESULTS.GRANTED) {
        handsFreeEnabledRef.current = false;
        setMicrophoneSettingsRequired(true);
        transitionHandsFreeState({ type: 'permission-denied' });
        announce(t.microphoneDenied);
        return;
      }
      setMicrophoneSettingsRequired(false);
      setVoiceEnabled(true);
      errorCode = 'wake_capture_start_failed';
      await voiceController.stopping;
      if (!isCurrent()) return;
      if (voiceStartInFlight.current || operationInFlight.current || voiceSessionActive.current || voiceFinalizing.current || pendingPlayback.current.size > 0) {
        scheduleWakeResume();
        return;
      }
      const opening = offlineWhisper
        ? offlineWhisper.start(sessionId, language, whisperModel, false, whisperSilenceMs)
        : NativeModules.OrayaWakeWord.start(sessionId);
      const status = await withTimeout(opening, 15000, 'Wake detector startup timed out');
      if (!isCurrent()) return;
      if (!voiceController.confirm(sessionId, status)) throw new Error('Wake capture did not confirm audio');
      handsFreeRecoveryAttempts.current = 0;
      if (handsFreeStateRef.current.cycle > 1 || handsFreeStateRef.current.session > 0) {
        recordVoiceDiagnostic('wake-resumed', 'Native recorder delivered wake samples.');
      }
      transitionHandsFreeState({ type: 'ready' });
      recordVoiceDiagnostic('wake-listening', offlineWhisper ? 'Whisper recorder active, samples confirmed.' : 'sherpa-onnx recorder active, samples confirmed.');
      for (const event of voiceController.takeBuffered(sessionId)) void wakeEventHandlerRef.current(event);
      if (announceReady) announce(t.handsFreeListening);
    } catch (error) {
      if (!isCurrent()) return;
      const nativeCode = (error as { code?: string } | null)?.code;
      const code = nativeCode === 'timeout' ? 'wake_start_timeout' : nativeCode || errorCode;
      console.warn('[OrayaWakeWord] initialization-failed code=' + code + ' audio_saved=false');
      if (code === 'wake_permission_required') {
        handsFreeEnabledRef.current = false;
        setMicrophoneSettingsRequired(true);
        transitionHandsFreeState({ type: 'permission-denied' });
        announce(t.microphoneDenied);
      } else {
        const stopping = stopWakeCapture();
        const generation = voiceController.generation;
        try { await stopping; } catch { /* A retry checks for any worker still releasing the recorder. */ }
        if (generation === voiceController.generation) scheduleWakeRecovery(code);
      }
    } finally {
      wakeStartInFlight.current = false;
      if (!isCurrent() && ['INITIALIZING', 'SUSPENDED'].includes(handsFreeStateRef.current.state) && !voiceController.hasWakeRequest()) scheduleWakeResume();
      voiceController.pump();
    }
  };

  const enableHandsFree = async (userInitiated = true) => {
    if (Platform.OS !== 'android' || !nativeWakeDetector) return;
    if (!userInitiated && handsFreeUserPaused.current) return;
    if (!handsFreeEnabledRef.current) {
      handsFreeUserPaused.current = false;
      wakePermissionRetry.current = userInitiated;
      handsFreeEnabledRef.current = true;
      handsFreeRecoveryAttempts.current = 0;
      transitionHandsFreeState({ type: 'enable' });
    }
    await startWakeListening(userInitiated);
  };

  const disableHandsFree = async (message: string = t.handsFreeOff, userInitiated = true) => {
    handsFreeUserPaused.current = userInitiated;
    handsFreeEnabledRef.current = false;
    wakePermissionRetry.current = false;
    voiceController.cancelWake();
    transitionHandsFreeState({ type: userInitiated ? 'disable' : 'timeout' });
    const stopping = stopWakeCapture();
    const generation = voiceController.generation;
    if (offlineVoiceSession.current !== null) {
      offlineVoiceSession.current = null;
      voiceCancelled.current = true;
      voiceSessionActive.current = false;
      setManualCommand(false);
      clearVoiceTimers();
      setCommandAudio('closed');
      setVoiceInteractionState('cancelled', t.voiceCancelled, false);
    } else if (voiceSessionActive.current) cancelVoiceCommand();
    try {
      await stopping;
      if (generation !== voiceController.generation) return;
      transitionHandsFreeState({ type: 'wake-released' });
      transitionHandsFreeState({ type: 'command-ended' });
      announce(message);
    } catch {
      if (generation === voiceController.generation) {
        transitionHandsFreeState({ type: 'error', message: 'wake_stop_timeout' });
        announce(t.handsFreeFailure);
      }
    }
  };

  const wakeForegroundRef = useRef<() => Promise<void>>(async () => {});
  useEffect(() => {
    wakeResumeRef.current = startWakeListening;
    wakeForegroundRef.current = async () => {
      const state = handsFreeStateRef.current;
      if (handsFreeUserPaused.current || state.state === 'TIMED_OUT') return;
      if (handsFreeEnabledRef.current || state.state === 'INITIALIZING' || state.error === 'permission-denied') {
        await enableHandsFree(false);
      }
    };
  });

  useEffect(() => {
    const subscription = AppState.addEventListener('change', (state) => {
      setAppActive(state === 'active');
      if (state !== 'active' && environmentalAwarenessEnabled) {
        setEnvironmentalAwarenessEnabled(false);
        setEnvironmentalStatus(t.environmentalOff);
        environmentalTracker.current = createEnvironmentalTracker();
        environmentalFirstFrame.current = false;
        setEnvironmentalDetections([]);
        environmentalPausedInBackground.current = true;
      } else if (state === 'active' && environmentalPausedInBackground.current) {
        environmentalPausedInBackground.current = false;
        setEnvironmentalStatus(t.environmentalOff);
        announce(t.environmentalOff);
      }
      appForegroundRef.current = state === 'active';
      if (state !== 'active') {
        if (handsFreeEnabledRef.current || offlineVoiceSession.current !== null) {
          voiceController.cancelWake();
          if (handsFreeEnabledRef.current) transitionHandsFreeState({ type: 'suspend' });
          const hadOfflineCommand = offlineVoiceSession.current !== null;
          offlineVoiceSession.current = null;
          const stopping = stopWakeCapture();
          const generation = voiceController.generation;
          const releaseInterruptedCommand = () => {
            if (generation !== voiceController.generation) return;
            if (hadOfflineCommand) {
              transitionHandsFreeState({ type: 'command-ended' });
              setCommandAudio('closed');
            }
          };
          void stopping.then(() => {
            releaseInterruptedCommand();
            if (hadOfflineCommand && appForegroundRef.current) void wakeForegroundRef.current();
          }).catch(() => {
            releaseInterruptedCommand();
            if (generation === voiceController.generation) scheduleWakeRecovery('whisper_microphone_release_timeout');
          });
        }
        voiceStartCancelled.current = true;
        api.current.cancelPending();
        suppressNextSpeech.current = true;
        speechToken.current += 1;
        clearTrackedPlayback();
        Speech.stop();
        voiceFailureAfterRelease.current = '';
        cameraReadyRef.current = false;
        if (voiceSessionActive.current) {
          voiceCancelled.current = true;
          voiceSessionActive.current = false;
          setManualCommand(false);
          voiceRecognitionMetrics.current.stopReason = 'backgrounded';
          voiceTranscript.current = '';
          clearVoiceTimers();
          if (!offlineWhisper) ExpoSpeechRecognitionModule.abort();
          voiceStateSetterRef.current('cancelled', language === 'fr' ? copy.fr.voiceCancelled : copy.en.voiceCancelled);
        }
      }
      if (state === 'active') void wakeForegroundRef.current();
      if (state !== 'active' && automaticDocumentCapture.current) {
        automaticDocumentCapture.current = false;
        automaticCaptureStartedAt.current = monotonicNow();
        cameraSpeechGeneration.current += 1;
        Speech.stop();
        setAutoGuidanceStatus('cancelled');
      }
      if (state !== 'active') {
        if (operationInFlight.current) announce(language === 'fr' ? 'Demande interrompue en arrière-plan. Revenez ici et relancez-la.' : 'Request interrupted in the background. Return here and start it again.');
        return;
      }
      if (!restoreForegroundFocus.current) return;
      const target = restoreForegroundFocus.current;
      restoreForegroundFocus.current = null;
      announce(t.returnedToOraya, target);
    });
    return () => subscription.remove();
  }, [announce, clearTrackedPlayback, clearVoiceTimers, environmentalAwarenessEnabled, language, scheduleWakeRecovery, stopWakeCapture, transitionHandsFreeState, t.environmentalOff, t.returnedToOraya, voiceController]);

  useEffect(() => {
    appForegroundRef.current = AppState.currentState === 'active';
    if (appForegroundRef.current) void wakeForegroundRef.current();
  }, []);

  const handsFreeTimeoutRef = useRef<() => void>(() => {});
  useEffect(() => { handsFreeTimeoutRef.current = () => { void disableHandsFree(t.handsFreeTimeout, false); }; });
  useEffect(() => {
    if (!handsFreeState.enabled || !appActive || handsFreeTimeoutMs <= 0) return;
    const timer = setTimeout(() => handsFreeTimeoutRef.current(), handsFreeTimeoutMs);
    return () => clearTimeout(timer);
  }, [handsFreeState.enabled, appActive, handsFreeTimeoutMs]);

  const handleNativeWakeEvent = async (event: NativeVoiceEvent) => {
    if (offlineWhisper && (event.type === 'wake' || event.type === 'capture-ended' || event.type === 'command')) {
      if (voiceController.accept(event)) offlineVoiceEventRef.current(event);
      return;
    }
    if (event.sessionId !== voiceController.generation || !handsFreeEnabledRef.current || !appForegroundRef.current) return;
    if (event.type === 'error' || event.type === 'stopped') {
      const code = event.message || 'wake_capture_stopped';
      recordVoiceDiagnostic('error', code);
      transitionHandsFreeState({ type: 'recoverable-error', message: code });
      const stopping = stopWakeCapture();
      const generation = voiceController.generation;
      try { await stopping; } catch { /* Native retries also check for an earlier worker. */ }
      if (generation !== voiceController.generation) return;
      transitionHandsFreeState({ type: 'wake-released' });
      scheduleWakeRecovery(code);
      return;
    }
    if (event.type !== 'wake' || handsFreeStateRef.current.state !== 'WAITING_FOR_WAKE_WORD' || handsFreeStateRef.current.micOwner !== 'wake-detector') return;
    recordVoiceDiagnostic('wake', 'Hey Oraya detected.');
    const previous = handsFreeStateRef.current;
    const detected = transitionHandsFreeState({ type: 'wake', cooldownMs: 1500 }) !== previous;
    const stopping = stopWakeCapture();
    const generation = voiceController.generation;
    const isCurrent = () => generation === voiceController.generation && handsFreeEnabledRef.current && appForegroundRef.current;
    try {
      await stopping;
      if (!isCurrent()) return;
      transitionHandsFreeState({ type: 'wake-released' });
      if (!detected || voiceStartInFlight.current || operationInFlight.current) {
        if (!operationInFlight.current) scheduleWakeResume();
        else transitionHandsFreeState({ type: 'resume' });
        return;
      }
      recordVoiceDiagnostic('wake-handoff', 'Wake microphone released, starting command recognition.');
      await voiceCommandStartRef.current(false, true);
    } catch {
      if (isCurrent()) scheduleWakeRecovery('microphone-handoff-failed');
    }
  };

  useEffect(() => { wakeEventHandlerRef.current = handleNativeWakeEvent; });

  const enableVoiceCommands = async (enabled: boolean): Promise<boolean> => {
    if (!enabled) {
      if (handsFreeEnabledRef.current) await disableHandsFree(t.voiceCancelled);
      cancelVoiceCommand();
      speechToken.current += 1;
      Speech.stop();
      setVoiceEnabled(false);
      setVoiceInteractionState('idle', t.voiceReady);
      return false;
    }
    try {
      const permissionResult = await ExpoSpeechRecognitionModule.requestPermissionsAsync();
      if (!permissionResult.granted) {
        setMicrophoneSettingsRequired(true);
        setVoiceEnabled(false);
        setVoiceInteractionState('error', t.microphoneDenied);
        await speakVoiceText(t.microphoneDenied);
        return false;
      }
      if (!offlineWhisper && !offlineRecognitionLocales && !ExpoSpeechRecognitionModule.isRecognitionAvailable()) throw new Error(t.voiceUnavailable);
      setMicrophoneSettingsRequired(false);
      setVoiceEnabled(true);
      setVoiceInteractionState('idle', t.voicePermission);
      return true;
    } catch {
      setVoiceEnabled(false);
      setVoiceInteractionState('error');
      await speakVoiceText(t.voiceUnavailable);
      return false;
    }
  };

  const retrieveEarlierCapture = async () => {
    if (!api.current.connected || memoryGeneration === null) {
      await speakVoiceText(t.voiceRecallUnavailable);
      return;
    }
    if (!beginOperation(t.searching)) return;
    let message: string = t.voiceNoHistory;
    try {
      let entries: typeof memories = [];
      try {
        const query = language === 'fr' ? 'Qu’ai-je vu précédemment ?' : 'What visual observations did I save earlier?';
        const result = await api.current.json<{ entries: typeof memories }>('/api/semantic/search', { query, start: null, end: null, anchor: null, cursor: null });
        entries = result.entries || [];
      } catch {
        const result = await api.current.json<{ entries: typeof memories }>('/api/memory/retrieve', { mode: 'last', keyword: '', start: null, end: null, anchor: null, cursor: null });
        entries = result.entries || [];
      }
      if (!entries.length) {
        const result = await api.current.json<{ entries: typeof memories }>('/api/memory/retrieve', { mode: 'last', keyword: '', start: null, end: null, anchor: null, cursor: null });
        entries = result.entries || [];
      }
      setMemories(entries);
      navigate('memories');
      const entry = entries[0];
      const recalled = entry?.scene_description || entry?.matching_text || entry?.raw_ocr_text || '';
      message = recalled && entry?.browser_capture_at_utc ? `${entry.browser_capture_at_utc}. ${recalled}` : recalled || t.voiceNoHistory;
    } catch {
      message = t.voiceRecallUnavailable;
    } finally {
      finishOperation();
    }
    await speakVoiceText(message);
  };

  const saveLastCapture = async () => {
    const capture = lastCapture.current;
    if (!capture) { await speakVoiceText(t.voiceNothingToSave); return; }
    if (!serviceConnected || !memoryEnabled || memoryGeneration === null) {
      await speakVoiceText(t.voiceSavingOff);
      return;
    }
    if (!beginOperation(t.busy)) return;
    try {
      if (!capture.saved) {
        const image = await prepareUploadImage(capture.uri);
        const observation = capture.observation || newRequestId();
        const stored = await api.current.upload<{ raw_text: string; status: string; memory?: { status: string } }>('/api/read-text', image, {
          'Content-Type': image.type || 'image/jpeg', 'X-Oraya-Request': observation,
          'X-Oraya-Captured-At': capture.capturedAt, 'X-Oraya-Memory-Generation': String(memoryGeneration),
        });
        if (stored.memory?.status !== 'ready') throw new Error(t.memorySaveFailed);
        await api.current.json('/api/memory/save', { observation, generation: memoryGeneration });
        capture.observation = observation;
        capture.saved = true;
      }
      const visual = lastVisualObservation.current;
      if (visual && visual.observation === capture.observation && !visual.saved) {
        await api.current.json('/api/memory/visual', { observation: visual.observation, generation: memoryGeneration, scene_description: visual.description, visual_objects: visual.objects });
        visual.saved = true;
      }
      await speakVoiceText(visual?.saved ? t.visualSaved : t.voiceSaved);
    } catch {
      await speakVoiceText(t.memorySaveFailed);
    } finally { finishOperation(); }
  };

  const handleVoiceCommand = async (transcript: string) => {
    const command = routeVoiceCommand(transcript);
    if (command.action === 'unclear') {
      recordVoiceDiagnostic('command-rejected', 'No complete supported command.');
      logSpeechDiagnostic('command_parse_error', { action: 'unclear', transcriptCharacters: transcript.length, session: voiceRecognitionMetrics.current.session });
      await speakVoiceText(t.voiceUnclear);
      return;
    }
    recordVoiceDiagnostic('command-understood', command.action);
    logSpeechDiagnostic('command_parsed', { action: command.action, transcriptCharacters: transcript.length, session: voiceRecognitionMetrics.current.session });
    if (command.action === 'ask') { await captureAndAsk(command.prompt, false, undefined, true); return; }
    if (command.action === 'awareness-start') { if (!environmentalAwarenessEnabled) startEnvironmentalAwareness(); else await speakVoiceText(t.environmentalOn); return; }
    if (command.action === 'awareness-stop') { if (environmentalAwarenessEnabled) stopEnvironmentalAwareness(); else await speakVoiceText(t.environmentalOff); return; }
    if (command.action === 'describe') { await captureAndAsk(t.describePrompt, true, undefined, true); return; }
    if (command.action === 'obstacle') { await captureAndAsk(t.obstaclePrompt, true, t.checkingObstacles, true); return; }
    if (command.action === 'read') { if (!await scan(true)) await speakVoiceText(t.ocrError); return; }
    if (command.action === 'repeat') {
      const lastSpoken = answer || text || environmentalLastAnnouncement.current;
      if (!lastSpoken) { await speakVoiceText(t.voiceNothingToSave); return; }
      const screenReaderEnabled = await AccessibilityInfo.isScreenReaderEnabled().catch(() => false);
      if (screenReaderEnabled) announce(lastSpoken, answer ? answerRef : resultRef);
      else await speakVoiceText(lastSpoken);
      return;
    }
    if (command.action === 'stop') { await stopSpeaking(); return; }
    if (command.action === 'save') { await saveLastCapture(); return; }
    if (command.action === 'recall') { await retrieveEarlierCapture(); return; }
    if (command.action === 'help') { await speakVoiceText(t.voiceHelpText); return; }
    if (command.action === 'language') {
      const next = command.language as Language;
      setLanguage(next);
      await speakVoiceText(next === 'fr' ? copy.fr.voiceFrenchChanged : copy.en.voiceCurrentLanguage, next);
    }
  };

  const completeVoiceRecognition = async (emptyReason?: string) => {
    if (!voiceSessionActive.current || voiceFinalizing.current || voiceCancelled.current) return;
    voiceFinalizing.current = true;
    voiceSessionActive.current = false;
    setManualCommand(false);
    clearVoiceTimers();
    const transcript = voiceTranscript.current.trim();
    voiceTranscript.current = '';
    if (!appForegroundRef.current) {
      voiceFinalizing.current = false;
      return;
    }
    if (!transcript) {
      recordVoiceDiagnostic('command-rejected', emptyReason === 'whisper_no_transcript' ? 'Audio captured, Whisper returned empty.' : 'No final transcript.');
      if (handsFreeStateRef.current.state === 'PROCESSING_COMMAND') transitionHandsFreeState({ type: 'processing' });
      setVoiceInteractionState('error');
      try { await speakVoiceText(emptyReason === 'whisper_no_transcript' ? t.voiceRetry : t.voiceNoSpeech); }
      finally {
        voiceFinalizing.current = false;
        if (pendingPlayback.current.size === 0 && !voiceController.hasWakeRequest()) scheduleWakeResume();
        voiceController.pump();
      }
      return;
    }
    if (handsFreeStateRef.current.state === 'PROCESSING_COMMAND') transitionHandsFreeState({ type: 'processing' });
    setVoiceInteractionState('processing', t.voiceProcessing);
    try {
      await voiceCommandRef.current(transcript);
      if (voiceStateRef.current.state === 'processing') setVoiceInteractionState('idle');
      if (handsFreeEnabledRef.current && ['PROCESSING_COMMAND', 'LISTENING_FOR_COMMAND'].includes(handsFreeStateRef.current.state)) scheduleWakeResume();
    }
    catch { setVoiceInteractionState('error'); await speakVoiceText(t.voiceError); }
    finally {
      voiceFinalizing.current = false;
      if (pendingPlayback.current.size === 0 && !voiceController.hasWakeRequest()) scheduleWakeResume();
      voiceController.pump();
    }
  };

  const handleOfflineVoiceEvent = (event: NativeVoiceEvent) => {
    if (!appForegroundRef.current || event.sessionId !== voiceController.generation) return;
    if (event.type === 'wake') {
      if (!handsFreeEnabledRef.current || handsFreeStateRef.current.micOwner !== 'wake-detector') return;
      if (voiceStartInFlight.current || voiceFinalizing.current || operationInFlight.current) {
        recordVoiceDiagnostic('wake-deferred', 'Wake matched while another operation owned the voice workflow.');
        const stopping = stopWakeCapture();
        const generation = voiceController.generation;
        void stopping.then(() => {
          if (generation !== voiceController.generation) return;
          transitionHandsFreeState({ type: 'wake-released' });
          scheduleWakeResume();
        }).catch(() => {
          if (generation === voiceController.generation) scheduleWakeRecovery('whisper_microphone_release_timeout');
        });
        return;
      }
      transitionHandsFreeState({ type: 'wake', cooldownMs: 0 });
      if (transitionHandsFreeState({ type: 'wake-command-start' }).micOwner !== 'command-recognizer') return;
      offlineVoiceSession.current = event.sessionId;
      voiceSessionActive.current = true;
      setManualCommand(false);
      voiceCancelled.current = false;
      suppressNextSpeech.current = false;
      voiceRecognitionMetrics.current.stopReason = '';
      setCommandAudio(event.message === 'inline' ? 'closed' : 'samples');
      if (event.message !== 'inline') setVoiceInteractionState('listening', t.voiceListening, false);
      recordVoiceDiagnostic('wake', event.message === 'inline' ? 'Wake and question captured in one utterance.' : 'Hey Oraya verified, speak after the vibration.');
      if (event.message !== 'inline') Vibration.vibrate(65);
      return;
    }
    if (offlineVoiceSession.current !== event.sessionId) return;
    if (event.type === 'capture-ended') {
      setCommandAudio('closed');
      transitionHandsFreeState({ type: 'command-capture-ended' });
      setVoiceInteractionState('processing', language === 'fr' ? 'Transcription avec Whisper…' : 'Transcribing with Whisper…', false);
      recordVoiceDiagnostic('command-capture-ended', event.message || 'microphone-released');
      return;
    }
    offlineVoiceSession.current = null;
    setCommandAudio('closed');
    transitionHandsFreeState({ type: 'command-ended' });
    const transcript = event.transcript || '';
    voiceTranscript.current = transcript;
    recordVoiceDiagnostic('recognition-ended', event.message || 'whisper-ended');
    recordVoiceDiagnostic('final', transcript.length + ' characters', transcript);
    if (event.message?.startsWith('whisper_') && !['whisper_no_speech', 'whisper_no_transcript'].includes(event.message)) {
      voiceSessionActive.current = false;
      setManualCommand(false);
      voiceTranscript.current = '';
      recordVoiceDiagnostic('error', event.message);
      void speakVoiceText(t.voiceRetry);
      return;
    }
    void completeVoiceRecognition(event.message);
  };

  useEffect(() => {
    offlineVoiceEventRef.current = handleOfflineVoiceEvent;
    voiceCommandRef.current = handleVoiceCommand;
  });

  const startVoiceCommand = async (permissionJustGranted = false, fromWake = false) => {
    if ((!voiceEnabled && !permissionJustGranted && !fromWake) || voiceSessionActive.current || voiceFinalizing.current || voiceStartInFlight.current || operationInFlight.current) return;
    voiceStartInFlight.current = true;
    voiceStartCancelled.current = false;
    try {
      if ((!fromWake && handsFreeEnabledRef.current) || handsFreeStateRef.current.micOwner === 'wake-detector' || voiceController.stopping) {
        voiceController.cancelWake();
        await stopWakeCapture();
        if (voiceStartCancelled.current || !appForegroundRef.current) return;
        transitionHandsFreeState({ type: 'wake-released' });
      }
      if (handsFreeStateRef.current.micOwner !== 'none') return;
      if (!offlineWhisper && offlineRecognitionLocales && !offlineRecognitionLocales.includes(recognitionLocale.toLowerCase())) {
        recordVoiceDiagnostic('error', offlineLanguageUnavailable);
        await speakVoiceText(offlineLanguageUnavailable);
        return;
      }
      if (!offlineWhisper && !offlineRecognitionLocales && !ExpoSpeechRecognitionModule.isRecognitionAvailable()) {
        setVoiceInteractionState('error', t.voiceUnavailable);
        await speakVoiceText(t.voiceUnavailable);
        return;
      }
      voiceCommandRef.current = handleVoiceCommand;
      completeVoiceRef.current = completeVoiceRecognition;
      voiceStateSetterRef.current = setVoiceInteractionState;
      voiceNoSpeechRef.current = t.voiceNoSpeech;
      voiceRetryRef.current = t.voiceRetry;
      voiceErrorRef.current = t.voiceError;
      voiceUnavailableRef.current = t.voiceUnavailable;
      voiceListeningMessageRef.current = t.voiceListening;
      voiceFeedbackRef.current = speakVoiceText;
      speechToken.current += 1;
      suppressNextSpeech.current = false;
      await Speech.stop().catch(() => {});
      for (let attempt = 0; attempt < 10 && await Speech.isSpeakingAsync().catch(() => false); attempt += 1) {
        if (voiceStartCancelled.current || !appForegroundRef.current) return;
        await new Promise((resolve) => setTimeout(resolve, 80));
      }
      if (voiceStartCancelled.current || !appForegroundRef.current || (fromWake && !handsFreeEnabledRef.current)) return;
      clearVoiceTimers();
      transitionHandsFreeState({ type: 'command-start' });
      const acquiredMicrophone = (handsFreeStateRef.current.micOwner as string) === 'command-recognizer';
      if (!acquiredMicrophone) return;
      voiceSessionActive.current = true;
      setManualCommand(!fromWake);
      voiceFailureAfterRelease.current = '';
      voiceFinalizing.current = false;
      voiceCancelled.current = false;
      voiceTranscript.current = '';
      const metrics = voiceRecognitionMetrics.current;
      metrics.session += 1;
      metrics.requestedAt = Date.now();
      metrics.readyAt = 0;
      metrics.audioStartedAt = 0;
      metrics.speechStartedAt = 0;
      metrics.partialCount = 0;
      metrics.lastPartialLogAt = 0;
      metrics.finalReceivedAt = 0;
      metrics.sawSegment = false;
      metrics.speaking = false;
      metrics.stopReason = '';
      setCommandAudio('waiting');
      setVoiceInteractionState('listening', t.voiceStarting, false);
      if (offlineWhisper) {
        const sessionId = voiceController.begin(true);
        offlineVoiceSession.current = sessionId;
        recordVoiceDiagnostic('recognition', 'Offline Whisper ' + whisperModel + ' · ' + language);
        const status = await withTimeout(offlineWhisper.start(sessionId, language, whisperModel, true, whisperSilenceMs), 15000, 'Offline recognition startup timed out');
        if (offlineVoiceSession.current !== sessionId || !appForegroundRef.current) return;
        if (!voiceController.confirm(sessionId, status)) throw new Error('Whisper microphone returned no samples');
        setCommandAudio('samples');
        setVoiceInteractionState('listening', t.voiceListening, false);
        Vibration.vibrate(65);
        for (const event of voiceController.takeBuffered(sessionId)) void wakeEventHandlerRef.current(event);
        return;
      }
      const options = createRecognitionOptions(language, Platform.OS, Number(Platform.Version), voiceDiagnosticsEnabledRef.current, englishRecognitionLocale);
      let provider = '';
      if (offlineRecognitionLocales) {
        options.requiresOnDeviceRecognition = true;
        provider = 'on-device recognizer';
      } else if (Platform.OS === 'android' && voiceDiagnosticsEnabledRef.current) {
        try { provider = ExpoSpeechRecognitionModule.getDefaultRecognitionService().packageName; } catch { /* Provider metadata is optional. */ }
      }
      recordVoiceDiagnostic('recognition', `${options.lang || 'unknown'} · ${provider || 'system provider'} · ${fromWake ? 'wake' : 'push to talk'}`);
      logSpeechDiagnostic('recognition_start_requested', { session: metrics.session, locale: options.lang || 'unknown', mode: fromWake ? 'wake_followup' : 'push_to_talk', atMs: metrics.requestedAt });
      ExpoSpeechRecognitionModule.start(options);
      voiceTimer.current = setTimeout(() => requestVoiceStop('30-second-limit'), VOICE_LISTENING_LIMIT_MS);
      voiceReadyTimer.current = setTimeout(() => {
        if (!voiceSessionActive.current || metrics.readyAt || metrics.speechStartedAt || metrics.partialCount || metrics.stopReason) return;
        metrics.stopReason = 'recognizer-ready-timeout';
        voiceFailureAfterRelease.current = voiceRetryRef.current;
        recordVoiceDiagnostic('timeout', 'Recognizer did not become ready.');
        ExpoSpeechRecognitionModule.abort();
      }, VOICE_READY_LIMIT_MS);
    } catch (error) {
      if (offlineWhisper && (voiceCancelled.current || !appForegroundRef.current)) return;
      if (offlineVoiceSession.current !== null) {
        offlineVoiceSession.current = null;
        try { await stopWakeCapture(); } catch { /* The native worker blocks a new recorder until it releases. */ }
      }
      logSpeechDiagnostic('recognition_start_error', { session: voiceRecognitionMetrics.current.session, type: error instanceof Error ? error.name : 'unknown' });
      recordVoiceDiagnostic('error', 'Could not start the command recognizer.');
      clearVoiceTimers();
      voiceSessionActive.current = false;
      setManualCommand(false);
      setCommandAudio('closed');
      if (handsFreeStateRef.current.micOwner === 'command-recognizer') transitionHandsFreeState({ type: 'command-ended' });
      setVoiceInteractionState('error', t.voiceRetry);
      await speakVoiceText(t.voiceRetry);
    } finally {
      voiceStartInFlight.current = false;
      if (!voiceSessionActive.current && ['INITIALIZING', 'SUSPENDED', 'WAKE_DETECTED'].includes(handsFreeStateRef.current.state) && !voiceController.hasWakeRequest()) scheduleWakeResume();
      voiceController.pump();
    }
  };

  useEffect(() => { voiceCommandStartRef.current = startVoiceCommand; });

  const previousWhisperConfiguration = useRef('');
  useEffect(() => {
    const configuration = whisperModel + ':' + language + ':' + whisperSilenceMs;
    const previous = previousWhisperConfiguration.current;
    previousWhisperConfiguration.current = configuration;
    if (!previous || previous === configuration || !offlineWhisper || handsFreeStateRef.current.micOwner !== 'wake-detector') return;
    const stopping = stopWakeCapture();
    const generation = voiceController.generation;
    void stopping.then(() => {
      if (generation !== voiceController.generation) return;
      transitionHandsFreeState({ type: 'wake-released' });
      void wakeForegroundRef.current();
    }).catch(() => {
      if (generation === voiceController.generation) scheduleWakeRecovery('whisper_microphone_release_timeout');
    });
  }, [language, whisperModel, whisperSilenceMs, scheduleWakeRecovery, stopWakeCapture, transitionHandsFreeState, voiceController]);

  const activateVoiceFirst = async () => {
    if (!voiceEnabled) {
      if (voiceStartInFlight.current || busy) return;
      voiceStartInFlight.current = true;
      voiceStartCancelled.current = false;
      try {
        const enabled = await enableVoiceCommands(true);
        if (voiceStartCancelled.current || !appForegroundRef.current) return;
        // The initiating button press is explicit push-to-talk consent; after
        // OS permission grant, begin that single bounded utterance.
        if (enabled) {
          voiceStartInFlight.current = false;
          await startVoiceCommand(true);
        }
      } finally {
        voiceStartInFlight.current = false;
        voiceController.pump();
      }
      return;
    }
    await startVoiceCommand();
  };

  useEffect(() => {
    if (offlineWhisper) return;
    const clearSegmentPause = () => {
      if (voiceSegmentTimer.current) clearTimeout(voiceSegmentTimer.current);
      voiceSegmentTimer.current = null;
    };
    const armSegmentPause = () => {
      clearSegmentPause();
      const metrics = voiceRecognitionMetrics.current;
      if (metrics.sawSegment && !metrics.speaking && !metrics.stopReason) {
        voiceSegmentTimer.current = setTimeout(() => requestVoiceStop('pause-after-final-segment'), SEGMENT_PAUSE_MS);
      }
    };
    const result = ExpoSpeechRecognitionModule.addListener('result', (event) => {
      if (!voiceSessionActive.current || voiceRecognitionMetrics.current.finalReceivedAt > 0) return;
      const metrics = voiceRecognitionMetrics.current;
      const summary = summarizeRecognitionResult(event);
      if (!event.isFinal) {
        metrics.partialCount += 1;
        const partial = event.results?.[0]?.transcript || '';
        armSegmentPause();
        if (Date.now() - metrics.lastPartialLogAt >= 350) {
          metrics.lastPartialLogAt = Date.now();
          recordVoiceDiagnostic('partial', summary.longestCandidateChars + ' characters', partial);
          logSpeechDiagnostic('partial_transcript', { session: metrics.session, partialCount: metrics.partialCount, alternatives: summary.resultCount, longestCandidateChars: summary.longestCandidateChars });
        }
        return;
      }
      const transcript = (event.isSegment || metrics.sawSegment)
        ? event.results?.[0]?.transcript?.trim() || ''
        : selectFinalTranscript(event, routeVoiceCommand) || '';
      voiceTranscript.current = appendFinalSegment(voiceTranscript.current, transcript);
      if (event.isSegment) {
        metrics.sawSegment = true;
        recordVoiceDiagnostic('segment', transcript.length + ' characters', transcript);
        armSegmentPause();
        return;
      }
      metrics.finalReceivedAt = Date.now();
      if (!metrics.stopReason) metrics.stopReason = 'provider-final';
      clearSegmentPause();
      watchVoiceFinalization();
    });
    const recognitionStart = ExpoSpeechRecognitionModule.addListener('start', () => {
      if (!voiceSessionActive.current || voiceRecognitionMetrics.current.stopReason) return;
      const metrics = voiceRecognitionMetrics.current;
      if (metrics.readyAt) return;
      metrics.readyAt = Date.now();
      if (voiceReadyTimer.current) clearTimeout(voiceReadyTimer.current);
      voiceReadyTimer.current = null;
      setCommandAudio((previous) => previous === 'waiting' ? 'ready' : previous);
      const latency = metrics.readyAt - metrics.requestedAt;
      logSpeechDiagnostic('recognizer_ready', { session: metrics.session, elapsedMs: latency });
      recordVoiceDiagnostic('recognition-ready', 'Ready after ' + latency + ' ms.');
      voiceStateSetterRef.current('listening', voiceListeningMessageRef.current, false);
      if (!metrics.speechStartedAt && !metrics.partialCount) Vibration.vibrate(65);
    });
    const audioStart = ExpoSpeechRecognitionModule.addListener('audiostart', (event) => {
      if (!voiceSessionActive.current) return;
      const metrics = voiceRecognitionMetrics.current;
      metrics.audioStartedAt = event.timestamp || Date.now();
      recordVoiceDiagnostic('command-microphone', 'Provider requested a command audio route.');
      logSpeechDiagnostic('microphone_capture_started', { session: metrics.session, atMs: metrics.audioStartedAt, startLatencyMs: metrics.audioStartedAt - metrics.requestedAt });
    });
    const audioBuffer = ExpoSpeechRecognitionModule.addListener('audiobuffer', ({ byteCount }) => {
      if (!voiceSessionActive.current || byteCount <= 0) return;
      setCommandAudio('samples');
      recordVoiceDiagnostic('command-microphone', 'Android delivered an audio buffer (' + byteCount + ' bytes).');
    });
    const volume = ExpoSpeechRecognitionModule.addListener('volumechange', ({ value }) => {
      if (!voiceSessionActive.current || !Number.isFinite(value)) return;
      setCommandAudio((previous) => previous === 'samples' || previous === 'closed' ? previous : 'signal');
    });
    const speechStart = ExpoSpeechRecognitionModule.addListener('speechstart', () => {
      if (!voiceSessionActive.current) return;
      const metrics = voiceRecognitionMetrics.current;
      metrics.speechStartedAt = Date.now();
      metrics.speaking = true;
      clearSegmentPause();
      recordVoiceDiagnostic('speech-start', 'Provider detected speech.');
      logSpeechDiagnostic('speech_detected', { session: metrics.session, afterCaptureMs: metrics.audioStartedAt ? metrics.speechStartedAt - metrics.audioStartedAt : null });
    });
    const speechEnd = ExpoSpeechRecognitionModule.addListener('speechend', () => {
      if (!voiceSessionActive.current) return;
      const metrics = voiceRecognitionMetrics.current;
      metrics.speaking = false;
      recordVoiceDiagnostic('speech-pause', 'Provider reported end of speech. Waiting for final results.');
      logSpeechDiagnostic('speech_pause_detected_waiting_for_final', { session: metrics.session, elapsedMs: Date.now() - metrics.requestedAt });
      armSegmentPause();
    });
    const audioEnd = ExpoSpeechRecognitionModule.addListener('audioend', (event) => {
      if (handsFreeStateRef.current.micOwner !== 'command-recognizer') return;
      setCommandAudio('closed');
      const metrics = voiceRecognitionMetrics.current;
      logSpeechDiagnostic('microphone_capture_ended', { session: metrics.session, atMs: event.timestamp, captureDurationMs: metrics.audioStartedAt ? event.timestamp - metrics.audioStartedAt : 0 });
    });
    const end = ExpoSpeechRecognitionModule.addListener('end', () => {
      if (handsFreeStateRef.current.micOwner !== 'command-recognizer') return;
      const metrics = voiceRecognitionMetrics.current;
      const reason = metrics.stopReason || (metrics.sawSegment ? 'provider-ended-segmented-session' : 'provider-ended');
      const receivedFinal = voiceTranscript.current.length > 0;
      logSpeechDiagnostic('recognition_ended', { session: metrics.session, reason, elapsedMs: Date.now() - metrics.requestedAt, finalReceived: receivedFinal, partialCount: metrics.partialCount });
      recordVoiceDiagnostic('recognition-ended', reason + ' · ' + (receivedFinal ? 'final text received' : 'no final text'));
      clearVoiceTimers();
      setCommandAudio('closed');
      transitionHandsFreeState({ type: 'command-ended' });
      if (voiceFailureAfterRelease.current) {
        const failure = voiceFailureAfterRelease.current;
        voiceFailureAfterRelease.current = '';
        voiceTranscript.current = '';
        voiceSessionActive.current = false;
        voiceFinalizing.current = false;
        recordVoiceDiagnostic('command-rejected', 'Recognition did not finish cleanly.');
        void voiceFeedbackRef.current(failure);
        return;
      }
      if (voiceSessionActive.current) {
        recordVoiceDiagnostic('final', voiceTranscript.current.length + ' characters', voiceTranscript.current);
        logSpeechDiagnostic('final_transcript', { session: metrics.session, transcriptCharacters: voiceTranscript.current.length, segmented: metrics.sawSegment });
        void completeVoiceRef.current();
      } else if (handsFreeEnabledRef.current && appForegroundRef.current) scheduleWakeResume();
    });
    const noMatch = ExpoSpeechRecognitionModule.addListener('nomatch', () => {
      if (!voiceSessionActive.current) return;
      const metrics = voiceRecognitionMetrics.current;
      recordVoiceDiagnostic('no-match', 'Provider returned no match.');
      logSpeechDiagnostic('recognition_no_match', { session: metrics.session, partialCount: metrics.partialCount });
    });
    const error = ExpoSpeechRecognitionModule.addListener('error', (event) => {
      if (!voiceSessionActive.current || voiceCancelled.current || event.error === 'aborted') return;
      const metrics = voiceRecognitionMetrics.current;
      metrics.stopReason = event.error;
      logSpeechDiagnostic('recognition_error', { session: metrics.session, error: event.error, nativeCode: event.code ?? null, elapsedMs: Date.now() - metrics.requestedAt, partialCount: metrics.partialCount });
      const message = ['no-speech', 'speech-timeout', 'no-match'].includes(event.error)
        ? voiceNoSpeechRef.current
        : ['not-allowed', 'audio-capture', 'interrupted'].includes(event.error)
          ? voiceErrorRef.current
          : ['service-not-allowed', 'language-not-supported', 'language-unavailable'].includes(event.error)
            ? voiceUnavailableRef.current
            : voiceRetryRef.current;
      recordVoiceDiagnostic('error', event.error + ' · code ' + (event.code ?? 'unknown'));
      voiceFailureAfterRelease.current = message;
      watchVoiceFinalization();
    });
    return () => {
      result.remove(); recognitionStart.remove(); audioStart.remove(); audioBuffer.remove(); volume.remove(); speechStart.remove(); speechEnd.remove(); audioEnd.remove(); end.remove(); noMatch.remove(); error.remove();
      clearVoiceTimers();
      if (voiceSessionActive.current) ExpoSpeechRecognitionModule.abort();
    };
  }, [clearVoiceTimers, recordVoiceDiagnostic, requestVoiceStop, scheduleWakeResume, transitionHandsFreeState, watchVoiceFinalization]);

  useEffect(() => { voiceController.pump(); });

  const requestCameraAccess = async () => {
    if (permissionRequestInFlight.current) return;
    permissionRequestInFlight.current = true;
    setPermissionBusy(true);
    announce(t.permissionRequest);
    try {
      const result = await requestPermission();
      if (result.granted) announce(t.permissionGranted, readButtonRef);
      else announce(t.permissionDenied);
    } catch { announce(t.permissionDenied); }
    finally { permissionRequestInFlight.current = false; setPermissionBusy(false); }
  };

  useEffect(() => { requestCameraAccessRef.current = requestCameraAccess; });

  const openPhoneSettings = async () => {
    announce(t.phoneSettingsOpened);
    restoreForegroundFocus.current = permissionButtonRef;
    try { await Linking.openSettings(); } catch { restoreForegroundFocus.current = null; announce(t.permissionDenied); }
  };

  const openMicrophoneSettings = async () => {
    announce(language === 'fr' ? 'Ouverture des réglages du microphone.' : 'Opening microphone settings.');
    try { await Linking.openSettings(); } catch { announce(t.microphoneDenied); }
  };

  const returnToPhoneOnly = () => {
    setPhoneMode((current) => selectPhoneMode(current, 'independent'));
    announce(t.phoneOnlySelected);
  };

  const voiceDiagnosticLabel = (kind: string) => {
    if (kind === 'partial') return t.voiceDiagnosticsPartial;
    if (kind === 'final') return t.voiceDiagnosticsFinal;
    if (kind === 'error') return t.voiceDiagnosticsError;
    if (kind === 'wake') return t.voiceDiagnosticsWake;
    if (kind === 'wake-transcript') return language === 'fr' ? 'Transcription du mot-clé' : 'Whisper wake transcript';
    if (kind === 'wake-listening') return t.handsFreeListening;
    if (kind === 'recognition-ready') return language === 'fr' ? 'Service de reconnaissance prêt' : 'Recognizer ready';
    if (kind === 'command-microphone') return language === 'fr' ? 'Microphone de commande' : 'Command microphone';
    if (kind === 'state') return t.voiceDiagnosticsState;
    if (kind === 'recognition') return language === 'fr' ? 'Reconnaissance demandée' : 'Recognition requested';
    if (kind === 'recognition-ended') return language === 'fr' ? 'Raison de l’arrêt' : 'Stop reason';
    if (kind === 'segment') return language === 'fr' ? 'Segment finalisé' : 'Finalized segment';
    if (kind === 'command-understood') return language === 'fr' ? 'Commande comprise' : 'Command understood';
    if (kind === 'command-rejected') return language === 'fr' ? 'Commande rejetée' : 'Command rejected';
    return kind;
  };

  const voiceCaptureCopy = language === 'fr' ? {
    cue: 'Dites « Hey Oraya » et votre question, ou attendez la vibration avant de poser votre question.',
    push: 'Parler avec le bouton', silence: 'Pause avant la fin de l’écoute',
    back: 'Retour aux réglages',
    test: 'Testez une commande non visuelle ici. Pour les questions avec la caméra, ouvrez Lecture puis revenez consulter les événements.',
    rawWake: 'Amplification des sons faibles du mot-clé', samples: 'Échantillons du microphone reçus',
    idleWake: 'Microphone du mot-clé fermé ou en attente de confirmation.',
    command: 'Microphone de reconnaissance',
    offline: 'Reconnaissance des commandes hors ligne', system: 'Service système, connexion internet possible', local: 'Reconnaissance sur l’appareil',
    audio: { waiting: 'Ouverture demandée', ready: 'Service prêt, aucun échantillon confirmé', signal: 'Signal audio mesuré par le service', samples: 'Échantillons audio reçus', closed: 'Fermé' },
  } : {
    cue: 'Say “Hey Oraya” and your question together, or wait for the vibration before asking.',
    push: 'Push to talk', silence: 'Pause before speech ends',
    back: 'Back to Settings',
    test: 'Try a non-camera command here. For camera questions, switch to Read and return here to review the events.',
    rawWake: 'Boost quiet wake-word audio', samples: 'Microphone samples received',
    idleWake: 'Wake microphone closed or awaiting sample confirmation.',
    command: 'Command microphone',
    offline: 'Use on-device command recognition', system: 'System provider, network use possible', local: 'On-device recognition',
    audio: { waiting: 'Opening requested', ready: 'Provider ready, samples unconfirmed', signal: 'Provider measured an audio signal', samples: 'Audio samples received', closed: 'Closed' },
  };

  const wakeStatusLabel: Record<string, string> = {
    INITIALIZING: t.handsFreeStatusStarting,
    WAITING_FOR_WAKE_WORD: language === 'fr' ? 'En attente de Hey Oraya' : 'Waiting for Hey Oraya',
    LISTENING_FOR_COMMAND: commandAudio === 'waiting' ? t.handsFreeStatusStarting : language === 'fr' ? 'À l’écoute' : 'Listening',
    TRANSCRIBING_COMMAND: language === 'fr' ? 'Transcription' : 'Transcribing',
    PROCESSING_COMMAND: language === 'fr' ? 'Traitement' : 'Processing',
    SPEAKING_RESPONSE: ttsPlaying ? (language === 'fr' ? 'Réponse vocale' : 'Speaking') : (language === 'fr' ? 'Réponse en cours' : 'Answering'),
    SUSPENDED: language === 'fr' ? 'En veille' : 'Standby',
    PAUSED: t.handsFreeStatusOff,
    TIMED_OUT: language === 'fr' ? 'Délai écoulé' : 'Time limit reached',
    ERROR: language === 'fr' ? 'Erreur du microphone' : 'Microphone error',
    RECOVERING_FROM_ERROR: language === 'fr' ? 'Nouvel essai' : 'Retrying',
  };
  const wakeStatusHint = Platform.OS !== 'android' || !nativeWakeDetector ? t.handsFreeUnsupported
    : handsFreeState.error === 'permission-denied' ? t.microphoneDenied
    : handsFreeState.state === 'ERROR' && offlineWhisper ? (language === 'fr'
      ? 'Impossible de démarrer la voix hors ligne. Vérifiez l’accès au microphone ou essayez le modèle Tiny dans le diagnostic vocal.'
      : 'Offline voice could not start. Check microphone access or try the Tiny model in Voice diagnostics.') + ' (' + handsFreeState.error + ')'
    : ['ERROR', 'RECOVERING_FROM_ERROR'].includes(handsFreeState.state) ? t.handsFreeFailure
    : handsFreeState.state === 'PAUSED' ? t.handsFreeOff
    : handsFreeState.state === 'TIMED_OUT' ? t.handsFreeTimeout
    : handsFreeState.state === 'SUSPENDED' ? t.handsFreePaused
    : handsFreeState.state === 'INITIALIZING' ? t.handsFreeStarting : t.handsFreeReady;
  const voiceFallbackControl = manualCommand && voiceState.state === 'listening'
    ? <Pressable accessibilityRole="button" accessibilityLabel={t.voiceCancel} onPress={() => cancelVoiceCommand()} style={styles.secondaryButton}>
      <Text style={styles.secondaryText}>{t.voiceCancel}</Text>
    </Pressable>
    : !ttsPlaying && !busy && !['listening', 'processing', 'speaking'].includes(voiceState.state)
      ? <Pressable accessibilityRole="button" accessibilityLabel={voiceCaptureCopy.push} accessibilityHint={voiceCaptureCopy.cue} onPress={() => { void activateVoiceFirst(); }} style={styles.secondaryButton}>
        <Text style={styles.secondaryText}>{voiceCaptureCopy.push}</Text>
      </Pressable> : null;

  return (
    <View style={styles.root}>
      <ExpoStatusBar style="light" />
      <View style={styles.header}>
        <Text accessibilityRole="header" accessibilityLabel="Oraya" style={styles.brandName}>Oraya</Text>
        {Platform.OS === 'android' && nativeWakeDetector && <Pressable accessibilityRole="button" accessibilityLabel={handsFreeState.enabled ? t.handsFreeDisable : t.handsFreeEnable} accessibilityHint={language === 'en' ? 'Controls local wake listening in the foreground. It does not listen while Oraya is in the background or the screen is locked.' : 'Contrôle l’écoute locale au premier plan. L’écoute s’arrête en arrière-plan et lorsque l’écran est verrouillé.'} accessibilityState={{ checked: handsFreeState.enabled, busy: handsFreeState.state === 'INITIALIZING' }} onPress={() => { if (handsFreeEnabledRef.current) void disableHandsFree(t.handsFreeOff); else void enableHandsFree(); }} style={styles.handsFreeHeaderButton}><Text accessible={false} style={styles.languageText}>{wakeStatusLabel[handsFreeState.state] || (language === 'fr' ? 'Mains libres' : 'Hands-free')}</Text></Pressable>}
        <Pressable ref={languageButtonRef} accessibilityRole="button" accessibilityLabel={language === 'en' ? t.languageAction : t.languageFrenchAction} accessibilityHint={language === 'en' ? 'Change spoken labels and announcements to French.' : 'Changer les libellés et annonces en anglais.'} onPress={() => { const next = language === 'en' ? 'fr' : 'en'; setLanguage(next); requestAnimationFrame(() => AccessibilityInfo.announceForAccessibility(next === 'fr' ? copy.fr.languageFrenchSelected : copy.en.languageEnglishSelected)); }} style={styles.language}>
          <Text style={styles.languageText}>{language === 'en' ? 'EN  ·  FR' : 'FR  ·  EN'}</Text>
        </Pressable>
      </View>
      <View accessibilityRole="tablist" accessibilityLabel={language === 'en' ? 'Main navigation' : 'Navigation principale'} style={styles.tabs}>
        {(['read', 'memories', 'settings'] as const).map((value) => <Pressable key={value} accessibilityRole="tab" accessibilityLabel={t[value]} accessibilityState={{ selected: tab === value }} onPress={() => navigate(value)} style={[styles.tab, tab === value && styles.tabActive]}><Text accessible={false} style={[styles.tabText, tab === value && styles.tabTextActive]}>{t[value]}</Text></Pressable>)}
      </View>
      <ScrollView contentContainerStyle={styles.content}>
        {ttsPlaying && <Pressable accessibilityRole="button" accessibilityLabel={t.stop} onPress={() => { void stopSpeaking(); }} style={styles.stopButton}><Text accessible={false} style={styles.stopText}>{t.stop}</Text></Pressable>}
        {tab === 'read' && <>
          <View style={styles.voiceCard}>
            <Text style={styles.modeHint}>{wakeStatusHint}</Text>
            <Text style={styles.modeHint}>{handsFreeState.state === 'WAITING_FOR_WAKE_WORD' ? voiceCaptureCopy.cue : voiceState.message || wakeStatusLabel[handsFreeState.state]}</Text>
            {(manualCommand || !handsFreeState.enabled || handsFreeState.state === 'ERROR') && voiceFallbackControl}
            {microphoneSettingsRequired && <Pressable accessibilityRole="button" accessibilityLabel={t.microphoneSettings} onPress={openMicrophoneSettings} style={styles.secondaryButton}><Text accessible={false} style={styles.secondaryText}>{t.microphoneSettings}</Text></Pressable>}
            <Pressable accessibilityRole="button" accessibilityLabel={t.repeatAnswer} onPress={repeatLastAnswer} style={styles.secondaryButton}><Text accessible={false} style={styles.secondaryText}>{t.repeatAnswer}</Text></Pressable>
          </View>
          <Text accessibilityRole="header" style={styles.title}>{t.subtitle}</Text>
          <Text style={styles.instructions}>{t.waiting}</Text>
          {!permission?.granted && <View style={styles.permissionBox}>
            <Text style={styles.permissionText}>{t.permission}</Text>
            <Pressable ref={permissionButtonRef} accessibilityRole="button" accessibilityLabel={t.grant} accessibilityHint={language === 'en' ? 'Opens the phone camera permission prompt.' : 'Ouvre la demande d’accès à la caméra.'} accessibilityState={{ disabled: permissionBusy, busy: permissionBusy }} disabled={permissionBusy} onPress={requestCameraAccess} style={styles.allowButton}><Text accessible={false} style={styles.allowText}>{t.grant}</Text></Pressable>
            {permission?.canAskAgain === false && <Pressable accessibilityRole="button" accessibilityLabel={t.openPhoneSettings} onPress={openPhoneSettings} style={styles.secondaryButton}><Text accessible={false} style={styles.secondaryText}>{t.openPhoneSettings}</Text></Pressable>}
          </View>}
          <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants" onLayout={(event) => setEnvironmentalPreviewSize({ width: event.nativeEvent.layout.width, height: event.nativeEvent.layout.height })} style={styles.cameraCard}>
            {permission?.granted && appActive && tab === 'read' ? <CameraView
              ref={camera}
              style={StyleSheet.absoluteFill}
              facing="back"
              environmentalAwarenessEnabled={Platform.OS === 'android' && environmentalAwarenessEnabled}
              onEnvironmentalObjectsDetected={Platform.OS === 'android' ? handleEnvironmentalDetections : undefined}
              onEnvironmentalAwarenessError={Platform.OS === 'android' ? () => {
                setEnvironmentalAwarenessEnabled(false);
                setEnvironmentalStatus(t.environmentalFailure);
                setEnvironmentalDetections([]);
                environmentalTracker.current = createEnvironmentalTracker();
                void announceEnvironmentalMessage(t.environmentalFailure);
              } : undefined}
              onCameraReady={() => { cameraReadyRef.current = true; if (environmentalAwarenessEnabled) setEnvironmentalStatus(t.environmentalOn); }}
              onMountError={() => { cameraReadyRef.current = false; }}
            /> : (
              <View />
            )}
            {environmentalDebugEnabled && environmentalAwarenessEnabled && environmentalDetections.map((detection) => {
              const box = mapDetectionBoxToPreview(detection, environmentalFrameSize, environmentalPreviewSize);
              if (!box) return null;
              return <View key={detection.trackId} pointerEvents="none" style={[styles.environmentalDetectionBox, { left: `${box.left}%`, top: `${box.top}%`, width: `${box.width}%`, height: `${box.height}%` }]}>
                <Text style={styles.environmentalDetectionTag}>{detection.label} {Math.round(detection.confidence * 100)}%</Text>
              </View>;
            })}
            <View pointerEvents="none" style={styles.scanFrame}><View style={[styles.corner, styles.tl]} /><View style={[styles.corner, styles.tr]} /><View style={[styles.corner, styles.bl]} /><View style={[styles.corner, styles.br]} /></View>
            <Text accessible={false} style={styles.cameraLabelText}>{t.camera}</Text>
          </View>
          {Platform.OS === 'android' ? <>
            <Pressable accessibilityRole="button" accessibilityLabel={environmentalAwarenessEnabled ? t.environmentalStop : t.environmentalStart} accessibilityHint={t.environmentalHint} accessibilityState={{ busy: environmentalAwarenessEnabled }} onPress={environmentalAwarenessEnabled ? stopEnvironmentalAwareness : startEnvironmentalAwareness} style={environmentalAwarenessEnabled ? styles.stopButton : styles.primaryButton}>
              <Text accessible={false} style={environmentalAwarenessEnabled ? styles.stopText : styles.scanButtonText}>{environmentalAwarenessEnabled ? t.environmentalStop : t.environmentalStart}</Text>
            </Pressable>
            <Text accessibilityLiveRegion="polite" accessibilityLabel={environmentalStatus || (environmentalAwarenessEnabled ? t.environmentalOn : t.environmentalOff)} style={styles.modeHint}>
              {environmentalStatus || (environmentalAwarenessEnabled ? t.environmentalOn : t.environmentalOff)}
            </Text>
            {environmentalDebugEnabled && environmentalAwarenessEnabled && <Text accessible={false} style={styles.debugInferenceTag}>Model: {Math.round(environmentalInferenceMs)} ms</Text>}
            {environmentalDebugEnabled && environmentalAwarenessEnabled && <Text accessible={false} style={[styles.modeHint, { backgroundColor: '#101916', color: '#ffffff', padding: 8 }]}>{t.environmentalSpeech}: {environmentalSpeechStatus || t.environmentalSpeechIdle} · {t.environmentalDetected}: {environmentalDetections.map((item) => `${environmentalObjectLabel(item.label)} ${Math.round(item.confidence * 100)}% ${item.horizontalPosition}`).join(' · ') || t.environmentalNone} · {t.environmentalDebugDecisions}: {environmentalDecisions.slice(0, 5).map((item) => `${environmentalObjectLabel(item.label)} ${Math.round(item.confidence * 100)}% ${item.reason === 'eligible' ? t.environmentalQueued : t.environmentalSuppressed} (${item.reason})`).join(' · ') || '—'}</Text>}
          </> : <Text accessibilityLiveRegion="polite" style={styles.modeHint}>{t.environmentalAndroidOnly}</Text>}
          <Pressable ref={readButtonRef} accessibilityRole="button" accessibilityLabel={text ? t.again : t.start} accessibilityHint={language === 'en' ? 'Captures one still photo and reads recognized text aloud on this phone.' : 'Prend une photo et lit le texte reconnu à voix haute sur ce téléphone.'} accessibilityState={{ disabled: busy || isAutoCapturing, busy }} disabled={busy || isAutoCapturing} onPress={() => scan()} style={({ pressed }) => [styles.primaryButton, (busy || isAutoCapturing) && styles.disabled, pressed && styles.pressed]}>
            {busy ? <ActivityIndicator accessibilityLabel={t.busy} color="#102822" /> : <Text accessible={false} style={styles.scanButtonText}>{text ? t.again : t.start}</Text>}
          </Pressable>
          <Pressable accessibilityRole="button" accessibilityLabel={isAutoCapturing ? t.documentAutoCancel : t.documentAuto} accessibilityHint={language === 'en' ? 'For documents only. Samples still photos on this phone and captures after three stable readable text checks. It does not send images to Gemini.' : 'Uniquement pour les documents. Analyse des photos sur ce téléphone et capture après trois contrôles stables du texte. Aucune image n’est envoyée à Gemini.'} accessibilityState={{ disabled: busy, busy: isAutoCapturing }} disabled={busy} onPress={() => { if (automaticDocumentCapture.current) void cancelAutomaticDocumentCapture(); else void startAutomaticDocumentCapture(); }} style={isAutoCapturing ? styles.stopButton : styles.secondaryButton}><Text accessible={false} style={isAutoCapturing ? styles.stopText : styles.secondaryText}>{isAutoCapturing ? t.documentAutoCancel : t.documentAuto}</Text></Pressable>
          <Text accessibilityLabel={autoGuidanceMessage || t.documentAutoIdle} style={styles.modeHint}>{autoGuidanceMessage || t.documentAutoIdle}</Text>
          <Text style={styles.optional}>{t.documentHelp}</Text>
          <Pressable accessibilityRole="button" accessibilityLabel={t.describe} accessibilityHint={language === 'en' ? 'Sends a new camera photo and the built-in surroundings prompt to Gemini. Gemini permission is required.' : 'Envoie une nouvelle photo et la demande de description à Gemini. Votre autorisation est requise.'} accessibilityState={{ disabled: busy || isAutoCapturing, busy }} disabled={busy || isAutoCapturing} onPress={() => captureAndAsk(t.describePrompt, true)} style={[styles.secondaryButton, (busy || isAutoCapturing) && styles.disabled]}><Text accessible={false} style={styles.secondaryText}>{t.describe}</Text></Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel={t.obstacleCheck} accessibilityHint={language === 'en' ? 'Takes one photo and asks Gemini to describe only visible objects that may obstruct walking. Requires the Oraya server and Gemini permission. This does not detect distance or whether it is safe to move.' : 'Prend une photo et demande à Gemini de décrire uniquement les objets visibles qui pourraient gêner la marche. Nécessite le serveur Oraya et l’autorisation Gemini. Ne détecte pas la distance et ne dit pas si vous pouvez avancer.'} accessibilityState={{ disabled: busy || isAutoCapturing, busy }} disabled={busy || isAutoCapturing} onPress={() => captureAndAsk(t.obstaclePrompt, true, t.checkingObstacles)} style={[styles.secondaryButton, (busy || isAutoCapturing) && styles.disabled]}><Text accessible={false} style={styles.secondaryText}>{t.obstacleCheck}</Text></Pressable>
          {!!error && <Text style={styles.error}>{error}</Text>}
          <View style={styles.resultCard}>
            <Text accessibilityRole="header" style={styles.resultTitle}>{t.result}</Text>
            {busy ? <Text style={styles.placeholder}>{t.busy}</Text> : <Text ref={resultRef} accessible accessibilityLabel={text || (hasReadText ? t.empty : t.waiting)} selectable style={[styles.resultText, !text && styles.placeholder]}>{text || (hasReadText ? t.empty : t.waiting)}</Text>}
            {!!text && <Pressable accessibilityRole="button" accessibilityLabel={t.speak} accessibilityState={{ disabled: busy }} disabled={busy} onPress={speak} style={styles.secondaryButton}><Text accessible={false} style={styles.secondaryText}>{t.speak}</Text></Pressable>}
          </View>
          <Text accessibilityRole="header" style={styles.sectionTitle}>{t.questionAction}</Text>
          <TextInput accessibilityLabel={t.question} accessibilityHint={language === 'en' ? 'Enter a question about the current camera view.' : 'Saisissez une question sur ce que voit la caméra.'} returnKeyType="send" onSubmitEditing={() => captureAndAsk()} placeholder={t.askPlaceholder} placeholderTextColor="#aab7af" value={question} onChangeText={setQuestion} style={styles.input} />
          <Pressable accessibilityRole="button" accessibilityLabel={t.ask} accessibilityHint={language === 'en' ? 'Captures the current view and sends your question to Gemini.' : 'Prend une photo et envoie votre question à Gemini.'} accessibilityState={{ disabled: busy || isAutoCapturing, busy }} disabled={busy || isAutoCapturing} onPress={() => captureAndAsk()} style={[styles.secondaryButton, (busy || isAutoCapturing) && styles.disabled]}><Text accessible={false} style={styles.secondaryText}>{t.ask}</Text></Pressable>
          {!!answer && <View style={styles.resultCard}>
            <Text accessibilityRole="header" style={styles.resultTitle}>{t.answerReady}</Text><Text ref={answerRef} accessible accessibilityLabel={answer} selectable style={styles.resultText}>{answer}</Text>
          </View>}
          {!!answer && <Pressable accessibilityRole="button" accessibilityLabel={t.saveVisual} accessibilityHint={language === 'en' ? 'Saves this Gemini description and its visible object evidence beside the matching OCR capture. Session memory must be enabled.' : 'Enregistre la description Gemini et les objets observés avec la capture OCR correspondante. La mémoire doit être activée.'} accessibilityState={{ disabled: busy || !memoryEnabled || !serviceConnected }} disabled={busy || !memoryEnabled || !serviceConnected} onPress={() => { void saveLastCapture(); }} style={[styles.secondaryButton, (busy || !memoryEnabled || !serviceConnected) && styles.disabled]}><Text accessible={false} style={styles.secondaryText}>{t.saveVisual}</Text></Pressable>}
          <Pressable accessibilityRole="button" accessibilityLabel={t.retrieve} accessibilityHint={language === 'en' ? 'Opens saved memory search.' : 'Ouvre la recherche dans les souvenirs.'} onPress={() => navigate('memories')} style={styles.secondaryButton}><Text accessible={false} style={styles.secondaryText}>{t.retrieve}</Text></Pressable>
          <Text style={styles.optional}>{t.offline}</Text>
        </>}
        {tab === 'memories' && <>
          <Text ref={memoryHeadingRef} accessibilityRole="header" style={styles.title}>{t.memoryTitle}</Text>
          <Text ref={serviceStatusRef} accessibilityLiveRegion="polite" style={styles.modeHint}>{serviceStatus || t.serverDisconnected}</Text>
          <TextInput accessibilityLabel={t.memorySearch} accessibilityHint={language === 'en' ? 'Enter a word or phrase to find saved OCR text.' : 'Saisissez un mot ou une expression pour rechercher du texte enregistré.'} returnKeyType="search" onSubmitEditing={searchMemories} placeholder={t.memorySearch} placeholderTextColor="#aab7af" value={memoryQuery} onChangeText={setMemoryQuery} style={styles.input} />
          <Pressable accessibilityRole="button" accessibilityLabel={t.memorySearchButton} accessibilityState={{ disabled: busy, busy }} disabled={busy} onPress={searchMemories} style={[styles.secondaryButton, busy && styles.disabled]}><Text accessible={false} style={styles.secondaryText}>{t.memorySearchButton}</Text></Pressable>
          <Pressable accessibilityRole="button" accessibilityLabel={t.semanticSearchButton} accessibilityHint={t.semanticLabel} accessibilityState={{ disabled: busy, busy }} disabled={busy} onPress={searchSemantic} style={[styles.secondaryButton, busy && styles.disabled]}><Text accessible={false} style={styles.secondaryText}>{t.semanticSearchButton}</Text></Pressable>
          <Text style={styles.optional}>{t.semanticLabel}</Text>
          {!memoryEnabled && <Text style={styles.optional}>{t.saved}</Text>}
          {memories.length === 0 && <Text accessibilityLiveRegion="polite" style={styles.placeholder}>{t.memoryEmpty}</Text>}
          {memories.map((entry) => { const content = [entry.scene_description, entry.matching_text, entry.raw_ocr_text, ...(entry.visual_objects || []).map((o) => [o.object, o.location, o.evidence].filter(Boolean).join(', '))].filter(Boolean).join('. ') || t.memoryEmpty; const detail = entry.browser_capture_at_utc || (entry.semantic ? `${t.similarity} ${entry.semantic.similarity.toFixed(3)}` : ''); return <View key={entry.observation_identity} accessible accessibilityLabel={`${content}. ${detail}`} style={styles.memoryCard}><Text accessible={false} style={styles.resultText}>{content}</Text><Text accessible={false} style={styles.memoryDate}>{detail}</Text></View>; })}
        </>}
        {tab === 'diagnostics' && <>
          <Text ref={diagnosticsHeadingRef} accessibilityRole="header" style={styles.title}>{t.voiceDiagnosticsTitle}</Text>
          <Pressable accessibilityRole="button" accessibilityLabel={voiceCaptureCopy.back} onPress={() => navigate('settings')} style={styles.secondaryButton}>
            <Text style={styles.secondaryText}>{voiceCaptureCopy.back}</Text>
          </Pressable>
          <Text style={styles.instructions}>{t.voiceDiagnosticsPrivacy}</Text>
          <Pressable accessibilityRole="checkbox" accessibilityLabel={voiceDiagnosticsEnabled ? t.voiceDiagnosticsDisable : t.voiceDiagnosticsEnable} accessibilityHint={t.voiceDiagnosticsPrivacy} accessibilityState={{ checked: voiceDiagnosticsEnabled }} onPress={() => setVoiceDiagnostics(!voiceDiagnosticsEnabled)} style={styles.consentRow}>
            <Text accessible={false} style={styles.consentMark}>{voiceDiagnosticsEnabled ? '☑' : '☐'}</Text><Text accessible={false} style={styles.modeHint}>{voiceDiagnosticsEnabled ? t.voiceDiagnosticsDisable : t.voiceDiagnosticsEnable}</Text>
          </Pressable>
          {voiceDiagnosticsEnabled && <View style={styles.memoryCard}>
            <Pressable accessibilityRole="checkbox" accessibilityLabel={t.voiceDiagnosticsTranscript} accessibilityHint={language === 'en' ? 'May show nearby speech during wake monitoring. Text is temporary and stays on this device.' : 'Peut afficher la parole à proximité pendant la veille. Le texte reste temporairement sur cet appareil.'} accessibilityState={{ checked: voiceTranscriptDiagnostics }} onPress={() => setVoiceTranscriptDiagnosticsConsent(!voiceTranscriptDiagnostics)} style={styles.consentRow}>
              <Text accessible={false} style={styles.consentMark}>{voiceTranscriptDiagnostics ? '☑' : '☐'}</Text><Text accessible={false} style={styles.modeHint}>{t.voiceDiagnosticsTranscript}</Text>
            </Pressable>
            <Text accessibilityRole="header" style={styles.resultTitle}>{t.voiceDiagnosticsState}</Text>
            <Text style={styles.modeHint}>{handsFreeState.state} / {voiceState.state} / {handsFreeState.micOwner}</Text>
            <Text accessibilityRole="header" style={styles.resultTitle}>{t.voiceDiagnosticsLanguage}</Text>
            <Text style={styles.modeHint}>{offlineWhisper ? language + ' · Whisper ' + whisperModel + ' Q5_1' : recognitionLocale + ' · ' + (offlineRecognitionLocales ? voiceCaptureCopy.local : voiceCaptureCopy.system)}</Text>
            {offlineWhisper && (['tiny', 'base'] as const).map((model) => <Pressable key={model} accessibilityRole="radio" accessibilityLabel={'Whisper ' + model} accessibilityState={{ checked: whisperModel === model, disabled: voiceState.state === 'listening' }} disabled={voiceState.state === 'listening'} onPress={() => setWhisperModel(model)} style={styles.consentRow}>
              <Text accessible={false} style={styles.consentMark}>{whisperModel === model ? '◉' : '○'}</Text>
              <Text style={styles.modeHint}>{'Whisper ' + model}</Text>
            </Pressable>)}
            {offlineWhisper && <>
              <Text accessibilityRole="header" style={styles.resultTitle}>{voiceCaptureCopy.silence}</Text>
              {[1000, 1320, 1500].map((value) => <Pressable key={value} accessibilityRole="radio" accessibilityLabel={value + ' ms'} accessibilityState={{ checked: whisperSilenceMs === value, disabled: ['listening', 'processing'].includes(voiceState.state) }} disabled={['listening', 'processing'].includes(voiceState.state)} onPress={() => setWhisperSilenceMs(value)} style={styles.consentRow}>
                <Text accessible={false} style={styles.consentMark}>{whisperSilenceMs === value ? '◉' : '○'}</Text>
                <Text style={styles.modeHint}>{(value / 1000).toLocaleString(language === 'fr' ? 'fr-FR' : 'en-US')} s</Text>
              </Pressable>)}
            </>}
            {!offlineWhisper && Platform.OS === 'android' && Number(Platform.Version) >= 33 && <Pressable accessibilityRole="checkbox" accessibilityLabel={voiceCaptureCopy.offline} accessibilityState={{ checked: !!offlineRecognitionLocales, disabled: checkingOfflineRecognition || voiceState.state === 'listening', busy: checkingOfflineRecognition }} disabled={checkingOfflineRecognition || voiceState.state === 'listening'} onPress={() => { void toggleOfflineRecognition(); }} style={styles.consentRow}>
              <Text accessible={false} style={styles.consentMark}>{offlineRecognitionLocales ? '☑' : '☐'}</Text>
              <Text style={styles.modeHint}>{voiceCaptureCopy.offline}</Text>
            </Pressable>}
            <Text accessibilityRole="header" style={styles.resultTitle}>{t.voiceDiagnosticsLevel}</Text>
            <Text style={styles.modeHint}>{microphoneLevel?.samplesReceived
              ? voiceCaptureCopy.samples + ' · ' + microphoneLevel.samplesReceived + ' · RMS ' + (microphoneLevel.rms * 100).toFixed(1) + '% · peak ' + (microphoneLevel.peak * 100).toFixed(1) + '%'
              : voiceCaptureCopy.idleWake}</Text>
            <Text accessibilityRole="header" style={styles.resultTitle}>{voiceCaptureCopy.command}</Text>
            <Text style={styles.modeHint}>{voiceCaptureCopy.audio[commandAudio]}</Text>
            {!offlineWhisper && Platform.OS === 'android' && NativeModules.OrayaWakeWord && <Pressable accessibilityRole="checkbox" accessibilityLabel={voiceCaptureCopy.rawWake} accessibilityState={{ checked: quietWakeGainEnabled }} onPress={() => {
              const enabled = !quietWakeGainEnabled;
              NativeModules.OrayaWakeWord.setQuietInputGainEnabled(enabled);
              setQuietWakeGainEnabled(enabled);
              recordVoiceDiagnostic('wake-gain', enabled ? 'Quiet gain enabled.' : 'Unity gain.');
            }} style={styles.consentRow}>
              <Text accessible={false} style={styles.consentMark}>{quietWakeGainEnabled ? '☑' : '☐'}</Text>
              <Text accessible={false} style={styles.modeHint}>{voiceCaptureCopy.rawWake}</Text>
            </Pressable>}
            <Text style={styles.optional}>{voiceCaptureCopy.test}</Text>
            <Text style={styles.optional}>{voiceCaptureCopy.cue}</Text>
            {voiceFallbackControl}
            <Text accessibilityRole="header" style={styles.resultTitle}>{t.voiceDiagnosticsEvents}</Text>
            {voiceDiagnosticEvents.length === 0 ? <Text style={styles.placeholder}>{t.voiceDiagnosticsEmpty}</Text> : voiceDiagnosticEvents.map((event, index) => <Text key={`${event.at}-${index}`} style={styles.modeHint}>{event.at} · {voiceDiagnosticLabel(event.kind)}: {event.detail}{event.transcript ? ` — ${event.transcript}` : ''}</Text>)}
          </View>}
        </>}
        {tab === 'settings' && <>
          <Text ref={settingsHeadingRef} accessibilityRole="header" style={styles.title}>{t.settings}</Text>
          <Text accessibilityRole="header" style={styles.sectionTitle}>{t.voiceTitle}</Text>
          <Text style={styles.modeHint}>{wakeStatusHint}</Text>
          <Text style={styles.optional}>{t.handsFreeReady}</Text>
          <Text accessibilityRole="header" style={styles.sectionTitle}>{t.handsFreeTimeoutSetting}</Text>
          <Text style={styles.optional}>{t.handsFreeTimeoutHint}</Text>
          {[[0, t.handsFreeUntilPaused], [5 * 60 * 1000, t.handsFree5Min], [15 * 60 * 1000, t.handsFree15Min], [30 * 60 * 1000, t.handsFree30Min]].map(([duration, label]) => <Pressable key={duration} accessibilityRole="radio" accessibilityLabel={label as string} accessibilityHint={t.handsFreeTimeoutHint} accessibilityState={{ checked: handsFreeTimeoutMs === duration, disabled: handsFreeState.enabled }} disabled={handsFreeState.enabled} onPress={() => setHandsFreeTimeoutMs(duration as number)} style={[styles.consentRow, handsFreeState.enabled && styles.disabled]}><Text accessible={false} style={styles.consentMark}>{handsFreeTimeoutMs === duration ? '◉' : '○'}</Text><Text accessible={false} style={styles.modeHint}>{label}</Text></Pressable>)}
          <Pressable accessibilityRole="checkbox" accessibilityLabel={voiceEnabled ? t.voiceDisable : t.voiceEnable} accessibilityHint={language === 'en' ? 'Voice commands use the microphone only after you start each push-to-talk session.' : 'Les commandes vocales utilisent le microphone uniquement après le lancement de chaque session.'} accessibilityState={{ checked: voiceEnabled }} onPress={() => { void enableVoiceCommands(!voiceEnabled); }} style={styles.consentRow}><Text accessible={false} style={styles.consentMark}>{voiceEnabled ? '☑' : '☐'}</Text><Text accessible={false} style={styles.modeHint}>{voiceEnabled ? t.voiceDisable : t.voiceEnable}</Text></Pressable>
          <Text style={styles.optional}>{t.voicePermission}</Text>
          {voiceFallbackControl}
          <Pressable accessibilityRole="button" accessibilityLabel={t.voiceDiagnosticsTitle} onPress={() => navigate('diagnostics')} style={styles.secondaryButton}>
            <Text style={styles.secondaryText}>{t.voiceDiagnosticsTitle}</Text>
          </Pressable>
          <Text accessibilityRole="header" style={styles.sectionTitle}>{language === 'fr' ? 'Variété d’anglais pour la reconnaissance' : 'English recognition locale'}</Text>
          {(['en-US', 'en-GB'] as const).map((locale) => <Pressable key={locale} accessibilityRole="radio" accessibilityLabel={locale === 'en-US' ? (language === 'fr' ? 'Anglais des États-Unis' : 'English, United States') : (language === 'fr' ? 'Anglais du Royaume-Uni' : 'English, United Kingdom')} accessibilityState={{ checked: englishRecognitionLocale === locale }} onPress={() => setEnglishRecognitionLocale(locale)} style={styles.consentRow}>
            <Text accessible={false} style={styles.consentMark}>{englishRecognitionLocale === locale ? '◉' : '○'}</Text>
            <Text style={styles.modeHint}>{locale}</Text>
          </Pressable>)}
          <>
            <Text accessibilityRole="header" style={styles.sectionTitle}>{t.environmentalStart}</Text>
            <Pressable accessibilityRole="checkbox" accessibilityLabel={t.environmentalDebug} accessibilityHint={t.environmentalHint} accessibilityState={{ checked: environmentalDebugEnabled }} onPress={() => setEnvironmentalDebugEnabled((enabled) => !enabled)} style={styles.consentRow}>
              <Text accessible={false} style={styles.consentMark}>{environmentalDebugEnabled ? '☑' : '☐'}</Text>
              <Text accessible={false} style={styles.modeHint}>{t.environmentalDebug}</Text>
            </Pressable>
          </>
          <Text accessibilityRole="header" style={styles.sectionTitle}>{t.environmentalSettings}</Text>
          {[5000, 10000, 20000].map((duration) => {
            const label = duration === 5000 ? t.environmentalCooldown5 : duration === 10000 ? t.environmentalCooldown10 : t.environmentalCooldown20;
            return <Pressable key={duration} accessibilityRole="radio" accessibilityLabel={label} accessibilityHint={t.environmentalCooldownHint} accessibilityState={{ checked: environmentalCooldownMs === duration }} onPress={() => setEnvironmentalCooldownMs(duration)} style={styles.consentRow}><Text accessible={false} style={styles.consentMark}>{environmentalCooldownMs === duration ? '◉' : '○'}</Text><Text accessible={false} style={styles.modeHint}>{label}</Text></Pressable>;
          })}
          <Text style={styles.modeHint}>{t.modeHelp}</Text>
          <TextInput accessibilityLabel={t.server} accessibilityHint={language === 'en' ? 'Enter the Oraya server HTTPS address.' : 'Saisissez l’adresse HTTPS du serveur Oraya.'} autoCapitalize="none" autoCorrect={false} keyboardType="url" returnKeyType="next" placeholder={t.server} placeholderTextColor="#aab7af" value={serverUrl} onChangeText={setServerUrl} style={styles.input} />
          <TextInput accessibilityLabel={t.room} accessibilityHint={language === 'en' ? 'Enter the pairing code from the Oraya phone link.' : 'Saisissez le code de jumelage du lien téléphone Oraya.'} autoCapitalize="none" autoCorrect={false} returnKeyType="done" placeholder={t.room} placeholderTextColor="#aab7af" value={roomToken} onChangeText={setRoomToken} secureTextEntry style={styles.input} />
          <Pressable accessibilityRole="button" accessibilityLabel={t.connect} accessibilityState={{ disabled: busy, busy }} disabled={busy} onPress={connectServices} style={[styles.secondaryButton, busy && styles.disabled]}><Text accessible={false} style={styles.secondaryText}>{t.connect}</Text></Pressable>
          <Text ref={serviceStatusRef} style={styles.modeHint}>{serviceStatus || t.serverDisconnected}</Text>
          {serviceConnected && <Pressable accessibilityRole="button" accessibilityLabel={t.disconnect} onPress={disconnectServices} style={styles.stopButton}><Text accessible={false} style={styles.stopText}>{t.disconnect}</Text></Pressable>}
          <Pressable ref={geminiConsentButtonRef} accessibilityRole="checkbox" accessibilityLabel={t.geminiConsent} accessibilityState={{ checked: geminiAllowed, disabled: !serviceConnected || !geminiConfigured || busy }} disabled={!serviceConnected || !geminiConfigured || busy} onPress={() => setGeminiConsent(!geminiAllowed)} style={[styles.consentRow, (!serviceConnected || !geminiConfigured || busy) && styles.disabled]}><Text accessible={false} style={styles.consentMark}>{geminiAllowed ? '☑' : '☐'}</Text><Text accessible={false} style={styles.modeHint}>{t.geminiConsent}</Text></Pressable>
          <Text style={styles.optional}>{t.geminiNotice}</Text>
          {!geminiConfigured && <Text style={styles.optional}>{t.noProvider}</Text>}
          {serviceConnected && <><Pressable ref={memoryConsentButtonRef} accessibilityRole="checkbox" accessibilityLabel={memoryEnabled ? t.memoryDisable : t.memoryEnable} accessibilityState={{ checked: memoryEnabled, disabled: busy }} disabled={busy} onPress={() => setMemoryConsent(!memoryEnabled)} style={[styles.secondaryButton, busy && styles.disabled]}><Text accessible={false} style={styles.secondaryText}>{memoryEnabled ? t.memoryDisable : t.memoryEnable}</Text></Pressable><Text style={styles.optional}>{t.memoryNotice}</Text></>}
          <Text accessibilityRole="header" style={styles.sectionTitle}>{mode === 'independent' ? t.independent : t.connectedMode}</Text>
          <Text style={styles.modeHint}>{t.viewerHelp}</Text>
          {mode === 'connected' && <Pressable accessibilityRole="button" accessibilityLabel={t.phoneOnly} onPress={returnToPhoneOnly} style={styles.stopButton}><Text accessible={false} style={styles.stopText}>{t.phoneOnly}</Text></Pressable>}
          <Pressable ref={viewerButtonRef} accessibilityRole="button" accessibilityLabel={t.openVideo} accessibilityHint={language === 'en' ? 'Opens the existing browser phone page. Video remains off until you allow live video there.' : 'Ouvre la page téléphone dans le navigateur. La vidéo reste désactivée jusqu’à votre autorisation.'} accessibilityState={{ disabled: !hasSettings || busy, busy }} disabled={!hasSettings || busy} onPress={startConnectedDemo} style={[styles.secondaryButton, (!hasSettings || busy) && styles.disabled]}><Text accessible={false} style={styles.secondaryText}>{t.openVideo}</Text></Pressable>
          <Text style={styles.optional}>{t.optional}</Text>
        </>}
          {!!error && tab !== 'read' && <Text style={styles.error}>{error}</Text>}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: '#101916', paddingTop: Platform.OS === 'android' ? (NativeStatusBar.currentHeight ?? 24) : 52 },
  header: { minHeight: 64, paddingHorizontal: 12, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', borderBottomWidth: 1, borderBottomColor: '#52615a', gap: 8 },
  tabs: { flexDirection: 'row', paddingHorizontal: 12, paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: '#52615a', gap: 8 }, tab: { flex: 1, minHeight: 52, justifyContent: 'center', alignItems: 'center', borderRadius: 12, borderWidth: 1, borderColor: '#718078' }, tabActive: { backgroundColor: '#2a3931', borderColor: '#c9f69b' }, tabText: { color: '#e5ece7', fontSize: 15, fontWeight: '700' }, tabTextActive: { color: '#d4ffab' },
  brandName: { color: '#ffffff', fontSize: 22, fontWeight: '800', letterSpacing: 0 }, handsFreeHeaderButton: { borderWidth: 2, borderColor: '#b9c8bf', borderRadius: 14, minHeight: 52, minWidth: 72, maxWidth: '52%', alignItems: 'center', justifyContent: 'center', paddingHorizontal: 10 }, language: { borderWidth: 2, borderColor: '#b9c8bf', borderRadius: 14, minHeight: 52, minWidth: 80, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 10 }, languageText: { color: '#ffffff', fontSize: 13, fontWeight: '800', textAlign: 'center' },
  content: { padding: 18, paddingBottom: 40 }, title: { color: '#ffffff', fontSize: 28, fontWeight: '800', marginBottom: 14 }, sectionTitle: { color: '#ffffff', fontSize: 20, fontWeight: '800', marginTop: 20, marginBottom: 4 }, instructions: { color: '#e0e8e2', fontSize: 16, lineHeight: 24, marginBottom: 14 },
  modeHint: { color: '#d0dbd4', fontSize: 15, lineHeight: 23, marginBottom: 12 },
  cameraCard: { height: 250, backgroundColor: '#202b27', borderRadius: 18, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', borderWidth: 2, borderColor: '#b8f36b', marginTop: 14 },
  permissionBox: { alignItems: 'center', padding: 16, backgroundColor: '#1a2420', borderColor: '#b8f36b', borderWidth: 2, borderRadius: 14, marginBottom: 12 }, permissionText: { color: '#ffffff', fontSize: 16, textAlign: 'center', lineHeight: 24, marginBottom: 12 }, allowButton: { backgroundColor: '#c9f69b', borderRadius: 12, minHeight: 56, minWidth: 180, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 18 }, allowText: { color: '#102016', fontSize: 16, fontWeight: '800' },
  scanFrame: { position: 'absolute', width: '72%', height: '50%' }, corner: { position: 'absolute', width: 25, height: 25, borderColor: '#c9f69b' }, tl: { left: 0, top: 0, borderLeftWidth: 3, borderTopWidth: 3, borderTopLeftRadius: 9 }, tr: { right: 0, top: 0, borderRightWidth: 3, borderTopWidth: 3, borderTopRightRadius: 9 }, bl: { left: 0, bottom: 0, borderLeftWidth: 3, borderBottomWidth: 3, borderBottomLeftRadius: 9 }, br: { right: 0, bottom: 0, borderRightWidth: 3, borderBottomWidth: 3, borderBottomRightRadius: 9 }, cameraLabelText: { position: 'absolute', top: 14, left: 14, color: '#ffffff', fontSize: 15, fontWeight: '800', backgroundColor: '#101916', padding: 8 }, environmentalDetectionBox: { position: 'absolute', borderWidth: 3, borderColor: '#d4ffab' }, environmentalDetectionTag: { position: 'absolute', top: 0, left: 0, overflow: 'hidden', color: '#ffffff', backgroundColor: '#101916', paddingHorizontal: 6, paddingVertical: 3, fontSize: 12, fontWeight: '800' }, debugInferenceTag: { position: 'absolute', top: 14, right: 14, color: '#ffffff', fontSize: 12, fontWeight: '800', backgroundColor: '#101916', padding: 8 },
  primaryButton: { backgroundColor: '#c9f69b', minHeight: 60, marginTop: 14, borderRadius: 14, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 16 }, disabled: { opacity: 0.6 }, pressed: { opacity: 0.8 }, scanButtonText: { color: '#102016', fontSize: 17, fontWeight: '800' }, error: { color: '#ffb4a8', fontSize: 16, lineHeight: 23, marginTop: 12 },
  voiceCard: { backgroundColor: '#1a2420', borderWidth: 2, borderColor: '#b8f36b', borderRadius: 16, padding: 16, marginTop: 8 }, resultCard: { backgroundColor: '#1a2420', borderWidth: 1, borderColor: '#65766c', borderRadius: 16, padding: 16, marginTop: 18, minHeight: 120 }, resultTitle: { color: '#ffffff', fontSize: 17, fontWeight: '800', marginBottom: 10 }, resultText: { color: '#ffffff', fontSize: 17, lineHeight: 26 }, placeholder: { color: '#d2ddd5', fontSize: 16, lineHeight: 24 },
  input: { color: '#ffffff', backgroundColor: '#1a2420', borderColor: '#b0beb5', borderWidth: 2, borderRadius: 13, paddingHorizontal: 14, paddingVertical: 12, marginTop: 14, minHeight: 56, fontSize: 16 }, secondaryButton: { backgroundColor: '#2a3931', borderColor: '#829188', borderWidth: 1, borderRadius: 13, minHeight: 56, marginTop: 12, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 16 }, secondaryText: { color: '#d4ffab', fontWeight: '800', fontSize: 16, textAlign: 'center' }, consentRow: { flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: 56, paddingVertical: 10, paddingHorizontal: 10, borderWidth: 1, borderColor: '#829188', borderRadius: 12, marginTop: 12 }, consentMark: { color: '#d4ffab', fontSize: 22 }, memoryCard: { backgroundColor: '#1a2420', borderColor: '#829188', borderWidth: 1, borderRadius: 13, padding: 16, marginTop: 12 }, memoryDate: { color: '#d0dbd4', fontSize: 14, lineHeight: 20, marginTop: 8 },
  stopButton: { backgroundColor: '#381f1a', borderColor: '#ffb4a8', borderWidth: 2, borderRadius: 13, minHeight: 56, marginTop: 12, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 16 }, stopText: { color: '#ffffff', fontSize: 16, fontWeight: '800' }, optional: { color: '#d0dbd4', textAlign: 'left', fontSize: 14, lineHeight: 21, marginTop: 14 },
});
