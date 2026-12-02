'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { createVoiceSessionController } = require('../handsFreeInteraction.cjs');
const { routeVoiceCommand } = require('../voiceInteraction.cjs');
const { STATES, OWNERS, initialHandsFreeState, transitionHandsFree, shouldResumeWake, shouldPauseEnvironmentalAnnouncement, wakeRecoveryDelay, WAKE_RECOVERY_DELAYS_MS } = require('../handsFreeInteraction.cjs');

function microphoneStatus(sessionId, samplesReceived = 320) {
  return { sessionId, modelLoaded: true, captureRunning: true, samplesReceived };
}

test('fast inline completion waits for native sample confirmation and ignores duplicate terminal events', () => {
  const voice = createVoiceSessionController();
  const sessionId = voice.begin(false);
  const events = [
    { sessionId, type: 'wake' },
    { sessionId, type: 'capture-ended' },
    { sessionId, type: 'command', transcript: 'what can you see' },
  ];
  for (const event of [...events, events[2]]) assert.equal(voice.accept(event), false);
  assert.equal(voice.confirm(sessionId, microphoneStatus(sessionId, 0)), false);
  assert.equal(voice.confirm(sessionId, { ...microphoneStatus(sessionId), captureRunning: false }), false);
  assert.equal(voice.phase, 'opening-wake');
  assert.equal(voice.confirm(sessionId, microphoneStatus(sessionId)), true);
  assert.deepEqual(voice.takeBuffered(sessionId), events);
  for (const event of events) assert.equal(voice.accept(event), true);
  assert.equal(voice.phase, 'finished');
  assert.equal(voice.accept(events[2]), false);
});

test('ten consecutive full-transcript routes rearm only after simulated processing and playback complete', () => {
  let time = 0;
  let timer;
  const voice = createVoiceSessionController({
    now: () => time,
    setTimer: (callback) => { timer = callback; return callback; },
    clearTimer: () => { timer = undefined; },
  });
  let processing = false;
  let speaking = false;
  let sessionId;
  let starts = 0;
  const startWake = () => {
    assert.equal(processing || speaking, false);
    sessionId = voice.begin(false);
    assert.equal(voice.confirm(sessionId, microphoneStatus(sessionId)), true);
    starts++;
  };
  startWake();
  for (let turn = 0; turn < 10; turn++) {
    const question = turn % 2 ? 'que vois-tu devant toi' : 'what can you see';
    assert.equal(voice.accept({ sessionId, type: 'wake' }), true);
    assert.equal(voice.accept({ sessionId, type: 'command', transcript: question }), false);
    assert.equal(voice.accept({ sessionId, type: 'capture-ended' }), true);
    const final = { sessionId, type: 'command', transcript: question };
    assert.equal(voice.accept(final), true);
    assert.deepEqual(routeVoiceCommand(final.transcript), { action: 'ask', prompt: question });
    processing = speaking = true;
    voice.requestWake(240, () => !processing && !speaking, startWake);
    time += 240;
    timer();
    assert.equal(voice.hasWakeRequest(), true);
    processing = false;
    voice.pump();
    assert.equal(starts, turn + 1);
    speaking = false;
    voice.pump();
    assert.equal(starts, turn + 2);
    assert.equal(voice.accept(final), false);
  }
  assert.equal(voice.phase, 'wake');
});

test('privacy cancels a queued restart and coalesced stop preserves explicit release failures', async () => {
  const voice = createVoiceSessionController();
  const id = voice.begin(true);
  assert.equal(voice.confirm(id, microphoneStatus(id)), true);
  voice.requestWake(0, () => false, () => assert.fail('Privacy should have canceled this restart'));
  voice.cancelWake();
  let rejectStop;
  const stopping = voice.release(() => new Promise((resolve, reject) => { rejectStop = reject; }));
  assert.equal(voice.release(() => assert.fail('Only one stop is allowed')), stopping);
  assert.equal(voice.accept({ sessionId: id, type: 'capture-ended' }), false);
  rejectStop(new Error('test release failure'));
  await assert.rejects(stopping);
  assert.equal(voice.phase, 'release-failed');
  await voice.release(async () => {});
  voice.pump();
  assert.equal(voice.phase, 'idle');
});

