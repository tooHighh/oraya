'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { optionsForLanguage, chooseVoice } = require('../speechVoice.cjs');

const voices = [
  { identifier: 'French', language: 'fr-FR', quality: 'Enhanced' },
  { identifier: 'English basic', language: 'en-US', quality: 'Default' },
  { identifier: 'English enhanced', language: 'en-US', quality: 'Enhanced' },
];
test('English selects an enhanced English voice and en-US locale', () => {
  const options = optionsForLanguage('en', voices, { rate: 0.9 });
  assert.equal(options.language, 'en-US');
  assert.equal(options.voice, 'English enhanced');
  assert.equal(options.rate, 0.9);
});
test('French selects a French voice and fr-FR locale', () => {
  const options = optionsForLanguage('fr', voices);
  assert.equal(options.language, 'fr-FR');
  assert.equal(options.voice, 'French');
});
test('never selects a French voice as English fallback', () => {
  assert.equal(chooseVoice([voices[0]], 'en'), null);
  assert.equal(optionsForLanguage('en', [voices[0]]).language, 'en-US');
});
