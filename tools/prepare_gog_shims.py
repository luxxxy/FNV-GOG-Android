#!/usr/bin/env python3
"""Stage the offline GalaxyWrp and Android audio compatibility layers."""
from pathlib import Path
import re
import subprocess
import sys

UPSTREAM_COMMIT = "e73d948d0f1c9d468c4a75cfb84883279cbe33da"
ROOT = Path(__file__).resolve().parents[1]
PORT = ROOT / "port"
SOURCE = ROOT / "tools/gog_compat/runtime/gog_compat.c"
TARGET = PORT / "runtime/gog_compat.c"
SHIMS = PORT / "runtime/shims.c"
DSOUND = PORT / "runtime/dsound.c"
MODULES_C = PORT / "runtime/modules.c"
AUDIO_PATCH = ROOT / "tools/gog_compat/patches/gog_dsound_audio.inc"

def git(*args: str) -> str:
    return subprocess.check_output(["git", "-C", str(PORT), *args],
                                   text=True, encoding="utf-8").strip()

def stage_dsound_audio() -> None:
    if not AUDIO_PATCH.is_file():
        raise SystemExit(f"Missing GOG Android audio implementation: {AUDIO_PATCH}")
    source = DSOUND.read_text(encoding="utf-8").replace("\r\n", "\n")
    if "AUDIO_F32SYS" not in source or "SDL_OpenAudioDevice(NULL, 0, &want, &have, 0)" not in source:
        raise SystemExit("Unexpected upstream DirectSound source; refusing an unsafe audio patch.")
    start = source.find("static void mix_cb(void *ud, Uint8 *stream, int len) {")
    end = source.find("static uint32_t buf_register(DSBuf *b) {", start)
    if start < 0 or end < 0 or end <= start:
        raise SystemExit("Could not locate the exact upstream DirectSound mixer block.")
    replacement = AUDIO_PATCH.read_text(encoding="utf-8").replace("\r\n", "\n")
    if replacement.count("static void mix_cb(") != 1 or replacement.count("static void audio_open(") != 1:
        raise SystemExit("GOG audio patch must define exactly one mixer and one device opener.")
    staged = source[:start] + replacement + "\n" + source[end:]

    old_play = """SHIM(dsb_Play) {
    DSBuf *b = B;
    SDL_LockMutex(g_mix_lock);
    b->playing = 1;
    b->looping = (ARG(3) & 1) != 0;
    SDL_UnlockMutex(g_mix_lock);
    RET(0, 4);
}"""
    new_play = """SHIM(dsb_Play) {
    static unsigned logged;
    DSBuf *b = B;
    SDL_LockMutex(g_mix_lock);
    b->playing = 1;
    b->looping = (ARG(3) & 1) != 0;
    SDL_UnlockMutex(g_mix_lock);
    if (logged++ < 12)
        LOG("gog-audio: DirectSound buffer Play bytes=%u ch=%d rate=%d bits=%d loop=%d",
            b->d ? b->d->size : 0, b->channels, b->rate, b->bits, b->looping);
    RET(0, 4);
}"""
    if staged.count(old_play) != 1:
        raise SystemExit("Could not safely instrument the DirectSound Play method.")
    staged = staged.replace(old_play, new_play, 1)
    DSOUND.write_text(staged, encoding="utf-8", newline="\n")
    if "AUDIO_S16SYS" not in DSOUND.read_text(encoding="utf-8"):
        raise SystemExit("The GOG DirectSound PCM16 patch was not staged.")
    print("Staged GOG-only DirectSound PCM16 backend with Android rate fallback and runtime diagnostics.")

