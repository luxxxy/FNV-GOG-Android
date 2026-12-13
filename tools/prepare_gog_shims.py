#!/usr/bin/env python3
"""Stage the dedicated GalaxyWrp compatibility source for the APK build."""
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

def git(*args: str) -> str:
    return subprocess.check_output(["git", "-C", str(PORT), *args],
                                   text=True, encoding="utf-8").strip()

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

    pe = pefile.PE(str(exe), fast_load=False)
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
    if ordinals:
        raise SystemExit("Unmapped GalaxyWrp ordinal imports: " +
                         ", ".join(str(x) for x in ordinals))
    missing = sorted(set(imports) - handled - data_exports)
    if missing:
        raise SystemExit("Dedicated GOG handlers missing for: " + ", ".join(missing))
    required_registry = {"RegOpenKeyExW", "RegQueryValueExW"}
    missing_registry = sorted(required_registry & registry_imports)
    source_registry = set(re.findall(
        r'\{"ADVAPI32\.dll",\s*"(RegOpenKeyExW|RegQueryValueExW)"\s*,',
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
    call_anchor = "    marvel_shims_init();"
    if updated.count(call_anchor) != 1:
        raise SystemExit("Could not locate the runtime shim initialization anchor.")
    updated = updated.replace(
        call_anchor,
        call_anchor + "\n#if defined(GAME_FALLOUTNV)\n    gog_compat_init();\n#endif",
        1,
    )

    TARGET.write_text(table_source, encoding="utf-8", newline="\n")
    SHIMS.write_text(updated, encoding="utf-8", newline="\n")
    if TARGET.read_text(encoding="utf-8") != SOURCE.read_text(encoding="utf-8"):
        raise SystemExit("Staged GOG runtime source differs from the checked-in source.")
    print("Staged dedicated GalaxyWrp.dll compatibility module.")
    print("Validated static GalaxyWrp imports: " + ", ".join(sorted(set(imports))))
    print(f"Dedicated GalaxyWrp handlers: {len(handled)}; data exports: {len(data_exports)}.")
    print("GOG registry imports found: " + ", ".join(sorted(required_registry & registry_imports)))
    print("Generic Steam shim table and launcher/audio sources were not changed.")

if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"GOG compatibility staging failed: {error}", file=sys.stderr)
        raise
