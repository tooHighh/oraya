'use strict';

const VOICE_LISTENING_LIMIT_MS = 30000;
const VOICE_READY_LIMIT_MS = 6000;
const FINAL_RESULT_FALLBACK_MS = 5000;
const SEGMENT_PAUSE_MS = 2800;

function createRecognitionOptions(language, platform, androidApi = 0, diagnostics = false, englishLocale = 'en-US') {
  const isFrench = language === 'fr';
  const options = {
    lang: isFrench ? 'fr-FR' : englishLocale,
    continuous: false,
    interimResults: true,
    maxAlternatives: 3,
    addsPunctuation: true,
    contextualStrings: isFrench
      ? ['Oraya', 'décris ce qui m’entoure', 'lis ce texte', 'qu’est-ce qu’il y a devant moi', 'enregistre ça', 'répète ça', 'arrête de parler', 'aide-moi', 'passe en français', 'passe en anglais']
      : ['Oraya', 'describe my surroundings', 'read this text', 'what is in front of me', 'save this', 'repeat that', 'stop speaking', 'help', 'switch to French', 'switch to English'],
  };

  if (platform === 'android') {
    options.androidIntentOptions = {
      EXTRA_SPEECH_INPUT_MINIMUM_LENGTH_MILLIS: 3000,
      EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS: 2200,
      EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS: 2600,
    };
    if (androidApi >= 33) {
      // Keep the provider-owned mic. Services can fall back to one terminal result.
      options.androidIntentOptions.EXTRA_SEGMENTED_SESSION = 'android.speech.extras.SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS';
    }
    if (diagnostics) options.volumeChangeEventOptions = { enabled: true, intervalMillis: 500 };
  }

  return options;
}

function summarizeRecognitionResult(event) {
  const results = Array.isArray(event?.results) ? event.results : [];
  return {
    kind: event?.isFinal === true ? 'final_transcript' : 'partial_transcript',
    resultCount: results.length,
    longestCandidateChars: results.reduce((max, result) => Math.max(max, String(result?.transcript || '').length), 0),
    transcriptRedacted: true,
  };
}

function selectFinalTranscript(event, routeCommand) {
  if (event?.isFinal !== true) return null;
  const candidates = (Array.isArray(event.results) ? event.results : [])
    .map((result) => String(result?.transcript || '').trim())
    .filter(Boolean);
  if (candidates.length === 0) return '';
  const supported = candidates.find((candidate) => routeCommand(candidate).action !== 'unclear');
  return supported || candidates[0];
}

function appendFinalSegment(previous, next) {
  const first = previous.trim();
  const second = next.trim();
  if (!first || !second) return first || second;
  const words = (sentence) => sentence.toLowerCase().replace(/[.,?!;:]+/gu, '').split(/\s+/u);
  const firstWords = words(first);
  const secondWords = words(second);
  if (firstWords.every((word, index) => word === secondWords[index])) return second;
  if (secondWords.every((word, index) => word === firstWords[index])) return first;
  for (let overlap = Math.min(firstWords.length, secondWords.length) - 1; overlap >= 2; overlap--) {
    if (firstWords.slice(-overlap).every((word, index) => word === secondWords[index])) {
      return `${first} ${second.split(/\s+/u).slice(overlap).join(' ')}`;
    }
  }
  return `${first} ${second}`;
}

module.exports = {
  VOICE_LISTENING_LIMIT_MS,
  VOICE_READY_LIMIT_MS,
  FINAL_RESULT_FALLBACK_MS,
  SEGMENT_PAUSE_MS,
  createRecognitionOptions,
  summarizeRecognitionResult,
  selectFinalTranscript,
  appendFinalSegment,
};
