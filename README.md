# Fallout: New Vegas — clean GOG Android build

This branch is based on the exact official Fallout Android 0.10.3 source revision:

`e73d948d0f1c9d468c4a75cfb84883279cbe33da`

It provides a new GOG integration. It does not carry forward the previous hand-written GOG API emulator, GalaxyWrp-to-Steam aliases, custom audio backend, or translated-module experiment.

## How GOG compatibility works

The original GOG `Galaxy.dll` and `GalaxyWrp.dll` are treated as the game’s real x86 PE modules. The unmodified 0.10.3 discovery and lifting tools recompile them into native Android code alongside FalloutNV.exe, D3DX, Bink and Vorbis.

At startup the guest loader registers the original modules in dependency order:

1. `Galaxy.dll`
2. `GalaxyWrp.dll`

The game’s imports are resolved against the original GOG exports. No Steam API vtables are fabricated and no Galaxy function names are redirected to the port’s generic offline Steam functions.

The only new runtime shim is the Windows registry install-path response expected by the GOG installation. It is isolated in `tools/gog_compat/runtime/gog_registry.c` and returns the game’s virtual install folder. It does not modify the Android or Windows registry.

The crash log showed that the game allocates `0x0D000000–0x0D800000`; therefore the two GOG modules are assigned `0x0E000000` and `0x0F000000`. The PE audit rejects overlaps and unsupported forwarded exports before code generation.

## Preserved upstream code

The official launcher, gameplay code, DirectSound implementation, SDL audio, graphics runtime and upstream discovery/lifting tools remain unchanged. The GOG registry layer and module-table entries are staged only for the build and are restored afterwards.

No audio fixes, performance changes, launcher redesigns, gameplay patches or NVSE support are included.

## Required files

The private `gog-build-1` release must contain these six original files from the same GOG installation:

- `FalloutNV.exe`
- `Galaxy.dll`
- `GalaxyWrp.dll`
- `binkw32.dll`
- `libvorbis.dll`
- `libvorbisfile.dll`

The workflow obtains the matching 32-bit `d3dx9_38.dll` from Microsoft's DirectX June 2010 redistributable.

At runtime, keep all six GOG files and `d3dx9_38.dll` together in the selected game folder. The original Galaxy DLLs are required at runtime because the 0.10.3 PE loader loads their exports, imports and initialisation code.

**The current `gog-build-1` release has only the first four files.** Add `Galaxy.dll` and `GalaxyWrp.dll` from the same GOG game folder before building this branch.

## Build and verification

The build performs these gates:

- exact upstream 0.10.3 submodule commit check;
- PE32 architecture and image-range checks for every input;
- static validation of FalloutNV.exe → GalaxyWrp.dll → Galaxy.dll exports;
- dependency load-order and forwarded-export checks;
- native recompilation of the executable and all six DLL modules using unmodified upstream tools;
- exact restoration of the upstream module loader and shim registry after APK compilation;
- verification that the launcher and audio source files remain byte-identical to upstream;
- APK package ID and signature verification.

The output APK uses `com.tj.fallout.gog` so it can be installed alongside the original port. The app label remains `Fallout`.

A successful build confirms that the PE modules were translated and the APK was packaged. It does not by itself prove every operating-system import used by Galaxy is supported at runtime; any unresolved external imports must be audited separately.
