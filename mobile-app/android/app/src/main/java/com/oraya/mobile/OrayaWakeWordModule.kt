package com.oraya.mobile

import android.Manifest
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.media.ToneGenerator
import android.media.AudioManager
import android.media.AudioRecordingConfiguration
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.util.Log
import com.facebook.react.bridge.LifecycleEventListener
import com.facebook.react.common.LifecycleState
import com.facebook.react.bridge.Arguments
import com.facebook.react.bridge.Promise
import com.facebook.react.bridge.ReactApplicationContext
import com.facebook.react.bridge.ReactContextBaseJavaModule
import com.facebook.react.bridge.ReactMethod
import com.facebook.react.modules.core.DeviceEventManagerModule
import com.k2fsa.sherpa.onnx.FeatureConfig
import com.k2fsa.sherpa.onnx.KeywordSpotter
import com.k2fsa.sherpa.onnx.KeywordSpotterConfig
import com.k2fsa.sherpa.onnx.OnlineModelConfig
import com.k2fsa.sherpa.onnx.OnlineTransducerModelConfig
import java.io.File
import kotlin.concurrent.thread

/** Local-only, foreground-session wake phrase detector. It stores or transmits no microphone audio. */
class OrayaWakeWordModule(private val context: ReactApplicationContext) : ReactContextBaseJavaModule(context), LifecycleEventListener {
  @Volatile private var recording = false
  @Volatile private var modelLoaded = false
  @Volatile private var samplesReceived = 0L
  @Volatile private var diagnosticsEnabled = false
  @Volatile private var quietInputGainEnabled = true
  @Volatile private var audioRecord: AudioRecord? = null
  @Volatile private var worker: Thread? = null
  @Volatile private var sessionGeneration = 0
  private val captureLock = Any()
  private val mainHandler = Handler(Looper.getMainLooper())

  init { context.addLifecycleEventListener(this) }

  override fun onHostResume() = Unit
  override fun onHostPause() { cancelCapture() }
  override fun onHostDestroy() { cancelCapture() }

  override fun invalidate() {
    context.removeLifecycleEventListener(this)
    cancelCapture()
    super.invalidate()
  }

  override fun getName() = "OrayaWakeWord"

  @ReactMethod
  fun addListener(eventName: String) { /* Required by NativeEventEmitter. */ }

  @ReactMethod
  fun removeListeners(count: Int) { /* Required by NativeEventEmitter. */ }

  @ReactMethod
  fun setDiagnosticsEnabled(enabled: Boolean) {
    diagnosticsEnabled = enabled
    diagnosticLog(Log.INFO, "voice_diagnostics_enabled=$enabled; audio_saved=false; transcripts_saved=false")
  }

  @ReactMethod
  fun setQuietInputGainEnabled(enabled: Boolean) {
    quietInputGainEnabled = enabled
  }

