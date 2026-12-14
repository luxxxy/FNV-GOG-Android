#!/usr/bin/env python3
"""Prepare only the package identity and executable hash for the clean GOG APK."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

UPSTREAM_COMMIT = "e73d948d0f1c9d468c4a75cfb84883279cbe33da"
PORT = Path("port")
PROTECTED = (
    "android/app/src/main/java/com/tj/oblivion/LauncherActivity.java",
    "android/app/src/main/java/com/tj/oblivion/OblivionActivity.java",
    "android/app/src/main/java/org/libsdl/app/SDLAudioManager.java",
    "runtime/dsound.c",
    "runtime/platform_sdl.c",
    "runtime/xaudio2.c",
)


def git(*args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(PORT), *args], text=True, encoding="utf-8"
    ).strip()


def replace_once(source: str, old: str, new: str, purpose: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{purpose}: expected one upstream anchor, found {count}")
    return source.replace(old, new, 1)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def verify_baseline() -> dict[str, str]:
    if git("rev-parse", "HEAD") != UPSTREAM_COMMIT:
        raise SystemExit("Port submodule is not official Fallout Android 0.10.4.")
    hashes = {}
    for rel in PROTECTED:
        expected = git("rev-parse", f"HEAD:{rel}")
        actual = git("hash-object", rel)
        if expected != actual:
            raise SystemExit(f"Upstream file is already modified: {rel}")
        hashes[rel] = expected
    return hashes


def prepare_gradle(exe_sha1: str) -> None:
    path = PORT / "android/app/build.gradle"
    source = read(path)
    source = replace_once(
        source,
        "falloutnv: [pkg: 'com.tj.fallout', app: 'Fallout',",
        "falloutnv: [pkg: 'com.tj.fallout.gog', app: 'Fallout',",
        "set a separate GOG application ID",
    )
    # GOG loads these original modules during startup. Check them before enabling Play.
    source = replace_once(
        source,
        "dlls: 'd3dx9_38.dll,binkw32.dll,libvorbis.dll,libvorbisfile.dll'",
        "dlls: 'd3dx9_38.dll,binkw32.dll,libvorbis.dll,libvorbisfile.dll,Galaxy.dll,GalaxyWrp.dll'",
        "require both Galaxy modules in the selected folder",
    )
    source = replace_once(
        source,
        'versionName dual ? "0.1-dual" : "0.1"',
        'versionName "0.10.4-gog"',
        "identify the GOG build in Android settings",
    )
    # Use the port's existing x86 memory ordering option for the ARM64 build.
    source = replace_once(
        source,
        '"-DPORT_GAME=" + g.define',
        '"-DLB_STRICT_ORDER=ON", "-DPORT_GAME=" + g.define',
        "enable strict ordering for translated game threads",
    )
    old_hashes = (
        "sha: 'd068f394521a67c6e74fe572f59bd1be71e855f3,"
        "6c5dcb6173c8509272f83bacfb5b11b664e00012', define: 'GAME_FALLOUTNV'],"
    )
    source = replace_once(
        source,
        old_hashes,
        f"sha: '{exe_sha1}', define: 'GAME_FALLOUTNV'],",
        "bind launcher validation to the exact GOG executable",
    )
    source = replace_once(
        source,
        "        versionCode 1",
        "        versionCode Integer.parseInt(System.getenv('FNV_VERSION_CODE') ?: '1')",
        "make APK version codes increase between builds",
    )
    signing = (
        "    signingConfigs {\n"
        "        fnvGog {\n"
        "            storeFile file(System.getenv(\"FNV_KEYSTORE_PATH\"))\n"
        "            storePassword System.getenv(\"FNV_KEYSTORE_PASSWORD\")\n"
        "            keyAlias \"fnv-gog\"\n"
        "            keyPassword System.getenv(\"FNV_KEYSTORE_PASSWORD\")\n"
        "        }\n"
        "    }\n\n"
        "    buildTypes {\n"
    )
    source = replace_once(source, "    buildTypes {\n", signing,
                          "add the persistent GOG APK signing identity")
    debug_old = (
        "        debug {\n"
        "            externalNativeBuild { cmake { arguments \"-DCMAKE_BUILD_TYPE=Release\" } }\n"
        "            debuggable true\n"
        "            jniDebuggable false\n"
        "        }\n"
    )
    debug_new = (
        "        debug {\n"
        "            externalNativeBuild { cmake { arguments \"-DCMAKE_BUILD_TYPE=Release\" } }\n"
        "            signingConfig signingConfigs.fnvGog\n"
        "            debuggable true\n"
        "            jniDebuggable false\n"
        "        }\n"
    )
    source = replace_once(source, debug_old, debug_new,
                          "sign the installable GOG APK")
    write(path, source)


def prepare_private_directory() -> None:
    path = PORT / "runtime/game.h"
    source = read(path)
    source = replace_once(
        source,
        '#define GAME_PKG_DIR   "com.tj.fallout"',
        '#define GAME_PKG_DIR   "com.tj.fallout.gog"',
        "match the runtime data directory to the GOG package ID",
    )
    write(path, source)


def main() -> int:
    protected = verify_baseline()
    exe_sha1 = os.environ.get("FNV_GOG_SHA", "").strip().lower()
    if len(exe_sha1) != 40 or any(ch not in "0123456789abcdef" for ch in exe_sha1):
        raise SystemExit("FNV_GOG_SHA must be the SHA-1 of game/FalloutNV.exe.")
    prepare_gradle(exe_sha1)
    prepare_private_directory()

    for rel, expected in protected.items():
        if git("hash-object", rel) != expected:
            raise SystemExit(f"Package preparation changed protected upstream code: {rel}")

    gradle = read(PORT / "android/app/build.gradle")
    if "app: 'Fallout GOG'" in gradle:
        raise SystemExit("The upstream app label must remain unchanged.")
    if "d3dx9_38.dll,binkw32.dll,libvorbis.dll,libvorbisfile.dll,Galaxy.dll,GalaxyWrp.dll" not in gradle:
        raise SystemExit("The launcher must require all six GOG build DLLs.")

    print(f"Prepared com.tj.fallout.gog for GOG executable SHA-1 {exe_sha1}.")
    print("Launcher, gameplay, audio and upstream runtime implementations remain unchanged.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"GOG package preparation failed: {error}", file=sys.stderr)
        raise
