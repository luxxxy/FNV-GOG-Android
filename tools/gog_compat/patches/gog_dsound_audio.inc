/*
 * GOG-only DirectSound audio backend patch.
 *
 * The upstream 0.10.3 mixer requests AUDIO_F32SYS at one exact device format.
 * Some Android audio backends reject that request and the upstream code then
 * continues with a dead (silent) device.  New Vegas' GOG executable imports
 * DirectSoundCreate8 by DSOUND ordinal 11, so this is the output path used by
 * both the game and Bink's DirectSound fallback.
 *
 * Request the broadly supported signed-16-bit PCM format, allow the Android
 * backend to select its preferred sample rate/buffer size, and mix at the
 * actual opened rate.  The game-side DirectSound buffers remain unchanged.
 */
#include <math.h>

static unsigned g_mix_rate = MIX_RATE;
#define GOG_MAX_AUDIO_FRAMES 8192
static float g_mix_scratch[GOG_MAX_AUDIO_FRAMES * 2];

static void mix_cb(void *ud, Uint8 *stream, int len) {
    (void)ud;
    if (!stream || len <= 0) return;
    memset(stream, 0, (size_t)len);

    /* The device is opened as stereo AUDIO_S16SYS. */
    int frames = len / (int)(2 * sizeof(int16_t));
    if (frames <= 0 || !g_mix_lock) return;

    /* SDL callbacks are serial for one device; use bounded static scratch to
       keep mixing float precision before final PCM16 clipping. */
    if (frames > GOG_MAX_AUDIO_FRAMES) {
        LOG("gog-audio: callback too large (%d frames); dropping block", frames);
        return;
    }
    float *mix = g_mix_scratch;
    memset(mix, 0, (size_t)frames * 2 * sizeof(float));

    SDL_LockMutex(g_mix_lock);
    for (int k = 0; k < MAX_BUFFERS; ++k) {
        DSBuf *b = g_bufs[k];
        if (!b || b->primary || !b->playing || !b->d || !b->d->size) continue;
        if (b->channels < 1 || b->channels > 2 ||
            (b->bits != 8 && b->bits != 16) || b->rate <= 0) continue;

        uint32_t bpf = (uint32_t)(b->channels * b->bits / 8);
        if (!bpf) continue;
        double nframes = (double)(b->d->size / bpf);
        if (nframes <= 0.0) continue;

        double step = (double)(b->freq ? b->freq : (uint32_t)b->rate) /
                      (double)(g_mix_rate ? g_mix_rate : MIX_RATE);
        if (step <= 0.0) continue;

        float g3, p3;
        spatial(b, &g3, &p3);
        float vol = db_to_amp(b->volume) * g_master * g3;
        float lv = vol * (b->pan > 0 ? db_to_amp(-b->pan) : 1.0f);
        float rv = vol * (b->pan < 0 ? db_to_amp(b->pan) : 1.0f);
        if ((b->flags & DSBCAPS_CTRL3D) && b->channels == 1 && b->mode3d != 2) {
            float a = (p3 + 1.0f) * 0.78539816f;
            lv *= 1.41421356f * cosf(a);
            rv *= 1.41421356f * sinf(a);
        }

        for (int i = 0; i < frames; ++i) {
            uint32_t f = (uint32_t)b->pos;
            mix[2 * i] += sample_at(b, f, 0) * lv;
            mix[2 * i + 1] += sample_at(b, f, 1) * rv;
            b->pos += step;
            if (b->pos >= nframes) {
                if (b->looping) {
                    b->pos = fmod(b->pos, nframes);
                } else {
                    b->pos = 0.0;
                    b->playing = 0;
                    break;
                }
            }
        }
    }
    SDL_UnlockMutex(g_mix_lock);

    int16_t *out = (int16_t *)stream;
    for (int i = 0; i < frames * 2; ++i) {
        float value = mix[i];
        if (value >= 1.0f) out[i] = 32767;
        else if (value <= -1.0f) out[i] = -32768;
        else out[i] = (int16_t)lrintf(value * 32767.0f);
    }
}

static void audio_open(void) {
    if (g_dev) return;
    if (!g_mix_lock) g_mix_lock = SDL_CreateMutex();
    if (!g_mix_lock) {
        LOG("gog-audio: SDL_CreateMutex failed: %s", SDL_GetError());
        return;
    }

    SDL_AudioSpec want = {0}, have = {0};
    want.freq = MIX_RATE;
    want.format = AUDIO_S16SYS;
    want.channels = 2;
    want.samples = 1024;
    want.callback = mix_cb;

    /* Keep PCM16/stereo fixed, but let Android choose rate and callback size. */
    const int allowed = SDL_AUDIO_ALLOW_FREQUENCY_CHANGE |
                        SDL_AUDIO_ALLOW_SAMPLES_CHANGE;
    char first_error[256] = {0};
    rt_host_affinity_begin();
    g_dev = SDL_OpenAudioDevice(NULL, 0, &want, &have, allowed);
    rt_host_affinity_end();

    if (!g_dev) {
        snprintf(first_error, sizeof(first_error), "%s", SDL_GetError());
        SDL_ClearError();
        want.freq = 48000;
        want.samples = 512;
        rt_host_affinity_begin();
        g_dev = SDL_OpenAudioDevice(NULL, 0, &want, &have, allowed);
        rt_host_affinity_end();
    }

    if (!g_dev) {
        LOG("gog-audio: PCM16 device open failed (44.1kHz: %s; 48kHz: %s)",
            first_error[0] ? first_error : "not attempted", SDL_GetError());
        return;
    }

    if (have.format != AUDIO_S16SYS || have.channels != 2 || have.freq <= 0) {
        LOG("gog-audio: unsupported Android audio format 0x%x, %u channels, %d Hz",
            have.format, have.channels, have.freq);
        SDL_CloseAudioDevice(g_dev);
        g_dev = 0;
        return;
    }

    g_mix_rate = (unsigned)have.freq;
    LOG("gog-audio: opened Android PCM16 stereo output at %u Hz, %u-sample callback",
        g_mix_rate, have.samples);
    SDL_PauseAudioDevice(g_dev, 0);
}
