#include "oraya_decode.h"
#include <jni.h>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <vector>

namespace {
std::atomic<int64_t> cancelled_through{0};
using Clock = std::chrono::steady_clock;
struct DecodeJob {
    int64_t id;
    Clock::time_point deadline;
};
bool cancelled(int64_t id) {
    return id <= cancelled_through.load(std::memory_order_relaxed);
}
bool should_abort(void * data) {
    const auto & job = *static_cast<const DecodeJob *>(data);
    return cancelled(job.id) || Clock::now() >= job.deadline;
}

jstring to_java(JNIEnv * env, const std::string & text) {
    // Whisper emits standard UTF-8, while NewStringUTF expects modified UTF-8.
    const auto bytes = env->NewByteArray(static_cast<jsize>(text.size()));
    if (!bytes) return nullptr;
    env->SetByteArrayRegion(bytes, 0, static_cast<jsize>(text.size()), reinterpret_cast<const jbyte *>(text.data()));
    auto string_class = env->FindClass("java/lang/String");
    if (!string_class) return nullptr;
    auto constructor = env->GetMethodID(string_class, "<init>", "([BLjava/lang/String;)V");
    if (!constructor) return nullptr;
    return static_cast<jstring>(env->NewObject(string_class, constructor, bytes, env->NewStringUTF("UTF-8")));
}
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_oraya_mobile_WhisperNative_open(JNIEnv * env, jobject, jstring path) {
    const char * file = env->GetStringUTFChars(path, nullptr);
    if (!file) return 0;
    auto params = whisper_context_default_params();
    params.use_gpu = false;
    auto * context = whisper_init_from_file_with_params(file, params);
    env->ReleaseStringUTFChars(path, file);
    return reinterpret_cast<jlong>(context);
}

extern "C" JNIEXPORT void JNICALL
Java_com_oraya_mobile_WhisperNative_close(JNIEnv *, jobject, jlong handle) {
    if (handle) whisper_free(reinterpret_cast<whisper_context *>(handle));
}

extern "C" JNIEXPORT void JNICALL
Java_com_oraya_mobile_WhisperNative_cancel(JNIEnv *, jobject, jlong job) {
    auto current = cancelled_through.load(std::memory_order_relaxed);
    while (current < job && !cancelled_through.compare_exchange_weak(current, job, std::memory_order_relaxed)) {}
}

extern "C" JNIEXPORT jstring JNICALL
Java_com_oraya_mobile_WhisperNative_transcribe(JNIEnv * env, jobject, jlong handle,
                                            jshortArray samples, jstring language, jlong token, jboolean command) {
    DecodeJob job{static_cast<int64_t>(token), Clock::now() + std::chrono::milliseconds(command ? 9000 : 4500)};
    if (!handle || cancelled(job.id)) return env->NewStringUTF("");
    const auto count = env->GetArrayLength(samples);
    std::vector<jshort> input(count);
    env->GetShortArrayRegion(samples, 0, count, input.data());
    if (env->ExceptionCheck()) return nullptr;
    std::vector<float> pcm(count);
    for (int i = 0; i < count; ++i) pcm[i] = input[i] / 32768.0f;
    const char * locale = env->GetStringUTFChars(language, nullptr);
    if (!locale) return nullptr;
    int status = 0;
    auto text = decode_oraya(reinterpret_cast<whisper_context *>(handle), pcm.data(), count, locale, should_abort, &job, &status);
    env->ReleaseStringUTFChars(language, locale);
    if (cancelled(job.id)) return env->NewStringUTF("");
    const bool timeout = Clock::now() >= job.deadline;
    if (status != 0 || timeout) {
        env->ThrowNew(env->FindClass("java/lang/IllegalStateException"), timeout ? "whisper_decode_timeout" : "whisper_decode_failed");
        return nullptr;
    }
    return to_java(env, text);
}
