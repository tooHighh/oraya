import type { ExpoSpeechRecognitionOptions } from 'expo-speech-recognition';

export const VOICE_LISTENING_LIMIT_MS: number;
export const VOICE_READY_LIMIT_MS: number;
export const FINAL_RESULT_FALLBACK_MS: number;
export const SEGMENT_PAUSE_MS: number;
export function createRecognitionOptions(language: 'en' | 'fr', platform: string, androidApi?: number, diagnostics?: boolean, englishLocale?: 'en-US' | 'en-GB'): ExpoSpeechRecognitionOptions;
export function summarizeRecognitionResult(event: { isFinal?: boolean; results?: Array<{ transcript?: string }> }): {
  kind: 'partial_transcript' | 'final_transcript';
  resultCount: number;
  longestCandidateChars: number;
  transcriptRedacted: true;
};
export function selectFinalTranscript(
  event: { isFinal?: boolean; results?: Array<{ transcript?: string }> },
  routeCommand: (transcript: string) => { action: string },
): string | null;
export function appendFinalSegment(previous: string, next: string): string;
