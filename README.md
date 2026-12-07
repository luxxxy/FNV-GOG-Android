# Fallout: New Vegas — GOG Android build adaptation

This repository adapts the GOG executable check for the Android port by [ttom795](https://github.com/ttom795/Fallout_Android). The upstream project is pinned as the `port/` submodule; its own notices and restrictions apply.

## What this repo changes

- Adds the upstream port as a pinned submodule.
- Adds `build_gog_windows.bat`, which hashes the exact GOG `FalloutNV.exe`, adds that SHA-1 to the launcher's allow-list, clears stale generated code, and invokes the upstream build.
- Adds a private GitHub Actions workflow for building on a Windows runner once the user's own game build inputs are uploaded as a private release asset.

The upstream regeneration script already processes DRM-free executables directly. The adaptation addresses the remaining launcher restriction that only lists the known Steam executable hashes.

## Build input archive

Create a ZIP named exactly `fnv-gog-build-input.zip` containing these five files (at the ZIP root, or together in one folder):

- `FalloutNV.exe`
- `d3dx9_38.dll` (32-bit)
- `binkw32.dll`
- `libvorbis.dll`
- `libvorbisfile.dll`

The complete `Data/` folder is **not** needed to compile the APK. Keep it on the phone for gameplay. Do not upload saves or the full game-data folder.

Upload the ZIP as an asset to a **private GitHub Release** in this repository. Do not commit the ZIP to Git.

## Run the build

1. Open the private repository's **Releases** page and create a release with a tag, for example `gog-input`.
2. Attach `fnv-gog-build-input.zip` to that release.
3. Open **Actions** → **Build GOG Fallout New Vegas Android APK** → **Run workflow**.
4. Enter the release tag (for example `gog-input`) and start the workflow.
5. When it finishes, open the run and download the `Fallout-GOG-Android-APK` artifact.

The APK is built from the uploaded executable and DLLs. It has not yet been built or tested against this user's GOG files or phone.

## Runtime game files

After installing the APK, copy the complete GOG game folder (including `Data/`, INI files, and the required DLLs) to phone storage outside `Android/data`, then select that folder in the port's launcher.


Build workflow checksum updated after validating the Microsoft DirectX download on GitHub Actions.
