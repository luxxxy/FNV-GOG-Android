#!/usr/bin/env python3
"""Add launcher-free audio diagnostics to the native runtime.

The patch only adds LOG() records to port/log.txt. It does not alter audio
mixing, SDL selection, Java sources, or the upstream launcher.
"""
from pathlib import Path

DS = Path("port/runtime/dsound.c")
XA = Path("port/runtime/xaudio2.c")
K32 = Path("port/runtime/kernel32.c")
MARKER = "FNV_GOG_AUDIO_OPEN_DIAGNOSTICS_V1"


def replace_once(path: Path, source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{path}: {label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)


def main() -> None:
    sources = {p: p.read_text(encoding="utf-8") for p in (DS, XA, K32)}
    if all(MARKER in s for s in sources.values()):
        print("Launcher-free audio diagnostics already installed.")
        return
    if any(MARKER in s for s in sources.values()):
        raise SystemExit("Partial audio diagnostics patch detected; refusing to continue.")

    ds = sources[DS]
    ds = replace_once(
        DS, ds,
        '    if (!g_dev) LOG("audio: SDL_OpenAudioDevice failed: %s (continuing silently)", SDL_GetError());\n'
        '    else SDL_PauseAudioDevice(g_dev, 0);',
        '    if (!g_dev) {\n'
        '        LOG("' + MARKER + ' DirectSound SDL_OpenAudioDevice FAILED: %s", SDL_GetError());\n'
        '    } else {\n'
        '        SDL_PauseAudioDevice(g_dev, 0);\n'
        '        LOG("' + MARKER + ' DirectSound device=%u driver=%s rate=%d format=0x%x channels=%u samples=%u",\n'
        '            g_dev, SDL_GetCurrentAudioDriver() ? SDL_GetCurrentAudioDriver() : "(none)",\n'
        '            have.freq, have.format, have.channels, have.samples);\n'
        '    }',
        "DirectSound device-open result",
    )
    ds = replace_once(
        DS, ds,
        '        audio_open();\n'
        '        init = 1;',
        '        audio_open();\n'
        '        LOG("' + MARKER + ' DirectSoundCreate8 initialized output device=%u", g_dev);\n'
        '        init = 1;',
        "DirectSound initialization result",
    )

    xa = sources[XA]
    xa = replace_once(
        XA, xa,
        '    if (!g_dev) LOG("xaudio2: SDL_OpenAudioDevice failed: %s (mixing silently)", SDL_GetError());\n'
        '    else SDL_PauseAudioDevice(g_dev, 0);',
        '    if (!g_dev) {\n'
        '        LOG("' + MARKER + ' XAudio2 SDL_OpenAudioDevice FAILED: %s", SDL_GetError());\n'
        '    } else {\n'
        '        SDL_PauseAudioDevice(g_dev, 0);\n'
        '        LOG("' + MARKER + ' XAudio2 device=%u driver=%s rate=%d format=0x%x channels=%u samples=%u",\n'
        '            g_dev, SDL_GetCurrentAudioDriver() ? SDL_GetCurrentAudioDriver() : "(none)",\n'
        '            have.freq, have.format, have.channels, have.samples);\n'
        '    }',
        "XAudio2 device-open result",
    )

    k32 = sources[K32]
    k32 = replace_once(
        K32, k32,
        '    int fd = bsa ? bsa_open(host, &bsa_first) : open(host, fl, 0644);\n'
        '    if (bsa && bsa_first < 0) bsa = 0;',
        '    int fd = bsa ? bsa_open(host, &bsa_first) : open(host, fl, 0644);\n'
        '    if (bsa && bsa_first == 1)\n'
        '        LOG("' + MARKER + ' BSA first-open path=%s fd=%d", host, fd);\n'
        '    if (bsa && fd < 0)\n'
        '        LOG("' + MARKER + ' BSA OPEN FAILED path=%s error=%s", host, strerror(errno));\n'
        '    if (bsa && bsa_first < 0) bsa = 0;',
        "BSA archive open result",
    )

    for p, content in ((DS, ds), (XA, xa), (K32, k32)):
        p.write_text(content, encoding="utf-8", newline="\n")
    print("Installed launcher-free audio diagnostics.")
    print("DirectSound/XAudio2 SDL device-open results and BSA archive opens will be recorded in port/log.txt.")
    print("No audio mixing or launcher code was changed.")


if __name__ == "__main__":
    main()
