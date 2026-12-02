'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const nativePath = path.resolve(process.cwd(), 'android/app/src/main/java/com/oraya/mobile/OrayaWakeWordModule.kt');
const native = fs.readFileSync(nativePath, 'utf8');
const modelDir = path.resolve(process.cwd(), 'android/app/src/main/assets/oraya-kws-en');
const keywords = fs.readFileSync(path.join(modelDir, 'keywords.txt'), 'utf8').trim();
const modelInfo = fs.readFileSync(path.join(modelDir, 'MODEL_INFO.md'), 'utf8');

test('wake pipeline feeds mono 16 kHz PCM16 blocks to sherpa with PCM normalization', () => {
  assert.match(native, /AudioRecord\([\s\S]*?SAMPLE_RATE,[\s\S]*?AudioFormat\.CHANNEL_IN_MONO,[\s\S]*?AudioFormat\.ENCODING_PCM_16BIT/);
  assert.match(native, /recorder\.read\(pcm, 0, pcm\.size, AudioRecord\.READ_BLOCKING\)/);
  assert.match(native, /inputGain = WakeInputGain\(\)[\s\S]*?inputGain\.multiplier\(blockRms, blockPeak\)/);
  assert.match(native, /pcm\[it\] \* \(gain \/ 32768\.0f\)/);
  assert.match(native, /stream\.acceptWaveform\(samples, SAMPLE_RATE\)/);
  assert.match(native, /actual_sample_rate=\$\{recorder\.sampleRate\}/);
});

test('audio aggregates stay debug-only and release diagnostics report lifecycle stages without PCM', () => {
  assert.match(native, /if \(!BuildConfig\.DEBUG\) return/);
  for (const metric of [
    'window_rms=', 'window_peak_pcm16=', 'clipped_samples=', 'partial_reads=',
    'zero_reads=', 'max_read_start_gap_ms=', 'max_inference_ms=',
    'requested_sample_rate=', 'actual_sample_rate=', 'buffer_bytes=',
  ]) assert.ok(native.includes(metric), `missing raw-audio-free diagnostic ${metric}`);
  assert.match(native, /audio_saved=false/);
  assert.doesNotMatch(native, /Log\.[diwe]\([^\n]*(?:pcm\[|samples\.join|transcript=)/i);
  for (const stage of ['permission-missing', 'model-loading', 'model-ready', 'microphone-opening', 'samples-received', 'wake-monitoring-active', 'initialization-failed']) {
    assert.ok(native.includes(`"${stage}"`), `missing wake stage ${stage}`);
  }
  assert.match(native, /wake_no_audio_samples/);
  assert.match(native, /wake_model_load_failed/);
});

test('a detected keyword resets the sherpa stream before handling the event', () => {
  assert.match(native, /if \(result\.keyword\.equals\("HEY_ORAYA", ignoreCase = true\)\) \{\s*\/\/ sherpa-onnx requires a stream reset after every detected keyword\.\s*spotter\.reset\(stream\)/);
  assert.match(native, /emit\(sessionId, "wake", "HEY_ORAYA"\)/);
});

test('bundled wake keyword uses the model BPE representation and conservative existing threshold', () => {
  assert.equal(keywords, '▁HE Y ▁OR A Y A #0.10 @HEY_ORAYA');
  assert.match(modelInfo, /Zipformer transducer, int8 encoder\/joiner, CPU provider, one inference thread/);
  assert.match(modelInfo, /Wake phrase recognition is English-only/);
});
