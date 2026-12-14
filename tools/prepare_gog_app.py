#!/usr/bin/env python3
"""Apply only the package identity required by the GOG build.

The upstream launcher/activity, SDL audio Java code, and native audio/runtime
sources are deliberately protected and must remain byte-identical to upstream.
"""
from pathlib import Path
import os
import subprocess
import sys

UPSTREAM_COMMIT = "e73d948d0f1c9d468c4a75cfb84883279cbe33da"
PORT = Path("port")
PROTECTED = (
    "android/app/src/main/java/com/tj/oblivion/LauncherActivity.java",
    "android/app/src/main/java/com/tj/oblivion/OblivionActivity.java",
    "android/app/src/main/java/org/libsdl/app/SDLAudioManager.java",
    "runtime/dsound.c",
    "runtime/modules.c",
    "runtime/platform_sdl.c",
    "runtime/xaudio2.c",
)

def git(*args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(PORT), *args], text=True, encoding="utf-8"
    ).strip()

def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source anchor, found {count}")
    return source.replace(old, new, 1)

def read(path: Path) -> str:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")

def write(path: Path, source: str) -> None:
    path.write_text(source, encoding="utf-8", newline="\n")

def verify_upstream_and_protected_sources() -> dict[str, str]:
    actual = git("rev-parse", "HEAD")
    if actual != UPSTREAM_COMMIT:
        raise SystemExit(f"Wrong upstream baseline: expected {UPSTREAM_COMMIT}, found {actual}")
    blobs = {}
    for rel in PROTECTED:
        baseline = git("rev-parse", f"HEAD:{rel}")
        working = git("hash-object", rel)
        if baseline != working:
            raise SystemExit(f"Protected upstream source was already modified: {rel}")
        blobs[rel] = baseline
    return blobs

def prepare_gradle(gog_sha1: str) -> None:
    path = PORT / "android/app/build.gradle"
    source = read(path)
    # Keep upstream app label, launcher title, game name and required DLL list.
    source = replace_once(
        source,
        "falloutnv: [pkg: 'com.tj.fallout', app: 'Fallout',",
        "falloutnv: [pkg: 'com.tj.fallout.gog', app: 'Fallout',",
        "set side-by-side package ID without changing the app label",
    )
    source = replace_once(
        source,
        "dlls: 'd3dx9_38.dll,binkw32.dll,libvorbis.dll,libvorbisfile.dll',",
        "dlls: 'd3dx9_38.dll,binkw32.dll,libvorbis.dll,libvorbisfile.dll,Galaxy.dll,GalaxyWrp.dll',",
        "require the original GOG Galaxy wrapper in the selected game folder",
    )
    old_sha = "sha: 'd068f394521a67c6e74fe572f59bd1be71e855f3,6c5dcb6173c8509272f83bacfb5b11b664e00012', define: 'GAME_FALLOUTNV'],"
    new_sha = f"sha: '{gog_sha1}', define: 'GAME_FALLOUTNV'],"
    source = replace_once(
        source, old_sha, new_sha,
        "restrict the launcher to the exact GOG executable used for native generation",
    )
    source = replace_once(
        source,
        "        versionCode 1",
        "        versionCode Integer.parseInt(System.getenv('FNV_VERSION_CODE') ?: '1')",
        "set monotonically increasing APK version code",
    )
    signing_block = (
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
    source = replace_once(source, "    buildTypes {\n", signing_block, "add stable GOG APK signing")
    old_debug = (
        "        debug {\n"
        "            externalNativeBuild { cmake { arguments \"-DCMAKE_BUILD_TYPE=Release\" } }\n"
        "            debuggable true\n"
        "            jniDebuggable false\n"
        "        }\n"
    )
    new_debug = (
        "        debug {\n"
        "            externalNativeBuild { cmake { arguments \"-DCMAKE_BUILD_TYPE=Release\" } }\n"
        "            signingConfig signingConfigs.fnvGog\n"
        "            debuggable true\n"
        "            jniDebuggable false\n"
        "        }\n"
    )
    source = replace_once(source, old_debug, new_debug, "sign the installable GOG debug APK")
    write(path, source)

def prepare_runtime_package_path() -> None:
    path = PORT / "runtime/game.h"
    source = read(path)
    source = replace_once(
        source,
        '#define GAME_PKG_DIR   "com.tj.fallout"',
        '#define GAME_PKG_DIR   "com.tj.fallout.gog"',
        "match runtime private-data path to the side-by-side package ID",
    )
    write(path, source)

def main() -> None:
    protected_blobs = verify_upstream_and_protected_sources()
    gog_sha1 = os.environ.get("FNV_GOG_SHA", "").strip().lower()
    if len(gog_sha1) != 40 or any(c not in "0123456789abcdef" for c in gog_sha1):
        raise SystemExit("FNV_GOG_SHA must be the 40-character SHA-1 of game/FalloutNV.exe.")
    prepare_gradle(gog_sha1)
    prepare_runtime_package_path()
    for rel, expected in protected_blobs.items():
        if git("hash-object", rel) != expected:
            raise SystemExit(f"GOG preparation changed protected upstream source: {rel}")
    gradle = read(PORT / "android/app/build.gradle")
    if "app: 'Fallout GOG'" in gradle:
        raise SystemExit("The upstream app label must remain 'Fallout'.")
    if "d3dx9_38.dll,binkw32.dll,libvorbis.dll,libvorbisfile.dll,Galaxy.dll,GalaxyWrp.dll" not in gradle:
        raise SystemExit("The upstream required-DLL validation list was changed.")
    print(f"Prepared com.tj.fallout.gog for exact GOG executable SHA-1 {gog_sha1}.")
    print("Launcher, game activity, SDL audio Java and native audio sources are unchanged.")

if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"GOG app preparation failed: {error}", file=sys.stderr)
        raise
