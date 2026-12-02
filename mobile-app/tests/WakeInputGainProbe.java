package com.oraya.mobile;

import java.util.Locale;
import java.util.Scanner;

/** Runs the Android gain code over RMS/peak pairs from the offline inference test. */
public final class WakeInputGainProbe {
  public static void main(String[] args) {
    WakeInputGain gain = new WakeInputGain();
    try (Scanner input = new Scanner(System.in).useLocale(Locale.ROOT)) {
      while (input.hasNextDouble()) {
        System.out.println(gain.multiplier(input.nextDouble(), input.nextInt()));
      }
    }
  }
}