test('offline wake changes the role of the same recorder and releases it before processing', () => {
  const listening = transitionHandsFree(transitionHandsFree(initialHandsFreeState(), { type: 'enable' }), { type: 'ready' });
  const wake = transitionHandsFree(listening, { type: 'wake' }, 10000);
  const command = transitionHandsFree(wake, { type: 'wake-command-start' });
  assert.equal(command.micOwner, 'command-recognizer');
  assert.equal(command.state, 'LISTENING_FOR_COMMAND');
  assert.equal(transitionHandsFree(command, { type: 'wake-command-start' }), command);
  const captured = transitionHandsFree(command, { type: 'command-capture-ended' });
  assert.equal(captured.micOwner, 'none');
  assert.equal(captured.state, 'TRANSCRIBING_COMMAND');
  assert.equal(shouldResumeWake(captured, { appForeground: true, permissionGranted: true, explicitConsent: true }), false);
  const released = transitionHandsFree(captured, { type: 'command-ended' });
  assert.equal(released.micOwner, 'none');
  assert.equal(released.state, 'PROCESSING_COMMAND');
});

function ready() {
  let state = transitionHandsFree(initialHandsFreeState(), { type: 'enable' });
  state = transitionHandsFree(state, { type: 'ready' });
  return state;
}
function fullCycle() {
  let state = ready();
  state = transitionHandsFree(state, { type: 'wake' }, 5000);
  state = transitionHandsFree(state, { type: 'wake-released' });
  state = transitionHandsFree(state, { type: 'command-start' });
  state = transitionHandsFree(state, { type: 'command-ended' });
  state = transitionHandsFree(state, { type: 'processing' });
  state = transitionHandsFree(state, { type: 'speaking' });
  state = transitionHandsFree(state, { type: 'resume' });
  state = transitionHandsFree(state, { type: 'ready' });
  return state;
}

test('exposes required lifecycle states and a single microphone owner', () => {
  for (const state of ['INITIALIZING', 'WAITING_FOR_WAKE_WORD', 'WAKE_DETECTED', 'LISTENING_FOR_COMMAND', 'PROCESSING_COMMAND', 'SPEAKING_RESPONSE', 'RECOVERING_FROM_ERROR']) assert.ok(STATES.includes(state));
  assert.deepEqual(OWNERS, ['none', 'wake-detector', 'command-recognizer']);
  assert.equal(initialHandsFreeState().micOwner, 'none');
});

test('full wake → command → process → speak → wake cycle releases the mic at each handoff', () => {
  const state = fullCycle();
  assert.equal(state.state, 'WAITING_FOR_WAKE_WORD');
  assert.equal(state.micOwner, 'wake-detector');
  assert.equal(state.enabled, true);
});

test('wake detector must release the microphone before command recognition can start', () => {
  let state = transitionHandsFree(ready(), { type: 'wake' }, 5000);
  assert.equal(state.micOwner, 'wake-detector');
  assert.equal(transitionHandsFree(state, { type: 'command-start' }), state);
  state = transitionHandsFree(state, { type: 'wake-released' });
  state = transitionHandsFree(state, { type: 'command-start' });
  assert.equal(state.state, 'LISTENING_FOR_COMMAND');
  assert.equal(state.micOwner, 'command-recognizer');
  assert.equal(transitionHandsFree(state, { type: 'ready' }), state);
});

test('stopping wake listening for manual push-to-talk does not fabricate a wake detection', () => {
  let state = transitionHandsFree(ready(), { type: 'wake-released' });
  assert.equal(state.state, 'INITIALIZING');
  state = transitionHandsFree(state, { type: 'disable' });
  state = transitionHandsFree(state, { type: 'ready' });
  state = transitionHandsFree(state, { type: 'wake-released' });
  assert.equal(state.state, 'PAUSED');
});

test('recognizer retains ownership until its end event and only then allows processing and TTS', () => {
  let state = transitionHandsFree(ready(), { type: 'wake' }, 5000);
  state = transitionHandsFree(state, { type: 'wake-released' });
  state = transitionHandsFree(state, { type: 'command-start' });
  assert.equal(transitionHandsFree(state, { type: 'speaking' }), state);
  assert.equal(transitionHandsFree(state, { type: 'resume' }), state);
  state = transitionHandsFree(state, { type: 'command-ended' });
  assert.equal(state.micOwner, 'none');
  assert.equal(state.state, 'PROCESSING_COMMAND');
  assert.equal(transitionHandsFree(state, { type: 'speaking' }).state, 'SPEAKING_RESPONSE');
});

