#!/usr/bin/env python3
"""Temporarily stage GOG registry, timing and offline wrapper handlers."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

UPSTREAM_COMMIT = "e73d948d0f1c9d468c4a75cfb84883279cbe33da"
ROOT = Path(__file__).resolve().parents[1]
PORT = ROOT / "port"

OFFLINE_SOURCE = ROOT / "tools/gog_compat/runtime/gog_offline.c"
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
                 "void gog_offline_init(void);\n"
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
        "    gog_offline_init();\n"
        "#endif\n",
        "register the GOG timing and registry shims before generic runtime shims",
    )
    # Keep GOG-only sources in the temporary runtime unit and leave the
    # upstream DLL list alone. Initializing Windows Galaxy requires MSVCR110.
    REGISTRY_TARGET.write_bytes(REGISTRY_SOURCE.read_bytes() + b"\n" + OFFLINE_SOURCE.read_bytes())
    KERNEL32_TARGET.write_bytes(KERNEL32_SOURCE.read_bytes())
    SHIMS.write_text(source, encoding="utf-8", newline="\n")


def main() -> int:
    if git("rev-parse", "HEAD") != UPSTREAM_COMMIT:
        raise SystemExit("Unexpected upstream Fallout Android revision.")
    if len(sys.argv) != 1:
        raise SystemExit("Usage: python tools/stage_gog_runtime.py")
    try:
        stage_registry()
    except Exception:
        # Keep the source tree recoverable if the second part fails.
        subprocess.run(["git", "-C", str(PORT), "checkout", "--", "runtime/shims.c"],
                       check=False)
        for target in (REGISTRY_TARGET, KERNEL32_TARGET):
            if target.exists():
                target.unlink()
        raise
    print("Staged offline GalaxyWrp imports without loading the Windows Galaxy client.")
    print("Staged GOG install-path and GetTickCount64 compatibility.")
    print("No legacy GOG shim aliases or custom audio code are used.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"GOG runtime staging failed: {error}", file=sys.stderr)
        raise
