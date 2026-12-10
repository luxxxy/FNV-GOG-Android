from pathlib import Path

DS = Path("port/runtime/dsound.c")
XA = Path("port/runtime/xaudio2.c")
JA = Path("port/android/app/src/main/java/com/tj/oblivion/LauncherActivity.java")
MARKER = "GOG_AUDIO_DIAGNOSTICS_V2"

def once(source, old, new, label):
    n = source.count(old)
    if n != 1:
        raise SystemExit(f"{label}: expected exactly one anchor, found {n}")
    return source.replace(old, new, 1)

ds = DS.read_text(encoding="utf-8")
xa = XA.read_text(encoding="utf-8")
ja = JA.read_text(encoding="utf-8")

if all(MARKER in s for s in (ds, xa, ja)):
    print("Audio diagnostics already installed.")
    raise SystemExit(0)
if any(MARKER in s for s in (ds, xa, ja)):
    raise SystemExit("Partial audio diagnostics patch detected; refusing to continue.")

# DirectSound: distinguish creation, writes, playback, actual mixing and signal level.
ds = once(ds, '#include <SDL2/SDL.h>\n',
          '#include <SDL2/SDL.h>\n#include <stdio.h>\n', "DirectSound stdio include")
ds = once(ds, 'static float g_master = 1.0f;\n',
          'static float g_master = 1.0f;\n'
          'static volatile uint64_t gog_ds_create, gog_ds_lock, gog_ds_locked_bytes;\n'
          'static volatile uint64_t gog_ds_play, gog_ds_mixbuf, gog_ds_mixframes;\n'
          'static volatile uint64_t gog_ds_nonzero_passes, gog_ds_peak;\n',
          "DirectSound counters")
ds = once(ds, 'SHIM(dsb_Play) {\n    DSBuf *b = B;\n',
          'SHIM(dsb_Play) {\n    DSBuf *b = B;\n'
          '    __atomic_add_fetch(&gog_ds_play, 1, __ATOMIC_RELAXED);\n',
          "DirectSound Play")
ds = once(ds, 'SHIM(dsb_Lock) {\n    /* (this, offset, bytes, p1, n1, p2, n2, flags) */\n    DSBuf *b = B;\n',
          'SHIM(dsb_Lock) {\n    /* (this, offset, bytes, p1, n1, p2, n2, flags) */\n    DSBuf *b = B;\n'
          '    __atomic_add_fetch(&gog_ds_lock, 1, __ATOMIC_RELAXED);\n',
          "DirectSound Lock")
ds = once(ds, '    if (n > size) n = size;\n    off %= size;\n',
          '    if (n > size) n = size;\n'
          '    __atomic_add_fetch(&gog_ds_locked_bytes, n, __ATOMIC_RELAXED);\n'
          '    off %= size;\n', "DirectSound locked bytes")
ds = once(ds, 'SHIM(ds_CreateSoundBuffer) {\n    uint32_t desc = ARG(1);\n',
          'SHIM(ds_CreateSoundBuffer) {\n    uint32_t desc = ARG(1);\n'
          '    __atomic_add_fetch(&gog_ds_create, 1, __ATOMIC_RELAXED);\n',
          "DirectSound buffer creation")

# The prior, tested mixer integration is deliberately kept intact. Instrument its exact post-patch body.
ds = once(ds,
          '    SDL_LockMutex(g_mix_lock);\n'
          '    for (int k = 0; k < MAX_BUFFERS; k++) {\n'
          '        DSBuf *b = g_bufs[k];\n',
          '    SDL_LockMutex(g_mix_lock);\n'
          '    float local_peak = 0.0f;\n'
          '    for (int k = 0; k < MAX_BUFFERS; k++) {\n'
          '        DSBuf *b = g_bufs[k];\n', "DirectSound mixer start")
ds = once(ds,
          '        if (!b || b->primary || !b->playing || !b->d || !b->d->size) continue;\n'
          '        if (b->channels < 1 || (b->bits != 8 && b->bits != 16)) continue;\n',
          '        if (!b || b->primary || !b->playing || !b->d || !b->d->size) continue;\n'
          '        __atomic_add_fetch(&gog_ds_mixbuf, 1, __ATOMIC_RELAXED);\n'
          '        __atomic_add_fetch(&gog_ds_mixframes, (uint64_t)frames, __ATOMIC_RELAXED);\n'
          '        if (b->channels < 1 || (b->bits != 8 && b->bits != 16)) continue;\n',
          "DirectSound active mix counters")
