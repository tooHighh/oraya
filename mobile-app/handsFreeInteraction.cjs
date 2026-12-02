'use strict';

const STATES = Object.freeze([
  'INITIALIZING', 'WAITING_FOR_WAKE_WORD', 'WAKE_DETECTED',
  'LISTENING_FOR_COMMAND', 'TRANSCRIBING_COMMAND', 'PROCESSING_COMMAND', 'SPEAKING_RESPONSE',
  'RECOVERING_FROM_ERROR', 'SUSPENDED', 'PAUSED', 'TIMED_OUT', 'ERROR',
]);
const OWNERS = Object.freeze(['none', 'wake-detector', 'command-recognizer']);
const WAKE_RECOVERY_DELAYS_MS = Object.freeze([500, 1500, 4000]);

function initialHandsFreeState() {
  return { state: 'INITIALIZING', enabled: false, cycle: 0, lastWakeAt: 0, error: '', micOwner: 'none', session: 0, commandReturnState: 'INITIALIZING' };
}
function createWakePermissionGate({ check, request, onMissing }) {
  let prompted = false;
  let pending;
  return (canPrompt, retry = false) => {
    if (pending) return pending;
    pending = (async () => {
      if (await check()) return 'granted';
      // A permission dialog can temporarily move the activity into the background.
      if (!canPrompt()) return 'deferred';
      onMissing();
      if (prompted && !retry) return 'denied';
      prompted = true;
      return await request();
    })().finally(() => { pending = undefined; });
    return pending;
  };
}

function isWakeCaptureActive(status, sessionId) {
  return Boolean(status && status.sessionId === sessionId && status.modelLoaded && status.captureRunning
    && status.samplesReceived > 0);
}

