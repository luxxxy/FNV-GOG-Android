#!/usr/bin/env python3
"""Validate the original GOG PE dependency graph before native recompilation."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
import sys

import pefile

ROOT = Path(__file__).resolve().parents[1]
PORT = ROOT / "port"
GAME_DIR = ROOT / "game"
MODULES = (
    ("FalloutNV.exe", None, "exe"),
    ("d3dx9_38.dll", 0x08000000, "d3dx9"),
    ("binkw32.dll", 0x0A000000, "bink"),
    ("libvorbis.dll", 0x0B000000, "vorbis"),
    ("libvorbisfile.dll", 0x0C000000, "vorbisf"),
    ("Galaxy.dll", 0x0E000000, "galaxy"),
    ("GalaxyWrp.dll", 0x0F000000, "galaxywrp"),
)
LOG_RESERVED = ((0x0D000000, 0x0D800000),)
GUEST_STACK_BASE = 0x10000000
MAX_IMAGE_SPAN = 0x01000000


def symbol_name(item) -> str:
    if item.name is None:
        return f"#{int(item.ordinal)}"
    return item.name.decode("ascii", "strict")


def imports_of(pe):
    imports = []
    for attr in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT"):
        for desc in getattr(pe, attr, []) or []:
            dll = (desc.dll or b"").decode("ascii", "strict").lower()
            for item in desc.imports:
                imports.append({
                    "dll": dll,
                    "symbol": symbol_name(item),
                    "ordinal": item.name is None,
                    "delay": attr == "DIRECTORY_ENTRY_DELAY_IMPORT",
                })
    return imports


def exports_of(pe):
    names, ordinals, forwarders = set(), set(), []
    directory = getattr(pe, "DIRECTORY_ENTRY_EXPORT", None)
    for item in getattr(directory, "symbols", []) or []:
        ordinals.add(int(item.ordinal))
        if item.name:
            names.add(item.name.decode("ascii", "strict"))
        if getattr(item, "forwarder", None):
            label = (item.name.decode("ascii", "replace")
                     if item.name else f"#{int(item.ordinal)}")
            forwarders.append(label)
    return names, ordinals, forwarders


def dll_key(name: str) -> str:
    name = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name[:-4] if name.endswith(".dll") else name


def runtime_shim_keys() -> set[tuple[str, str]]:
    sources = []
    runtime = PORT / "runtime"
    for path in (*runtime.glob("*.c"), *runtime.glob("*.cpp")):
        sources.append(path.read_text(encoding="utf-8", errors="ignore"))
    for path in (
        ROOT / "tools/gog_compat/runtime/gog_registry.c",
        ROOT / "tools/gog_compat/runtime/gog_kernel32.c",
    ):
        sources.append(path.read_text(encoding="utf-8", errors="ignore"))
    source = "\n".join(sources)
    result: set[tuple[str, str]] = set()
    direct_pattern = r'\{\s*"([^"]+)"\s*,\s*"([^"]+)"\s*,'
    macro_pattern = r'S\(\s*"([^"]+)"\s*,\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)'
    for dll, symbol in re.findall(direct_pattern, source):
        result.add((dll_key(dll), symbol.lower()))
    for dll, symbol in re.findall(macro_pattern, source):
        result.add((dll_key(dll), symbol.lower()))
    return result


def find_input(name: str) -> Path:
    for folder in (GAME_DIR, GAME_DIR / "redist", GAME_DIR / "Redist"):
        for candidate in folder.glob("*"):
            if candidate.name.lower() == name.lower() and candidate.is_file():
                return candidate
    raise SystemExit(f"Required GOG input is missing: {name}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, default=ROOT / "gog-pe-audit.json")
    args = parser.parse_args()

    loaded = {}
    modules = {}
    errors = []
    address_ranges = []

    for filename, requested_base, label in MODULES:
        path = find_input(filename)
        pe = pefile.PE(str(path), fast_load=False)
        if int(pe.FILE_HEADER.Machine) != 0x014C or int(pe.OPTIONAL_HEADER.Magic) != 0x10B:
            errors.append(f"{filename}: expected x86 PE32")
        preferred_base = int(pe.OPTIONAL_HEADER.ImageBase)
        base = preferred_base if requested_base is None else requested_base
        size = int(pe.OPTIONAL_HEADER.SizeOfImage)
        if not size:
            errors.append(f"{filename}: SizeOfImage is zero")
        if requested_base is not None:
            if size > MAX_IMAGE_SPAN:
                errors.append(f"{filename}: image exceeds 16 MiB assigned range")
            lo, hi = base, base + size
            for reserved_lo, reserved_hi in LOG_RESERVED:
                if lo < reserved_hi and reserved_lo < hi:
                    errors.append(
                        f"{filename}: range 0x{lo:08x}-0x{hi:08x} overlaps "
                        f"runtime allocation 0x{reserved_lo:08x}-0x{reserved_hi:08x}"
                    )
            if hi > GUEST_STACK_BASE:
                errors.append(f"{filename}: image reaches guest thread stack range")
            for other_lo, other_hi, other_name in address_ranges:
                if lo < other_hi and other_lo < hi:
                    errors.append(f"{filename}: overlaps {other_name}")
            address_ranges.append((lo, hi, filename))

        names, ordinals, forwarders = exports_of(pe)
        if forwarders:
            errors.append(
                f"{filename}: forwarded exports cannot be resolved by this runtime: "
                + ", ".join(sorted(forwarders))
            )
        imports = imports_of(pe)
        loaded[filename.lower()] = {
            "pe": pe,
            "names": names,
            "ordinals": ordinals,
            "label": label,
        }
        modules[filename] = {
            "path": str(path.relative_to(ROOT)),
            "image_base": f"0x{preferred_base:08x}",
            "guest_base": f"0x{base:08x}",
            "image_size": f"0x{size:08x}",
            "entry_rva": f"0x{int(pe.OPTIONAL_HEADER.AddressOfEntryPoint):08x}",
            "imports": imports,
            "export_count": len(names),
            "ordinal_count": len(ordinals),
            "sha256": __import__("hashlib").sha256(path.read_bytes()).hexdigest(),
        }

    # The executable must call the actual GOG wrapper, and that wrapper must
    # resolve against the original Galaxy DLL. No Steam aliases are accepted.
    exe_imports = modules["FalloutNV.exe"]["imports"]
    wrapper_imports = [
        item for item in exe_imports if item["dll"] == "galaxywrp.dll"
    ]
    if not wrapper_imports:
        errors.append("FalloutNV.exe has no static GalaxyWrp.dll imports")

    wrapper = loaded["galaxywrp.dll"]
    galaxy = loaded["galaxy.dll"]
    wrapper_internal = []
    for item in modules["FalloutNV.exe"]["imports"]:
        if item["dll"] != "galaxywrp.dll":
            continue
        valid = (int(item["symbol"][1:]) in wrapper["ordinals"]
                 if item["ordinal"] else item["symbol"] in wrapper["names"])
        if not valid:
            errors.append(f"FalloutNV.exe imports missing GalaxyWrp export {item['symbol']}")
        else:
            wrapper_internal.append(item["symbol"])

    galaxy_internal = []
    for item in modules["GalaxyWrp.dll"]["imports"]:
        if item["dll"] != "galaxy.dll":
            continue
        valid = (int(item["symbol"][1:]) in galaxy["ordinals"]
                 if item["ordinal"] else item["symbol"] in galaxy["names"])
        if not valid:
            errors.append(f"GalaxyWrp.dll imports missing Galaxy export {item['symbol']}")
        else:
            galaxy_internal.append(item["symbol"])

    native_dlls = {filename.lower() for filename, _, _ in MODULES}
    registered_shims = runtime_shim_keys()
    if ("kernel32", "gettickcount64") not in registered_shims:
        errors.append("GOG runtime is missing its KERNEL32!GetTickCount64 compatibility shim")
    unmapped_external = []
    for filename, module in modules.items():
        for item in module["imports"]:
            if item["dll"] in native_dlls:
                continue
            key = (dll_key(item["dll"]), item["symbol"].lower())
            if key not in registered_shims:
                unmapped_external.append({
                    "module": filename,
                    "dll": item["dll"],
                    "symbol": item["symbol"],
                    "delay": item["delay"],
                })

    # load_pe resolves imports as each image is loaded. Every provider must
    # therefore appear before the importing module in the startup order.
    order = [filename.lower() for filename, _, _ in MODULES[1:]]
    positions = {name: index for index, name in enumerate(order)}
    for consumer, module in loaded.items():
        if consumer not in positions:
            continue  # FalloutNV.exe is loaded after every DLL.
        display = next(filename for filename, _, _ in MODULES
                       if filename.lower() == consumer)
        for item in modules[display]["imports"]:
            provider = item["dll"]
            if provider in positions and positions[provider] >= positions[consumer]:
                errors.append(
                    f"{consumer} imports {provider}, but {provider} loads after its consumer"
                )

    report = {
        "schema": 1,
        "load_order": [filename for filename, _, _ in MODULES[1:]],
        "modules": modules,
        "falloutnv_galaxywrp_imports": wrapper_internal,
        "galaxywrp_galaxy_imports": galaxy_internal,
        "unmapped_external_imports": unmapped_external,
        "errors": errors,
    }
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("GOG PE dependency audit")
    for filename, module in modules.items():
        print(
            f"  {filename}: image {module['image_size']}, "
            f"{len(module['imports'])} imports, "
            f"{module['export_count']} named exports, "
            f"guest base {module['guest_base']}"
        )
    print(f"  FalloutNV -> GalaxyWrp: {len(wrapper_internal)} imports resolved")
    print(f"  GalaxyWrp -> Galaxy: {len(galaxy_internal)} imports resolved")
    print(f"  external imports without a matching runtime shim registration: {len(unmapped_external)}")
    for item in unmapped_external:
        print(f"    {item['module']}: {item['dll']}!{item['symbol']}")
    if errors:
        print("Audit failures:")
        for error in errors:
            print("  " + error)
        return 1
    print(f"Audit report: {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