ds = once(ds,
          '            float l = sample_at(b, f, 0);\n'
          '            float r = sample_at(b, f, 1);\n'
          '            out[2 * i] += l * lv;\n'
          '            out[2 * i + 1] += r * rv;\n',
          '            float l = sample_at(b, f, 0);\n'
          '            float r = sample_at(b, f, 1);\n'
          '            float sl = l * lv, sr = r * rv;\n'
          '            float al = fabsf(sl), ar = fabsf(sr);\n'
          '            if (al > local_peak) local_peak = al;\n'
          '            if (ar > local_peak) local_peak = ar;\n'
          '            out[2 * i] += sl;\n'
          '            out[2 * i + 1] += sr;\n', "DirectSound signal measurement")
ds = once(ds,
          '    SDL_UnlockMutex(g_mix_lock);\n\n'
          '    /* XAudio2 has already mixed its voices; clip only after both paths add. */\n',
          '    SDL_UnlockMutex(g_mix_lock);\n'
          '    if (local_peak > 0.0f) __atomic_add_fetch(&gog_ds_nonzero_passes, 1, __ATOMIC_RELAXED);\n'
          '    uint64_t peak_milli = (uint64_t)(local_peak * 1000.0f);\n'
          '    uint64_t old_peak = __atomic_load_n(&gog_ds_peak, __ATOMIC_RELAXED);\n'
          '    if (peak_milli > old_peak) __atomic_store_n(&gog_ds_peak, peak_milli, __ATOMIC_RELAXED);\n\n'
          '    /* XAudio2 has already mixed its voices; clip only after both paths add. */\n',
          "DirectSound peak update")
ds = once(ds, '/* ---------------- IDirectSound8 ---------------- */\n',
          'void dsound_audio_diag(FILE *f) {\n'
          '    fprintf(f, "DirectSound created=%llu lock_calls=%llu locked_bytes=%llu play_calls=%llu "\n'
          '               "active_buffer_passes=%llu mixed_frames=%llu nonzero_passes=%llu peak_milli=%llu\\n",\n'
          '        (unsigned long long)__atomic_load_n(&gog_ds_create, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_ds_lock, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_ds_locked_bytes, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_ds_play, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_ds_mixbuf, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_ds_mixframes, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_ds_nonzero_passes, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_ds_peak, __ATOMIC_RELAXED));\n'
          '}\n\n'
          '/* ---------------- IDirectSound8 ---------------- */\n', "DirectSound report")
ds = ds.replace('/* GOG_DIRECTSOUND_SHARED_MIXER',
                '/* GOG_DIRECTSOUND_SHARED_MIXER\n * ' + MARKER, 1)
if MARKER not in ds:
    raise SystemExit("DirectSound mixer marker missing; refusing partial install.")

# XAudio2: record source voices/formats, submitted data, frames consumed, routing and final output.
xa = once(xa, '#include <unistd.h>\n',
          '#include <unistd.h>\n#include <stdio.h>\n', "XAudio2 stdio include")
xa = once(xa, 'static SDL_AudioDeviceID g_dev;\n',
          'static SDL_AudioDeviceID g_dev;\n'
          'static volatile uint64_t gog_xa_fmt[7], gog_xa_sources, gog_xa_submits, gog_xa_submit_bytes;\n'
          'static volatile uint64_t gog_xa_starts, gog_xa_queue_full, gog_xa_zero_frames;\n'
          'static volatile uint64_t gog_xa_mixpasses, gog_xa_frames_read, gog_xa_starved_passes;\n'
          'static volatile uint64_t gog_xa_route_ok, gog_xa_route_missing, gog_xa_outframes;\n'
          'static volatile uint64_t gog_xa_master_peak, gog_xa_final_peak;\n',
          "XAudio2 counters")
