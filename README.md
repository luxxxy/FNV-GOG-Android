# Fallout: New Vegas GOG Android build

This repository builds the official ttom795/Fallout_Android port at the exact
upstream commit e73d948d0f1c9d468c4a75cfb84883279cbe33da (release 0.10.3) with
only the compatibility changes required by the GOG executable.

## Compatibility boundary

The shipped application keeps the upstream launcher, game activity, SDL audio
Java code, DirectSound implementation, module loader and other audio sources
byte-for-byte unchanged. The app label remains Fallout; the application ID is
com.tj.fallout.gog so it installs alongside a normal upstream build. The
launcher checks the SHA-1 of the exact GOG executable used to generate the
native code.

The GOG-only changes are limited to:
- the side-by-side package ID and matching private-data directory;
- a SHA-1 allow-list entry for the exact FalloutNV.exe used by the build;
- temporary function-discovery/lifting entry points for the GOG executable and
  DirectX 9 module, with the upstream tools restored byte-for-byte immediately
  after native generation;
- temporary GalaxyWrp.dll import aliases to the existing offline Steam shims,
  restored after APK compilation.

Bink and Vorbis DLLs are generated with the upstream discovery and lifting
algorithms. No audio backend, launcher screen, media library, or audio-related
runtime source is patched.

## Build inputs and installation

The private gog-build-1 release contains the user's own:
- FalloutNV.exe
- binkw32.dll
- libvorbis.dll
- libvorbisfile.dll

The workflow obtains the matching 32-bit d3dx9_38.dll from Microsoft's
DirectX June 2010 redistributable. The upstream launcher still requires this
DLL in the selected game folder. It is published as the separate artifact
Fallout-GOG-Required-D3DX9; place that file beside FalloutNV.exe in the game
folder before selecting it. The launcher validation list is not weakened and
no code copies files into the game folder.

Install the APK artifact. It uses com.tj.fallout.gog and is signed with a
persistent key so later builds can update it. Game saves remain in the
selected game folder under port/save.

## Validation

Every build verifies:
- the exact upstream submodule commit;
- unchanged launcher/activity and SDL audio Java sources;
- unchanged DirectSound, module-loading and SDL audio runtime sources;
- exact restoration of the upstream function-discovery and lifting tools;
- a complete Bink, Vorbis, VorbisFile, D3DX and executable code-generation output;
- APK package ID, app label and signing certificate.

The build computes the GOG executable SHA-1 once and passes it directly to the preparation script before adding it to the workflow environment. This keeps the launcher hash check bound to the exact executable used for native generation.

A successful CI build proves the APK was generated and signed; runtime audio
must still be confirmed on-device.
