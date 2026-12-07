# GOG compatibility adaptation plan

Target: Fallout: New Vegas GOG 1.4.0.525, Android ARM64.

## Findings from the upstream Android port

The upstream port's own build instructions describe two executable paths:

- Steam 1.4.0.525: the executable has SteamStub protection and is unpacked before recompilation; the Android runtime also supports decrypting that SteamStub build at launch.
- DRM-free GOG/Epic executable: the build generator lifts the executable directly, without running the SteamStub unpacker.

The launcher still validates the executable SHA-1. A DRM-free executable therefore needs both:
1. Generated native code produced from that exact GOG executable and its matching game DLLs.
2. That executable's SHA-1 added to the Fallout: New Vegas accepted-hash list.

## Required GOG adaptation

1. Keep the SteamStub unpacker conditional: invoke it only when the executable has a Steam `.bind` section. Never attempt to decrypt a DRM-free GOG executable.
2. Run the existing function-discovery and lifting pipeline against the GOG `FalloutNV.exe` and the matching `d3dx9_38.dll`, `binkw32.dll`, `libvorbis.dll`, and `libvorbisfile.dll`.
3. Record the generated-code provenance (executable SHA-1 and DLL hashes) so generated code cannot accidentally be paired with another installation.
4. Add the exact GOG executable SHA-1 to the launcher's accepted list only after generation succeeds and the executable passes PE/code-section checks.
5. Keep all proprietary game files, generated game code, and private game-data archives out of Git history and build artifacts intended for public distribution.

## Validation gates

- Confirm the GOG executable is a 32-bit PE and is DRM-free (no SteamStub `.bind` section).
- Run the upstream generator's executable integrity checks.
- Generate native code from the user's own GOG files.
- Verify that the launcher's hash check accepts that exact executable.
- Build the Android ARM64 APK and test startup with the matching game folder.

## Important limitation

This repository currently contains only this adaptation plan. It does not yet contain the Android port's runtime, launcher, lifting tools, or Gradle project, so it cannot produce an APK by itself.

The upstream repository's LICENSE.md distinguishes open-source components from proprietary components and reserves rights where source is not explicitly identified as open source. Before copying upstream implementation files into this repository, their applicable file-level licensing must be confirmed. No upstream implementation or game binary has been copied here.
