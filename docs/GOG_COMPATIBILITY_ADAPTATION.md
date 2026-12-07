# GOG compatibility adaptation

## Selected port

This repository now pins the actual Android port you selected as a Git submodule:

- Upstream: https://github.com/ttom795/Fallout_Android
- Local path: `port/`
- Pinned upstream commit: `77dfd95a5b347485a214aa8867fbd6abe3479298`

The upstream repository's top-level licence is mixed: only source files explicitly identified as open source may be reused; its release APKs and proprietary additions are restricted. This project therefore links the upstream repository as a submodule and does not copy or redistribute its binaries or unmarked implementation files. All upstream notices remain in the submodule.

## What the upstream code already supports

The upstream New Vegas regeneration script, `tools/regen_gen_falloutnv.py`, already has a DRM-free executable path:

- If the EXE has a SteamStub `.bind` section, it unpacks the Steam wrapper first.
- If the EXE is DRM-free (including a candidate GOG EXE), it lifts the EXE directly.
- It regenerates native code from the exact supplied EXE and the required DLLs.

The remaining GOG-specific blocker is the Android launcher's executable SHA-1 allow-list in `android/app/build.gradle`. The upstream file currently lists the two tested Steam EXE hashes. A GOG EXE regenerated into `gen/` would still be rejected by the launcher until its own SHA-1 is added.

## GOG build adaptation added here

Run `build_gog_windows.bat GAME_FOLDER` from a Windows build environment after cloning this repository with its submodule. The wrapper:

1. Calculates SHA-1 of that exact `GAME_FOLDER/FalloutNV.exe`.
2. Adds that hash to the New Vegas allow-list in the submodule's Gradle configuration without removing the known Steam hashes.
3. Calls the upstream New Vegas build script, which regenerates native code from the supplied game folder when needed and builds the Android APK.

This wrapper does not patch or replace the user's game executable. It does not claim that a GOG executable has been tested; it only removes the launcher's hard-coded Steam-only hash restriction for the exact EXE being built.

## Required game files

The upstream README requires these files in the supplied game folder:

- `FalloutNV.exe`
- `d3dx9_38.dll` (32-bit; may be in the game's redist folder)
- `binkw32.dll`
- `libvorbis.dll`
- `libvorbisfile.dll`

The complete `Data/` folder and the game's INI/assets are also required on the phone for gameplay. Keep game files, generated native code, saves, and APKs out of this Git repository.

## Current status and limitations

- [x] Pin the selected Android port as a submodule.
- [x] Add a GOG-aware Windows build wrapper that registers the exact executable SHA-1.
- [x] Add a private Windows Actions workflow for the build inputs.
- [ ] Upload the user's five build input files in a private release asset and run the workflow.
- [ ] Verify native-code generation and compile the APK.
- [ ] Install and test on the user's POCO M8.

No APK has been built or GOG executable tested yet. The wrapper still requires a Windows build environment and the user's own game files. A private Windows GitHub Actions workflow is now present. It downloads a ZIP named `fnv-gog-build-input.zip` from a private release asset, builds on a Windows runner, and publishes only the APK as a private workflow artifact. The game files must not be committed to this repository or exposed in public artifacts.