xa = once(xa,
          '    v->bpf = v->fmt == FMT_ADPCM ? 2 * v->in_ch : v->block_align ? v->block_align : v->in_ch * bits / 8;\n',
          '    v->bpf = v->fmt == FMT_ADPCM ? 2 * v->in_ch : v->block_align ? v->block_align : v->in_ch * bits / 8;\n'
          '    __atomic_add_fetch(&gog_xa_fmt[v->fmt], 1, __ATOMIC_RELAXED);\n',
          "XAudio2 source format counters")
xa = once(xa, '    v->kind = kind;\n',
          '    v->kind = kind;\n'
          '    if (kind == V_SOURCE) __atomic_add_fetch(&gog_xa_sources, 1, __ATOMIC_RELAXED);\n',
          "XAudio2 source voice counter")
xa = once(xa,
          '    if (!n && g_master && v != g_master) { dests[0] = g_master; n = 1; }\n'
          '    for (int i = 0; i < n; i++) {\n'
          '        Voice *d = dests[i];\n'
          '        if (!d || d->dead || !d->acc) continue;\n',
          '    if (!n && g_master && v != g_master) { dests[0] = g_master; n = 1; }\n'
          '    int routed = 0;\n'
          '    for (int i = 0; i < n; i++) {\n'
          '        Voice *d = dests[i];\n'
          '        if (!d || d->dead || !d->acc) continue;\n'
          '        routed++;\n', "XAudio2 route tracking start")
xa = once(xa,
          '                d->acc[f * d->in_ch + dc] += sum;\n'
          '            }\n'
          '    }\n'
          '}\n\n'
          'static void mix_source(Voice *v, int frames, float *tmp) {\n',
          '                d->acc[f * d->in_ch + dc] += sum;\n'
          '            }\n'
          '    }\n'
          '    if (routed) __atomic_add_fetch(&gog_xa_route_ok, 1, __ATOMIC_RELAXED);\n'
          '    else __atomic_add_fetch(&gog_xa_route_missing, 1, __ATOMIC_RELAXED);\n'
          '}\n\n'
          'static void mix_source(Voice *v, int frames, float *tmp) {\n', "XAudio2 route tracking end")
xa = once(xa,
          '    int ch = v->in_ch;\n'
          '    if (!v->primed) {\n',
          '    int ch = v->in_ch;\n'
          '    uint64_t played_before = v->played;\n'
          '    if (!v->qn) __atomic_add_fetch(&gog_xa_starved_passes, 1, __ATOMIC_RELAXED);\n'
          '    if (!v->primed) {\n', "XAudio2 source queue tracking")
xa = once(xa,
          '    route(v, tmp, frames);\n'
          '}\n\n'
          'static void engine_pass(CPU *c, int frames, float *out) {\n',
          '    route(v, tmp, frames);\n'
          '    __atomic_add_fetch(&gog_xa_mixpasses, 1, __ATOMIC_RELAXED);\n'
          '    __atomic_add_fetch(&gog_xa_frames_read, v->played - played_before, __ATOMIC_RELAXED);\n'
          '}\n\n'
          'static void engine_pass(CPU *c, int frames, float *out) {\n', "XAudio2 source frame counters")
xa = once(xa,
          'SHIM(xs_Start) { V->running = 1; RET(0, 3); }\n',
          'SHIM(xs_Start) { V->running = 1; __atomic_add_fetch(&gog_xa_starts, 1, __ATOMIC_RELAXED); RET(0, 3); }\n',
          "XAudio2 Start counter")
xa = once(xa,
          '    if (v->qn >= MAX_QUEUE) { pthread_mutex_unlock(&g_lock); RET(0x88960001u, 3); } /* XAUDIO2_E_INVALID_CALL */\n',
          '    if (v->qn >= MAX_QUEUE) {\n'
          '        __atomic_add_fetch(&gog_xa_queue_full, 1, __ATOMIC_RELAXED);\n'
          '        pthread_mutex_unlock(&g_lock);\n'
          '        RET(0x88960001u, 3);\n'
          '    } /* XAUDIO2_E_INVALID_CALL */\n',
          "XAudio2 queue-full counter")
