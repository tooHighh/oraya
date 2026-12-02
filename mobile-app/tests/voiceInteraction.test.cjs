'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { initialVoiceState, transitionVoiceState, routeVoiceCommand } = require('../voiceInteraction.cjs');

test('routes every supported English voice command', () => {
  const commands = {
    'What is in front of me?': 'ask', 'Describe my surroundings.': 'describe', 'Read this text.': 'read',
    'What is on the table?': 'ask', 'Start environmental awareness': 'awareness-start', 'Stop environmental awareness': 'awareness-stop',
    'Check for obstacles.': 'obstacle', 'Check for nearby obstacles': 'obstacle', 'Look for obstacles': 'obstacle',
    'Repeat that.': 'repeat', 'Stop speaking.': 'stop', 'Save this.': 'save',
    'What did I see earlier?': 'recall', 'Help.': 'help',
    'Switch to French.': 'language', 'Switch to English.': 'language',
  };
  for (const [phrase, action] of Object.entries(commands)) assert.equal(routeVoiceCommand(phrase).action, action, phrase);
  assert.equal(routeVoiceCommand('Switch to French').language, 'fr');
});

test('routes natural multiword and polite English questions and commands', () => {
  const commands = [
    ['Could you tell me what is in front of me?', 'ask'],
    ['Tell me what is written on this page.', 'ask'],
    ['Please describe my surroundings.', 'describe'],
    ['Can you read the text, please?', 'read'],
    ['Could you help me?', 'help'],
    ['Please repeat the last answer.', 'repeat'],
    ['Would you stop speaking, please?', 'stop'],
    ['Hey Oraya, can you please read the words on this page for me?', 'read'],
    ['Please could you tell me what I can see?', 'ask'],
  ];
  for (const [phrase, action] of commands) assert.equal(routeVoiceCommand(phrase).action, action, phrase);
  assert.equal(routeVoiceCommand('Tell me what is written on this page.').prompt, 'tell me what is written on this page');
});

test('routes natural multiword and polite French questions and commands', () => {
  const commands = [
    ['Peux-tu me dire ce qu’il y a devant moi ?', 'ask'],
    ['Je voudrais savoir ce qui est écrit sur cette page.', 'ask'],
    ['S’il te plaît, lis le texte.', 'read'],
    ['Pourrais-tu m’aider ?', 'help'],
    ['Répète la dernière réponse.', 'repeat'],
  ];
  for (const [phrase, action] of commands) assert.equal(routeVoiceCommand(phrase).action, action, phrase);
});

test('routes French commands with punctuation and apostrophe normalization', () => {
  const commands = [
    ["Qu’est-ce qu’il y a devant moi ?", 'ask'], ['Décris ce qui m’entoure.', 'describe'],
    ["Vérifie s’il y a des obstacles", 'obstacle'], ['Cherche les obstacles.', 'obstacle'],
    ['Lis ce texte.', 'read'], ['Répète ça.', 'repeat'], ['Arrête de parler.', 'stop'],
    ['Enregistre ça.', 'save'], ["Qu’est-ce que j’ai vu tout à l’heure ?", 'recall'],
    ['Démarre la détection de l’environnement.', 'awareness-start'], ['Arrête la détection de l’environnement.', 'awareness-stop'],
    ['Aide-moi.', 'help'], ['Passe en français.', 'language'], ['Passe en anglais.', 'language'],
  ];
  for (const [phrase, action] of commands) assert.equal(routeVoiceCommand(phrase).action, action, phrase);
  assert.equal(routeVoiceCommand('Passe en français').language, 'fr');
  assert.equal(routeVoiceCommand('Passe en anglais').language, 'en');
});

test('unclear phrases do not fall through to Gemini or arbitrary questions', () => {
  assert.deepEqual(routeVoiceCommand('Tell me a joke'), { action: 'unclear' });
  assert.deepEqual(routeVoiceCommand('Tell me a joke'), { action: 'unclear' });
  assert.equal(routeVoiceCommand('What is that?').action, 'ask');
});

test('voice state machine accepts normal, cancellation, recovery, and speech interruption paths', () => {
  let state = initialVoiceState();
  state = transitionVoiceState(state, 'listening');
  state = transitionVoiceState(state, 'processing');
  state = transitionVoiceState(state, 'speaking');
  state = transitionVoiceState(state, 'listening');
  state = transitionVoiceState(state, 'cancelled');
  state = transitionVoiceState(state, 'idle');
  state = transitionVoiceState(state, 'error', 'no speech');
  state = transitionVoiceState(state, 'idle');
  assert.equal(state.state, 'idle');
  assert.throws(() => transitionVoiceState(state, 'cancelled'), /Invalid voice state transition/);
});

test('mobile implementation uses explicit, bounded, non-continuous push-to-talk', () => {
  const app = fs.readFileSync(path.resolve(process.cwd(), 'App.tsx'), 'utf8');
  assert.match(app, /VOICE_LISTENING_LIMIT_MS/);
  assert.match(app, /voiceEnabled/);
  assert.match(app, /routeVoiceCommand/);
  assert.match(app, /ExpoSpeechRecognitionModule\.start\(/);
  assert.match(app, /createRecognitionOptions\(language, Platform\.OS, Number\(Platform\.Version\), voiceDiagnosticsEnabledRef\.current, englishRecognitionLocale\)/);
  const speechCapture = fs.readFileSync(path.resolve(process.cwd(), 'speechCapture.cjs'), 'utf8');
  assert.match(speechCapture, /continuous: false/);
  assert.match(app, /if \(!event\.isFinal\)[\s\S]{0,600}return;/);
  assert.match(app, /recognition_start_requested/);
  assert.match(app, /partial_transcript/);
  assert.match(app, /final_transcript/);
  assert.match(app, /command_parse_error/);
  assert.match(app, /microphone_capture_started/);
  assert.match(app, /recognition_ended/);
  assert.doesNotMatch(speechCapture, /continuous:\s*true/);
  assert.match(app, /manualCommand && voiceState\.state === 'listening'[\s\S]*?accessibilityLabel=\{t\.voiceCancel\}/);
  assert.match(app, /accessibilityLabel=\{voiceCaptureCopy\.push\}/);
  assert.match(app, /const enabled = await enableVoiceCommands\(true\)/);
  assert.match(app, /startVoiceCommand\(true\)/);
  assert.match(app, /action === 'awareness-start'/);
  assert.match(app, /action === 'awareness-stop'/);
});
