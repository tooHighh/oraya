package com.oraya.mobile;

import java.text.Normalizer;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Recognizes an addressed wake phrase and preserves the actual inline question. */
final class WakePhrase {
  private static final Pattern WORD = Pattern.compile("[\\p{L}\\p{N}]+");
  private static final Pattern TRIM_START = Pattern.compile("^[\\p{P}\\p{Z}\\s]+");
  private static final Pattern TRAILING_GREETING = Pattern.compile("(?iu)(?<=[.!?])\\s+(?:hey|hé|eh)[.!?]*$");

  private WakePhrase() {}

  static String commandAfterWake(String transcript) {
    Matcher words = WORD.matcher(transcript);
    if (!words.find()) return null;
    String greeting = Normalizer.normalize(words.group(), Normalizer.Form.NFC).toLowerCase(Locale.ROOT);
    if (!greeting.equals("hey") && !greeting.equals("hé") && !greeting.equals("eh")) return null;
    if (!words.find()) return null;
    String name = fold(words.group());
    if (name.equals("o") || name.equals("a")) {
      if (!words.find()) return null;
      name += fold(words.group());
    }
    if (!name.equals("oraya") && !name.equals("auraya") && !name.equals("oreya")
        && !name.equals("oraia") && !name.equals("aurea") && !name.equals("oria")
        && !name.equals("orea") && !name.equals("oreja")) return null;
    String command = TRIM_START.matcher(transcript.substring(words.end())).replaceFirst("").trim();
    return TRAILING_GREETING.matcher(command).replaceFirst("");
  }

  private static String fold(String word) {
    return Normalizer.normalize(word, Normalizer.Form.NFD)
        .replaceAll("\\p{M}+", "").toLowerCase(Locale.ROOT);
  }
}
