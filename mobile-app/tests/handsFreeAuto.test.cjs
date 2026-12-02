'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { createWakePermissionGate, initialHandsFreeState, isWakeCaptureActive, shouldResumeWake, transitionHandsFree } = require('../handsFreeInteraction.cjs');

const app = fs.readFileSync(path.resolve(process.cwd(), 'App.tsx'), 'utf8');
const native = fs.readFileSync(path.resolve(process.cwd(), 'android/app/src/main/java/com/oraya/mobile/OrayaWakeWordModule.kt'), 'utf8');

test('Android automatically requests permission and starts local wake detection on app launch', () => {
  assert.match(app, /if \(appForegroundRef\.current\) void wakeForegroundRef\.current\(\)/);
  assert.match(app, /if \(state === 'active'\) void wakeForegroundRef\.current\(\)/);
  assert.match(app, /Platform\.OS !== 'android' \|\| !nativeWakeDetector/);
  assert.match(app, /PermissionsAndroid\.request\(PermissionsAndroid\.PERMISSIONS\.RECORD_AUDIO\)/);
  const start = app.slice(app.indexOf('const startWakeListening ='), app.indexOf('const enableHandsFree ='));
  assert.match(start, /await wakePermission[\s\S]*?offlineWhisper\.start\(sessionId, language, whisperModel, false, whisperSilenceMs\)[\s\S]*?voiceController\.confirm\(sessionId, status\)[\s\S]*?type: 'ready'/);
  assert.doesNotMatch(start, /isRecognitionAvailable/);
});

test('already-granted microphone permission skips the system prompt', async () => {
  const permission = createWakePermissionGate({
    check: async () => true,
    request: async () => assert.fail('A granted permission must not prompt again'),
    onMissing: () => assert.fail('Granted permission must not be reported as missing'),
  });
  assert.equal(await permission(() => true), 'granted');
});

test('permission dialog tolerates an activity round trip with one native request', async () => {
  let foreground = true;
  let granted = false;
  let prompts = 0;
  let diagnostics = 0;
  let grant;
  const permission = createWakePermissionGate({
    check: async () => granted,
    request: () => {
      prompts++;
      foreground = false;
      return new Promise((resolve) => { grant = resolve; });
    },
    onMissing: () => { diagnostics++; },
  });
  const startup = permission(() => foreground);
  await Promise.resolve();
  assert.equal(foreground, false);
  assert.equal(permission(() => foreground), startup);
  grant('granted');
  granted = true;
  assert.equal(await startup, 'granted');
  foreground = true;
  assert.equal(await permission(() => foreground), 'granted');
  assert.equal(prompts, 1);
  assert.equal(diagnostics, 1);
});

test('permission denial stays an error, avoids repeated prompts, and can recover through settings', async () => {
  let granted = false;
  let prompts = 0;
  const permission = createWakePermissionGate({
    check: async () => granted,
    request: async () => { prompts++; return 'never_ask_again'; },
    onMissing: () => {},
  });
  assert.equal(await permission(() => false), 'deferred');
  assert.equal(prompts, 0);
  assert.equal(await permission(() => true), 'never_ask_again');
  const pending = transitionHandsFree(initialHandsFreeState(), { type: 'enable' });
  const denied = transitionHandsFree(pending, { type: 'permission-denied' });
  assert.equal(denied.state, 'ERROR');
  assert.equal(denied.enabled, false);
  assert.equal(await permission(() => true), 'denied');
  assert.equal(prompts, 1);
  granted = true;
  assert.equal(await permission(() => true), 'granted');
  assert.equal(prompts, 1);
});

test('an explicit retry can request microphone permission after an earlier denial', async () => {
  const outcomes = ['denied', 'granted'];
  const permission = createWakePermissionGate({
    check: async () => false,
    request: async () => outcomes.shift(),
    onMissing: () => {},
  });
  assert.equal(await permission(() => true), 'denied');
  assert.equal(await permission(() => true, true), 'granted');
});

