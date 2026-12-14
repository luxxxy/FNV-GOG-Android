#!/usr/bin/env python3
"""Temporarily stage the fresh GOG registry shim and original Galaxy modules."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

UPSTREAM_COMMIT = "e73d948d0f1c9d468c4a75cfb84883279cbe33da"
ROOT = Path(__file__).resolve().parents[1]
PORT = ROOT / "port"

MODULES = PORT / "runtime/modules.c"
SHIMS = PORT / "runtime/shims.c"
REGISTRY_SOURCE = ROOT / "tools/gog_compat/runtime/gog_registry.c"
REGISTRY_TARGET = PORT / "runtime/gog_registry.c"
KERNEL32_SOURCE = ROOT / "tools/gog_compat/runtime/gog_kernel32.c"
KERNEL32_TARGET = PORT / "runtime/gog_kernel32.c"


def git(*args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(PORT), *args], text=True, encoding="utf-8"
    ).strip()


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one upstream anchor; found {count}")
    return source.replace(old, new, 1)


def verify_pristine(path: Path) -> None:
    rel = path.relative_to(PORT).as_posix()
    expected = git("rev-parse", f"HEAD:{rel}")
    actual = git("hash-object", str(path))
    if expected != actual:
        raise SystemExit(f"Refusing to patch non-pristine upstream file: {rel}")


def stage_modules() -> None:
    verify_pristine(MODULES)
    source = MODULES.read_text(encoding="utf-8").replace("\r\n", "\n")
    replacements = (
        (
            "#define MODS(X) X(bink) X(vorbis) X(vorbisf)",
            "#define MODS(X) X(bink) X(vorbis) X(vorbisf) X(galaxy) X(galaxywrp)",
        ),
        (
            'const FnModule g_modules[] = {\n'
            '    {GAME_EXE, g_fn_table_exe, 0},\n'
            '    {"d3dx9_38.dll", g_fn_table_d3dx9, 0},\n'
            '    {"binkw32.dll", g_fn_table_bink, 0},\n'
            '    {"libvorbis.dll", g_fn_table_vorbis, 0},\n'
            '    {"libvorbisfile.dll", g_fn_table_vorbisf, 0},\n'
            '};',
            'const FnModule g_modules[] = {\n'
            '    {GAME_EXE, g_fn_table_exe, 0},\n'
            '    {"d3dx9_38.dll", g_fn_table_d3dx9, 0},\n'
            '    {"binkw32.dll", g_fn_table_bink, 0},\n'
            '    {"libvorbis.dll", g_fn_table_vorbis, 0},\n'
            '    {"libvorbisfile.dll", g_fn_table_vorbisf, 0},\n'
            '    {"Galaxy.dll", g_fn_table_galaxy, 0},\n'
            '    {"GalaxyWrp.dll", g_fn_table_galaxywrp, 0},\n'
            '};',
        ),
        (
            "    case 4: return g_fn_count_vorbisf;",
            "    case 4: return g_fn_count_vorbisf;\n"
            "    case 5: return g_fn_count_galaxy;\n"
            "    case 6: return g_fn_count_galaxywrp;",
        ),
        (
            'const char *const g_dll_modules[] = {"libvorbis.dll", "libvorbisfile.dll", "binkw32.dll", "d3dx9_38.dll", NULL};',
            'const char *const g_dll_modules[] = {"libvorbis.dll", "libvorbisfile.dll", "binkw32.dll", "d3dx9_38.dll", "Galaxy.dll", "GalaxyWrp.dll", NULL};',
        ),
        (
            "const uint32_t g_dll_bases[] = {0x0B000000u, 0x0C000000u, 0x0A000000u, 0x08000000u, 0};",
            "const uint32_t g_dll_bases[] = {0x0B000000u, 0x0C000000u, 0x0A000000u, 0x08000000u, 0x0E000000u, 0x0F000000u, 0};",
        ),
    )
    for old, new in replacements:
        source = replace_once(source, old, new, "register native Galaxy modules")
    if "0x0D000000u" in source:
        raise SystemExit("Unsafe Galaxy module base 0x0D000000 was introduced.")
    MODULES.write_text(source, encoding="utf-8", newline="\n")


def stage_registry() -> None:
    verify_pristine(SHIMS)
    if not REGISTRY_SOURCE.is_file():
        raise SystemExit(f"Fresh GOG registry implementation is missing: {REGISTRY_SOURCE}")
    if not KERNEL32_SOURCE.is_file():
        raise SystemExit(f"Fresh GOG KERNEL32 implementation is missing: {KERNEL32_SOURCE}")
    if REGISTRY_TARGET.exists() or KERNEL32_TARGET.exists():
        raise SystemExit("A temporary GOG runtime source already exists.")
    source = SHIMS.read_text(encoding="utf-8").replace("\r\n", "\n")
    prototype = ("#if defined(GAME_FALLOUTNV)\n"
                 "void gog_registry_init(void);\n"
                 "void gog_kernel32_init(void);\n"
                 "#endif\n\n")
    source = replace_once(
        source,
        "void rt_init_shims(void) {",
        prototype + "void rt_init_shims(void) {",
        "declare the new standalone GOG registry and KERNEL32 layers",
    )
    source = replace_once(
        source,
        "void rt_init_shims(void) {\n",
        "void rt_init_shims(void) {\n"
        "#if defined(GAME_FALLOUTNV)\n"
        "    gog_kernel32_init();\n"
        "    gog_registry_init();\n"
        "#endif\n",
        "register the GOG timing and registry shims before generic runtime shims",
    )
    REGISTRY_TARGET.write_bytes(REGISTRY_SOURCE.read_bytes())
    KERNEL32_TARGET.write_bytes(KERNEL32_SOURCE.read_bytes())
    SHIMS.write_text(source, encoding="utf-8", newline="\n")


def main() -> int:
    if git("rev-parse", "HEAD") != UPSTREAM_COMMIT:
        raise SystemExit("Unexpected upstream Fallout Android revision.")
    if len(sys.argv) != 1:
        raise SystemExit("Usage: python tools/stage_gog_runtime.py")
    stage_modules()
    try:
        stage_registry()
    except Exception:
        # Keep the source tree recoverable if the second part fails.
        subprocess.run(["git", "-C", str(PORT), "checkout", "--", "runtime/modules.c", "runtime/shims.c"],
                       check=False)
        for target in (REGISTRY_TARGET, KERNEL32_TARGET):
            if target.exists():
                target.unlink()
        raise
    print("Staged original Galaxy.dll and GalaxyWrp.dll as native guest modules.")
    print("Staged standalone GOG install-path and GetTickCount64 compatibility only.")
    print("No legacy GOG shim aliases or custom audio code are used.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"GOG runtime staging failed: {error}", file=sys.stderr)
        raise
