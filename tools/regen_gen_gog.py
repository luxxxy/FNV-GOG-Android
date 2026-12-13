#!/usr/bin/env python3
"""Generate GOG native modules using the upstream New Vegas generator.

Only two GOG-specific cases are handled:
  * one runtime-reported entry point in the DRM-free FalloutNV.exe;
  * one runtime-reported entry point in d3dx9_38.dll, including its LES opcode.
The Bink/Vorbis DLLs use the upstream discover.py and lift.py algorithms
without code-coverage, gap-fill or output-altering optimizations.
Upstream tools are restored byte-for-byte before this script exits.
"""
from pathlib import Path
import json
import os
import subprocess
import sys

UPSTREAM_COMMIT = "e73d948d0f1c9d468c4a75cfb84883279cbe33da"
ROOT = Path.cwd()
PORT = ROOT / "port"
TOOLS = PORT / "tools"
DISCOVER = TOOLS / "discover.py"
LIFT = TOOLS / "lift.py"

D3DX_ALIAS = r'''
    # GOG's reported D3DX entry may point into an already discovered function.
    # Export an independent callable entry at that instruction boundary.
    if NEW_BASE == 0x08000000:
        for item in os.environ.get("FNV_EXTRA_D3DX_ROOTS", "").split(","):
            if not item.strip():
                continue
            target = int(item.strip(), 0)
            if target in funcs:
                print("forced d3dx entry 0x%08X is already a function start" % target, flush=True)
                continue
            aliased = False
            for parent in sorted(funcs):
                parent_blocks = funcs[parent]
                for block_start in sorted(parent_blocks):
                    insns = list(parent_blocks[block_start]["insns"])
                    if target not in insns:
                        continue
                    clone = {}
                    for block_start2, block in parent_blocks.items():
                        seq = list(block["insns"])
                        if target in seq:
                            cut = seq.index(target)
                            if cut:
                                clone[block_start2] = {"insns": array("I", seq[:cut])}
                            clone[target] = {"insns": array("I", seq[cut:])}
                        else:
                            clone[block_start2] = {"insns": array("I", seq)}
                    funcs[target] = clone
                    print("created callable d3dx entry 0x%08X from containing function 0x%08X" %
                          (target, parent), flush=True)
                    aliased = True
                    break
                if aliased:
                    break
            if not aliased:
                window_lo = max(TEXT_LO, target - 0x20000)
                candidates = {a for a in TAIL_STARTS if window_lo <= a < target}
                p = window_lo
                while p < target:
                    if img[p - BASE] in (0xCC, 0x90, 0xC3):
                        q = p + 1
                        while q < target and img[q - BASE] in (0xCC, 0x90):
                            q += 1
                        if q < target:
                            candidates.add(q)
                        p = q
                    else:
                        p += 1
                patterns = (b"\x55\x8B\xEC", b"\x8B\xFF\x55\x8B\xEC",
                            b"\x53\x56\x57", b"\x56\x8B\xF1",
                            b"\x57\x8B\xF9", b"\x55\x8B\xEC\x83\xEC")
                image_lo = window_lo - BASE
                image_hi = target - BASE
                for pattern in patterns:
                    pos = img.find(pattern, image_lo, image_hi)
                    while pos >= 0:
                        candidates.add(BASE + pos)
                        pos = img.find(pattern, pos + 1, image_hi)
                tried = 0
                for candidate in sorted(candidates, reverse=True):
                    if tried >= 384:
                        break
                    if candidate in funcs or candidate in bad_starts:
                        continue
                    tried += 1
                    parent_blocks, parent_calls = explore_function(candidate)
                    if parent_blocks is None:
                        continue
                    if not any(target in block["insns"] for block in parent_blocks.values()):
                        continue
                    funcs[candidate] = parent_blocks
                    clone = {}
                    for block_start2, block in parent_blocks.items():
                        seq = list(block["insns"])
                        if target in seq:
                            cut = seq.index(target)
                            if cut:
                                clone[block_start2] = {"insns": array("I", seq[:cut])}
                            clone[target] = {"insns": array("I", seq[cut:])}
                        else:
                            clone[block_start2] = {"insns": array("I", seq)}
                    funcs[target] = clone
                    print("recovered d3dx entry 0x%08X from nearby function 0x%08X after %d probes" %
                          (target, candidate, tried), flush=True)
                    aliased = True
                    break
                if not aliased:
                    blocks, calls = explore_function(target)
                    if blocks is not None:
                        funcs[target] = blocks
                        print("recovered standalone d3dx entry 0x%08X" % target, flush=True)
                    else:
                        raw = bytes(img[target - BASE:target - BASE + 16]).hex()
                        print("unresolved d3dx entry 0x%08X; bytes=%s; candidates=%d probes=%d" %
                              (target, raw, len(candidates), tried), flush=True)
'''