def stage_galaxywrp_module() -> None:
    """Register translated original GalaxyWrp.dll as a guest PE module."""
    source = MODULES_C.read_text(encoding="utf-8").replace("\r\n", "\n")
    replacements = (
        ("#define MODS(X) X(bink) X(vorbis) X(vorbisf)",
         "#define MODS(X) X(bink) X(vorbis) X(vorbisf) X(galaxy) X(galaxywrp)"),
        ('    {"libvorbisfile.dll", g_fn_table_vorbisf, 0},',
         '    {"libvorbisfile.dll", g_fn_table_vorbisf, 0},\n'
         '    {"Galaxy.dll", g_fn_table_galaxy, 0},\n'
         '    {"GalaxyWrp.dll", g_fn_table_galaxywrp, 0},'),
        ("    case 4: return g_fn_count_vorbisf;",
         "    case 4: return g_fn_count_vorbisf;\n"
         "    case 5: return g_fn_count_galaxy;\n"
         "    case 6: return g_fn_count_galaxywrp;"),
        ('const char *const g_dll_modules[] = {"libvorbis.dll", "libvorbisfile.dll", "binkw32.dll", "d3dx9_38.dll", NULL};',
         'const char *const g_dll_modules[] = {"libvorbis.dll", "libvorbisfile.dll", "binkw32.dll", "d3dx9_38.dll", "Galaxy.dll", "GalaxyWrp.dll", NULL};'),
        ("const uint32_t g_dll_bases[] = {0x0B000000u, 0x0C000000u, 0x0A000000u, 0x08000000u, 0};",
         "const uint32_t g_dll_bases[] = {0x0B000000u, 0x0C000000u, 0x0A000000u, 0x08000000u, 0x0D000000u, 0x0E000000u, 0};"),
    )
    for old, new in replacements:
        if source.count(old) != 1:
            raise SystemExit("Could not safely register GalaxyWrp module; missing or ambiguous source anchor: " + old)
        source = source.replace(old, new, 1)
    MODULES_C.write_text(source, encoding="utf-8", newline="\n")
    print("Staged translated GalaxyWrp.dll at guest base 0x0D000000.")