/** Owns native capture identity, terminal events and deferred foreground restarts. */
function createVoiceSessionController({ now = Date.now, setTimer = setTimeout, clearTimer = clearTimeout } = {}) {
  let generation = 0;
  /** @type {'idle'|'opening-wake'|'opening-command'|'wake'|'command'|'transcribing'|'finished'|'release-failed'} */
  let phase = 'idle';
  /** @type {{ sessionId: number, type: string, message?: string, transcript?: string }[]} */
  let buffered = [];
  /** @type {Promise<void> | null} */
  let stopping = null;
  /** @type {{ due: number, ready: () => boolean, run: () => void } | null} */
  let resume = null;
  /** @type {ReturnType<typeof setTimeout> | null} */
  let timer = null;

  const clearWakeTimer = () => {
    if (timer !== null) clearTimer(timer);
    timer = null;
  };
  const pump = () => {
    if (!resume || timer !== null) return;
    const wait = resume.due - now();
    if (wait > 0) {
      timer = setTimer(() => { timer = null; pump(); }, wait);
      return;
    }
    if (!resume.ready()) return;
    const { run } = resume;
    resume = null;
    run();
  };

  return {
    get generation() { return generation; },
    get phase() { return phase; },
    get stopping() { return stopping; },
    hasWakeRequest: () => resume !== null,
    requestWake(delay, ready, run) {
      resume = { due: Math.max(resume?.due ?? 0, now() + delay), ready, run };
      clearWakeTimer();
      pump();
    },
    pump,
    cancelWake() { resume = null; clearWakeTimer(); },
    begin(command) {
      buffered = [];
      phase = command ? 'opening-command' : 'opening-wake';
      return ++generation;
    },
    confirm(id, status) {
      if (generation !== id || !isWakeCaptureActive(status, id)) return false;
      if (phase === 'opening-command') phase = 'command';
      else if (phase === 'opening-wake') phase = 'wake';
      else return false;
      return true;
    },
    /** @param {{ sessionId: number, type: string, message?: string, transcript?: string }} event */
    accept(event) {
      if (event.sessionId !== generation) return false;
      if (phase === 'opening-wake' || phase === 'opening-command') {
        if (buffered.length < 3 && !buffered.some((entry) => entry.type === event.type)) buffered.push(event);
        return false;
      }
      if (event.type === 'wake' && phase === 'wake') phase = 'command';
      else if (event.type === 'capture-ended' && phase === 'command') phase = 'transcribing';
      else if (event.type === 'command' && phase === 'transcribing') phase = 'finished';
      else if (event.type === 'command' && phase === 'command' && event.message === 'whisper_microphone_release_timeout') phase = 'release-failed';
      else return false;
      return true;
    },
    takeBuffered(id) {
      if (generation !== id) return [];
      const events = buffered;
      buffered = [];
      return events;
    },
    /** @param {() => Promise<void>} stopRecorder */
    release(stopRecorder) {
      generation += 1;
      phase = 'idle';
      buffered = [];
      if (stopping) return stopping;
      try { stopping = Promise.resolve(stopRecorder()); }
      catch (error) { stopping = Promise.reject(error); }
      const pending = stopping;
      const cleared = () => {
        if (stopping === pending) stopping = null;
      };
      void pending.then(cleared, () => {
        if (stopping === pending && phase === 'idle') phase = 'release-failed';
        cleared();
      });
      return pending;
    },
  };
}
function transitionHandsFree(current, event, now = Date.now()) {
  const next = (patch) => ({ ...current, ...patch });
  switch (event.type) {
    case 'enable': return next({ state: 'INITIALIZING', enabled: true, cycle: current.cycle + 1, error: '' });
    case 'prepare': return current.enabled && current.micOwner === 'none' ? next({ state: 'INITIALIZING', error: '' }) : current;
    case 'ready': return current.enabled && current.micOwner === 'none' ? next({ state: 'WAITING_FOR_WAKE_WORD', micOwner: 'wake-detector', error: '' }) : current;
    case 'wake':
      if (!current.enabled || current.state !== 'WAITING_FOR_WAKE_WORD' || current.micOwner !== 'wake-detector' || now - current.lastWakeAt < (event.cooldownMs ?? 1500)) return current;
      return next({ state: 'WAKE_DETECTED', cycle: current.cycle + 1, lastWakeAt: now, error: '' });
    case 'wake-released': {
      if (current.micOwner !== 'wake-detector') return current;
      const releasedState = current.state === 'WAITING_FOR_WAKE_WORD' ? 'INITIALIZING' : current.state;
      return next({ state: releasedState, micOwner: 'none' });
    }
    case 'wake-command-start':
      if (!current.enabled || current.state !== 'WAKE_DETECTED' || current.micOwner !== 'wake-detector') return current;
      return next({ state: 'LISTENING_FOR_COMMAND', micOwner: 'command-recognizer', session: current.session + 1, commandReturnState: 'INITIALIZING' });
    case 'command-start':
      if (!['INITIALIZING', 'WAITING_FOR_WAKE_WORD', 'WAKE_DETECTED', 'PAUSED', 'ERROR', 'TIMED_OUT', 'RECOVERING_FROM_ERROR'].includes(current.state) || current.micOwner !== 'none') return current;
      return next({ state: 'LISTENING_FOR_COMMAND', micOwner: 'command-recognizer', cycle: current.cycle + 1, session: current.session + 1, commandReturnState: current.state });
    case 'command-capture-ended':
      if (current.state !== 'LISTENING_FOR_COMMAND' || current.micOwner !== 'command-recognizer') return current;
      return next({ state: 'TRANSCRIBING_COMMAND', micOwner: 'none' });
    case 'command-ended': {
      if (current.micOwner !== 'command-recognizer' && current.state !== 'TRANSCRIBING_COMMAND') return current;
      const state = current.state === 'SUSPENDED' ? current.state : current.enabled ? 'PROCESSING_COMMAND'
        : ['LISTENING_FOR_COMMAND', 'TRANSCRIBING_COMMAND'].includes(current.state) ? current.commandReturnState : current.state;
      return next({ state, micOwner: 'none' });
    }
    case 'processing': return current.micOwner === 'none' && ['LISTENING_FOR_COMMAND', 'PROCESSING_COMMAND', 'RECOVERING_FROM_ERROR'].includes(current.state) ? next({ state: 'PROCESSING_COMMAND' }) : current;
    case 'speaking': return current.enabled && current.micOwner === 'none' ? next({ state: 'SPEAKING_RESPONSE' }) : current;
    case 'resume': return current.enabled && current.micOwner === 'none' ? next({ state: 'INITIALIZING', error: '' }) : current;
    case 'suspend': return next({ state: 'SUSPENDED', micOwner: current.micOwner === 'command-recognizer' ? current.micOwner : 'none' });
    case 'timeout': return next({ state: 'TIMED_OUT', enabled: false, error: '' });
    case 'pause': return next({ state: 'PAUSED', enabled: false, error: '' });
    case 'recoverable-error': return next({ state: 'RECOVERING_FROM_ERROR', error: String(event.message || 'microphone-interrupted') });
    case 'permission-denied': return next({ state: 'ERROR', enabled: false, error: 'permission-denied' });
    case 'error': return next({ state: 'ERROR', enabled: false, error: String(event.message || 'unavailable') });
    case 'disable': return next({ state: 'PAUSED', enabled: false, error: '' });
    default: throw new Error(`Unknown hands-free event: ${event.type}`);
  }
}
function shouldResumeWake(state, { appForeground, permissionGranted, explicitConsent }) {
  return Boolean(state.enabled && explicitConsent && appForeground && permissionGranted && state.micOwner === 'none' && ['INITIALIZING', 'SPEAKING_RESPONSE', 'PROCESSING_COMMAND', 'RECOVERING_FROM_ERROR', 'WAKE_DETECTED', 'SUSPENDED'].includes(state.state));
}
function shouldPauseEnvironmentalAnnouncement(state) {
  return Boolean(state.enabled && ['WAKE_DETECTED', 'LISTENING_FOR_COMMAND', 'TRANSCRIBING_COMMAND', 'PROCESSING_COMMAND', 'SPEAKING_RESPONSE'].includes(state.state));
}
function wakeRecoveryDelay(attempt) { return WAKE_RECOVERY_DELAYS_MS[Math.max(0, Math.min(WAKE_RECOVERY_DELAYS_MS.length - 1, attempt))]; }
module.exports = { STATES, OWNERS, WAKE_RECOVERY_DELAYS_MS, initialHandsFreeState, transitionHandsFree, shouldResumeWake, shouldPauseEnvironmentalAnnouncement, wakeRecoveryDelay, createWakePermissionGate, isWakeCaptureActive, createVoiceSessionController };
