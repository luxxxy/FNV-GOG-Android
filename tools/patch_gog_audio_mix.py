#!/usr/bin/env python3
"""Route the port's DirectSound buffers into its already-open XAudio2 stream.

Fallout New Vegas uses both audio paths. Opening a second SDL output device for
DirectSound can fail on Android backends that expose only one output stream.
The XAudio2 engine already owns the working device, so mix DirectSound buffers
into each XAudio2 output block instead.
"""
from pathlib import Path

DS_PATH = Path("port/runtime/dsound.c")
XA_PATH = Path("port/runtime/xaudio2.c")
MARKER = "GOG_DIRECTSOUND_SHARED_MIXER"


def require_once(source: str, needle: str, label: str) -> None:
    count = source.count(needle)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source match, found {count}")


def main() -> None:
    ds = DS_PATH.read_text(encoding="utf-8")
    xa = XA_PATH.read_text(encoding="utf-8")

    ds_marked = MARKER in ds
    xa_marked = MARKER in xa
    if ds_marked and xa_marked:
        print("DirectSound shared mixer is already installed.")
        return
    if ds_marked != xa_marked:
        raise SystemExit("Partial DirectSound shared-mixer patch detected; refusing to guess.")

    require_once(ds, "#define MIX_RATE 44100\n", "DirectSound sample-rate define")
    require_once(ds, "static SDL_AudioDeviceID g_dev;\n", "DirectSound SDL device")
    start = ds.find("static void mix_cb(void *ud, Uint8 *stream, int len) {")
    end = ds.find("static uint32_t buf_register(DSBuf *b) {", start)
    if start < 0 or end < 0 or end <= start:
        raise SystemExit("Could not locate the complete DirectSound output-mixer block.")
    require_once(ds, "        audio_open();\n", "DirectSound initialization call")

    shared_mixer = r'''/* GOG_DIRECTSOUND_SHARED_MIXER
 * DirectSound effects share the XAudio2-owned SDL output device. This avoids
 * opening a second Android output stream and keeps both paths synchronized. */
static void audio_init(void) {
    if (g_mix_lock) return;
    g_mix_lock = SDL_CreateMutex();
    if (!g_mix_lock) rt_fatal("dsound: SDL_CreateMutex failed: %s", SDL_GetError());
}

/* Add DirectSound buffers to the XAudio2 engine's interleaved stereo float
 * block. Called once per audio pass, outside XAudio2's voice mutex. */
void dsound_mix(float *out, int frames, int output_rate) {
    if (!out || frames <= 0 || output_rate <= 0 || !g_mix_lock) return;

    SDL_LockMutex(g_mix_lock);
    for (int k = 0; k < MAX_BUFFERS; k++) {
        DSBuf *b = g_bufs[k];
        if (!b || b->primary || !b->playing || !b->d || !b->d->size) continue;
        if (b->channels < 1 || (b->bits != 8 && b->bits != 16)) continue;

        uint32_t bpf = (uint32_t)(b->channels * b->bits / 8);
        if (!bpf) continue;
        double nframes = (double)(b->d->size / bpf);
        if (nframes <= 0.0) continue;
        double step = (double)(b->freq ? b->freq : (uint32_t)b->rate) / (double)output_rate;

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

        for (int i = 0; i < frames; i++) {
            uint32_t f = (uint32_t)b->pos;
            float l = sample_at(b, f, 0);
            float r = sample_at(b, f, 1);
            out[2 * i] += l * lv;
            out[2 * i + 1] += r * rv;
            b->pos += step;
            if (b->pos >= nframes) {
                if (b->looping) b->pos = fmod(b->pos, nframes);
                else {
                    b->pos = 0;
                    b->playing = 0;
                    break;
                }
            }
        }
    }
    SDL_UnlockMutex(g_mix_lock);

    /* XAudio2 has already mixed its voices; clip only after both paths add. */
    for (int i = 0; i < 2 * frames; i++) {
        if (out[i] > 1.0f) out[i] = 1.0f;
        else if (out[i] < -1.0f) out[i] = -1.0f;
    }
}

'''
    ds = ds[:start] + shared_mixer + ds[end:]
    ds = ds.replace("#define MIX_RATE 44100\n", "")
    ds = ds.replace("static SDL_AudioDeviceID g_dev;\n", "")
    ds = ds.replace("        audio_open();\n", "        audio_init();\n")
    if "audio_open" in ds or "mix_cb" in ds or "MIX_RATE" in ds or "g_dev" in ds:
        raise SystemExit("Unexpected DirectSound audio-device references remain after patch.")
    if "void dsound_mix(float *out, int frames, int output_rate)" not in ds:
        raise SystemExit("DirectSound shared mixer was not inserted.")

    require_once(xa, '#include <unistd.h>\n', "XAudio2 include anchor")
    xa = xa.replace(
        '#include <unistd.h>\n',
        '#include <unistd.h>\n\n/* Shared DirectSound effects are mixed into this output stream. */\n'
        'extern void dsound_mix(float *out, int frames, int output_rate);\n',
    )
    old_call = (
        "        engine_pass(c, frames, out);\n"
        "        if (g_dev) SDL_QueueAudio(g_dev, out, (Uint32)(sizeof(float) * 2 * (size_t)frames));"
    )
    new_call = (
        "        engine_pass(c, frames, out);\n"
        "        dsound_mix(out, frames, g_rate);\n"
        "        if (g_dev) SDL_QueueAudio(g_dev, out, (Uint32)(sizeof(float) * 2 * (size_t)frames));"
    )
    require_once(xa, old_call, "XAudio2 output queue")
    xa = xa.replace(old_call, new_call)
    xa = xa.replace("/* XAudio2 2.7 shim", "/* GOG_DIRECTSOUND_SHARED_MIXER */\n/* XAudio2 2.7 shim", 1)

    DS_PATH.write_text(ds, encoding="utf-8", newline="\n")
    XA_PATH.write_text(xa, encoding="utf-8", newline="\n")
    print("Installed shared DirectSound/XAudio2 mixing.")
    print("DirectSound no longer opens a competing SDL output device.")
    print("DirectSound effects are resampled into the active XAudio2 output rate.")


if __name__ == "__main__":
    main()