def main() -> None:
    if git("rev-parse", "HEAD") != UPSTREAM_COMMIT:
        raise SystemExit("Unexpected upstream Fallout Android revision.")
    if not SOURCE.is_file():
        raise SystemExit(f"Missing GOG compatibility source: {SOURCE}")
    if TARGET.exists():
        raise SystemExit("Refusing to overwrite staged runtime/gog_compat.c.")

    try:
        import pefile
    except ImportError as error:
        raise SystemExit("pefile is required for exact GOG import validation.") from error
    exe = ROOT / "game/FalloutNV.exe"
    if not exe.is_file():
        raise SystemExit("game/FalloutNV.exe is missing.")
    wrapper_path = ROOT / "game/GalaxyWrp.dll"
    galaxy_path = ROOT / "game/Galaxy.dll"
    if not wrapper_path.is_file() or not galaxy_path.is_file():
        raise SystemExit("game/GalaxyWrp.dll and game/Galaxy.dll are required; upload both original GOG DLLs.")

    pe = pefile.PE(str(exe), fast_load=False)
    wrapper_pe = pefile.PE(str(wrapper_path), fast_load=False)
    galaxy_pe = pefile.PE(str(galaxy_path), fast_load=False)
    if wrapper_pe.FILE_HEADER.Machine != 0x014C or wrapper_pe.OPTIONAL_HEADER.Magic != 0x10B:
        raise SystemExit("The supplied GalaxyWrp.dll must be an x86 PE32 DLL.")
    if galaxy_pe.FILE_HEADER.Machine != 0x014C or galaxy_pe.OPTIONAL_HEADER.Magic != 0x10B:
        raise SystemExit("The supplied Galaxy.dll must be an x86 PE32 DLL.")
    wrapper_exports = getattr(getattr(wrapper_pe, "DIRECTORY_ENTRY_EXPORT", None), "symbols", []) or []
    wrapper_export_names = {
        item.name.decode("ascii", "strict") for item in wrapper_exports if item.name is not None
    }
    wrapper_export_ordinals = {int(item.ordinal) for item in wrapper_exports}
    galaxy_exports = getattr(getattr(galaxy_pe, "DIRECTORY_ENTRY_EXPORT", None), "symbols", []) or []
    galaxy_export_names = {
        item.name.decode("ascii", "strict") for item in galaxy_exports if item.name is not None
    }
    galaxy_export_ordinals = {int(item.ordinal) for item in galaxy_exports}
    if pe.FILE_HEADER.Machine != 0x014C or pe.OPTIONAL_HEADER.Magic != 0x10B:
        raise SystemExit("The supplied FalloutNV.exe must be an x86 PE32 executable.")

    table_source = SOURCE.read_text(encoding="utf-8")
    handled = set(re.findall(r'GOG_IMPORT\(\s*"([^"]+)"\s*,', table_source))
    data_exports = set(re.findall(r'GOG_DATA\(\s*"([^"]+)"\s*\)', table_source))
    imports, ordinals = [], []
    registry_imports = set()
    for entry in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
        dll = (entry.dll or b"").lower()
        if dll == b"advapi32.dll":
            registry_imports.update(
                item.name.decode("ascii", "strict")
                for item in entry.imports if item.name is not None
            )
        if dll != b"galaxywrp.dll":
            continue
        for item in entry.imports:
            if item.name is None:
                ordinals.append(int(item.ordinal))
            else:
                imports.append(item.name.decode("ascii", "strict"))
    if not imports and not ordinals:
        raise SystemExit("No static GalaxyWrp.dll imports were found in this executable.")
    missing_ordinals = sorted(set(ordinals) - wrapper_export_ordinals)
    if missing_ordinals:
        raise SystemExit("GalaxyWrp ordinal imports are not exported by the supplied wrapper: " +
                         ", ".join(str(x) for x in missing_ordinals))
    missing = sorted(name for name in set(imports)
                     if name not in wrapper_export_names
                     and name not in handled and name not in data_exports)
    if missing:
        raise SystemExit("GalaxyWrp imports are not exported by the wrapper or covered by an offline fallback: " +
                         ", ".join(missing))
    galaxy_imports = []
    for entry in getattr(wrapper_pe, "DIRECTORY_ENTRY_IMPORT", []):
        if (entry.dll or b"").lower() != b"galaxy.dll":
            continue
        for item in entry.imports:
            if item.name is None:
                if int(item.ordinal) not in galaxy_export_ordinals:
                    galaxy_imports.append(f"#{int(item.ordinal)} (not exported)")
            else:
                name = item.name.decode("ascii", "strict")
                if name not in galaxy_export_names:
                    galaxy_imports.append(name)
    if galaxy_imports:
        raise SystemExit("GalaxyWrp.dll imports symbols not exported by Galaxy.dll: " +
                         ", ".join(sorted(set(galaxy_imports))))
    required_registry = {"RegOpenKeyExA", "RegQueryValueExA"}
    missing_registry = required_registry & registry_imports
    source_registry = set(re.findall(
        r'\{"ADVAPI32\.dll",\s*"(RegOpenKeyExA|RegQueryValueExA|RegOpenKeyExW|RegQueryValueExW)"\s*,',
        table_source
    ))
    if missing_registry - source_registry:
        raise SystemExit("Dedicated GOG install-path registry handlers missing for: " +
                         ", ".join(sorted(missing_registry - source_registry)))

    original = SHIMS.read_text(encoding="utf-8").replace("\r\n", "\n")
    declaration = "#if defined(GAME_FALLOUTNV)\nvoid gog_compat_init(void);\n#endif\n\n"
    anchor = "void rt_init_shims(void) {"
    if original.count(anchor) != 1 or "gog_compat_init" in original:
        raise SystemExit("Could not safely connect the dedicated GOG compatibility module.")
    updated = original.replace(anchor, declaration + anchor, 1)
    misc_anchor = "    misc_init();"
    if updated.count(misc_anchor) != 1:
        raise SystemExit("Could not locate the runtime misc initialization anchor.")
    updated = updated.replace(
        misc_anchor,
        "#if defined(GAME_FALLOUTNV)\n    gog_compat_init();\n#endif\n" + misc_anchor,
        1,
    )

    stage_dsound_audio()
    stage_galaxywrp_module()
    TARGET.write_text(table_source, encoding="utf-8", newline="\n")
    SHIMS.write_text(updated, encoding="utf-8", newline="\n")
    if TARGET.read_text(encoding="utf-8") != SOURCE.read_text(encoding="utf-8"):
        raise SystemExit("Staged GOG runtime source differs from the checked-in source.")
    print("Staged translated GalaxyWrp.dll and offline fallback import handlers.")
    print("Validated static GalaxyWrp imports: " + ", ".join(sorted(set(imports))))
    print(f"Galaxy.dll exports: {len(galaxy_export_names)} names and {len(galaxy_export_ordinals)} ordinals.")
    print(f"GalaxyWrp.dll exports: {len(wrapper_export_names)} names and {len(wrapper_export_ordinals)} ordinals.")
    print(f"Offline fallback handlers: {len(handled)} names; data exports: {len(data_exports)}.")
    print("GOG ANSI registry imports found: " + ", ".join(sorted(required_registry & registry_imports)))

if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"GOG compatibility staging failed: {error}", file=sys.stderr)
        raise