test('duplicate wake and stale release events cannot acquire or steal an active microphone lease', () => {
  let state = transitionHandsFree(ready(), { type: 'wake' }, 5000);
  assert.equal(transitionHandsFree(state, { type: 'wake' }, 7000), state);
  state = transitionHandsFree(state, { type: 'wake-released' });
  state = transitionHandsFree(state, { type: 'command-start' });
  const recognizerOwns = state;
  assert.equal(transitionHandsFree(state, { type: 'wake-released' }), recognizerOwns);
  assert.equal(transitionHandsFree(state, { type: 'command-start' }), recognizerOwns);
});

test('interrupted TTS can resume wake listening after speech has released audio', () => {
  let state = transitionHandsFree(ready(), { type: 'wake' }, 5000);
  state = transitionHandsFree(state, { type: 'wake-released' });
  state = transitionHandsFree(state, { type: 'command-start' });
  state = transitionHandsFree(state, { type: 'command-ended' });
  state = transitionHandsFree(state, { type: 'speaking' });
  state = transitionHandsFree(state, { type: 'resume' });
  assert.equal(state.state, 'INITIALIZING');
  assert.equal(state.micOwner, 'none');
  assert.equal(shouldResumeWake(state, { appForeground: true, permissionGranted: true, explicitConsent: true }), true);
});

test('cancellation and privacy pause never restart wake listening without renewed consent', () => {
  let state = transitionHandsFree(ready(), { type: 'wake' }, 5000);
  state = transitionHandsFree(state, { type: 'wake-released' });
  state = transitionHandsFree(state, { type: 'command-start' });
  state = transitionHandsFree(state, { type: 'disable' });
  state = transitionHandsFree(state, { type: 'command-ended' });
  assert.equal(state.state, 'PAUSED');
  assert.equal(state.micOwner, 'none');
  assert.equal(shouldResumeWake(state, { appForeground: true, permissionGranted: true, explicitConsent: false }), false);
});

test('environmental announcements defer during wake handoff, command, processing and speech', () => {
  let state = ready();
  assert.equal(shouldPauseEnvironmentalAnnouncement(state), false);
  state = transitionHandsFree(state, { type: 'wake' }, 5000);
  assert.equal(shouldPauseEnvironmentalAnnouncement(state), true);
  state = transitionHandsFree(state, { type: 'wake-released' });
  state = transitionHandsFree(state, { type: 'command-start' });
  assert.equal(shouldPauseEnvironmentalAnnouncement(state), true);
  state = transitionHandsFree(state, { type: 'command-ended' });
  state = transitionHandsFree(state, { type: 'speaking' });
  assert.equal(shouldPauseEnvironmentalAnnouncement(state), true);
});

test('screen background pause and missing permission prevent wake recovery', () => {
  const state = ready();
  assert.equal(shouldResumeWake(state, { appForeground: false, permissionGranted: true, explicitConsent: true }), false);
  assert.equal(shouldResumeWake(state, { appForeground: true, permissionGranted: false, explicitConsent: true }), false);
  const denied = transitionHandsFree(state, { type: 'permission-denied' });
  assert.equal(denied.enabled, false);
  assert.equal(denied.state, 'ERROR');
});

test('recognizer and wake detector failures enter recovery and use bounded backoff', () => {
  let state = ready();
  state = transitionHandsFree(state, { type: 'recoverable-error', message: 'audio-focus-lost' });
  assert.equal(state.state, 'RECOVERING_FROM_ERROR');
  assert.equal(shouldResumeWake(state, { appForeground: true, permissionGranted: true, explicitConsent: true }), false);
  state = transitionHandsFree(state, { type: 'wake-released' });
  assert.equal(state.micOwner, 'none');
  assert.deepEqual(WAKE_RECOVERY_DELAYS_MS, [500, 1500, 4000]);
  assert.deepEqual([wakeRecoveryDelay(0), wakeRecoveryDelay(1), wakeRecoveryDelay(2), wakeRecoveryDelay(9)], [500, 1500, 4000, 4000]);
});

test('a late end event after user disable releases the mic but stays paused', () => {
  let state = ready();
  state = transitionHandsFree(state, { type: 'wake' }, 5000);
  state = transitionHandsFree(state, { type: 'wake-released' });
  state = transitionHandsFree(state, { type: 'command-start' });
  state = transitionHandsFree(state, { type: 'disable' });
  state = transitionHandsFree(state, { type: 'command-ended' });
  assert.equal(state.state, 'PAUSED');
  assert.equal(state.micOwner, 'none');
});
