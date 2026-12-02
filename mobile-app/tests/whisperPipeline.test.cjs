'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const { execFileSync } = require('node:child_process');

const nativeDirectory = path.resolve('android/app/src/main/java/com/oraya/mobile');

test('Android VAD preserves pre-roll and natural pauses, and requires a complete addressed wake phrase', () => {
  const classes = fs.mkdtempSync(path.join(os.tmpdir(), 'oraya-whisper-test-'));
  try {
    execFileSync('javac', ['-encoding', 'UTF-8', '-d', classes, path.join(nativeDirectory, 'VoiceEndpoint.java'),
      path.join(nativeDirectory, 'WakePhrase.java'), path.resolve('tests/WhisperPipelineProbe.java')]);
    execFileSync('java', ['-cp', classes, 'com.oraya.mobile.WhisperPipelineProbe']);
  } finally {
    const resolved = fs.realpathSync(classes);
    if (path.dirname(resolved) === fs.realpathSync(os.tmpdir())) fs.rmSync(resolved, { recursive: true, force: true });
  }
});

test('Android routes both entry paths through Whisper and dispatches after native capture release', () => {
  const app = fs.readFileSync('App.tsx', 'utf8');
  const native = fs.readFileSync(path.join(nativeDirectory, 'OrayaWhisperModule.kt'), 'utf8');
  assert.match(app, /offlineWhisper\.start\(sessionId, language, whisperModel, false, whisperSilenceMs\)/);
  assert.match(app, /offlineWhisper\.start\(sessionId, language, whisperModel, true, whisperSilenceMs\)/);
  assert.match(app, /type: 'wake-command-start'/);
  assert.match(native, /newSingleThreadExecutor/);
  assert.match(native, /Semaphore\(2\)/);
  assert.match(native, /awaitReader\(session\.reader\)[\s\S]*?emit\(session, if \(session\.command\) "command" else "error"/);
  assert.match(native, /WakePhrase\.commandAfterWake\(text\)[\s\S]*?complete\(session, inline, "whisper-inline"\)/);
  assert.match(native, /RECORDSTATE_RECORDING[\s\S]*?mic\.read[\s\S]*?session\.promise\.resolve\(active\)/);
  assert.match(native, /endpoint\.add\(frame, session\.silenceFrames, VoiceEndpoint\.MAX_SAMPLES\)/);
  assert.match(native, /command && !releaseCommandCapture\(session, reason\)[\s\S]*?WhisperNative\.transcribe/);
  assert.match(native, /\(!command && session\.command\)\) return@execute/);
  assert.match(native, /AudioRecord\.READ_NON_BLOCKING[\s\S]*?whisper_audio_stalled/);
  assert.match(native, /requestRelease\(session\)[\s\S]*?awaitReader\(session\.reader\)[\s\S]*?emit\(session, "capture-ended"/);
});

test('Whisper auto-ends capture and playback has its own interrupt control', () => {
  const app = fs.readFileSync('App.tsx', 'utf8');
  assert.doesNotMatch(app, /voiceCaptureCopy\.finish|Finish speaking/);
  assert.match(app, /onStart: \(\) => \{[\s\S]*?setTtsPlaying\(true\)/);
  assert.match(app, /ttsPlaying && <Pressable[^\n]*accessibilityLabel=\{t\.stop\}/);
  const stop = app.slice(app.indexOf('const stopSpeaking = async'), app.indexOf('const cancelVoiceCommand ='));
  assert.doesNotMatch(stop, /cancelVoiceCommand|stopWakeCapture/);
  assert.match(app, /event\.type === 'capture-ended'[\s\S]*?command-capture-ended[\s\S]*?completeVoiceRecognition\(event\.message\)/);
});
