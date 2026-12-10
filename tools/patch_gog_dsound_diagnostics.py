from pathlib import Path

DS = Path("port/runtime/dsound.c")
JA = Path("port/android/app/src/main/java/com/tj/oblivion/LauncherActivity.java")
MARKER = "GOG_DIRECTSOUND_DIAGNOSTICS_V1"

def once(src, old, new, label):
    n = src.count(old)
    if n != 1:
        raise SystemExit(f"{label}: expected one anchor, found {n}")
    return src.replace(old, new, 1)

ds = DS.read_text(encoding="utf-8")
ja = JA.read_text(encoding="utf-8")
if MARKER in ds or MARKER in ja:
    if MARKER in ds and MARKER in ja:
        print("DirectSound diagnostics already installed.")
        raise SystemExit(0)
    raise SystemExit("Partial DirectSound diagnostics patch; refusing to continue.")

# Counters are atomic. Reporting is performed by a separate SDL thread, never
# by the real-time audio callback or game thread.
ds = once(ds, "#include <SDL2/SDL.h>\n",
          "#include <SDL2/SDL.h>\n#include <stdio.h>\n", "stdio include")
ds = once(ds, "static float g_master = 1.0f;\n",
          "static float g_master = 1.0f;\n"
          "/* " + MARKER + " */\n"
          "static volatile uint64_t gog_ds_created, gog_ds_locks, gog_ds_lock_bytes;\n"
          "static volatile uint64_t gog_ds_play_calls, gog_ds_mix_callbacks, gog_ds_active_passes;\n"
          "static volatile uint64_t gog_ds_nonzero_passes, gog_ds_peak_milli;\n"
          "static SDL_Thread *gog_ds_report_thread;\n", "counter declarations")

ds = once(ds, "static void mix_cb(void *ud, Uint8 *stream, int len) {\n",
          "static void mix_cb(void *ud, Uint8 *stream, int len) {\n"
          "    __atomic_add_fetch(&gog_ds_mix_callbacks, 1, __ATOMIC_RELAXED);\n"
          "    float gog_local_peak = 0.0f;\n", "mixer entry")
ds = once(ds, "        if (!b || b->primary || !b->playing || !b->d->size) continue;\n",
          "        if (!b || b->primary || !b->playing || !b->d->size) continue;\n"
          "        __atomic_add_fetch(&gog_ds_active_passes, 1, __ATOMIC_RELAXED);\n", "active buffer")
ds = once(ds, "            float l = sample_at(b, f, 0), r = sample_at(b, f, 1);\n"
              "            out[2 * i] += l * lv;\n"
              "            out[2 * i + 1] += r * rv;\n",
          "            float l = sample_at(b, f, 0), r = sample_at(b, f, 1);\n"
          "            float sl = l * lv, sr = r * rv;\n"
          "            float al = fabsf(sl), ar = fabsf(sr);\n"
          "            if (al > gog_local_peak) gog_local_peak = al;\n"
          "            if (ar > gog_local_peak) gog_local_peak = ar;\n"
          "            out[2 * i] += sl;\n"
          "            out[2 * i + 1] += sr;\n", "sample measurement")
ds = once(ds, "    SDL_UnlockMutex(g_mix_lock);\n    for (int i = 0; i < 2 * frames; i++) {\n",
          "    SDL_UnlockMutex(g_mix_lock);\n"
          "    if (gog_local_peak > 0.0f) __atomic_add_fetch(&gog_ds_nonzero_passes, 1, __ATOMIC_RELAXED);\n"
          "    uint64_t peak = (uint64_t)(gog_local_peak * 1000.0f);\n"
          "    uint64_t old_peak = __atomic_load_n(&gog_ds_peak_milli, __ATOMIC_RELAXED);\n"
          "    while (peak > old_peak && !__atomic_compare_exchange_n(&gog_ds_peak_milli, &old_peak, peak, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {}\n"
          "    for (int i = 0; i < 2 * frames; i++) {\n", "mixer exit counters")

ds = once(ds, "static void audio_open(void) {\n",
          "static int gog_ds_report(void *unused) {\n"
          "    (void)unused;\n"
          "    for (;;) {\n"
          "        SDL_Delay(2000);\n"
          "        char path[1200];\n"
          "        snprintf(path, sizeof(path), \"%s/fnv_audio_diagnostics.txt\", g_game_dir);\n"
          "        FILE *f = fopen(path, \"w\");\n"
          "        if (!f) continue;\n"
          "        fprintf(f, \"" + MARKER + "\\n\");\n"
          "        fprintf(f, \"device_open=%d callbacks=%llu created=%llu lock_calls=%llu locked_bytes=%llu play_calls=%llu active_buffer_passes=%llu nonzero_passes=%llu peak_milli=%llu\\\\n\",\n"
          "            g_dev != 0,\n"
          "            (unsigned long long)__atomic_load_n(&gog_ds_mix_callbacks, __ATOMIC_RELAXED),\n"
          "            (unsigned long long)__atomic_load_n(&gog_ds_created, __ATOMIC_RELAXED),\n"
          "            (unsigned long long)__atomic_load_n(&gog_ds_locks, __ATOMIC_RELAXED),\n"
          "            (unsigned long long)__atomic_load_n(&gog_ds_lock_bytes, __ATOMIC_RELAXED),\n"
          "            (unsigned long long)__atomic_load_n(&gog_ds_play_calls, __ATOMIC_RELAXED),\n"
          "            (unsigned long long)__atomic_load_n(&gog_ds_active_passes, __ATOMIC_RELAXED),\n"
          "            (unsigned long long)__atomic_load_n(&gog_ds_nonzero_passes, __ATOMIC_RELAXED),\n"
          "            (unsigned long long)__atomic_load_n(&gog_ds_peak_milli, __ATOMIC_RELAXED));\n"
          "        fclose(f);\n"
          "    }\n"
          "    return 0;\n"
          "}\n\n"
          "static void audio_open(void) {\n", "report thread")
