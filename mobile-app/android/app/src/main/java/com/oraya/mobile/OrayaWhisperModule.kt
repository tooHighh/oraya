package com.oraya.mobile

import android.Manifest
import android.annotation.SuppressLint
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import com.facebook.react.bridge.*
import com.facebook.react.common.LifecycleState
import com.facebook.react.modules.core.DeviceEventManagerModule
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.Semaphore
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong
import kotlin.concurrent.thread

internal object WhisperNative {
  init { System.loadLibrary("oraya_whisper") }
  external fun open(path: String): Long
  external fun close(handle: Long)
  external fun cancel(token: Long)
  external fun transcribe(handle: Long, pcm: ShortArray, language: String, token: Long, command: Boolean): String
}

class OrayaWhisperModule(private val context: ReactApplicationContext) :
  ReactContextBaseJavaModule(context), LifecycleEventListener {
  private class Session(
    val id: Double, val token: Long, val language: String, val model: String, val silenceFrames: Int,
    command: Boolean, val promise: Promise,
  ) {
    @Volatile var command = command
    @Volatile var commandAt = 0L
    @Volatile var running = true
    @Volatile var recorder: AudioRecord? = null
    @Volatile var reader: Thread? = null
    @Volatile var samples = 0L
    val settled = AtomicBoolean()
    val finishing = AtomicBoolean()
    val commandQueued = AtomicBoolean()
    val captureEnded = AtomicBoolean()
  }

  private val main = Handler(Looper.getMainLooper())
  private val lock = Any()
  private val decoder = Executors.newSingleThreadExecutor { task -> Thread(task, "OrayaWhisperDecoder") }
  private val queueSlots = Semaphore(2)
  @Volatile private var current: Session? = null
  @Volatile private var lastReader: Thread? = null
  @Volatile private var diagnostics = false
  @Volatile private var transcriptDiagnostics = false
  private var modelHandle = 0L
  private var loadedModel = ""

  init { context.addLifecycleEventListener(this) }
  override fun getName() = "OrayaWhisper"
  override fun onHostResume() = Unit
  override fun onHostPause() { cancelCapture() }
  override fun onHostDestroy() { cancelCapture() }

  override fun invalidate() {
    context.removeLifecycleEventListener(this)
    cancelCapture()
    decoder.execute {
      if (modelHandle != 0L) WhisperNative.close(modelHandle)
      modelHandle = 0L
    }
    decoder.shutdown()
    super.invalidate()
  }

  @ReactMethod fun addListener(name: String) = Unit
  @ReactMethod fun removeListeners(count: Int) = Unit
  @ReactMethod fun setDiagnosticsEnabled(enabled: Boolean) {
    diagnostics = enabled
    if (!enabled) transcriptDiagnostics = false
  }
  @ReactMethod fun setTranscriptDiagnosticsEnabled(enabled: Boolean) {
    transcriptDiagnostics = diagnostics && enabled
  }

  @ReactMethod
  fun start(id: Double, language: String, model: String, command: Boolean, silenceMs: Double, promise: Promise) {
    val session = synchronized(lock) {
      if (context.lifecycleState != LifecycleState.RESUMED) {
        promise.reject("wake_not_foreground", "Oraya must be in the foreground")
        return
      }
      if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
        promise.reject("wake_permission_required", "Microphone permission is required")
        return
      }
      if (current != null) {
        promise.reject("wake_busy", "An earlier microphone session is still active")
        return
      }
      Session(id, tokens.incrementAndGet(), if (language == "fr") "fr" else "en",
        if (model == "base") "base" else "tiny", silenceMs.toInt().coerceIn(1000, 1500) / 20,
        command, promise).also { current = it }
    }
    decoder.execute {
      if (current !== session) return@execute
      var code = "whisper_model_load_failed"
      try {
        if (modelHandle == 0L || loadedModel != session.model) {
          status(session, "model-loading")
          if (modelHandle != 0L) WhisperNative.close(modelHandle)
          modelHandle = 0L
          val started = SystemClock.elapsedRealtime()
          modelHandle = WhisperNative.open(modelFile(session.model).absolutePath)
          check(modelHandle != 0L)
          loadedModel = session.model
          status(session, "model-ready", elapsed = SystemClock.elapsedRealtime() - started)
        } else {
          status(session, "model-ready", elapsed = 0)
        }
        code = "whisper_microphone_release_timeout"
        check(awaitReader(lastReader))
        synchronized(lock) {
          if (current !== session) return@execute
          val reader = thread(start = false, name = "OrayaWhisperCapture", isDaemon = true) { readAudio(session) }
          session.reader = reader
          lastReader = reader
          reader.start()
        }
      } catch (_: Throwable) { failure(session, code) }
    }
  }

  @ReactMethod
  fun stop(promise: Promise) {
    val reader = cancelCapture()
    if (reader?.isAlive != true) { promise.resolve(null); return }
    thread(name = "OrayaWhisperRelease", isDaemon = true) {
      if (awaitReader(reader)) promise.resolve(null)
      else promise.reject("whisper_microphone_release_timeout", "Android did not release the microphone")
    }
  }

  private fun requestRelease(session: Session) {
    session.running = false
    try { session.recorder?.stop() } catch (_: Exception) {}
  }

  private fun cancelCapture(): Thread? {
    val session = synchronized(lock) { current.also { current = null } }
    if (session != null) {
      try { WhisperNative.cancel(session.token) } catch (_: LinkageError) {}
      requestRelease(session)
      rejectPending(session, "wake_start_cancelled")
    }
    return lastReader
  }

  private fun awaitReader(reader: Thread?): Boolean {
    if (reader == null || reader === Thread.currentThread()) return true
    return try {
      reader.join(2500)
      !reader.isAlive
    } catch (_: InterruptedException) {
      Thread.currentThread().interrupt()
      false
    }
  }

  @SuppressLint("MissingPermission")
  private fun readAudio(session: Session) {
    var recorder: AudioRecord? = null
    var errorCode: String? = "whisper_microphone_open_failed"
    try {
      status(session, "microphone-opening")
      val minimum = AudioRecord.getMinBufferSize(16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
      check(minimum > 0)
      val mic = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, 16000,
        AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, maxOf(minimum * 2, 3200))
      recorder = mic
      check(mic.state == AudioRecord.STATE_INITIALIZED)
      check(mic.sampleRate == 16000 && mic.channelCount == 1 && mic.audioFormat == AudioFormat.ENCODING_PCM_16BIT)
      synchronized(lock) {
        if (current !== session || context.lifecycleState != LifecycleState.RESUMED) return
        mic.startRecording()
        check(mic.recordingState == AudioRecord.RECORDSTATE_RECORDING)
        session.recorder = mic
      }
      errorCode = "whisper_no_audio_samples"
      val endpoint = VoiceEndpoint()
      val frame = ShortArray(VoiceEndpoint.FRAME)
      var offset = 0
      var lastEvidence = 0L
      var lastSampleAt = SystemClock.elapsedRealtime()
      while (session.running && current === session) {
        // A stalled input route must not trap this thread inside a blocking read.
        val count = mic.read(frame, offset, frame.size - offset, AudioRecord.READ_NON_BLOCKING)
        if (!session.running || current !== session) break
        val now = SystemClock.elapsedRealtime()
        if (count < 0) { errorCode = "whisper_audio_read_failed"; break }
        if (count == 0) {
          val waitingForFirstSample = session.samples == 0L
          val stallLimit = if (waitingForFirstSample) 3000 else 2500
          if (now - lastSampleAt >= stallLimit) {
            errorCode = if (waitingForFirstSample) "whisper_no_audio_samples" else "whisper_audio_stalled"
            break
          }
          Thread.sleep(5)
          continue
        }
        lastSampleAt = now
        if (session.samples == 0L || now - lastEvidence >= 750) {
          if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q && mic.activeRecordingConfiguration?.isClientSilenced == true) {
            errorCode = "whisper_audio_silenced"
            break
          }
          lastEvidence = now
          if (session.samples > 0L && diagnostics) evidence(session, frame)
        }
        session.samples += count
        if (session.settled.compareAndSet(false, true)) {
          if (session.command) session.commandAt = now
          val active = Arguments.createMap().apply {
            putDouble("sessionId", session.id)
            putBoolean("modelLoaded", true)
            putBoolean("captureRunning", mic.recordingState == AudioRecord.RECORDSTATE_RECORDING)
            putDouble("samplesReceived", session.samples.toDouble())
          }
          main.post { session.promise.resolve(active) }
          status(session, "samples-received", "pcm16-mono-16000hz")
          status(session, if (session.command) "command-capture-active" else "wake-monitoring-active")
          errorCode = null
        }
        offset += count
        if (offset != frame.size) continue
        offset = 0
        val command = session.command
        if (command && session.commandQueued.get()) break
        // Wake audio can already contain the command. Its endpoint must allow the same pauses.
        val wasSpeaking = endpoint.hasSpeech()
        val captured = endpoint.add(frame, session.silenceFrames, VoiceEndpoint.MAX_SAMPLES)
        if (!wasSpeaking && endpoint.hasSpeech()) {
          status(session, "speech-start", if (command) "command" else "wake-or-inline")
        }
        if (wasSpeaking && captured == null && !endpoint.hasSpeech() && diagnostics) {
          status(session, "capture-rejected", "vad_rejected_segment", voicedMs = endpoint.voicedMs())
        }
        val elapsed = now - session.commandAt
        val timedOut = command && (elapsed >= 20000 || (elapsed >= 8500 && !endpoint.hasSpeech()))
        val segment = captured ?: if (timedOut) endpoint.finish() else null
        if (segment != null) {
          val reason = if (timedOut || endpoint.hitLimit()) "vad-max-utterance" else "vad-speech-ended"
          status(session, "speech-end", reason, captureMs = segment.size / 16, voicedMs = endpoint.voicedMs())
          if (enqueue(session, segment, now - endpoint.trailingSilenceMs(), command, reason)) {
            if (command) break
          } else if (command) {
            if (!session.commandQueued.get()) complete(session, "", "whisper_queue_busy")
            break
          }
        } else if (timedOut) {
          status(session, "vad-timeout", "whisper_no_speech")
          if (!session.commandQueued.get()) complete(session, "", "whisper_no_speech")
          break
        }
      }
    } catch (_: Exception) {
      if (session.running && current === session) errorCode = errorCode ?: "whisper_audio_read_failed"
    } finally {
      synchronized(lock) { session.recorder = null }
      try { recorder?.stop() } catch (_: Exception) {}
      try { recorder?.release() } catch (_: Exception) {}
      if (errorCode != null && current === session && !session.finishing.get()) failure(session, errorCode)
    }
  }

  private fun enqueue(session: Session, pcm: ShortArray, endpointAt: Long, command: Boolean, reason: String): Boolean {
    if (!queueSlots.tryAcquire()) return false
    if (command && !session.commandQueued.compareAndSet(false, true)) {
      queueSlots.release()
      return false
    }
    try {
      decoder.execute {
        try {
          // A queued wake candidate still belongs to wake monitoring after a different candidate activates the command.
          if (current !== session || session.finishing.get() || (!command && session.command)) return@execute
          if (command && !releaseCommandCapture(session, reason)) {
            complete(session, "", "whisper_microphone_release_timeout")
            return@execute
          }
          if (current !== session) return@execute
          val started = SystemClock.elapsedRealtime()
          status(session, "whisper-inference-start", if (command) "command" else "wake-or-inline", captureMs = pcm.size / 16)
          val text = WhisperNative.transcribe(modelHandle, pcm, session.language, session.token, command).trim()
          if (current !== session || session.finishing.get()) return@execute
          status(session, if (command) "command-decoded" else "wake-decoded",
            code = if (text.isEmpty()) "whisper_no_transcript" else null,
            elapsed = SystemClock.elapsedRealtime() - started, fromEndpoint = SystemClock.elapsedRealtime() - endpointAt)
          if (command) {
            complete(session, text, if (text.isEmpty()) "whisper_no_transcript" else reason)
          } else {
            if (transcriptDiagnostics) emit(session, "wake-transcript", "whisper-final", text)
            val inline = WakePhrase.commandAfterWake(text)
            if (inline == null) {
              if (diagnostics) status(session, "wake-not-recognized", if (text.isEmpty()) "whisper_no_transcript" else "wake_phrase_mismatch")
              return@execute
            }
            session.commandAt = SystemClock.elapsedRealtime()
            session.command = true
            status(session, "wake-accepted", fromEndpoint = SystemClock.elapsedRealtime() - endpointAt)
            emit(session, "wake", if (inline.isEmpty()) "follow-up" else "inline")
            if (inline.isNotEmpty()) complete(session, inline, "whisper-inline")
          }
        } catch (error: Throwable) {
          if (current === session) {
            val code = if (error.message == "whisper_decode_timeout") "whisper_decode_timeout" else "whisper_decode_failed"
            status(session, "whisper-inference-error", code)
            if (!command && code == "whisper_decode_timeout") status(session, "wake-decode-timeout", code)
            else complete(session, "", code)
          }
        } finally { queueSlots.release() }
      }
    } catch (_: RejectedExecutionException) {
      queueSlots.release()
      return false
    }
    return true
  }

  private fun releaseCommandCapture(session: Session, reason: String): Boolean {
    requestRelease(session)
    if (!awaitReader(session.reader)) return false
    if (current === session && session.captureEnded.compareAndSet(false, true)) {
      emit(session, "capture-ended", reason)
    }
    return true
  }

  private fun complete(session: Session, transcript: String, reason: String) {
    if (current !== session || !session.finishing.compareAndSet(false, true)) return
    requestRelease(session)
    val finishAfterRelease = {
      val released = awaitReader(session.reader)
      if (released && session.command && current === session && session.captureEnded.compareAndSet(false, true)) {
        emit(session, "capture-ended", reason)
      }
      val owned = synchronized(lock) {
        if (current !== session) false else { current = null; true }
      }
      if (owned) {
        val result = if (released) transcript else ""
        val code = if (released) reason else "whisper_microphone_release_timeout"
        status(session, "stopped", code)
        emit(session, if (session.command) "command" else "error", code, result)
      }
    }
    if (session.reader === Thread.currentThread()) {
      thread(name = "OrayaWhisperFinalize", isDaemon = true) { finishAfterRelease() }
    } else {
      finishAfterRelease()
    }
  }

  private fun failure(session: Session, code: String) {
    status(session, "capture-failed", code)
    if (!session.settled.get()) {
      synchronized(lock) { if (current === session) current = null }
      rejectPending(session, code)
    } else complete(session, "", code)
  }

  private fun rejectPending(session: Session, code: String) {
    if (session.settled.compareAndSet(false, true)) main.post {
      session.promise.reject(code, "Oraya could not start offline voice capture ($code)")
    }
  }

  private fun modelFile(model: String): File {
    val name = "ggml-$model-q5_1.bin"
    val target = File(context.filesDir, "whisper-v1.8.2-$name")
    context.assets.open("oraya-whisper/$name").use { input ->
      if (!target.isFile || target.length() != input.available().toLong()) {
        val temporary = File(context.filesDir, "$name.part")
        temporary.outputStream().use(input::copyTo)
        check(temporary.renameTo(target))
      }
    }
    return target
  }

  private fun evidence(session: Session, frame: ShortArray) {
    var squares = 0.0
    var peak = 0
    for (sample in frame) {
      val value = sample.toInt()
      squares += value.toDouble() * value
      peak = maxOf(peak, kotlin.math.abs(value))
    }
    event("OrayaWhisperEvent", session, "level") {
      putDouble("rms", kotlin.math.sqrt(squares / frame.size) / 32768)
      putDouble("peak", peak / 32768.0)
      putDouble("samplesReceived", session.samples.toDouble())
    }
  }

  private fun status(
    session: Session, stage: String, code: String? = null, elapsed: Long? = null,
    fromEndpoint: Long? = null, captureMs: Int? = null, voicedMs: Int? = null,
  ) {
    Log.i("OrayaWhisper", "stage=$stage model=${session.model} code=${code ?: "-"} time_ms=${elapsed ?: -1} endpoint_ms=${fromEndpoint ?: -1}")
    event("OrayaWhisperStatus", session, stage) {
      putString("code", code)
      putString("engine", "whisper.cpp")
      if (elapsed != null) putDouble("elapsedMs", elapsed.toDouble())
      if (fromEndpoint != null) putDouble("endpointMs", fromEndpoint.toDouble())
      if (captureMs != null) putInt("captureMs", captureMs)
      if (voicedMs != null) putInt("voicedMs", voicedMs)
    }
  }

  private fun emit(session: Session, type: String, message: String, transcript: String = "") {
    event("OrayaWhisperEvent", session, type) {
      putString("message", message)
      if (transcript.isNotEmpty()) putString("transcript", transcript)
    }
  }

  private fun event(name: String, session: Session, type: String, fill: WritableMap.() -> Unit) {
    val data = Arguments.createMap().apply {
      putDouble("sessionId", session.id)
      putString("type", type)
      fill()
    }
    main.post {
      if (context.hasActiveReactInstance()) {
        context.getJSModule(DeviceEventManagerModule.RCTDeviceEventEmitter::class.java).emit(name, data)
      }
    }
  }

  companion object { private val tokens = AtomicLong() }
}

class OrayaWhisperPackage : com.facebook.react.ReactPackage {
  override fun createNativeModules(reactContext: ReactApplicationContext): List<NativeModule> = listOf(OrayaWhisperModule(reactContext))
  override fun createViewManagers(reactContext: ReactApplicationContext): List<com.facebook.react.uimanager.ViewManager<*, *>> = emptyList()
}
