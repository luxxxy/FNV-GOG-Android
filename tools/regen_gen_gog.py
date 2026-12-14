#!/usr/bin/env python3
"""Recompile the exact GOG game inputs without editing upstream tools.

The upstream discovery/lifting tools and PE loader are copied to a temporary
directory. GOG-specific entry points and the D3DX LES compatibility rule are
applied only to those copies. No source under port/tools is modified.
"""
from __future__ import annotations
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PORT = ROOT / "port"
TOOLS = PORT / "tools"
MODULES = (
    ("d3dx9_38.dll", "d3dx9", "08000000", "functions_d3dx.json"),
    ("binkw32.dll", "bink", "0A000000", "functions_bink.json"),
    ("libvorbis.dll", "vorbis", "0B000000", "functions_vorbis.json"),
    ("libvorbisfile.dll", "vorbisf", "0C000000", "functions_vorbisf.json"),
    ("Galaxy.dll", "galaxy", "0D000000", "functions_galaxy.json"),
    ("GalaxyWrp.dll", "galaxywrp", "0E000000", "functions_galaxywrp.json"),
)
EXE_ROOT = 0x00FDE590
D3DX_ROOT = 0x08367641

def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def one(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source anchor, found {count}")
    return source.replace(old, new, 1)

def prepare_discover(source: str) -> str:
    source = one(source, "import json\n", "import json\nimport os\n",
                 "add per-module GOG entry-point support")
    source = one(
        source,
        "CODE = [(BASE + s.VirtualAddress, BASE + s.VirtualAddress + s.Misc_VirtualSize)",
        "CODE = [(BASE + s.VirtualAddress, BASE + s.VirtualAddress +\n"
        "        (max(s.Misc_VirtualSize, s.SizeOfRawData) if NEW_BASE is None else s.Misc_VirtualSize))",
        "include raw-backed code tail in the DRM-free executable",
    )
    anchor = "    roots = {entry} | {a for a in EXPORTS.values() if in_text(a)}"
    replacement = r'''    roots = {entry} | {a for a in EXPORTS.values() if in_text(a)}
    if NEW_BASE is None:
        root_env = "FNV_EXTRA_ROOTS"
    elif NEW_BASE == 0x08000000:
        root_env = "FNV_EXTRA_D3DX_ROOTS"
    else:
        root_env = None
    if root_env:
        for item in os.environ.get(root_env, "").split(","):
            if not item.strip():
                continue
            reported = int(item.strip(), 0)
            addr = next((candidate for candidate in (reported, BASE + reported)
                         if in_text(candidate)), None)
            if addr is None:
                raise SystemExit("GOG entry 0x%08X is outside %s code sections" %
                                 (reported, root_env))
            roots.add(addr)
            print("GOG entry 0x%08X added to %s" % (addr, root_env), flush=True)'''
    return one(source, anchor, replacement, "register the GOG entry points")

def prepare_lift(source: str) -> str:
    source = one(
        source,
        '    "les", "lds", "arpl", "bound", "into", "sti", "cli", "daa", "das", "aaa", "aas", "aam",',
        '    "lds", "arpl", "bound", "into", "sti", "cli", "daa", "das", "aaa", "aas", "aam",',
        "allow LES only for the supplied DirectX module",
    )
    source = one(
        source,
        "}\n\n\ndef decode_block(a, b):",
        '}\nif MOD != "d3dx9":\n    JUNK.add("les")\n\n\ndef decode_block(a, b):',
        "keep LES blocked in all non-D3DX modules",
    )
    return one(
        source,
        '        if mn == "mov":',
        '        if mn == "les" and MOD == "d3dx9":\n'
        '            # Guest segment bases are flat; preserve the LES offset load.\n'
        '            e(self.set(i, ops[0], "M32(%s)" % self.addr(i, ops[1])))\n'
        '        elif mn == "mov":',
        "lower the GOG DirectX LES instruction",
    )

def find(game: Path, name: str) -> Path:
    for folder in (game, game / "redist", game / "Redist"):
        if folder.is_dir():
            for child in folder.iterdir():
                if child.name.lower() == name.lower():
                    return child
    raise SystemExit(f"Required GOG input not found: {name}")

def check_pe(path: Path) -> None:
    import pefile
    pe = pefile.PE(str(path), fast_load=False)
    if pe.FILE_HEADER.Machine != 0x014C or pe.OPTIONAL_HEADER.Magic != 0x10B:
        raise SystemExit(f"{path.name}: expected x86 PE32.")
    sections = {s.Name.rstrip(b"\0").decode("ascii", "replace") for s in pe.sections}
    if path.name.lower() == "falloutnv.exe" and ".bind" in sections:
        raise SystemExit("FalloutNV.exe still has a SteamStub .bind section; expected the DRM-free GOG executable.")
    if path.name.lower() in ("galaxy.dll", "galaxywrp.dll"):
        guest_base = 0x0D000000 if path.name.lower() == "galaxy.dll" else 0x0E000000
        if int(pe.OPTIONAL_HEADER.SizeOfImage) > 0x01000000:
            raise SystemExit(f"{path.name} exceeds its reserved 16 MiB guest range at {guest_base:#010x}.")
        reloc = pe.OPTIONAL_HEADER.DATA_DIRECTORY[5]
        if int(pe.OPTIONAL_HEADER.ImageBase) != guest_base and not int(reloc.VirtualAddress):
            raise SystemExit(f"{path.name} has no relocation table for loading at {guest_base:#010x}.")
    text = next((s.get_data() for s in pe.sections if s.Name.startswith(b".text")), b"")
    if text:
        counts = [0] * 256
        for value in text:
            counts[value] += 1
        entropy = -sum((n / len(text)) * math.log2(n / len(text)) for n in counts if n)
        if entropy > 7.5:
            raise SystemExit(f"{path.name}: suspiciously high .text entropy ({entropy:.2f}); refusing to lift encrypted code.")

def run(command, cwd: Path, env: dict[str, str]) -> None:
    print(">", " ".join(str(x) for x in command), flush=True)
    subprocess.run([sys.executable, *map(str, command)], cwd=cwd, env=env, check=True)

def validate() -> None:
    required = (
        "GAME", "exe_table.c", "d3dx9_table.c", "bink_table.c",
        "vorbis_table.c", "vorbisf_table.c", "galaxy_table.c", "galaxywrp_table.c",
    )
    missing = [name for name in required if not (PORT / "gen" / name).is_file()]
    if missing:
        raise SystemExit("Native module output missing: " + ", ".join(missing))
    if (PORT / "gen/GAME").read_text(encoding="utf-8").strip() != "falloutnv":
        raise SystemExit("Generated module marker is not falloutnv.")
    for filename, root in (("analysis/functions.json", EXE_ROOT),
                           ("analysis/functions_d3dx.json", D3DX_ROOT)):
        data = json.loads((PORT / filename).read_text(encoding="utf-8"))
        if hex(root) not in data.get("functions", {}):
            raise SystemExit(f"Required GOG entry point {root:#010x} is absent from {filename}.")
    for name in ("functions.json", "functions_d3dx.json", "functions_bink.json",
                 "functions_vorbis.json", "functions_vorbisf.json",
                 "functions_galaxy.json", "functions_galaxywrp.json"):
        data = json.loads((PORT / "analysis" / name).read_text(encoding="utf-8"))
        if not data.get("functions"):
            raise SystemExit(f"Native discovery produced zero functions in {name}.")
    for table in ("exe_table.c", "d3dx9_table.c", "bink_table.c",
                  "vorbis_table.c", "vorbisf_table.c", "galaxy_table.c", "galaxywrp_table.c"):
        if (PORT / "gen" / table).stat().st_size < 100:
            raise SystemExit(f"Generated module table is unexpectedly small: {table}")
    print("Validated non-empty GOG native modules and both known GOG entry points.")

def main() -> None:
    if len(sys.argv) == 2 and sys.argv[1] == "--validate":
        validate()
        return
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python tools/regen_gen_gog.py GAME_DIR | --validate")
    game = Path(sys.argv[1]).resolve()
    exe = find(game, "FalloutNV.exe")
    input_paths = [exe] + [find(game, item[0]) for item in MODULES]
    for path in input_paths:
        check_pe(path)

    original_paths = (TOOLS / "discover.py", TOOLS / "lift.py", TOOLS / "peimg.py")
    original_hashes = {path.name: digest(path) for path in original_paths}
    analysis, generated = PORT / "analysis", PORT / "gen"
    if analysis.exists():
        shutil.rmtree(analysis)
    if generated.exists():
        shutil.rmtree(generated)
    analysis.mkdir(parents=True)
    generated.mkdir(parents=True)

    env = dict(os.environ)
    env["LIFT_GAME"] = "falloutnv"
    env["FNV_EXTRA_ROOTS"] = hex(EXE_ROOT)
    env["FNV_EXTRA_D3DX_ROOTS"] = hex(D3DX_ROOT)

    with tempfile.TemporaryDirectory(prefix="fnv-gog-tools-") as temp:
        temp_tools = Path(temp)
        for path in original_paths:
            shutil.copy2(path, temp_tools / path.name)
        discover, lift = temp_tools / "discover.py", temp_tools / "lift.py"
        discover.write_text(prepare_discover(discover.read_text(encoding="utf-8")),
                            encoding="utf-8", newline="\n")
        lift.write_text(prepare_lift(lift.read_text(encoding="utf-8")),
                        encoding="utf-8", newline="\n")
        subprocess.run([sys.executable, "-m", "py_compile", str(discover), str(lift)],
                       cwd=temp_tools, env=env, check=True)

        run([discover, exe, analysis / "functions.json"], temp_tools, env)
        for filename, _module, base, analysis_name in MODULES:
            run([discover, find(game, filename), analysis / analysis_name, base],
                temp_tools, env)
        run([lift, exe, analysis / "functions.json", generated, "exe"],
            temp_tools, env)
        for filename, module, base, analysis_name in MODULES:
            run([lift, find(game, filename), analysis / analysis_name,
                 generated, module, base], temp_tools, env)

    (generated / "GAME").write_text("falloutnv\n", encoding="utf-8")
    for path in original_paths:
        if digest(path) != original_hashes[path.name]:
            raise SystemExit(f"Upstream tool was unexpectedly modified: {path.name}")
    validate()

if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"Isolated GOG native generation failed: {error}", file=sys.stderr)
        raise