def git(*args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(PORT), *args], text=True, encoding="utf-8"
    ).strip()

def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one upstream anchor, found {count}")
    return source.replace(old, new, 1)

def prepare_discover(source: str) -> str:
    source = replace_once(source, "import json\n", "import json\nimport os\n", "add GOG root environment support")
    source = replace_once(
        source,
        "CODE = [(BASE + s.VirtualAddress, BASE + s.VirtualAddress + s.Misc_VirtualSize)",
        "CODE = [(BASE + s.VirtualAddress, BASE + s.VirtualAddress +\n"
        "        (max(s.Misc_VirtualSize, s.SizeOfRawData) if NEW_BASE is None else s.Misc_VirtualSize))",
        "include raw-backed code tail in the GOG executable",
    )
    roots_anchor = "    roots = {entry} | {a for a in EXPORTS.values() if in_text(a)}"
    roots_patch = r'''    roots = {entry} | {a for a in EXPORTS.values() if in_text(a)}
    # Runtime-reported GOG entry points are added only to their owning module.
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
                ranges = ", ".join("0x%08X-0x%08X" % pair for pair in CODE)
                raise SystemExit("GOG root 0x%08X is outside module code (base 0x%08X; %s)" %
                                 (reported, BASE, ranges))
            roots.add(addr)
            print("GOG root 0x%08X registered in %s" % (addr, root_env), flush=True)'''
    source = replace_once(source, roots_anchor, roots_patch, "register only the known GOG entry points")
    source = replace_once(
        source,
        "    # Coverage of .text.",
        D3DX_ALIAS + "\n    # Coverage of .text.",
        "handle the runtime-reported D3DX entry point",
    )
    return source

def prepare_lift(source: str) -> str:
    old_junk = '    "les", "lds", "arpl", "bound", "into", "sti", "cli", "daa", "das", "aaa", "aas", "aam",'
    new_junk = '    "lds", "arpl", "bound", "into", "sti", "cli", "daa", "das", "aaa", "aas", "aam",'
    source = replace_once(source, old_junk, new_junk, "allow LES only in GOG D3DX")
    source = replace_once(
        source,
        "}\n\n\ndef decode_block(a, b):",
        "}\nif MOD != \"d3dx9\":\n    JUNK.add(\"les\")\n\n\ndef decode_block(a, b):",
        "retain upstream LES rejection for non-D3DX modules",
    )
    source = replace_once(
        source,
        '        if mn == "mov":',
        '        if mn == "les" and MOD == "d3dx9":\n'
        '            # Win32 ES is flat here; load the 32-bit offset.\n'
        '            e(self.set(i, ops[0], "M32(%s)" % self.addr(i, ops[1])))\n'
        '        elif mn == "mov":',
        "lower the GOG D3DX LES instruction",
    )
    return source

