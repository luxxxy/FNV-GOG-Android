# Fallout: New Vegas for Android — GOG build

This repository builds the Android port from the official [Fallout_Android](https://github.com/ttom795/Fallout_Android) **0.10.3** release as its baseline. The upstream submodule is pinned to commit `e73d948d0f1c9d468c4a75cfb84883279cbe33da`.

The adaptation is limited to the DRM-free GOG executable and its required native modules:

- Rebuilds the native code from the supplied GOG executable and DLLs.
- Bypasses the upstream Steam executable SHA-1 allow-list for this GOG build.
- Registers the GOG `GalaxyWrp.dll` imports against the port's existing offline Steam compatibility shims.
- Bundles the matching 32-bit `d3dx9_38.dll` and places it in the selected game folder when missing.

The upstream `LauncherActivity.java` is kept unchanged. No audio backend, renderer, physics, or crash-handling modifications are carried on top of upstream.

## Build inputs

The GitHub release tag `gog-build-1` must contain these four files:

- `FalloutNV.exe`
- `binkw32.dll`
- `libvorbis.dll`
- `libvorbisfile.dll`

The workflow downloads the x86 `d3dx9_38.dll` from Microsoft's DirectX June 2010 redistributable, checking its PE architecture against `FalloutNV.exe`. Do not upload the full game folder or saves to the build repository.

## Build

Open **Actions → Build GOG Fallout New Vegas Android APK → Run workflow** and use release tag `gog-build-1`. The output is the `Fallout-GOG-Android-APK` workflow artifact.

The APK uses package ID `com.tj.fallout.gog` so it can be installed alongside the original upstream package. Repeated GOG builds use one persistent signing key and increasing version codes.

## On the phone

Keep the complete GOG installation on shared storage, including `Data/`, INI files, music, video, and the original game DLLs. Select that folder in the launcher. The bundled x86 DirectX DLL is copied into the selected folder if it is missing.

The port stores its saves and settings in the selected game folder under `port/save`; the build does not package, replace, or delete them.
