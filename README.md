# Fallout: New Vegas — GOG Android compatibility build

This repository adapts the Android port for the user's GOG release of Fallout: New Vegas.

## Compatibility approach

The original Android application, launcher, game activity, graphics path, SDL audio path, DirectSound implementation and game runtime remain the upstream port. GOG compatibility is implemented separately:

- tools/gog_compat/runtime/gog_compat.c provides an explicit GalaxyWrp.dll import table and offline handlers. Galaxy imports are registered under the GalaxyWrp.dll module name, not aliased into the generic Steam shim table.
- The same GOG layer virtualizes the GOG install-path registry key (Software\\Bethesda Softworks\\FalloutNV / Installed Path) and returns the port's virtual game folder for the wide-character registry calls.
- tools/prepare_gog_shims.py validates the supplied GOG executable's static Galaxy imports and stages the dedicated compatibility source into the upstream runtime. It temporarily connects that source to the runtime import registry; the original runtime/shims.c is restored after APK compilation.
- tools/regen_gen_gog.py runs native code generation using temporary copies of the upstream discovery/lifting tools. The upstream discover.py, lift.py and peimg.py files are never edited.
- tools/gog_compat/audit.py checks the actual PE import/export tables. It verifies every static GalaxyWrp import against the dedicated GOG implementation and checks imports between the recompiled executable/DLL modules against the supplied PE exports.

The compatibility implementation is intentionally offline. It supplies local identity, local interface behavior and user-local storage. GOG Galaxy online services, friends, matchmaking, achievements synchronization and cloud synchronization are not provided. Storage API calls that can be handled locally use the game's port/save/gog-cloud folder.

## Build inputs

The private gog-build-1 release supplies the user's own:
- FalloutNV.exe
- binkw32.dll
- libvorbis.dll
- libvorbisfile.dll

The workflow obtains the matching 32-bit d3dx9_38.dll from Microsoft's DirectX June 2010 redistributable. The original launcher still checks for the DirectX DLL in the selected game folder; the workflow publishes it as the separate Fallout-GOG-Required-D3DX9 artifact.

## Build and installation

A successful GitHub Actions run publishes:
- Fallout-GOG-Android-APK
- Fallout-GOG-Required-D3DX9
- FNV-GOG-Compatibility-Audit

The APK uses application ID com.tj.fallout.gog so it can be installed next to an upstream port installation. The existing launcher and game-folder selection remain unchanged. The APK is signed with the repository's persistent CI signing key so future builds can update it.

Place d3dx9_38.dll beside FalloutNV.exe in the selected game folder, install the APK, select the game folder, and launch the game.

## Validation boundary

CI verifies source restoration, APK identity/signature, native generation and the static PE import graph. Those checks do not prove every runtime behavior works on a phone. Actual launch, sound output and gameplay stability still require on-device testing.