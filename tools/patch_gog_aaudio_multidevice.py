#!/usr/bin/env python3
"""Make SDL's Android AAudio backend support multiple output devices."""
from pathlib import Path
import re

P = Path("port/android/app/jni/SDL2/src/audio/aaudio/SDL_aaudio.c")
MARK = "FNV_GOG_AAUDIO_MULTIOUTPUT_V1"

def once(s, old, new, what):
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"{what}: expected one anchor, found {n}")
    return s.replace(old, new, 1)

def replace_function(s, name, new, what):
    # Match the function's unindented closing brace; comments may separate
    # neighbouring functions, so do not require the next declaration to follow.
    pattern = rf"^(?:static )?(?:void|SDL_bool) {name}\([^)]*\)\n\{{.*?^\}}"
    out, n = re.subn(pattern, new, s, count=1, flags=re.S | re.M)
    if n != 1:
        raise SystemExit(f"{what}: expected one function, found {n}")
    return out

def main():
    s = P.read_text(encoding="utf-8").replace("\r\n", "\n")
    if MARK in s:
        print("AAudio multi-output fix already applied.")
        return

    s = once(s, '#include "SDL_audio.h"\n',
             '#include "SDL_audio.h"\n#include "SDL_atomic.h"\n', "atomic include")
    old = ("static SDL_AudioDevice *audioDevice = NULL;\n"
           "static SDL_AudioDevice *captureDevice = NULL;\n")
    new = r'''/* FNV_GOG_AAUDIO_MULTIOUTPUT_V1
 * New Vegas opens DirectSound and XAudio2 as independent SDL outputs. */
#define FNV_AAUDIO_MAX_OUTPUT_DEVICES 8
static SDL_AudioDevice *aaudioOutputDevices[FNV_AAUDIO_MAX_OUTPUT_DEVICES];
static SDL_AudioDevice *captureDevice = NULL;
static SDL_SpinLock aaudioDevicesLock;
static SDL_mutex *aaudioBuilderLock;

static int aaudio_AddOutputDevice(SDL_AudioDevice *device)
{
    int slot = -1;
    SDL_AtomicLock(&aaudioDevicesLock);
    for (int i = 0; i < FNV_AAUDIO_MAX_OUTPUT_DEVICES; i++) {
        if (aaudioOutputDevices[i] == device) {
            SDL_AtomicUnlock(&aaudioDevicesLock);
            return 0;
        }
        if (!aaudioOutputDevices[i] && slot < 0) slot = i;
    }
    if (slot >= 0) aaudioOutputDevices[slot] = device;
    SDL_AtomicUnlock(&aaudioDevicesLock);
    if (slot < 0) return SDL_SetError("AAudio output device limit reached");
    return 0;
}
static void aaudio_RemoveOutputDevice(SDL_AudioDevice *device)
{
    SDL_AtomicLock(&aaudioDevicesLock);
    for (int i = 0; i < FNV_AAUDIO_MAX_OUTPUT_DEVICES; i++)
        if (aaudioOutputDevices[i] == device) aaudioOutputDevices[i] = NULL;
    SDL_AtomicUnlock(&aaudioDevicesLock);
}
static int aaudio_CopyOutputDevices(SDL_AudioDevice **devices)
{
    int count = 0;
    SDL_AtomicLock(&aaudioDevicesLock);
    for (int i = 0; i < FNV_AAUDIO_MAX_OUTPUT_DEVICES; i++)
        if (aaudioOutputDevices[i]) devices[count++] = aaudioOutputDevices[i];
    SDL_AtomicUnlock(&aaudioDevicesLock);
    return count;
}
static int aaudio_SetCaptureDevice(SDL_AudioDevice *device)
{
    SDL_AtomicLock(&aaudioDevicesLock);
    if (device && captureDevice && captureDevice != device) {
        SDL_AtomicUnlock(&aaudioDevicesLock);
        return SDL_SetError("AAudio capture device already open");
    }
    if (!device || captureDevice == device) captureDevice = device;
    SDL_AtomicUnlock(&aaudioDevicesLock);
    return 0;
}
static void aaudio_RemoveCaptureDevice(SDL_AudioDevice *device)
{
    SDL_AtomicLock(&aaudioDevicesLock);
    if (captureDevice == device) captureDevice = NULL;
    SDL_AtomicUnlock(&aaudioDevicesLock);
}
static SDL_AudioDevice *aaudio_GetCaptureDevice(void)
{
    SDL_AudioDevice *device;
    SDL_AtomicLock(&aaudioDevicesLock);
    device = captureDevice;
    SDL_AtomicUnlock(&aaudioDevicesLock);
    return device;
}
'''
    s = once(s, old, new, "replace singleton output pointer")
    s = once(s,
        "    SDL_assert((captureDevice == NULL) || !iscapture);\n"
        "    SDL_assert((audioDevice == NULL) || iscapture);\n\n", "",
        "remove single-device assertions")
    old_reg = ("    if (iscapture) {\n"
               "        captureDevice = this;\n"
               "    } else {\n"
               "        audioDevice = this;\n"
               "    }\n\n"
               "    this->hidden = (struct SDL_PrivateAudioData *)SDL_calloc(1, sizeof(*this->hidden));\n"
               "    if (!this->hidden) {\n"
               "        return SDL_OutOfMemory();\n"
               "    }\n"
               "    private = this->hidden;\n\n")
    new_reg = ("    this->hidden = (struct SDL_PrivateAudioData *)SDL_calloc(1, sizeof(*this->hidden));\n"
               "    if (!this->hidden) {\n"
               "        return SDL_OutOfMemory();\n"
               "    }\n"
               "    private = this->hidden;\n"
               "    if (iscapture && aaudio_SetCaptureDevice(this) < 0) return -1;\n\n")
    s = once(s, old_reg, new_reg, "register capture after allocation")

    s = once(s, "    ctx.AAudioStreamBuilder_setSampleRate(ctx.builder, this->spec.freq);\n",
             "    SDL_LockMutex(aaudioBuilderLock);\n"
             "    ctx.AAudioStreamBuilder_setSampleRate(ctx.builder, this->spec.freq);\n",
             "serialize AAudio open")
    s = once(s, "    res = ctx.AAudioStreamBuilder_openStream(ctx.builder, &private->stream);\n",
             "    res = ctx.AAudioStreamBuilder_openStream(ctx.builder, &private->stream);\n"
             "    SDL_UnlockMutex(aaudioBuilderLock);\n", "unlock AAudio open")
    s = once(s, "    LOGI(\"SDL AAudioStream_requestStart OK\");\n    return 0;\n",
             "    LOGI(\"SDL AAudioStream_requestStart OK\");\n"
             "    if (!iscapture && aaudio_AddOutputDevice(this) < 0) return -1;\n"
             "    return 0;\n", "register output stream")

    close_new = r'''static void aaudio_CloseDevice(_THIS)
{
    struct SDL_PrivateAudioData *private = this->hidden;
    aaudio_result_t res;
    SDL_bool safeToFree = SDL_TRUE;
    LOGI(__func__);
    if (!private) return;

    if (this->iscapture) aaudio_RemoveCaptureDevice(this);
    else aaudio_RemoveOutputDevice(this);

    if (private->stream) {
        res = ctx.AAudioStream_requestStop(private->stream);
        if (res != AAUDIO_OK)
            LOGI("SDL AAudioStream_requestStop during close: %d", res);
        res = ctx.AAudioStream_close(private->stream);
        if (res != AAUDIO_OK) {
            LOGI("SDL AAudioStream_close during close: %d", res);
            SDL_SetError("%s : %s", __func__, ctx.AAudio_convertResultToText(res));
            /* Do not free callback userData if AAudio did not close the stream. */
            safeToFree = SDL_FALSE;
        }
        private->stream = NULL;
    }
    if (safeToFree) {
        SDL_free(private->mixbuf);
        SDL_free(private);
    }
    this->hidden = NULL;
}'''
    s = replace_function(s, "aaudio_CloseDevice", close_new, "replace close path")

    s = once(s, "    ctx.AAudioStreamBuilder_setSampleRate(ctx.builder, device->spec.freq);\n",
             "    SDL_LockMutex(aaudioBuilderLock);\n"
             "    ctx.AAudioStreamBuilder_setSampleRate(ctx.builder, device->spec.freq);\n",
             "serialize AAudio recovery")
    s = once(s, "    res = ctx.AAudioStreamBuilder_openStream(ctx.builder, &hidden->stream);\n",
             "    res = ctx.AAudioStreamBuilder_openStream(ctx.builder, &hidden->stream);\n"
             "    SDL_UnlockMutex(aaudioBuilderLock);\n", "unlock AAudio recovery")

    s = once(s, "    ctx.builder = NULL;\n    LOGI(\"End AAUDIO %s\", SDL_GetError());",
             "    ctx.builder = NULL;\n"
             "    if (aaudioBuilderLock) {\n"
             "        SDL_DestroyMutex(aaudioBuilderLock);\n"
             "        aaudioBuilderLock = NULL;\n    }\n"
             "    LOGI(\"End AAUDIO %s\", SDL_GetError());", "destroy builder mutex")
    s = once(s,
        "    if (aaudio_LoadFunctions(&ctx) < 0) {\n"
        "        goto failure;\n    }\n\n"
        "    res = ctx.AAudio_createStreamBuilder(&ctx.builder);",
        "    if (aaudio_LoadFunctions(&ctx) < 0) {\n"
        "        goto failure;\n    }\n\n"
        "    aaudioBuilderLock = SDL_CreateMutex();\n"
        "    if (!aaudioBuilderLock) goto failure;\n\n"
        "    res = ctx.AAudio_createStreamBuilder(&ctx.builder);",
        "create builder mutex")
    s = once(s,
        "    ctx.builder = NULL;\n    return SDL_FALSE;\n}\n\nAudioBootStrap aaudio_bootstrap",
        "    ctx.builder = NULL;\n"
        "    if (aaudioBuilderLock) {\n"
        "        SDL_DestroyMutex(aaudioBuilderLock);\n"
        "        aaudioBuilderLock = NULL;\n    }\n"
        "    return SDL_FALSE;\n}\n\nAudioBootStrap aaudio_bootstrap",
        "destroy builder mutex on init failure")

    pause = r'''void aaudio_PauseDevices(void)
{
    SDL_AudioDevice *outputs[FNV_AAUDIO_MAX_OUTPUT_DEVICES];
    struct SDL_PrivateAudioData *private;
    int count = aaudio_CopyOutputDevices(outputs);
    for (int i = 0; i < count; i++) {
        SDL_AudioDevice *device = outputs[i];
        if (!device || !device->hidden) continue;
        SDL_LockMutex(device->mixer_lock);
        private = device->hidden;
        if (private->stream) {
            aaudio_result_t res = ctx.AAudioStream_requestPause(private->stream);
            if (res != AAUDIO_OK) {
                LOGI("SDL Failed AAudioStream_requestPause %d", res);
                SDL_SetError("%s : %s", __func__, ctx.AAudio_convertResultToText(res));
            }
        }
    }
    SDL_AudioDevice *capture = aaudio_GetCaptureDevice();
    if (capture && capture->hidden) {
        SDL_LockMutex(capture->mixer_lock);
        private = capture->hidden;
        if (private->stream) {
            aaudio_result_t res = ctx.AAudioStream_requestStop(private->stream);
            if (res != AAUDIO_OK) {
                LOGI("SDL Failed AAudioStream_requestStop %d", res);
                SDL_SetError("%s : %s", __func__, ctx.AAudio_convertResultToText(res));
            }
        }
    }
}'''
    s = replace_function(s, "aaudio_PauseDevices", pause, "replace pause path")

    resume = r'''void aaudio_ResumeDevices(void)
{
    SDL_AudioDevice *outputs[FNV_AAUDIO_MAX_OUTPUT_DEVICES];
    struct SDL_PrivateAudioData *private;
    int count = aaudio_CopyOutputDevices(outputs);
    for (int i = 0; i < count; i++) {
        SDL_AudioDevice *device = outputs[i];
        if (!device || !device->hidden) continue;
        private = device->hidden;
        if (private->stream) {
            aaudio_result_t res = ctx.AAudioStream_requestStart(private->stream);
            if (res != AAUDIO_OK) {
                LOGI("SDL Failed AAudioStream_requestStart %d", res);
                SDL_SetError("%s : %s", __func__, ctx.AAudio_convertResultToText(res));
            }
        }
        SDL_UnlockMutex(device->mixer_lock);
    }
    SDL_AudioDevice *capture = aaudio_GetCaptureDevice();
    if (capture && capture->hidden) {
        private = capture->hidden;
        if (private->stream) {
            aaudio_result_t res = ctx.AAudioStream_requestStart(private->stream);
            if (res != AAUDIO_OK) {
                LOGI("SDL Failed AAudioStream_requestStart %d", res);
                SDL_SetError("%s : %s", __func__, ctx.AAudio_convertResultToText(res));
            }
        }
        SDL_UnlockMutex(capture->mixer_lock);
    }
}'''
    s = replace_function(s, "aaudio_ResumeDevices", resume, "replace resume path")

    detect = r'''SDL_bool aaudio_DetectBrokenPlayState(void)
{
    SDL_AudioDevice *outputs[FNV_AAUDIO_MAX_OUTPUT_DEVICES];
    int count = aaudio_CopyOutputDevices(outputs);
    for (int i = 0; i < count; i++) {
        SDL_AudioDevice *device = outputs[i];
        struct SDL_PrivateAudioData *private;
        AAudioStream *stream;
        int64_t framePosition, timeNanoseconds;
        aaudio_result_t res;
        if (!device || !device->hidden) continue;
        private = device->hidden;
        stream = private->stream;
        if (!stream) continue;
        res = ctx.AAudioStream_getTimestamp(stream, CLOCK_MONOTONIC, &framePosition, &timeNanoseconds);
        if (res == AAUDIO_ERROR_INVALID_STATE &&
            ctx.AAudioStream_getState(stream) == AAUDIO_STREAM_STATE_STARTED) {
            LOGI("SDL AAudio invalid output state: device=%p", (void *)device);
            return SDL_TRUE;
        }
    }
    return SDL_FALSE;
}'''
    s = replace_function(s, "aaudio_DetectBrokenPlayState", detect, "replace broken-state detector")

    leftovers = [(i, line) for i, line in enumerate(s.splitlines(), 1) if re.search(r"(?<![A-Za-z0-9_])audioDevice(?![A-Za-z0-9_])", line)]
    if leftovers:
        for line_no, line in leftovers:
            print(f"Remaining audioDevice reference at SDL_aaudio.c:{line_no}: {line}", flush=True)
        raise SystemExit("Single-output AAudio pointer remains; see exact references above.")
    P.write_text(s, encoding="utf-8", newline="\n")
    print("Applied AAudio multi-output support for concurrent DirectSound/XAudio2.")

if __name__ == "__main__":
    main()