test('startup accepts only its own active native recorder after a positive read', () => {
  const session = { sessionId: 7, modelLoaded: true, captureRunning: true, samplesReceived: 1600 };
  assert.equal(isWakeCaptureActive(null, 7), false);
  assert.equal(isWakeCaptureActive(session, 8), false);
  assert.equal(isWakeCaptureActive({ ...session, samplesReceived: 0 }, 7), false);
  assert.equal(isWakeCaptureActive({ ...session, modelLoaded: false }, 7), false);
  assert.equal(isWakeCaptureActive({ ...session, captureRunning: false }, 7), false);
  assert.equal(isWakeCaptureActive(session, 7), true);
  assert.match(native, /AudioRecord\.RECORDSTATE_RECORDING[\s\S]*?recorder\.read\([\s\S]*?if \(read == 0\)[\s\S]*?samplesReceived = totalFrames[\s\S]*?promise\.resolve\(status\)/);
});

test('wake listening defaults to no timeout and offers an accessible pause on every Android screen', () => {
  assert.match(app, /useState\(0\);/);
  assert.match(app, /handsFreeUntilPaused/);
  assert.match(app, /handsFreeTimeoutMs <= 0\) return;\s*const timer = setTimeout/);
  assert.match(app, /accessibilityLabel=\{handsFreeState\.enabled \? t\.handsFreeDisable : t\.handsFreeEnable\}/);
  assert.match(app, /handsFreeHeaderButton/);
  assert.match(app, /handsFreeUserPaused\.current = userInitiated/);
});

test('foreground screen navigation leaves the wake detector enabled', () => {
  const navigate = app.match(/const navigate = \(next: typeof tab\) => \{([\s\S]*?)\n  \};/);
  assert.ok(navigate);
  assert.doesNotMatch(navigate[1], /disableHandsFree|OrayaWakeWord\.stop/);
});

test('automatic foreground recovery backs off and an explicit user pause blocks it', () => {
  assert.match(app, /if \(!handsFreeEnabledRef\.current \|\| handsFreeUserPaused\.current \|\| !appForegroundRef\.current \|\| voiceController\.hasWakeRequest\(\)\) return/);
  assert.match(app, /attempt >= 3 \? 30000 : wakeRecoveryDelay\(attempt\)/);
  assert.match(app, /handsFreeUserPaused\.current = false/);
  const wanted = transitionHandsFree(initialHandsFreeState(), { type: 'enable' });
  const suspended = transitionHandsFree(wanted, { type: 'suspend' });
  const paused = transitionHandsFree(suspended, { type: 'disable' });
  const options = { appForeground: true, permissionGranted: true, explicitConsent: true };
  assert.equal(suspended.state, 'SUSPENDED');
  assert.equal(shouldResumeWake(suspended, options), true);
  assert.equal(shouldResumeWake(paused, options), false);
});

test('native stop waits for the AudioRecord worker to finish releasing microphone resources', () => {
  const stop = native.match(/fun stop\(promise: Promise\) \{([\s\S]*?)\n  \}/);
  assert.ok(stop);
  assert.match(stop[1], /stoppingWorker\.join\(STOP_RELEASE_TIMEOUT_MS\)/);
  assert.match(stop[1], /stoppingWorker\.isAlive/);
  assert.match(stop[1], /promise\.resolve\(null\)/);
  const joinedBranch = stop[1].slice(stop[1].indexOf('} else {'));
  assert.ok(joinedBranch.indexOf('stoppingWorker.join') === -1, 'the join is performed before choosing the resolution branch');
  assert.ok(joinedBranch.indexOf('promise.resolve') > -1, 'stop resolves after worker join completes');
});

test('all spoken answers stop local wake microphone before speaking', () => {
  assert.match(app, /const speakVoiceText = async[\s\S]*?if \(!await pauseWakeForSpeech\(\)\) return/);
  assert.match(app, /if \(!await pauseWakeForSpeech\(\)\) \{ release\(\); return false; \}/);
  assert.match(app, /if \(!await pauseWakeForSpeech\(\)\) return false/);
});

