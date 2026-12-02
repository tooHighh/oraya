package com.oraya.mobile;

/** Boosts quiet PCM blocks before wake-word inference. Levels are in PCM16 units. */
final class WakeInputGain {
  private static final double MAX_GAIN = 5.0; // About +14 dB.
  private static final double QUIET_PEAK = 350.0;
  private static final double FULL_BOOST_PEAK = 70.0;
  private static final double PEAK_DECAY = 0.8; // Per 100 ms block.
  private static final double FLOOR_RMS = 2.0;
  private static final double FULL_BOOST_RMS = 10.0;

  private double recentPeak;

  float multiplier(double rms, int peak) {
    // Hold loud peaks briefly so quiet syllables in normal speech stay close to unity gain.
    recentPeak = Math.max(peak, recentPeak * PEAK_DECAY);
    if (rms <= FLOOR_RMS || recentPeak >= QUIET_PEAK) return 1.0f;
    double aboveFloor = Math.min(1.0, (rms - FLOOR_RMS) / (FULL_BOOST_RMS - FLOOR_RMS));
    double belowQuietPeak = Math.min(1.0, (QUIET_PEAK - recentPeak) / (QUIET_PEAK - FULL_BOOST_PEAK));
    // Only sub-threshold peaks receive gain, giving the boosted audio ample headroom.
    return (float) (1.0 + (MAX_GAIN - 1.0) * aboveFloor * belowQuietPeak);
  }
}
