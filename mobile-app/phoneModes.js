'use strict';

const INDEPENDENT = 'independent';
const CONNECTED = 'connected';

function initialPhoneMode() {
  return { mode: INDEPENDENT, viewerConnected: false, videoAuthorized: false };
}

function selectPhoneMode(state, mode) {
  if (mode !== INDEPENDENT && mode !== CONNECTED) throw new Error('Unknown Oraya mode.');
  return { ...state, mode, videoAuthorized: mode === CONNECTED ? state.videoAuthorized : false };
}

function viewerChanged(state, connected) {
  return { ...state, viewerConnected: connected, videoAuthorized: connected ? state.videoAuthorized : false };
}

function authorizeVideo(state) {
  if (state.mode !== CONNECTED) throw new Error('Switch to connected mode before sharing video.');
  return { ...state, videoAuthorized: true };
}

function coreFeaturesAvailable() {
  return { camera: true, ocr: true, questions: true, speech: true, memory: true };
}

module.exports = { INDEPENDENT, CONNECTED, initialPhoneMode, selectPhoneMode, viewerChanged, authorizeVideo, coreFeaturesAvailable };