test('wake handoff awaits native microphone release before starting command recognition', () => {
  const wakeHandler = app.match(/const handleNativeWakeEvent = async[\s\S]*?\n  \};/);
  assert.ok(wakeHandler);
  const wakePath = wakeHandler[0].slice(wakeHandler[0].indexOf("if (event.type !== 'wake'"));
  const stopIndex = wakePath.indexOf('await stopping');
  const releaseIndex = wakePath.indexOf("transitionHandsFreeState({ type: 'wake-released' })", stopIndex);
  assert.ok(stopIndex >= 0 && releaseIndex > stopIndex);
  assert.ok(releaseIndex < wakePath.indexOf('voiceCommandStartRef.current(false, true)'));
});

test('final segments accumulate and dispatch only after the terminal end releases the microphone', () => {
  const result = app.match(/const result = ExpoSpeechRecognitionModule.addListener\('result',[\s\S]*?\n    \}\);/);
  const end = app.match(/const end = ExpoSpeechRecognitionModule.addListener\('end',[\s\S]*?\n    \}\);/);
  assert.ok(result && end);
  assert.match(result[0], /appendFinalSegment\(voiceTranscript\.current, transcript\)/);
  assert.match(result[0], /if \(event\.isSegment\) \{[\s\S]*?armSegmentPause\(\);[\s\S]*?return;/);
  assert.doesNotMatch(result[0], /ExpoSpeechRecognitionModule\.stop\(\)/);
  assert.doesNotMatch(result[0], /completeVoiceRef\.current\(\)/);
  assert.ok(end[0].indexOf("type: 'command-ended'") < end[0].indexOf('completeVoiceRef.current()'));
  assert.match(result[0], /watchVoiceFinalization\(\)/);
});

test('recognizer errors use the native terminal event and only force an abort after a release timeout', () => {
  const error = app.match(/const error = ExpoSpeechRecognitionModule.addListener\('error',[\s\S]*?\n    \}\);/);
  const end = app.match(/const end = ExpoSpeechRecognitionModule.addListener\('end',[\s\S]*?\n    \}\);/);
  assert.ok(error && end);
  assert.doesNotMatch(error[0], /ExpoSpeechRecognitionModule\.abort\(\)/);
  assert.match(error[0], /watchVoiceFinalization\(\)/);
  assert.doesNotMatch(error[0], /voiceFeedbackRef\.current\(message\)/);
  assert.match(end[0], /voiceFeedbackRef\.current\(failure\)/);
});

test('Android reports OS-silenced microphone capture and releases the wake recorder', () => {
  assert.match(native, /registerAudioRecordingCallback/);
  assert.match(native, /ownConfig\?\.isClientSilenced == true/);
  assert.match(native, /wake_capture_silenced/);
  assert.match(native, /unregisterAudioRecordingCallback/);
});

