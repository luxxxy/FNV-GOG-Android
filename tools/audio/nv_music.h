/* Included by dshow.c only in the GOG New Vegas build. dr_mp3.h is from
 * mackron/dr_libs @ 7f032b984ae5dd3ab8a58721375aca9200f91965 (MIT-0). */
#include <strings.h>
#define DR_MP3_NO_STDIO
#define DR_MP3_IMPLEMENTATION
#include "dr_mp3.h"

typedef struct {
    drmp3 mp3;
    unsigned char *data;
    uint64_t frames, start, end;
    double cursor;
    float pcm[2 * 1152];
} Track;

static void track_free(Track *t) {
    if (!t) return;
    if (t->frames) drmp3_uninit(&t->mp3);
    free(t->data);
    free(t);
}

/* This GOG build passes its own source filter to AddFilter. Its IBaseFilter
 * starts at +0x0c and the async reader stores its stream at +0x68+0x18.
 * Validate both vtables before using that layout. Keep all guest calls on
 * the caller's thread and never retain the filter after AddFilter returns. */
static Track *track_open(CPU *c, uint32_t filter) {
    if (filter < GUEST_IMAGE_BASE || filter > GUEST_VA_END - 0x78 ||
        M32(filter) != 0x0107cd6cu) return NULL;
    uint32_t stream = M32(filter + 0x74);
    if (stream < GUEST_IMAGE_BASE || stream > GUEST_VA_END - 0x138 ||
        M32(stream) != 0x0107cb4cu) return NULL;
    const char *path = GSTR(stream + 4);
    const char *end = memchr(path, 0, 260);
    if (!end || end - path < 4 || strcasecmp(end - 4, ".mp3")) return NULL;

    /* Use the game's stream so its file lookup and BSA precedence apply.
     * Size initializes the reader's length. Read returns HRESULT and writes
     * the actual byte count into the final argument. */
    const uint32_t chunk = 65536;
    uint32_t scratch = gmalloc(chunk + 8);
    if (!scratch) return NULL;
    Track *t = NULL;
    c->r[1] = stream;
    uint32_t size = rt_invoke(c, M32(M32(stream) + 12), 1, &scratch);
    if (!size || size > 64u * 1024 * 1024 || M32(scratch + 4)) goto done;
    t = calloc(1, sizeof *t);
    if (!t || !(t->data = malloc(size))) goto done;
    c->r[1] = stream;
    if (rt_invoke(c, M32(M32(stream) + 4), 2, (uint32_t[]){0, 0})) goto done;
    for (uint32_t pos = 0; pos < size;) {
        uint32_t want = size - pos < chunk ? size - pos : chunk;
        M32(scratch) = 0;
        c->r[1] = stream;
        if (rt_invoke(c, M32(M32(stream) + 8), 4, (uint32_t[]){scratch + 8, want, 0, scratch})) goto done;
        uint32_t n = M32(scratch);
        if (!n || n > want) goto done;
        memcpy(t->data + pos, MEM + scratch + 8, n);
        pos += n;
    }
    if (!drmp3_init_memory(&t->mp3, t->data, size, NULL)) goto done;
    t->frames = drmp3_get_pcm_frame_count(&t->mp3);
    if (!t->frames) drmp3_uninit(&t->mp3);
done:
    gfree(scratch);
    if (!t || !t->frames) {
        track_free(t);
        LOG("audio: cannot load MP3 %s (%u bytes)", path, size);
        return NULL;
    }
    LOG("audio: MP3 %s (%u Hz, %u channels)", path, t->mp3.sampleRate, t->mp3.channels);
    return t;
}

static double track_duration(Track *t) {
    return (double)t->frames / t->mp3.sampleRate;
}

static void track_seek(Track *t, double seconds) {
    uint64_t frame = seconds >= track_duration(t) ? t->frames : (uint64_t)(seconds * t->mp3.sampleRate);
    if (frame < t->frames && !drmp3_seek_to_pcm_frame(&t->mp3, frame)) return;
    t->cursor = frame;
    t->start = t->end = frame;
}

/* Decode small blocks from compressed memory. Keep the fractional cursor
 * across SDL callbacks for tracks with a different sample rate. */
static void track_mix(Track *t, float *out, int frames, int rate, int32_t volume) {
    float gain = volume <= -10000 ? 0 : volume >= 0 ? 1 : powf(10, volume / 2000.0f);
    double step = (double)t->mp3.sampleRate / rate;
    unsigned channels = t->mp3.channels;
    for (int i = 0; i < frames && t->cursor < t->frames; ++i, t->cursor += step) {
        uint64_t frame = (uint64_t)t->cursor;
        if (frame >= t->end) {
            t->start = t->end;
            t->end += drmp3_read_pcm_frames_f32(&t->mp3, 1152, t->pcm);
            if (frame >= t->end) {
                t->cursor = t->frames;
                break;
            }
        }
        const float *p = t->pcm + (frame - t->start) * channels;
        out[2*i] += gain * p[0];
        out[2*i + 1] += gain * p[channels - 1];
    }
}
