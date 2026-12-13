#!/usr/bin/env python3
"""Audit the exact GOG PE import graph before native generation."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from pathlib import Path
import pefile

ROOT = Path(__file__).resolve().parents[2]
GOG_SOURCE = ROOT / "tools/gog_compat/runtime/gog_compat.c"
INPUTS = ("FalloutNV.exe", "d3dx9_38.dll", "binkw32.dll",
          "libvorbis.dll", "libvorbisfile.dll")

def symbol_name(item) -> str:
    return f"#{int(item.ordinal)}" if item.name is None else item.name.decode("ascii", "strict")

def imports_of(pe):
    result = []
    for attr in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT"):
        for desc in getattr(pe, attr, []) or []:
            dll = (desc.dll or b"").decode("ascii", "strict")
            for item in desc.imports:
                result.append({"dll": dll, "symbol": symbol_name(item),
                               "ordinal": item.name is None,
                               "delay": attr == "DIRECTORY_ENTRY_DELAY_IMPORT"})
    return result

def exports_of(pe):
    names, ordinals = set(), set()
    for item in getattr(getattr(pe, "DIRECTORY_ENTRY_EXPORT", None), "symbols", []) or []:
        ordinals.add(int(item.ordinal))
        if item.name:
            names.add(item.name.decode("ascii", "strict"))
    return names, ordinals

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    game = args.game.resolve()
    source = GOG_SOURCE.read_text(encoding="utf-8")
    registered = set(re.findall(r'GOG_IMPORT\(\s*"([^"]+)"\s*,', source))
    registered_data = set(re.findall(r'GOG_DATA\(\s*"([^"]+)"\s*\)', source))
    registry_registered = set(re.findall(
        r'\{"ADVAPI32\.dll",\s*"(RegOpenKeyExW|RegQueryValueExW)"\s*,', source
    ))
    module_pes, report_modules = {}, {}
    for filename in INPUTS:
        path = game / filename
        if not path.is_file():
            raise SystemExit(f"Missing audit input: {path}")
        data = path.read_bytes()
        pe = pefile.PE(data=data, fast_load=False)
        machine = int(pe.FILE_HEADER.Machine)
        if machine != 0x014C or int(pe.OPTIONAL_HEADER.Magic) != 0x10B:
            raise SystemExit(f"{filename}: expected x86 PE32 (machine 0x014c, magic 0x10b)")
        key = filename.lower()
        module_pes[key] = pe
        report_modules[filename] = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "image_base": f"0x{int(pe.OPTIONAL_HEADER.ImageBase):08x}",
            "entry_rva": f"0x{int(pe.OPTIONAL_HEADER.AddressOfEntryPoint):08x}",
            "imports": imports_of(pe),
            "exports": sorted(exports_of(pe)[0]),
        }

    providers = {name.lower(): name.lower() for name in
                 ("d3dx9_38.dll", "binkw32.dll", "libvorbis.dll", "libvorbisfile.dll")}
    galaxy_imports, registry_imports, internal_edges, external = [], [], [], []
    errors = []
    for filename, pe in module_pes.items():
        display = next(x for x in INPUTS if x.lower() == filename)
        for item in report_modules[display]["imports"]:
            dll, symbol = item["dll"].lower(), item["symbol"]
            if dll == "galaxywrp.dll":
                galaxy_imports.append({"from": display, **item})
                known = registered_data if symbol in registered_data else registered
                if item["ordinal"] or symbol not in known:
                    errors.append(f"{display}: GalaxyWrp.dll!{symbol} has no dedicated handler")
                continue
            if dll == "advapi32.dll" and symbol in ("RegOpenKeyExW", "RegQueryValueExW"):
                registry_imports.append({"from": display, **item})
                if item["ordinal"] or symbol not in registry_registered:
                    errors.append(f"{display}: ADVAPI32.dll!{symbol} has no GOG install-path handler")
                continue
            provider = providers.get(dll)
            if provider:
                names, ordinals = exports_of(module_pes[provider])
                if item["ordinal"]:
                    valid = int(symbol[1:]) in ordinals
                else:
                    valid = symbol in names
                if not valid:
                    errors.append(f"{display}: {dll}!{symbol} is not exported by the supplied {dll}")
                else:
                    internal_edges.append({"from": display, "to": dll, "symbol": symbol})
            else:
                external.append({"from": display, **item})

    report = {
        "schema": 1,
        "executable_sha256": report_modules["FalloutNV.exe"]["sha256"],
        "modules": report_modules,
        "galaxywrp_imports": galaxy_imports,
        "gog_registry_imports": registry_imports,
        "recompiled_module_edges": internal_edges,
        "external_runtime_imports": external,
        "errors": errors,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("GOG PE import/export audit")
    for filename, module in report_modules.items():
        print(f"  {filename}: {len(module['imports'])} imports; SHA256 {module['sha256']}")
    print(f"  GalaxyWrp static imports: {len(galaxy_imports)}")
    for item in galaxy_imports:
        print(f"    {item['from']}: {item['symbol']}")
    print(f"  GOG install-path registry imports: {len(registry_imports)}")
    for item in registry_imports:
        print(f"    {item['from']}: {item['symbol']}")
    print(f"  Recompiled DLL dependency edges: {len(internal_edges)}")
    print(f"  External Windows/runtime imports: {len(external)}")
    if errors:
        print("Audit failures:")
        for error in errors:
            print("  " + error)
        return 1
    print(f"Audit report written to {args.report}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