test('foreground resume waits for release and ignores stale native callbacks', () => {
  assert.match(app, /await voiceController\.stopping;[\s\S]*?if \(!isCurrent\(\)[\s\S]*?NativeModules\.OrayaWakeWord\.start\(sessionId\)/);
  assert.match(app, /if \(event\.sessionId !== voiceController\.generation/);
  assert.match(app, /if \(!isCurrent\(\) && \['INITIALIZING', 'SUSPENDED'\][\s\S]*?scheduleWakeResume\(\)/);
  assert.match(native, /override fun onHostPause\(\) \{ cancelCapture\(\) \}/);
});

test('foreground return cannot reopen the microphone before the interrupted recognizer releases it', () => {
  const enabled = transitionHandsFree(initialHandsFreeState(), { type: 'enable' });
  const listening = transitionHandsFree(enabled, { type: 'command-start' });
  const suspended = transitionHandsFree(listening, { type: 'suspend' });
  const options = { appForeground: true, permissionGranted: true, explicitConsent: true };
  assert.equal(shouldResumeWake(suspended, options), false);
  const released = transitionHandsFree(suspended, { type: 'command-ended' });
  assert.equal(released.state, 'SUSPENDED');
  assert.equal(shouldResumeWake(released, options), true);
});

test('wake follow-up starts immediately after release and readiness vibration waits for native start', () => {
  const wake = app.match(/const handleNativeWakeEvent = async[\s\S]*?\n  \};/);
  const ready = app.match(/const recognitionStart = ExpoSpeechRecognitionModule.addListener\('start',[\s\S]*?\n    \}\);/);
  assert.ok(wake && ready);
  assert.doesNotMatch(wake[0], /playConfirmationTone|speakWakeReadyPrompt|announce\(/);
  assert.match(wake[0], /await stopping[\s\S]*?voiceCommandStartRef\.current\(false, true\)/);
  assert.match(ready[0], /voiceSessionActive\.current[\s\S]*?Vibration\.vibrate\(65\)/);
});

test('waiting status is not a repeated TalkBack live announcement on every wake cycle', () => {
  assert.match(app, /if \(announceReady\) announce\(t\.handsFreeListening\)/);
  assert.match(app, /await startWakeListening\(userInitiated\)/);
  assert.doesNotMatch(app, /<Text accessibilityLiveRegion="polite" style=\{styles\.modeHint\}>\{handsFreeState\.state === 'WAITING_FOR_WAKE_WORD'/);
});

test('unclear and empty speech asks for a repeat in English and French', () => {
  assert.match(app, /voiceUnclear: 'I did not understand that\. Please repeat your question\.'/);
  assert.match(app, /voiceNoSpeech: 'I did not hear a complete question\. Please say it again\.'/);
  assert.match(app, /voiceUnclear: 'Je n’ai pas compris\. Répétez votre question, s’il vous plaît\.'/);
  assert.match(app, /voiceNoSpeech: 'Je n’ai pas entendu de question complète\. Répétez-la, s’il vous plaît\.'/);
});

test('optional transcript diagnostics require explicit consent and clear on disable', () => {
  assert.match(app, /voiceDiagnosticsEnabledRef\.current = enabled/);
  assert.match(app, /voiceTranscriptDiagnosticsRef\.current = false/);
  assert.match(app, /setVoiceDiagnosticEvents\(\[\]\)/);
  assert.match(app, /if \(transcript && voiceTranscriptDiagnosticsRef\.current\) entry\.transcript = transcript/);
  assert.match(app, /setVoiceTranscriptDiagnosticsConsent\(!voiceTranscriptDiagnostics\)/);
  assert.match(app, /accessibilityLabel=\{t\.voiceDiagnosticsTranscript\}/);
  assert.match(app, /voiceDiagnosticEvents\.map/);
  assert.match(app, /tab === 'diagnostics'[\s\S]*?diagnosticsHeadingRef/);
  assert.match(app, /addListener\('audiobuffer'/);
  assert.match(app, /'command-understood'/);
  assert.match(app, /'command-rejected'/);
});

test('native microphone level is opt-in and reports only aggregate normalized levels', () => {
  assert.match(native, /fun setDiagnosticsEnabled\(enabled: Boolean\)/);
  assert.match(native, /if \(diagnosticsEnabled && now - lastLevelEventAt >= VOICE_LEVEL_INTERVAL_MS\)/);
  assert.match(native, /emit\(sessionId, "level", "", blockRms \/ 32768\.0, blockPeak \/ 32768\.0\)/);
  assert.match(native, /putDouble\("rms", rms\)/);
  assert.match(native, /putDouble\("samplesReceived", samplesReceived\.toDouble\(\)\)/);
  assert.match(app, /if \(event\.type === 'level'\)/);
  assert.match(app, /setDiagnosticsEnabled\(enabled\)/);
});