def validate_outputs() -> None:
    required = (
        "gen/GAME", "gen/exe_table.c", "gen/d3dx9_table.c",
        "gen/bink_table.c", "gen/vorbis_table.c", "gen/vorbisf_table.c",
        "gen/funcs_d3dx9.h",
        "analysis/functions.json", "analysis/functions_d3dx.json",
        "analysis/functions_bink.json", "analysis/functions_vorbis.json",
        "analysis/functions_vorbisf.json",
    )
    missing = [name for name in required if not (PORT / name).is_file()]
    if missing:
        raise SystemExit("Native code generation incomplete; missing: " + ", ".join(missing))
    if (PORT / "gen/GAME").read_text(encoding="utf-8").strip() != "falloutnv":
        raise SystemExit("Native output marker is not falloutnv.")

    counts = {}
    for module, filename, table in (
        ("exe", "analysis/functions.json", "gen/exe_table.c"),
        ("d3dx", "analysis/functions_d3dx.json", "gen/d3dx9_table.c"),
        ("bink", "analysis/functions_bink.json", "gen/bink_table.c"),
        ("vorbis", "analysis/functions_vorbis.json", "gen/vorbis_table.c"),
        ("vorbisf", "analysis/functions_vorbisf.json", "gen/vorbisf_table.c"),
    ):
        data = json.loads((PORT / filename).read_text(encoding="utf-8"))
        count = len(data.get("functions", {}))
        if count == 0 or (PORT / table).stat().st_size < 100:
            raise SystemExit(f"{module} native module output is incomplete.")
        counts[module] = count

    header = (PORT / "gen/funcs_d3dx9.h").read_text(encoding="utf-8")
    rejected = (PORT / "gen/d3dx9_rejected.json").read_text(encoding="utf-8")
    if "f_8367641" not in header or "0x8367641" in rejected.lower():
        raise SystemExit("GOG D3DX entry point 0x08367641 was not lifted.")
    print("Validated discovered functions: " +
          ", ".join(f"{name}={count}" for name, count in counts.items()))
    print("Bink/Vorbis/VorbisFile used the upstream discovery and lifting algorithms.")

def main() -> None:
    if git("rev-parse", "HEAD") != UPSTREAM_COMMIT:
        raise SystemExit("Unexpected upstream Fallout Android revision.")
    if len(sys.argv) == 2 and sys.argv[1] == "--validate":
        validate_outputs()
        return
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python tools/regen_gen_gog.py GAME_DIR | --validate")

    game = Path(sys.argv[1]).resolve()
    for name in ("FalloutNV.exe", "d3dx9_38.dll", "binkw32.dll", "libvorbis.dll", "libvorbisfile.dll"):
        options = (game / name, game / "redist" / name, game / "Redist" / name)
        if not any(path.is_file() for path in options):
            raise SystemExit(f"Missing GOG native-generation input: {name}")

    discover_original = DISCOVER.read_bytes()
    lift_original = LIFT.read_bytes()
    try:
        DISCOVER.write_text(
            prepare_discover(discover_original.decode("utf-8").replace("\r\n", "\n")),
            encoding="utf-8", newline="\n",
        )
        LIFT.write_text(
            prepare_lift(lift_original.decode("utf-8").replace("\r\n", "\n")),
            encoding="utf-8", newline="\n",
        )
        subprocess.run(
            [sys.executable, "-m", "py_compile", str(DISCOVER), str(LIFT)],
            cwd=TOOLS, check=True,
        )
        env = dict(os.environ)
        env["FNV_EXTRA_ROOTS"] = "0x00FDE590"
        env["FNV_EXTRA_D3DX_ROOTS"] = "0x08367641"
        env.pop("FNV_SKIP_DLL_GAP_FILL", None)
        print("Starting the upstream Fallout New Vegas generator with only two GOG-specific entry-point adaptations.", flush=True)
        subprocess.run(
            [sys.executable, str(TOOLS / "regen_gen_falloutnv.py"), str(game)],
            cwd=ROOT, env=env, check=True,
        )
    finally:
        DISCOVER.write_bytes(discover_original)
        LIFT.write_bytes(lift_original)

    if git("hash-object", "tools/discover.py") != git("rev-parse", "HEAD:tools/discover.py"):
        raise SystemExit("Upstream discover.py was not restored byte-for-byte.")
    if git("hash-object", "tools/lift.py") != git("rev-parse", "HEAD:tools/lift.py"):
        raise SystemExit("Upstream lift.py was not restored byte-for-byte.")
    validate_outputs()

if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"GOG native generation failed: {error}", file=sys.stderr)
        raise
