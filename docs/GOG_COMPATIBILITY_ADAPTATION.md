# GOG compatibility adaptation

## Selected source base

Use [ImpulsiveFun/Impulse-FONV](https://github.com/ImpulsiveFun/Impulse-FONV) as the implementation base. Its repository declares the MIT license; retain its copyright and license notices when adapting source.

Do **not** copy implementation files or binaries from [ttom795/Fallout_Android](https://github.com/ttom795/Fallout_Android): its repository-level notice says only files explicitly identified as open source are licensed for reuse, and the checked FalloutNV-specific files are not separately marked as open source.

## GOG executable path

Impulse-FONV's build pipeline expects an unencrypted 32-bit Windows Fallout: New Vegas executable. A DRM-free GOG executable is therefore a candidate input: it should be passed directly to the preparation step, without SteamStub unpacking.

Important: the upstream build guide documents one tested executable SHA-256:

`19406942e48724d797300c4ea6be9ac69a32f670b8c35db09279a2258422739f`

It explicitly says other executable hashes are unverified. Do not add a GOG hash to an accepted list or claim compatibility until the exact GOG executable passes validation and native-code generation.

## Adaptation steps

1. Base the Android app, launcher, runtime, and build scripts on the MIT-licensed Impulse-FONV source.
2. Keep the SteamStub unpacker out of the GOG path. Only Steam-protected inputs should go through a SteamStub removal step.
3. Validate the user's own GOG `FalloutNV.exe` as a 32-bit PE32 executable with unencrypted executable sections.
4. Run the upstream preparation pipeline against that exact executable. Keep generated native code and all game files private and out of Git history.
5. Record the executable SHA-256 in the generated build metadata, then package the playable APK and private game-data ZIP from the same installation.
6. Build and test the Android ARM64 APK. A successful setup-checker build is not evidence that the playable APK works.

## Current repository state

This private repository currently contains this adaptation document only. The Android runtime, launcher, Ghidra scripts, Gradle project, and build pipeline have not yet been imported. No APK has been built.

The upstream build guide requires a Windows build environment and the user's own game executable and data. A GitHub Actions Windows runner can host build tools, but the game input must first be made available to that runner through a private, controlled upload. Do not put game files, saves, generated game code, or a playable APK in public artifacts.
