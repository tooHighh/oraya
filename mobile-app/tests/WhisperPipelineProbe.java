package com.oraya.mobile;

import java.util.Arrays;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;

/** Exercises the Android VAD and wake parser without Android or a microphone. */
public final class WhisperPipelineProbe {
  private static final short[] QUIET = new short[VoiceEndpoint.FRAME];
  private static final short[] VOICE = new short[VoiceEndpoint.FRAME];

  static {
    for (int i = 0; i < VOICE.length; ++i) VOICE[i] = (short) (i % 2 == 0 ? 1500 : -1500);
  }

  public static void main(String[] args) throws java.io.IOException {
    if (args.length == 3) {
      writeCapturedSegment(args[0], args[1], Integer.parseInt(args[2]));
      return;
    }
    check("".equals(WakePhrase.commandAfterWake("Hey, O'Raya!")), "split wake name");
    check("What can you see?".equals(WakePhrase.commandAfterWake("Hey Orea, What can you see?")), "inline remainder");
    check("What can you see?".equals(WakePhrase.commandAfterWake("Hey Orea, What can you see? Hey")), "partial repeated wake removed");
    check("Lis ce texte.".equals(WakePhrase.commandAfterWake("Hé, Auréa ! Lis ce texte.")), "accent folding and French remainder");
    for (String negative : new String[] {"Oraya", "Hey", "Heyorea", "Hey Oreo", "He Oraya", "We said hey Oraya", "Hey, are you ready?", "Hey Orayaish", ""}) {
      check(WakePhrase.commandAfterWake(negative) == null, "false wake: " + negative);
    }
    VoiceEndpoint endpoint = new VoiceEndpoint();
    for (int i = 0; i < 60; i++) check(endpoint.add(QUIET, 27, VoiceEndpoint.MAX_SAMPLES) == null, "silence reached decoder");
    short[] preRoll = new short[VoiceEndpoint.FRAME];
    Arrays.fill(preRoll, (short) 15);
    endpoint.add(preRoll, 66, VoiceEndpoint.MAX_SAMPLES);
    for (int i = 0; i < 12; i++) endpoint.add(VOICE, 66, VoiceEndpoint.MAX_SAMPLES);
    for (int i = 0; i < 50; i++) check(endpoint.add(QUIET, 66, VoiceEndpoint.MAX_SAMPLES) == null, "natural pause ended speech");
    for (int i = 0; i < 12; i++) endpoint.add(VOICE, 66, VoiceEndpoint.MAX_SAMPLES);
    for (int i = 0; i < 65; i++) check(endpoint.add(QUIET, 66, VoiceEndpoint.MAX_SAMPLES) == null, "early endpoint");
    short[] segment = endpoint.add(QUIET, 66, VoiceEndpoint.MAX_SAMPLES);
    check(segment != null && segment.length > 16000, "question was clipped");
    boolean retained = false;
    for (short sample : segment) retained |= sample == 15;
    check(retained, "pre-roll marker was lost");
    for (int i = 0; i < 25; i++) endpoint.add(VOICE, 66, VoiceEndpoint.MAX_SAMPLES);
    check(endpoint.finish() != null && !endpoint.hasSpeech(), "manual finish did not drain");
    short[] bounded = null;
    endpoint = new VoiceEndpoint();
    for (int i = 0; i < 60 && bounded == null; i++) bounded = endpoint.add(VOICE, 66, 32 * VoiceEndpoint.FRAME);
    check(bounded != null && bounded.length <= 32 * VoiceEndpoint.FRAME && endpoint.hitLimit(), "segment exceeded the bound");
    endpoint = new VoiceEndpoint();
    for (int i = 0; i < 160; i++) check(endpoint.add(VOICE, 66, VoiceEndpoint.MAX_SAMPLES) == null, "steady background reached decoder");
    endpoint = new VoiceEndpoint();
    for (int i = 0; i < 15; i++) endpoint.add(VOICE, 50, VoiceEndpoint.MAX_SAMPLES);
    for (int i = 0; i < 49; i++) check(endpoint.add(QUIET, 50, VoiceEndpoint.MAX_SAMPLES) == null, "early one-second endpoint");
    check(endpoint.add(VOICE, 50, VoiceEndpoint.MAX_SAMPLES) != null, "isolated click delayed automatic finish");
  }

  private static void writeCapturedSegment(String source, String destination, int silenceMs) throws java.io.IOException {
    ByteBuffer input = ByteBuffer.wrap(Files.readAllBytes(Path.of(source))).order(ByteOrder.LITTLE_ENDIAN);
    VoiceEndpoint endpoint = new VoiceEndpoint();
    int silenceFrames = silenceMs / 20;
    short[] frame = new short[VoiceEndpoint.FRAME];
    short[] segment = null;
    int count = 0;
    int totalFrames = (input.remaining() / Short.BYTES + VoiceEndpoint.FRAME - 1) / VoiceEndpoint.FRAME;
    for (int i = 0; i < totalFrames + silenceFrames; ++i) {
      for (int j = 0; j < frame.length; ++j) frame[j] = input.remaining() >= Short.BYTES ? input.getShort() : 0;
      short[] captured = endpoint.add(frame, silenceFrames, VoiceEndpoint.MAX_SAMPLES);
      if (captured != null) {
        segment = captured;
        count++;
      }
    }
    check(count == 1 && segment != null && !endpoint.hasSpeech(), "expected exactly one automatically ended segment, got " + count);
    ByteBuffer output = ByteBuffer.allocate(segment.length * Short.BYTES).order(ByteOrder.LITTLE_ENDIAN);
    for (short sample : segment) output.putShort(sample);
    Files.write(Path.of(destination), output.array());
    System.out.println("VAD capture " + segment.length / 16 + " ms");
  }

  private static void check(boolean valid, String message) {
    if (!valid) throw new AssertionError(message);
  }
}
