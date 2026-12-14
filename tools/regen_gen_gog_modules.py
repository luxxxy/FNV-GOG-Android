#!/usr/bin/env python3
"""Recompile the user's original GOG modules with unmodified 0.10.3 tools."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pefile

ROOT = Path(__file__).resolve().parents[1]
PORT = ROOT / "port"
TOOLS = PORT / "tools"
GAME = ROOT / "game"

MODULES = (
    ("d3dx9_38.dll", "d3dx9", 0x08000000, "functions_d3dx.json"),
    ("binkw32.dll", "bink", 0x0A000000, "functions_bink.json"),
    ("libvorbis.dll", "vorbis", 0x0B000000, "functions_vorbis.json"),
    ("libvorbisfile.dll", "vorbisf", 0x0C000000, "functions_vorbisf.json"),
    # 0x0D000000-0x0D800000 is allocated by the GOG game at runtime.
    ("Galaxy.dll", "galaxy", 0x0E000000, "functions_galaxy.json"),
    ("GalaxyWrp.dll", "galaxywrp", 0x0F000000, "functions_galaxywrp.json"),
)
UPSTREAM_COMMIT = "e73d948d0f1c9d468c4a75cfb84883279cbe33da"


def git(*args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(PORT), *args], text=True, encoding="utf-8"
    ).strip()


def find_input(name: str) -> Path:
    for folder in (GAME, GAME / "redist", GAME / "Redist"):
        for candidate in folder.glob("*"):
            if candidate.name.lower() == name.lower() and candidate.is_file():
                return candidate
    raise SystemExit(f"Missing native input: {name}")


def pe_info(path: Path, guest_base: int | None):
    pe = pefile.PE(str(path), fast_load=False)
    if int(pe.FILE_HEADER.Machine) != 0x014C or int(pe.OPTIONAL_HEADER.Magic) != 0x10B:
        raise SystemExit(f"{path.name}: expected x86 PE32")
    size = int(pe.OPTIONAL_HEADER.SizeOfImage)
    base = int(pe.OPTIONAL_HEADER.ImageBase) if guest_base is None else guest_base
    if guest_base is not None and size > 0x01000000:
        raise SystemExit(f"{path.name}: image exceeds its reserved 16 MiB guest range")
    if base + size > 0x10000000:
        raise SystemExit(f"{path.name}: image overlaps the guest thread-stack range")
    return pe, base


def run(command, cwd: Path, env: dict[str, str]) -> None:
    print(">", " ".join(map(str, command)), flush=True)
    subprocess.run([str(x) for x in command], cwd=cwd, env=env, check=True)


def validate() -> None:
    required = (
        "GAME", "exe_table.c", "d3dx9_table.c", "bink_table.c",
        "vorbis_table.c", "vorbisf_table.c", "galaxy_table.c",
        "galaxywrp_table.c",
    )
    missing = [name for name in required if not (PORT / "gen" / name).is_file()]
    if missing:
        raise SystemExit("Generated native code is incomplete: " + ", ".join(missing))
    if (PORT / "gen/GAME").read_text(encoding="utf-8").strip() != "falloutnv":
        raise SystemExit("Generated module marker is not falloutnv.")

    for filename in ("functions.json", "functions_d3dx.json", "functions_bink.json",
                     "functions_vorbis.json", "functions_vorbisf.json",
                     "functions_galaxy.json", "functions_galaxywrp.json"):
        data = json.loads((PORT / "analysis" / filename).read_text(encoding="utf-8"))
        if not data.get("functions"):
            raise SystemExit(f"{filename}: discovery produced no functions")
        if "entry" not in data:
            raise SystemExit(f"{filename}: upstream discovery omitted the module entry")
    for table in required[1:]:
        if (PORT / "gen" / table).stat().st_size < 100:
            raise SystemExit(f"{table}: generated table is unexpectedly small")
    print("Validated the executable and all six original DLL modules.")


def main() -> int:
    if git("rev-parse", "HEAD") != UPSTREAM_COMMIT:
        raise SystemExit("The port submodule is not the exact official 0.10.3 revision.")
    if len(sys.argv) == 2 and sys.argv[1] == "--validate":
        validate()
        return 0
    if len(sys.argv) != 1:
        raise SystemExit("Usage: python tools/regen_gen_gog_modules.py [--validate]")

    exe = find_input("FalloutNV.exe")
    all_inputs = [(exe, None, "exe", "functions.json")]
    for filename, module, guest_base, analysis_name in MODULES:
        all_inputs.append((find_input(filename), guest_base, module, analysis_name))

    for path, guest_base, module, _ in all_inputs:
        pe, base = pe_info(path, guest_base)
        print(
            f"input {path.name}: image 0x{int(pe.OPTIONAL_HEADER.SizeOfImage):x}, "
            f"entry 0x{base + int(pe.OPTIONAL_HEADER.AddressOfEntryPoint):08x}, "
            f"guest base 0x{base:08x}"
        )

    analysis, generated = PORT / "analysis", PORT / "gen"
    if analysis.exists():
        shutil.rmtree(analysis)
    if generated.exists():
        shutil.rmtree(generated)
    analysis.mkdir(parents=True)
    generated.mkdir(parents=True)

    original_tools = {
        name: (TOOLS / name).read_bytes()
        for name in ("discover.py", "lift.py", "peimg.py")
    }
    original_hashes = {
        name: hashlib.sha256(data).hexdigest()
        for name, data in original_tools.items()
    }

    env = dict(os.environ)
    env["LIFT_GAME"] = "falloutnv"

    with tempfile.TemporaryDirectory(prefix="fnv-gog-upstream-tools-") as temp:
        temp_tools = Path(temp)
        for name, data in original_tools.items():
            (temp_tools / name).write_bytes(data)

        discover = temp_tools / "discover.py"
        lift = temp_tools / "lift.py"
        peimg = temp_tools / "peimg.py"
        for path in (discover, lift, peimg):
            if not path.is_file():
                raise SystemExit(f"Missing upstream generator tool: {path.name}")

        run([sys.executable, "-m", "py_compile", discover, lift, peimg],
            temp_tools, env)

        # Discover and lift exactly the files that the guest loader will load.
        exe_analysis = analysis / "functions.json"
        run([sys.executable, discover, exe, exe_analysis], temp_tools, env)
        run([sys.executable, lift, exe, exe_analysis, generated, "exe"],
            temp_tools, env)

        for path, guest_base, module, analysis_name in all_inputs[1:]:
            analysis_path = analysis / analysis_name
            base_arg = f"{guest_base:08X}"
            run([sys.executable, discover, path, analysis_path, base_arg],
                temp_tools, env)
            run([sys.executable, lift, path, analysis_path, generated,
                 module, base_arg], temp_tools, env)

    (generated / "GAME").write_text("falloutnv\n", encoding="utf-8")
    for name, original in original_tools.items():
        current = (TOOLS / name).read_bytes()
        if hashlib.sha256(current).hexdigest() != original_hashes[name]:
            raise SystemExit(f"Upstream tool changed unexpectedly: {name}")
        if current != original:
            raise SystemExit(f"Upstream tool is not byte-identical: {name}")

    validate()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"Native GOG recompilation failed: {error}", file=sys.stderr)
        raise
