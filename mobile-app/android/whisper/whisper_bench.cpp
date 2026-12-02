#include "oraya_decode.h"
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <vector>

int main(int argc, char ** argv) {
    if (argc < 4 || argc % 2 != 0) return 2;
    using Clock = std::chrono::steady_clock;
    auto since = [](auto time) {
        return std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - time).count();
    };
    const auto load_start = Clock::now();
    auto params = whisper_context_default_params();
    params.use_gpu = false;
    auto * context = whisper_init_from_file_with_params(argv[1], params);
    if (!context) return 3;
    std::cout << "load_ms=" << since(load_start) << '\n';
    int status = 0;
    for (int i = 2; i < argc; i += 2) {
        std::ifstream file(argv[i + 1], std::ios::binary);
        std::vector<float> pcm;
        for (int16_t sample; file.read(reinterpret_cast<char *>(&sample), sizeof(sample));) pcm.push_back(sample / 32768.0f);
        if (pcm.empty()) {
            status = 4;
            break;
        }
        const auto start = Clock::now();
        int decode_status = 0;
        const auto transcript = decode_oraya(context, pcm.data(), static_cast<int>(pcm.size()), argv[i], nullptr, nullptr, &decode_status);
        std::cout << "decode_ms=" << since(start) << '\t' << std::filesystem::path(argv[i+1]).filename().string()
                  << '\t' << transcript << '\n';
        if (decode_status != 0) { status = 5; break; }
    }
    whisper_free(context);
    return status;
}