  @ReactMethod
  fun start(sessionId: Double, promise: Promise) = synchronized(captureLock) startRequest@{
    if (context.lifecycleState != LifecycleState.RESUMED) {
      logStage("initialization-failed", "wake_not_foreground")
      promise.reject("wake_not_foreground", "Oraya must be in the foreground")
      return@startRequest
    }
    if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
      logStage("permission-missing", "wake_permission_required")
      promise.reject("wake_permission_required", "Microphone permission is required for hands-free listening")
      return@startRequest
    }
    if (worker?.isAlive == true) {
      logStage("initialization-failed", "wake_busy")
      promise.reject("wake_busy", "The previous wake detector is still releasing the microphone")
      return@startRequest
    }
    val generation = ++sessionGeneration
    modelLoaded = false
    samplesReceived = 0L
    val captureWorker = thread(start = false, name = "OrayaLocalWakeWord", isDaemon = true) {
      var spotter: KeywordSpotter? = null
      var stream: com.k2fsa.sherpa.onnx.OnlineStream? = null
      var recorder: AudioRecord? = null
      var recordingCallback: AudioManager.AudioRecordingCallback? = null
      var active = false
      var failureCode = "wake_model_load_failed"
      var startupError: String? = null
      var interruptionCode: String? = null
      var sampleTimeout: Runnable? = null
      var totalFrames = 0L
      var lastStatsAt = 0L
      var sessionStartedAt = 0L
      var windowReadCount = 0
      var windowZeroReads = 0
      var windowPartialReads = 0
      var windowClippedSamples = 0L
      var windowSampleCount = 0L
      var windowSumSquares = 0.0
      var windowPeak = 0
      var windowMaxReadGapMs = 0L
      var windowMaxInferenceMs = 0L
      var windowSlowInferenceReads = 0
      var previousReadStartNanos = 0L
      var lastLevelEventAt = 0L
      try {
        emitStatus(sessionId, "model-loading")
        val files = copyModelAssets()
        val model = OnlineModelConfig(
          transducer = OnlineTransducerModelConfig(
            encoder = File(files, "encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx").absolutePath,
            decoder = File(files, "decoder-epoch-12-avg-2-chunk-16-left-64.onnx").absolutePath,
            joiner = File(files, "joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx").absolutePath,
          ),
          tokens = File(files, "tokens.txt").absolutePath,
          numThreads = 1,
          provider = "cpu",
          modelType = "zipformer2",
          modelingUnit = "bpe",
          bpeVocab = File(files, "bpe.model").absolutePath,
        )
        spotter = KeywordSpotter(
          config = KeywordSpotterConfig(
            featConfig = FeatureConfig(sampleRate = SAMPLE_RATE, featureDim = 80),
            modelConfig = model,
            keywordsFile = File(files, "keywords.txt").absolutePath,
            keywordsScore = 1.5f,
            keywordsThreshold = 0.25f, // Per-keyword wake threshold (0.10) is bundled in keywords.txt.
            numTrailingBlanks = 2,
          ),
        )
        stream = spotter.createStream()
        modelLoaded = true
        if (generation != sessionGeneration) return@thread
        emitStatus(sessionId, "model-ready")
        failureCode = "wake_microphone_open_failed"
        emitStatus(sessionId, "microphone-opening")
        val minBuffer = AudioRecord.getMinBufferSize(SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        if (minBuffer <= 0) error("AudioRecord does not support 16 kHz mono input")
        val bufferBytes = maxOf(minBuffer * 2, FRAME_SAMPLES * 4)
        recorder = AudioRecord(
          MediaRecorder.AudioSource.VOICE_RECOGNITION,
          SAMPLE_RATE,
          AudioFormat.CHANNEL_IN_MONO,
          AudioFormat.ENCODING_PCM_16BIT,
          bufferBytes,
        )
        check(recorder.state == AudioRecord.STATE_INITIALIZED) { "The microphone could not be initialized" }
        if (generation != sessionGeneration) return@thread
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
          val activeRecorder = recorder
          val callback = object : AudioManager.AudioRecordingCallback() {
            override fun onRecordingConfigChanged(configs: MutableList<AudioRecordingConfiguration>) {
              val ownConfig = configs.firstOrNull { it.clientAudioSessionId == activeRecorder.audioSessionId }
              if (ownConfig?.isClientSilenced == true) synchronized(captureLock) {
                if (generation == sessionGeneration && recording) {
                  interruptionCode = "wake_capture_silenced"
                  recording = false
                  try { activeRecorder.stop() } catch (_: Exception) { }
                }
              }
            }
          }
          recordingCallback = callback
          recorder.registerAudioRecordingCallback(context.mainExecutor, callback)
        }
        val activeRecorder = recorder
        val timeout = Runnable {
          synchronized(captureLock) {
            if (generation == sessionGeneration && recording && samplesReceived == 0L) {
              interruptionCode = "wake_no_audio_samples"
              recording = false
              try { activeRecorder.stop() } catch (_: Exception) { }
            }
          }
        }
        sampleTimeout = timeout
        synchronized(captureLock) {
          if (generation != sessionGeneration || context.lifecycleState != LifecycleState.RESUMED) return@thread
          recorder.startRecording()
          check(recorder.recordingState == AudioRecord.RECORDSTATE_RECORDING) { "AudioRecord did not start" }
          audioRecord = recorder
          recording = true
          mainHandler.postDelayed(timeout, FIRST_SAMPLE_TIMEOUT_MS)
        }
        failureCode = "wake_audio_read_failed"
        sessionStartedAt = android.os.SystemClock.elapsedRealtime()
        lastStatsAt = sessionStartedAt

        val pcm = ShortArray(FRAME_SAMPLES)
        val inputGain = WakeInputGain()
        while (recording) {
          val readStartedAt = android.os.SystemClock.elapsedRealtimeNanos()
          if (previousReadStartNanos != 0L) {
            val gapMs = (readStartedAt - previousReadStartNanos) / 1_000_000L
            windowMaxReadGapMs = maxOf(windowMaxReadGapMs, gapMs)
          }
          previousReadStartNanos = readStartedAt
          val read = recorder.read(pcm, 0, pcm.size, AudioRecord.READ_BLOCKING)
          if (!recording) break
          if (read < 0) {
            diagnosticLog(Log.WARN, "wake_audio_read_error; code=$read; total_samples=$totalFrames; audio_saved=false")
            failureCode = when (read) {
              AudioRecord.ERROR_DEAD_OBJECT -> "wake_audio_device_lost"
              AudioRecord.ERROR_INVALID_OPERATION -> "wake_audio_invalid_operation"
              else -> "wake_audio_read_failed"
            }
            error("AudioRecord read failed with code $read")
          }
          if (read == 0) {
            windowZeroReads += 1
            continue
          }
          windowReadCount += 1
          if (read < pcm.size) windowPartialReads += 1
          totalFrames += read
          synchronized(captureLock) firstRead@{
            if (!recording || generation != sessionGeneration) return@firstRead
            samplesReceived = totalFrames
            if (!active) {
              if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q && recorder.activeRecordingConfiguration?.isClientSilenced == true) {
                failureCode = "wake_capture_silenced"
                error("Android silenced Oraya microphone access")
              }
              mainHandler.removeCallbacks(timeout)
              emitStatus(sessionId, "samples-received")
              active = true
              val status = captureStatus(sessionId, "wake-monitoring-active")
              mainHandler.post { promise.resolve(status) }
              emitStatus(sessionId, "wake-monitoring-active")
            }
          }
          if (!recording) break
          windowSampleCount += read
          var sumSquares = 0.0
          var blockPeak = 0
          for (index in 0 until read) {
            val sample = pcm[index].toInt()
            val magnitude = kotlin.math.abs(sample)
            blockPeak = maxOf(blockPeak, magnitude)
            if (magnitude > windowPeak) windowPeak = magnitude
            if (magnitude >= 32760) windowClippedSamples += 1
            sumSquares += sample.toDouble() * sample.toDouble()
          }
          windowSumSquares += sumSquares
          val blockRms = kotlin.math.sqrt(sumSquares / read)
          val adaptiveGain = inputGain.multiplier(blockRms, blockPeak)
          val gain = if (quietInputGainEnabled) adaptiveGain else 1.0f
          val now = android.os.SystemClock.elapsedRealtime()
          if (diagnosticsEnabled && now - lastLevelEventAt >= VOICE_LEVEL_INTERVAL_MS) {
            emit(sessionId, "level", "", blockRms / 32768.0, blockPeak / 32768.0)
            lastLevelEventAt = now
          }
          if (now - lastStatsAt >= DIAGNOSTIC_INTERVAL_MS) {
            val rms = if (windowSampleCount == 0L) 0.0 else kotlin.math.sqrt(windowSumSquares / windowSampleCount)
            diagnosticLog(Log.INFO, "wake_audio_stats; active=$recording; captured_seconds=${totalFrames.toDouble() / SAMPLE_RATE}; total_samples=$totalFrames; window_reads=$windowReadCount; zero_reads=$windowZeroReads; partial_reads=$windowPartialReads; window_rms=${"%.1f".format(rms)}; window_peak_pcm16=$windowPeak; clipped_samples=$windowClippedSamples; max_read_start_gap_ms=$windowMaxReadGapMs; max_inference_ms=$windowMaxInferenceMs; inference_over_100ms=$windowSlowInferenceReads; requested_sample_rate=$SAMPLE_RATE; actual_sample_rate=${recorder.sampleRate}; channels=${recorder.channelCount}; buffer_bytes=$bufferBytes; audio_saved=false")
            lastStatsAt = now
            windowReadCount = 0
            windowZeroReads = 0
            windowPartialReads = 0
            windowClippedSamples = 0L
            windowSampleCount = 0L
            windowSumSquares = 0.0
            windowPeak = 0
            windowMaxReadGapMs = 0L
            windowMaxInferenceMs = 0L
            windowSlowInferenceReads = 0
          }
          val samples = FloatArray(read) { pcm[it] * (gain / 32768.0f) }
          val inferenceStartedAt = android.os.SystemClock.elapsedRealtimeNanos()
          failureCode = "wake_model_inference_failed"
          stream.acceptWaveform(samples, SAMPLE_RATE)
          while (recording && spotter.isReady(stream)) {
            spotter.decode(stream)
            val result = spotter.getResult(stream)
            if (result.keyword.equals("HEY_ORAYA", ignoreCase = true)) {
              // sherpa-onnx requires a stream reset after every detected keyword.
              spotter.reset(stream)
              recording = false
              diagnosticLog(Log.INFO, "wake_detected; keyword=HEY_ORAYA; total_samples=$totalFrames; elapsed_ms=${android.os.SystemClock.elapsedRealtime() - sessionStartedAt}; audio_saved=false")
              emit(sessionId, "wake", "HEY_ORAYA")
              break
            }
          }
          val inferenceMs = (android.os.SystemClock.elapsedRealtimeNanos() - inferenceStartedAt) / 1_000_000L
          windowMaxInferenceMs = maxOf(windowMaxInferenceMs, inferenceMs)
          if (inferenceMs > FRAME_DURATION_MS) windowSlowInferenceReads += 1
          failureCode = "wake_audio_read_failed"
        }
        synchronized(captureLock) {
          interruptionCode?.let { code ->
            failureCode = code
            error("Wake capture interrupted")
          }
        }
      } catch (_: Throwable) {
        if (generation == sessionGeneration) {
          startupError = failureCode
          emitStatus(sessionId, if (active) "capture-failed" else "initialization-failed", failureCode)
          if (active) emit(sessionId, "error", failureCode)
        }
      } finally {
        sampleTimeout?.let(mainHandler::removeCallbacks)
        synchronized(captureLock) {
          recording = false
          audioRecord = null
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
          try { if (recordingCallback != null && recorder != null) recorder.unregisterAudioRecordingCallback(recordingCallback) } catch (_: Exception) { }
        }
        try { if (recorder?.recordingState == AudioRecord.RECORDSTATE_RECORDING) recorder.stop() } catch (_: Exception) { }
        try { recorder?.release() } catch (_: Exception) { }
        try { stream?.release() } catch (_: Exception) { }
        try { spotter?.release() } catch (_: Exception) { }
        modelLoaded = false
        if (!active) {
          val code = if (generation != sessionGeneration) "wake_start_cancelled" else startupError ?: "wake_not_foreground"
          mainHandler.post { promise.reject(code, "Wake detector startup ended ($code)") }
        }
        emitStatus(sessionId, "stopped")
      }
    }
    worker = captureWorker
    captureWorker.start()
  }

  private fun cancelCapture(): Thread? = synchronized(captureLock) {
    sessionGeneration += 1
    recording = false
    try { audioRecord?.stop() } catch (_: Exception) { }
    worker
  }

  @ReactMethod
  fun stop(promise: Promise) {
    val stoppingWorker = cancelCapture()
    if (stoppingWorker == null || stoppingWorker === Thread.currentThread()) {
      promise.resolve(null)
      return
    }
    thread(name = "OrayaWakeWordStopWait", isDaemon = true) {
      try {
        stoppingWorker.join(STOP_RELEASE_TIMEOUT_MS)
        if (stoppingWorker.isAlive) {
          promise.reject("wake_stop_timeout", "The local wake detector did not release the microphone in time")
        } else {
          promise.resolve(null)
        }
      } catch (error: InterruptedException) {
        Thread.currentThread().interrupt()
        promise.reject("wake_stop_interrupted", "Waiting for the local wake detector to stop was interrupted", error)
      }
    }
  }

  @ReactMethod
  fun playConfirmationTone(promise: Promise) {
    try {
      val tone = ToneGenerator(AudioManager.STREAM_NOTIFICATION, 70)
      tone.startTone(ToneGenerator.TONE_PROP_BEEP, 110)
      mainHandler.postDelayed({ tone.release() }, 180)
      promise.resolve(null)
    } catch (error: Throwable) {
      promise.reject("tone", error.message, error)
    }
  }

  private fun copyModelAssets(): File {
    val directory = File(context.filesDir, "oraya-wake-en-v1")
    directory.mkdirs()
    for (file in MODEL_FILES) {
      val destination = File(directory, file)
      val expectedBytes = context.assets.open("oraya-kws-en/$file").use { it.available().toLong() }
      if (destination.length() == expectedBytes && expectedBytes > 0) continue
      val temporary = File(directory, "$file.tmp")
      context.assets.open("oraya-kws-en/$file").use { input ->
        temporary.outputStream().use(input::copyTo)
      }
      check(temporary.renameTo(destination)) { "Failed to install wake model asset" }
    }
    return directory
  }

  private fun emit(sessionId: Double, type: String, message: String, rms: Double? = null, peak: Double? = null) {
    if (!context.hasActiveReactInstance()) return
    val data = Arguments.createMap().apply {
      putDouble("sessionId", sessionId)
      putString("type", type)
      putString("message", message)
      if (rms != null && peak != null) {
        putDouble("rms", rms)
        putDouble("peak", peak)
        putDouble("samplesReceived", samplesReceived.toDouble())
        putInt("sampleRate", SAMPLE_RATE)
        putInt("channels", 1)
      }
    }
    mainHandler.post {
      if (context.hasActiveReactInstance()) {
        context.getJSModule(DeviceEventManagerModule.RCTDeviceEventEmitter::class.java).emit("OrayaWakeWordEvent", data)
      }
    }
  }

  private fun captureStatus(sessionId: Double, stage: String, code: String? = null) = Arguments.createMap().apply {
    putDouble("sessionId", sessionId)
    putString("type", stage)
    putBoolean("modelLoaded", modelLoaded)
    putBoolean("captureRunning", recording && audioRecord?.recordingState == AudioRecord.RECORDSTATE_RECORDING)
    putDouble("samplesReceived", samplesReceived.toDouble())
    putString("code", code)
  }

  private fun emitStatus(sessionId: Double, stage: String, code: String? = null) {
    logStage(stage, code)
    val data = captureStatus(sessionId, stage, code)
    mainHandler.post {
      if (context.hasActiveReactInstance()) {
        context.getJSModule(DeviceEventManagerModule.RCTDeviceEventEmitter::class.java).emit("OrayaWakeWordStatus", data)
      }
    }
  }

  private fun logStage(stage: String, code: String? = null) {
    Log.println(if (code == null) Log.INFO else Log.WARN, TAG, "stage=$stage; code=${code ?: "none"}; audio_saved=false")
  }
  /** Aggregate, debug-build-only audio telemetry. Never logs samples, transcripts, or recordings. */
  private fun diagnosticLog(priority: Int, message: String, error: Throwable? = null) {
    if (!BuildConfig.DEBUG) return
    if (error == null) Log.println(priority, TAG, message) else Log.println(priority, TAG, message + " exception=${error.javaClass.simpleName}")
  }

  companion object {
    private const val TAG = "OrayaWakeWord"
    private const val SAMPLE_RATE = 16000
    private const val FRAME_SAMPLES = 1600 // 100 ms, low CPU and bounded inference cadence.
    private const val FRAME_DURATION_MS = FRAME_SAMPLES * 1000L / SAMPLE_RATE
    private const val DIAGNOSTIC_INTERVAL_MS = 30000L
    private const val VOICE_LEVEL_INTERVAL_MS = 750L
    private const val FIRST_SAMPLE_TIMEOUT_MS = 3000L
    private const val STOP_RELEASE_TIMEOUT_MS = 3000L
    private val MODEL_FILES = listOf(
      "encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
      "decoder-epoch-12-avg-2-chunk-16-left-64.onnx",
      "joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
      "tokens.txt", "bpe.model", "keywords.txt",
    )
  }
}

class OrayaWakeWordPackage : com.facebook.react.ReactPackage {
  override fun createNativeModules(context: ReactApplicationContext): List<com.facebook.react.bridge.NativeModule> =
    listOf(OrayaWakeWordModule(context))
  override fun createViewManagers(context: ReactApplicationContext): List<com.facebook.react.uimanager.ViewManager<*, *>> = emptyList()
}
