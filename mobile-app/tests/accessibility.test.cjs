'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');

const appPath = path.resolve(process.cwd(), 'App.tsx');
const appText = fs.readFileSync(appPath, 'utf8');
const source = ts.createSourceFile(appPath, appText, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);

function attributeNames(element) {
  return new Set(element.attributes.properties
    .filter((attribute) => ts.isJsxAttribute(attribute))
    .map((attribute) => attribute.name.getText(source)));
}

function findElements(tag) {
  const elements = [];
  const visit = (node) => {
    if ((ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) && node.tagName.getText(source) === tag) elements.push(node);
    ts.forEachChild(node, visit);
  };
  visit(source);
  return elements;
}

test('every native button has an explicit role, accessible name, and action', () => {
  const buttons = findElements('Pressable');
  assert.ok(buttons.length >= 12, `expected core actions and navigation, found ${buttons.length}`);
  for (const button of buttons) {
    const names = attributeNames(button);
    const line = source.getLineAndCharacterOfPosition(button.getStart(source)).line + 1;
    assert.ok(names.has('accessibilityRole'), `Pressable at line ${line} is missing a role`);
    assert.ok(names.has('accessibilityLabel'), `Pressable at line ${line} is missing an accessible name`);
    assert.ok(names.has('onPress'), `Pressable at line ${line} has no action`);
  }
});

test('every text field is named and gives task guidance', () => {
  const fields = findElements('TextInput');
  assert.ok(fields.length >= 4, 'question, memory search, server, and pairing fields should be present');
  for (const field of fields) {
    const names = attributeNames(field);
    const line = source.getLineAndCharacterOfPosition(field.getStart(source)).line + 1;
    assert.ok(names.has('accessibilityLabel'), `TextInput at line ${line} is missing a label`);
    assert.ok(names.has('accessibilityHint'), `TextInput at line ${line} is missing a hint`);
  }
});

test('main actions, screen-reader announcements, focus restoration, and duplicate guard are present', () => {
  for (const phrase of [
    "describe: 'Describe surroundings'", "start: 'Read text'", "questionAction: 'Ask a question'",
    "retrieve: 'Retrieve memories'", "repeatAnswer: 'Repeat the last answer'", "stop: 'Stop speaking'",
    "settings: 'Settings'", "describe: 'Décrire ce qui m’entoure'", "repeatAnswer: 'Répéter la dernière réponse'",
    "stop: 'Arrêter la lecture vocale'", "settings: 'Réglages'",
  ]) assert.ok(appText.includes(phrase), `missing localized workflow label: ${phrase}`);
  assert.match(appText, /AccessibilityInfo\.announceForAccessibility/);
  assert.match(appText, /AccessibilityInfo\.setAccessibilityFocus/);
  assert.match(appText, /operationInFlight\.current/);
  assert.match(appText, /permissionRequestInFlight\.current/);
  assert.match(appText, /accessibilityElementsHidden importantForAccessibility="no-hide-descendants"/);
  assert.match(appText, /AccessibilityInfo\.isScreenReaderEnabled\(\)/);
});

test('automatic foreground wake listening has an accessible pause and visible microphone state', () => {
  assert.ok(appText.includes("handsFreeEnable: 'Resume local wake listening'"));
  assert.ok(appText.includes("handsFreeDisable: 'Pause local wake listening'"));
  assert.ok(appText.includes("handsFreeEnable: 'Reprendre l’écoute locale du mot-clé'"));
  assert.ok(appText.includes("handsFreeDisable: 'Mettre en pause l’écoute locale'"));
  assert.match(appText, /if \(appForegroundRef\.current\) void wakeForegroundRef\.current\(\)/);
  assert.match(appText, /handsFreeHeaderButton/);
  assert.match(appText, /accessibilityLabel=\{handsFreeState\.enabled \? t\.handsFreeDisable : t\.handsFreeEnable\}/);
  assert.match(appText, /NativeModules\.OrayaWakeWord\.start\(sessionId\)/);
  assert.match(appText, /handsFreeEnabledRef\.current = false/);
  assert.match(appText, /if \(state !== 'active'\)[\s\S]{0,650}type: 'suspend'[\s\S]{0,360}stopWakeCapture\(\)/);
  assert.match(appText, /shouldPauseEnvironmentalAnnouncement\(handsFreeStateRef\.current\)/);
  const native = fs.readFileSync(path.resolve(process.cwd(), 'android/app/src/main/java/com/oraya/mobile/OrayaWakeWordModule.kt'), 'utf8');
  assert.match(native, /AudioRecord\(/);
  assert.match(native, /KeywordSpotter\(/);
  assert.match(native, /AudioRecord\.READ_BLOCKING/);
  assert.match(native, /emit\(sessionId, "wake", "HEY_ORAYA"\)/);
  assert.match(native, /sample_rate=\$SAMPLE_RATE/);
  assert.match(native, /audio_saved=false/);
  assert.match(native, /wake_detected/);
});

test('active wake-listening announcements do not speak the wake phrase into the open microphone', () => {
  const allStatuses = [...appText.matchAll(/handsFreeListening: '([^']+)'/gu)].map((match) => match[1]);
  assert.equal(allStatuses.length, 2, 'English and French active-listening statuses should both exist');
  assert.ok(allStatuses.every((status) => status.length > 0));
  for (const status of allStatuses) {
    assert.doesNotMatch(status, /hey\s+oraya/iu, 'do not acoustically play the wake phrase while detection is active');
  }
});

test('the obstacle check is an accessible bilingual one-photo Gemini action with bounded claims', () => {
  assert.ok(appText.includes("obstacleCheck: 'Check for visible obstacles'"));
  assert.ok(appText.includes("obstacleCheck: 'Vérifier les obstacles visibles'"));
  assert.match(appText, /accessibilityLabel=\{t\.obstacleCheck\} accessibilityHint=/);
  assert.match(appText, /captureAndAsk\(t\.obstaclePrompt, true, t\.checkingObstacles\)/);
  assert.match(appText, /Do not estimate distance/);
  assert.match(appText, /N’estime pas la distance/);
  assert.match(appText, /This is not a live warning/);
  assert.match(appText, /Ce n’est pas une alerte en direct/);
  assert.match(appText, /command\.action === 'obstacle'/);
});

test('primary controls meet large target sizing and contrast styles', () => {
  assert.match(appText, /primaryButton:\s*\{[^}]*minHeight:\s*60/);
  assert.match(appText, /secondaryButton:\s*\{[^}]*minHeight:\s*56/);
  assert.match(appText, /tab:\s*\{[^}]*minHeight:\s*52/);
  assert.match(appText, /input:\s*\{[^}]*minHeight:\s*56/);
  assert.match(appText, /optional:\s*\{[^}]*color:\s*'#d0dbd4'/);
});

test('connected workflow explains explicit live sharing and selected-frame backend processing in English and French', () => {
  assert.ok(appText.includes("openVideo: 'Open assignment streaming workflow'"));
  assert.ok(appText.includes('explicitly allow live video to the laptop dashboard'));
  assert.ok(appText.includes('select useful frames for server-side OCR'));
  assert.ok(appText.includes('video is not sent to Gemini continuously'));
  assert.ok(appText.includes("openVideo: 'Ouvrir le flux vidéo du projet'"));
  assert.ok(appText.includes('autorisez explicitement la vidéo en direct vers le tableau de bord'));
  assert.ok(appText.includes('les envoyer au serveur pour l’OCR'));
  assert.ok(appText.includes('la vidéo n’est pas envoyée en continu à Gemini'));
});
