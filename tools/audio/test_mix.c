#include "dsound.c"
#include <assert.h>

/* Exercise the real SDL callback without opening an audio device. */
float test_mix(int frames, uint32_t wav, uint32_t size) {
    if (!g_mix_lock) g_mix_lock = SDL_CreateMutex();
    assert(g_mix_lock);
    DSData data = {.data = wav, .size = size};
    DSBuf effect = {.d = &data, .channels = 1, .bits = 16, .rate = 44100, .playing = 1};
    if (wav) g_bufs[0] = &effect;
    float *out = calloc(frames * 2, sizeof(float));
    mix_cb(NULL, (Uint8 *)out, frames * 2 * sizeof(float));
    g_bufs[0] = NULL;
    float peak = 0;
    for (int i = 0; i < frames * 2; i++) {
        assert(isfinite(out[i]) && fabsf(out[i]) <= 1);
        peak = fmaxf(peak, fabsf(out[i]));
    }
    free(out);
    return peak;
}
