'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { routeVoiceCommand } = require('../voiceInteraction.cjs');
const {
  VOICE_LISTENING_LIMIT_MS,
  VOICE_READY_LIMIT_MS,
  FINAL_RESULT_FALLBACK_MS,
  SEGMENT_PAUSE_MS,
  appendFinalSegment,
  createRecognitionOptions,
  summarizeRecognitionResult,
  selectFinalTranscript,
} = require('../speechCapture.cjs');

test('recognition uses explicit speech locales independent of text-to-speech options', () => {
  const english = createRecognitionOptions('en', 'android');
  const french = createRecognitionOptions('fr', 'android');
  assert.equal(english.lang, 'en-US');
  assert.equal(french.lang, 'fr-FR');
  assert.equal(english.continuous, false);
  assert.equal(french.continuous, false);
  assert.equal(english.interimResults, true);
  assert.equal(createRecognitionOptions('en', 'android', 34, false, 'en-GB').lang, 'en-GB');
  assert.equal(createRecognitionOptions('fr', 'android', 34, true, 'en-GB').lang, 'fr-FR');
});

test('Android keeps the recognizer open for natural pauses with bounded silence and session limits', () => {
  const { androidIntentOptions, continuous, volumeChangeEventOptions } = createRecognitionOptions('en', 'android', 34, true);
  assert.equal(androidIntentOptions.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 2200);
  assert.equal(androidIntentOptions.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 2600);
  assert.equal(androidIntentOptions.EXTRA_SPEECH_INPUT_MINIMUM_LENGTH_MILLIS, 3000);
  assert.equal(androidIntentOptions.EXTRA_SEGMENTED_SESSION, 'android.speech.extras.SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS');
  assert.equal(continuous, false, 'Android retains ownership of the microphone');
  assert.equal(volumeChangeEventOptions.enabled, true);
  assert.equal(createRecognitionOptions('en', 'android', 32).androidIntentOptions.EXTRA_SEGMENTED_SESSION, undefined);
  assert.equal(createRecognitionOptions('en', 'android', 34).volumeChangeEventOptions, undefined);
  assert.equal(VOICE_LISTENING_LIMIT_MS, 30000);
  assert.equal(VOICE_READY_LIMIT_MS, 6000);
  assert.equal(FINAL_RESULT_FALLBACK_MS, 5000);
  assert.ok(SEGMENT_PAUSE_MS >= androidIntentOptions.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS);
  assert.equal(createRecognitionOptions('fr', 'ios').androidIntentOptions, undefined);
});

test('segmented and cumulative final results produce one command without repeating the overlap', () => {
  assert.equal(routeVoiceCommand('What').action, 'unclear');
  assert.equal(routeVoiceCommand('What is').action, 'unclear');
  const first = appendFinalSegment('', 'What is');
  const second = appendFinalSegment(first, 'in front');
  const final = appendFinalSegment(second, 'in front of me?');
  assert.equal(final, 'What is in front of me?');
  assert.equal(appendFinalSegment(final, 'what is in front of me'), 'what is in front of me');
  assert.equal(routeVoiceCommand(final).action, 'ask');
});

test('diagnostics identify partial/final results without logging transcript contents', () => {
  const partial = summarizeRecognitionResult({ isFinal: false, results: [{ transcript: 'what is in front' }] });
  const final = summarizeRecognitionResult({ isFinal: true, results: [{ transcript: 'what is in front of me' }] });
  assert.equal(partial.kind, 'partial_transcript');
  assert.equal(final.kind, 'final_transcript');
  assert.equal(final.longestCandidateChars, 22);
  assert.equal(JSON.stringify(final).includes('what is in front of me'), false);
  assert.equal(final.transcriptRedacted, true);
});

test('partial results are never processed and final alternatives can recover a parseable full command', () => {
  const partial = { isFinal: false, results: [{ transcript: 'what is in front of me' }] };
  assert.equal(selectFinalTranscript(partial, routeVoiceCommand), null);
  const final = {
    isFinal: true,
    results: [
      { transcript: 'some unrelated fragment' },
      { transcript: 'Could you tell me what is in front of me?' },
    ],
  };
  assert.equal(selectFinalTranscript(final, routeVoiceCommand), 'Could you tell me what is in front of me?');
  assert.equal(routeVoiceCommand(selectFinalTranscript(final, routeVoiceCommand)).action, 'ask');
});

test('dependency Logcat diagnostics redact partial and final transcript contents', () => {
  const patch = fs.readFileSync(path.resolve(process.cwd(), 'patches/expo-speech-recognition+58.0.1.patch'), 'utf8');
  for (const event of ['onResults', 'onPartialResults', 'onSegmentResults']) {
    assert.ok(patch.includes(`${event}(); result_count=`), `missing redacted ${event} log`);
  }
  const addedLines = patch.split(/\r?\n/u).filter((line) => line.startsWith('+'));
  assert.ok(addedLines.every((line) => !/results: \$(?:resultsList|nonEmptyStrings)|transcriptions: \$resultsList/u.test(line)));
  assert.ok(addedLines.some((line) => line.includes('transcript_redacted=true')));
  assert.ok(addedLines.some((line) => line.includes('"isSegment" to true')));
  assert.ok(addedLines.some((line) => line.includes('if (session == recognitionSession) callback()')));
  assert.ok(addedLines.some((line) => line.includes('sendEvent("audiobuffer", mapOf("byteCount" to buffer.size))')));
});