xa = once(xa,
          '    v->qn++;\n'
          '    pthread_mutex_unlock(&g_lock);\n'
          '    RET(0, 3);\n'
          '}\n'
          'SHIM(xs_FlushSourceBuffers)',
          '    v->qn++;\n'
          '    __atomic_add_fetch(&gog_xa_submits, 1, __ATOMIC_RELAXED);\n'
          '    __atomic_add_fetch(&gog_xa_submit_bytes, x->bytes, __ATOMIC_RELAXED);\n'
          '    if (!x->nframes) __atomic_add_fetch(&gog_xa_zero_frames, 1, __ATOMIC_RELAXED);\n'
          '    pthread_mutex_unlock(&g_lock);\n'
          '    RET(0, 3);\n'
          '}\n'
          'SHIM(xs_FlushSourceBuffers)',
          "XAudio2 submitted-buffer counters")

# Declare the cross-file report function before use; keep all file I/O off the game thread.
xa = once(xa, 'static uint64_t now_us(void) {\n',
          'extern void dsound_audio_diag(FILE *f);\n\n'
          'static void gog_update_peak(volatile uint64_t *dst, float peak) {\n'
          '    uint64_t value = (uint64_t)(peak * 1000.0f);\n'
          '    uint64_t old = __atomic_load_n(dst, __ATOMIC_RELAXED);\n'
          '    while (value > old && !__atomic_compare_exchange_n(dst, &old, value, 0,\n'
          '            __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {}\n'
          '}\n\n'
          'static void gog_audio_report(void) {\n'
          '    char path[1200];\n'
          '    snprintf(path, sizeof(path), "%s/fnv_audio_diagnostics.txt", g_game_dir);\n'
          '    FILE *f = fopen(path, "w");\n'
          '    if (!f) return;\n'
          '    fprintf(f, "' + MARKER + '\\n");\n'
          '    fprintf(f, "XAudio2 device_open=%d sample_rate=%d engine_running=%d\\\\n", g_dev != 0, g_rate, g_running);\n'
          '    fprintf(f, "XAudio2 source_voices=%llu formats PCM16=%llu PCM8=%llu FLOAT32=%llu PCM24=%llu PCM32=%llu ADPCM=%llu UNSUPPORTED=%llu\\\\n",\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_sources, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_fmt[FMT_PCM16], __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_fmt[FMT_PCM8], __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_fmt[FMT_F32], __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_fmt[FMT_PCM24], __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_fmt[FMT_PCM32], __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_fmt[FMT_ADPCM], __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_fmt[FMT_NONE], __ATOMIC_RELAXED));\n'
          '    fprintf(f, "XAudio2 submits=%llu bytes=%llu starts=%llu read_frames=%llu mixed_passes=%llu starved_passes=%llu zero_frame_submits=%llu queue_full=%llu\\\\n",\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_submits, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_submit_bytes, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_starts, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_frames_read, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_mixpasses, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_starved_passes, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_zero_frames, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_queue_full, __ATOMIC_RELAXED));\n'
          '    fprintf(f, "XAudio2 routed_passes=%llu missing_routes=%llu output_frames=%llu master_peak_milli=%llu final_peak_milli=%llu\\\\n",\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_route_ok, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_route_missing, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_outframes, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_master_peak, __ATOMIC_RELAXED),\n'
          '        (unsigned long long)__atomic_load_n(&gog_xa_final_peak, __ATOMIC_RELAXED));\n'
          '    dsound_audio_diag(f);\n'
          '    fclose(f);\n'
          '}\n\n'
          'static uint64_t now_us(void) {\n',
          "XAudio2 report helper")

# The shared-mixer patch runs earlier in the workflow; instrument after that call, not the pre-patch anchor.
xa = once(xa,
          '    uint64_t next = now_us();\n    for (;;) {\n',
          '    uint64_t next = now_us(), last_report = 0;\n    for (;;) {\n',
          "XAudio2 report timer")