ds = once(ds, "    else SDL_PauseAudioDevice(g_dev, 0);\n",
          "    else SDL_PauseAudioDevice(g_dev, 0);\n"
          "    if (!gog_ds_report_thread) gog_ds_report_thread = SDL_CreateThread(gog_ds_report, \"fnv-ds-report\", NULL);\n", "start report thread")
ds = once(ds, "SHIM(dsb_Lock) {\n    /* (this, offset, bytes, p1, n1, p2, n2, flags) */\n    DSBuf *b = B;\n",
          "SHIM(dsb_Lock) {\n    /* (this, offset, bytes, p1, n1, p2, n2, flags) */\n    DSBuf *b = B;\n"
          "    __atomic_add_fetch(&gog_ds_locks, 1, __ATOMIC_RELAXED);\n", "Lock calls")
ds = once(ds, "    if (n > size) n = size;\n    off %= size;\n",
          "    if (n > size) n = size;\n"
          "    __atomic_add_fetch(&gog_ds_lock_bytes, n, __ATOMIC_RELAXED);\n"
          "    off %= size;\n", "locked bytes")
ds = once(ds, "SHIM(dsb_Play) {\n    DSBuf *b = B;\n",
          "SHIM(dsb_Play) {\n    DSBuf *b = B;\n"
          "    __atomic_add_fetch(&gog_ds_play_calls, 1, __ATOMIC_RELAXED);\n", "Play calls")
ds = once(ds, "SHIM(ds_CreateSoundBuffer) {\n    uint32_t desc = ARG(1);\n",
          "SHIM(ds_CreateSoundBuffer) {\n    uint32_t desc = ARG(1);\n"
          "    __atomic_add_fetch(&gog_ds_created, 1, __ATOMIC_RELAXED);\n", "buffer creation")

ja = once(ja, "import android.app.Activity;\n",
          "import android.app.Activity;\nimport android.app.AlertDialog;\n", "AlertDialog import")
ja = once(ja, "    private Button playButton;\n",
          "    private Button playButton;\n    private Button audioDiagButton;\n", "button field")
ja = once(ja, "        root.addView(playButton, lp);\n        setContentView(sv);\n",
          "        root.addView(playButton, lp);\n"
          "        audioDiagButton = new Button(this);\n"
          "        audioDiagButton.setText(\"View audio diagnostics\");\n"
          "        audioDiagButton.setOnClickListener(v -> showAudioDiagnostics());\n"
          "        root.addView(audioDiagButton);\n"
          "        setContentView(sv);\n", "diagnostics button")
ja = once(ja, "    private void saveChoices() {\n",
          "    private void showAudioDiagnostics() {\n"
          "        String folder = prefs.getString(\"folder\", null);\n"
          "        File report = folder == null ? null : new File(folder, \"fnv_audio_diagnostics.txt\");\n"
          "        StringBuilder content = new StringBuilder();\n"
          "        if (report != null && report.isFile()) {\n"
          "            try (BufferedReader r = new BufferedReader(new InputStreamReader(new FileInputStream(report)))) {\n"
          "                for (String line; (line = r.readLine()) != null; ) content.append(line).append('\\n');\n"
          "            } catch (Exception e) { content.append(\"Read error: \").append(e); }\n"
          "        } else content.append(\"No DirectSound report yet. Launch the game and play for at least 3 seconds.\");\n"
          "        TextView t = new TextView(this);\n"
          "        t.setText(content.toString());\n"
          "        t.setTextIsSelectable(true);\n"
          "        t.setTextSize(15);\n"
          "        int p = dp(16);\n"
          "        t.setPadding(p, p, p, p);\n"
          "        ScrollView s = new ScrollView(this);\n"
          "        s.addView(t);\n"
          "        new AlertDialog.Builder(this).setTitle(\"DirectSound diagnostics\").setView(s).setPositiveButton(\"Close\", null).show();\n"
          "    }\n\n"
          "    private void saveChoices() {\n", "report viewer")

DS.write_text(ds, encoding="utf-8")
JA.write_text(ja, encoding="utf-8")
print("Installed low-overhead DirectSound-only diagnostics.")
