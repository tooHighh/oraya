#pragma once

#include "whisper.h"
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstring>
#include <limits>
#include <string>
#include <vector>

inline int repeated_tail(const whisper_token_data * tokens, int count) {
    for (int period = 2; period <= std::min(count / 2, 32); ++period) {
        const int copies = period < 4 ? 3 : 2;
        if (count < period * copies) continue;
        bool repeats = true;
        const int start = count - period * copies;
        for (int i = start + period; i < count; ++i) {
            if (tokens[i].id != tokens[i - period].id) { repeats = false; break; }
        }
        if (repeats) return start + period;
    }
    return count;
}

inline void stop_repeating(whisper_context * context, whisper_state *, const whisper_token_data * tokens,
                           int count, float * logits, void *) {
    if (repeated_tail(tokens, count) == count) return;
    std::fill_n(logits, whisper_n_vocab(context), -std::numeric_limits<float>::infinity());
    logits[whisper_token_eot(context)] = 0;
}

inline std::string decode_oraya(whisper_context * context, const float * pcm, int count,
                               const char * language, ggml_abort_callback abort = nullptr,
                               void * abort_data = nullptr, int * decode_status = nullptr) {
    if (decode_status) *decode_status = 0;
    if (count <= 0) return {};
    double sum = 0;
    double power = 0;
    for (int i = 0; i < count; ++i) {
        sum += pcm[i];
        power += static_cast<double>(pcm[i]) * pcm[i];
    }
    const double mean = sum / count;
    // Reject near-zero or DC-only input before the decoder can hallucinate on it.
    if (power / count - mean * mean < 1e-8) return {};

    // A small beam helped Base on short wake clips. Keep longer commands and Tiny greedy.
    const bool short_base = count <= 2 * WHISPER_SAMPLE_RATE &&
        std::strcmp(whisper_model_type_readable(context), "base") == 0;
    auto params = whisper_full_default_params(short_base ? WHISPER_SAMPLING_BEAM_SEARCH : WHISPER_SAMPLING_GREEDY);
    if (short_base) params.beam_search.beam_size = 3;
    params.n_threads = 4;
    params.language = language;
    params.no_context = true;
    params.no_timestamps = true;
    params.print_special = false;
    params.print_progress = false;
    params.print_realtime = false;
    params.print_timestamps = false;
    params.temperature_inc = 0;
    params.suppress_blank = true;
    params.suppress_nst = true;
    params.no_speech_thold = 0.72f;
    params.max_tokens = std::clamp(count / 2000 + 12, 20, 160);
    params.audio_ctx = std::clamp((count + 319) / 320 + 32, 128, 1500);
    params.logits_filter_callback = stop_repeating;
    params.abort_callback = abort;
    params.abort_callback_user_data = abort_data;
    const int status = whisper_full(context, params, pcm, count);
    if (decode_status) *decode_status = status;
    if (status != 0) return {};

    std::string text;
    for (int i = 0; i < whisper_full_n_segments(context); ++i) {
        if (whisper_full_get_segment_no_speech_prob(context, i) >= params.no_speech_thold) continue;
        std::vector<whisper_token_data> tokens;
        for (int j = 0; j < whisper_full_n_tokens(context, i); ++j) {
            const auto token = whisper_full_get_token_data(context, i, j);
            if (token.id < whisper_token_eot(context)) tokens.push_back(token);
        }
        const int retained = repeated_tail(tokens.data(), static_cast<int>(tokens.size()));
        float probability = 0;
        for (int j = 0; j < retained; ++j) probability += tokens[j].p;
        if (retained && probability / retained >= 0.38f) {
            for (int j = 0; j < retained; ++j) text += whisper_token_to_str(context, tokens[j].id);
        }
    }
    return text;
}