xa = once(xa,
          '        engine_pass(c, frames, out);\n'
          '        dsound_mix(out, frames, g_rate);\n'
          '        if (g_dev) SDL_QueueAudio(g_dev, out, (Uint32)(sizeof(float) * 2 * (size_t)frames));\n',
          '        engine_pass(c, frames, out);\n'
          '        float master_peak = 0.0f;\n'
          '        for (int i = 0; i < 2 * frames; i++) { float a = fabsf(out[i]); if (a > master_peak) master_peak = a; }\n'
          '        gog_update_peak(&gog_xa_master_peak, master_peak);\n'
          '        dsound_mix(out, frames, g_rate);\n'
          '        float final_peak = 0.0f;\n'
          '        for (int i = 0; i < 2 * frames; i++) { float a = fabsf(out[i]); if (a > final_peak) final_peak = a; }\n'
          '        gog_update_peak(&gog_xa_final_peak, final_peak);\n'
          '        __atomic_add_fetch(&gog_xa_outframes, (uint64_t)frames, __ATOMIC_RELAXED);\n'
          '        if (now_us() - last_report >= 2000000) { gog_audio_report(); last_report = now_us(); }\n'
          '        if (g_dev) SDL_QueueAudio(g_dev, out, (Uint32)(sizeof(float) * 2 * (size_t)frames));\n',
          "XAudio2 final output instrumentation")

xa = once(xa, '/* GOG_DIRECTSOUND_SHARED_MIXER */\n',
          '/* GOG_DIRECTSOUND_SHARED_MIXER */\n/* ' + MARKER + ' */\n',
          "XAudio2 diagnostics marker")

# Launcher button displays the report after returning from gameplay; no adb/logcat needed.
ja = once(ja, 'import android.app.Activity;\n',
          'import android.app.Activity;\nimport android.app.AlertDialog;\n',
          "Launcher AlertDialog import")
ja = once(ja, '    private Button playButton;\n',
          '    private Button playButton;\n    private Button audioDiagButton;\n',
          "Launcher diagnostics button field")
ja = once(ja,
          '        root.addView(playButton, lp);\n        setContentView(sv);\n',
          '        root.addView(playButton, lp);\n'
          '        audioDiagButton = new Button(this);\n'
          '        audioDiagButton.setText("View audio diagnostics");\n'
          '        audioDiagButton.setOnClickListener(v -> showAudioDiagnostics());\n'
          '        root.addView(audioDiagButton);\n'
          '        setContentView(sv);\n', "Launcher diagnostics button")
ja = once(ja, '    private void saveChoices() {\n',
          '    private void showAudioDiagnostics() {\n'
          '        String folder = prefs.getString("folder", null);\n'
          '        File report = folder == null ? null : new File(folder, "fnv_audio_diagnostics.txt");\n'
          '        StringBuilder content = new StringBuilder();\n'
          '        if (report != null && report.isFile()) {\n'
          '            try (BufferedReader r = new BufferedReader(new InputStreamReader(new FileInputStream(report)))) {\n'
          '                for (String line; (line = r.readLine()) != null; ) content.append(line).append(\'\\n\');\n'
          '            } catch (Exception e) { content.append("Read error: ").append(e); }\n'
          '        } else {\n'
          '            content.append("No report yet. Launch the game, play briefly, then return to this screen.");\n'
          '        }\n'
          '        TextView t = new TextView(this);\n'
          '        t.setText(content.toString());\n'
          '        t.setTextIsSelectable(true);\n'
          '        t.setTextSize(15);\n'
          '        int p = dp(16);\n'
          '        t.setPadding(p, p, p, p);\n'
          '        ScrollView s = new ScrollView(this);\n'
          '        s.addView(t);\n'
          '        new AlertDialog.Builder(this).setTitle("Audio diagnostics").setView(s).setPositiveButton("Close", null).show();\n'
          '    }\n\n'
          '    private void saveChoices() {\n', "Launcher diagnostics reader")
ja = once(ja, '        playButton.setEnabled(bad.isEmpty());\n',
          '        playButton.setEnabled(bad.isEmpty());\n'
          '        audioDiagButton.setEnabled(path != null && new File(path).isDirectory());\n',
          "Launcher diagnostics enable")
ja = once(ja, 'public class LauncherActivity extends Activity {\n',
          'public class LauncherActivity extends Activity { /* ' + MARKER + ' */\n',
          "Launcher diagnostics marker")

DS.write_text(ds, encoding="utf-8", newline="\n")
XA.write_text(xa, encoding="utf-8", newline="\n")
JA.write_text(ja, encoding="utf-8", newline="\n")
print("Installed " + MARKER + " in DirectSound, XAudio2 and launcher.")
print("Report: <selected GOG game folder>/fnv_audio_diagnostics.txt")
print("The report separates XAudio2 source, format, queue, routing and output metrics from DirectSound activity.")
