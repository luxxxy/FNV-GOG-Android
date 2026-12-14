# Fallout: New Vegas — GOG Android compatibility build

This repository adapts the Android port for the user's GOG release of Fallout: New Vegas.

## Compatibility approach

The original Android application, launcher, game activity, graphics path, SDL audio path, DirectSound implementation and game runtime remain the upstream port. GOG compatibility is implemented separately:

- The original `Galaxy.dll` and `GalaxyWrp.dll` are translated as guest PE modules by `tools/regen_gen_gog.py`. The runtime loads `Galaxy.dll` first, then `GalaxyWrp.dll`, then `FalloutNV.exe`, so the wrapper's imports resolve against the translated Galaxy DLL exports.
- `tools/gog_compat/runtime/gog_compat.c` remains as a narrow offline fallback for wrapper exports not present in the supplied DLL, plus the GOG install-path registry handlers. The fallback is not the primary implementation when the translated wrapper exports a symbol.
- The registry layer virtualizes `Software\\Bethesda Softworks\\FalloutNV / Installed Path` and returns the port's virtual game folder.
- `tools/prepare_gog_shims.py` temporarily registers the translated wrapper with the upstream runtime module loader and stages the registry/audio compatibility changes. Temporary upstream source edits are restored after APK compilation.
- `tools/regen_gen_gog.py` runs native code generation using temporary copies of the upstream discovery/lifting tools. The upstream `discover.py`, `lift.py` and `peimg.py` files are never edited.
- `tools/gog_compat/audit.py` checks the actual PE imports and exports, including whether each game import is supplied by the translated `GalaxyWrp.dll` or the explicit offline fallback.

The compatibility implementation is intentionally offline. It supplies local identity, local interface behavior and user-local storage. GOG Galaxy online services, friends, matchmaking, achievements synchronization and cloud synchronization are not provided. Storage API calls that can be handled locally use the game's port/save/gog-cloud folder.

## Build inputs

The private gog-build-1 release supplies the user's own:
- FalloutNV.exe
- binkw32.dll
- libvorbis.dll
- libvorbisfile.dll
- Galaxy.dll
- GalaxyWrp.dll

The workflow obtains the matching 32-bit d3dx9_38.dll from Microsoft's DirectX June 2010 redistributable. The original launcher still checks for the DirectX DLL in the selected game folder; the workflow publishes it as the separate Fallout-GOG-Required-D3DX9 artifact.

## Build and installation

A successful GitHub Actions run publishes:
- Fallout-GOG-Android-APK
- Fallout-GOG-Required-D3DX9
- FNV-GOG-Compatibility-Audit

The APK uses application ID `com.tj.fallout.gog` so it can be installed next to an upstream port installation. The existing launcher and game-folder selection remain unchanged. The selected game folder must contain both original `Galaxy.dll` and `GalaxyWrp.dll` as well as the other required DLLs. The APK is signed with the repository's persistent CI signing key so future builds can update it.

Place `d3dx9_38.dll` beside `FalloutNV.exe` in the selected game folder. Keep both original `Galaxy.dll` and `GalaxyWrp.dll` from your GOG installation in that folder, then install the APK, select the game folder, and launch the game.

## Validation boundary

CI verifies source restoration, APK identity/signature, native generation of both original Galaxy DLLs, and the static PE import/export graph. It also reports the wrapper's external dependencies. These checks do not prove every runtime behavior works on a phone; launch, offline Galaxy initialization, sound output and gameplay stability still require on-device testing.