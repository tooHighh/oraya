package com.oraya.mobile;

/** Bounded 16 kHz PCM16 endpoint with a 300 ms pre-roll and a noise-adaptive gate. */
final class VoiceEndpoint {
  static final int FRAME = 320;
  static final int MAX_SAMPLES = 18 * 16000;
  private static final int PRE_ROLL = 15 * FRAME;
  private static final int START_FRAMES = 3;
  private static final int MIN_VOICED_FRAMES = 9;

  private final short[] tail = new short[PRE_ROLL];
  private final short[] utterance = new short[MAX_SAMPLES];
  private int ringEnd;
  private int ringSize;
  private int length;
  private int onset;
  private int voiced;
  private int silence;
  private int resumeFrames;
  private int lastTrailingSilenceFrames;
  private int lastVoicedFrames;
  private boolean lastLimit;
  private boolean stationaryOnset;
  private double stationaryLevel;
  private int stationaryFrames;
  private double noise = 18;
  private boolean active;

  boolean hasSpeech() { return active; }
  int trailingSilenceMs() { return lastTrailingSilenceFrames * 20; }
  int voicedMs() { return lastVoicedFrames * 20; }
  boolean hitLimit() { return lastLimit; }

  short[] add(short[] pcm, int endSilenceFrames, int maxSamples) {
    double power = 0;
    double sum = 0;
    for (short value : pcm) {
      power += (double) value * value;
      sum += value;
    }
    double mean = sum / FRAME;
    double rms = Math.sqrt(Math.max(0, power / FRAME - mean * mean));
    // A new steady fan or hum should eventually become part of the floor.
    if (Math.abs(rms - stationaryLevel) <= Math.max(4, 0.12 * stationaryLevel)) {
      stationaryFrames++;
    } else {
      stationaryLevel = rms;
      stationaryFrames = 1;
    }
    boolean stationary = stationaryFrames >= 35;
    if (active && stationary && rms >= 26 && voiced < 35) stationaryOnset = true;
    if (stationary) noise += 0.15 * (rms - noise);
    boolean loud = !stationary && rms >= Math.max(26, noise * (active ? 1.55 : 2.2));
    if (!active) {
      System.arraycopy(pcm, 0, tail, ringEnd, FRAME);
      ringEnd = (ringEnd + FRAME) % PRE_ROLL;
      ringSize = Math.min(PRE_ROLL, ringSize + FRAME);
      if (!loud && !stationary) noise += (rms < noise ? 0.10 : 0.02) * (rms - noise);
      onset = loud ? onset + 1 : 0;
      if (onset < START_FRAMES) return null;

      active = true;
      voiced = onset;
      int first = (ringEnd + PRE_ROLL - ringSize) % PRE_ROLL;
      int contiguous = Math.min(ringSize, PRE_ROLL - first);
      System.arraycopy(tail, first, utterance, 0, contiguous);
      System.arraycopy(tail, 0, utterance, contiguous, ringSize - contiguous);
      length = ringSize;
      return null;
    }
    if (length + FRAME > Math.min(maxSamples, MAX_SAMPLES)) return finish(true);
    System.arraycopy(pcm, 0, utterance, length, FRAME);
    length += FRAME;
    ++silence;
    resumeFrames = loud ? resumeFrames + 1 : 0;
    // A single click during a pause cannot reopen the gate or reset its timer.
    if (resumeFrames >= 2) {
      voiced++;
      silence = 0;
      stationaryOnset = false;
    }
    return silence >= endSilenceFrames ? finish() : null;
  }

  short[] finish() { return finish(false); }

  private short[] finish(boolean limit) {
    short[] segment = null;
    lastTrailingSilenceFrames = silence;
    lastVoicedFrames = voiced;
    lastLimit = limit;
    // A stationary onset with no earlier substantial speech is a noise event.
    if (voiced >= MIN_VOICED_FRAMES && !stationaryOnset) {
      int retained = length - Math.max(0, silence - 9) * FRAME;
      segment = java.util.Arrays.copyOf(utterance, retained);
    }
    active = false;
    stationaryOnset = false;
    onset = voiced = silence = resumeFrames = length = ringEnd = ringSize = 0;
    return segment;
  }
}
