#!/usr/bin/env python3
"""Audit the exact GOG PE import graph and its Android runtime coverage."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
import pefile

ROOT = Path(__file__).resolve().parents[2]
PORT = ROOT / "port"
GOG_SOURCE = ROOT / "tools/gog_compat/runtime/gog_compat.c"
INPUTS = ("FalloutNV.exe", "d3dx9_38.dll", "binkw32.dll",
          "libvorbis.dll", "libvorbisfile.dll", "Galaxy.dll", "GalaxyWrp.dll")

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

def has_import(module, dll: str, symbol: str) -> bool:
    return any(item["dll"].lower() == dll.lower() and item["symbol"] == symbol
               for item in module["imports"])

def source_has(path: Path, pattern: str) -> bool:
    return re.search(pattern, path.read_text(encoding="utf-8"), re.MULTILINE) is not None

def method_table_count(source: str, table_name: str) -> int:
    marker = f"static const ShimFn {table_name}[] = {{"
    start = source.find(marker)
    if start < 0:
        raise ValueError(f"Missing interface method table: {table_name}")
    body_start = start + len(marker)
    end = source.find("};", body_start)
    if end < 0:
        raise ValueError(f"Unterminated interface method table: {table_name}")
    body = source[body_start:end]
    body = re.sub(r"/\*[\s\S]*?\*/|//[^\n]*", "", body)
    return len(re.findall(r"\bgog_[A-Za-z0-9_]+\b", body))

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    game = args.game.resolve()
    gog_source = GOG_SOURCE.read_text(encoding="utf-8")
    expected_method_tables = {
        "k_user_methods": 22,
        "k_apps_methods": 14,
        "k_utils_methods": 24,
        "k_stats_methods": 41,
        "k_storage_methods": 22,
        "k_friends_methods": 44,
    }
    method_table_sizes = {name: method_table_count(gog_source, name)
                          for name in expected_method_tables}
    registered = set(re.findall(r'GOG_IMPORT\(\s*"([^"]+)"\s*,', gog_source))
    registered_data = set(re.findall(r'GOG_DATA\(\s*"([^"]+)"\s*\)', gog_source))
    registry_registered = set(re.findall(
        r'\{"ADVAPI32\.dll",\s*"(RegOpenKeyExA|RegQueryValueExA|RegOpenKeyExW|RegQueryValueExW)"\s*,', gog_source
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
                 ("d3dx9_38.dll", "binkw32.dll", "libvorbis.dll", "libvorbisfile.dll", "Galaxy.dll")}
    galaxy_imports, registry_imports, internal_edges, external = [], [], [], []
    errors = []
    for name, expected_count in expected_method_tables.items():
        actual_count = method_table_sizes[name]
        if actual_count != expected_count:
            errors.append(f"{name} has {actual_count} methods; expected {expected_count}")
    if not source_has(GOG_SOURCE, r"c->r\[2\] = \(uint32_t\)\(value >> 32\)"):
        errors.append("GOG 64-bit x86 return helper does not populate EDX")
    if not source_has(GOG_SOURCE, r'GOG_DATA\("g_pSteamClientGameServer"\)') or not source_has(GOG_SOURCE, r'M32\(slot\)\s*=\s*0;\s*rt_register_data\("GalaxyWrp\.dll",\s*g_gog_data\[i\],\s*slot\);'):
        errors.append("Game-server client data export is not registered with its offline initial state")
    if not source_has(GOG_SOURCE, r"static void gog_utils_call_result\(CPU \*c\)\s*\{[\s\S]*?ARG\(4\)[\s\S]*?RET\(0,\s*5\);"):
        errors.append("ISteamUtils::GetAPICallResult has incorrect x86 stack cleanup")
    if not source_has(GOG_SOURCE, r"static void gog_stats_true2\(CPU \*c\)\s*\{\s*RET\(1,\s*2\);"):
        errors.append("ISteamUserStats two-argument methods have incorrect stack cleanup")
    if not source_has(GOG_SOURCE, r"static void gog_stats_true4\(CPU \*c\)\s*\{\s*RET\(1,\s*4\);"):
        errors.append("ISteamUserStats four-argument method has incorrect stack cleanup")
    if not source_has(GOG_SOURCE, r"gog_stats_most_achieved\(CPU \*c\)\s*\{\s*RET\(0xFFFFFFFFu,\s*4\);"):
        errors.append("ISteamUserStats::GetMostAchievedAchievementInfo has incorrect stack cleanup")
    if not source_has(GOG_SOURCE, r"gog_stats_next_most_achieved\(CPU \*c\)\s*\{\s*RET\(0xFFFFFFFFu,\s*5\);"):
        errors.append("ISteamUserStats::GetNextMostAchievedAchievementInfo has incorrect stack cleanup")
    wrapper_exports, _ = exports_of(module_pes["galaxywrp.dll"])
    if not wrapper_exports:
        errors.append("GalaxyWrp.dll has no named exports to translate")
    if int(module_pes["galaxy.dll"].OPTIONAL_HEADER.SizeOfImage) > 0x01000000:
        errors.append("Galaxy.dll exceeds the reserved 16 MiB guest range at 0x0D000000")
    if int(module_pes["galaxywrp.dll"].OPTIONAL_HEADER.SizeOfImage) > 0x01000000:
        errors.append("GalaxyWrp.dll exceeds the reserved 16 MiB guest range at 0x0E000000")
    galaxy_exports, _ = exports_of(module_pes["galaxy.dll"])
    if not galaxy_exports:
        errors.append("Galaxy.dll has no named exports to translate")
    forwarded = []
    for module_name in ("galaxy.dll", "galaxywrp.dll"):
        pe = module_pes[module_name]
        for symbol in getattr(getattr(pe, "DIRECTORY_ENTRY_EXPORT", None), "symbols", []) or []:
            if getattr(symbol, "forwarder", None):
                name = (symbol.name.decode("ascii", "replace")
                        if symbol.name else f"#{int(symbol.ordinal)}")
                forwarded.append(f"{module_name}!{name}")
    if forwarded:
        errors.append("Forwarded Galaxy exports are not yet resolvable by the runtime loader: " +
                      ", ".join(sorted(forwarded)))
    shim_source = PORT / "runtime/shims.c"
    if not source_has(shim_source, r"gog_compat_init\(\);\s*#endif\s*misc_init\(\);"):
        errors.append("GOG ANSI registry overrides are not registered before generic misc shims")
    for filename, pe in module_pes.items():
        display = next(x for x in INPUTS if x.lower() == filename)
        for item in report_modules[display]["imports"]:
            dll, symbol = item["dll"].lower(), item["symbol"]
            if dll == "galaxywrp.dll":
                galaxy_imports.append({"from": display, **item})
                wrapper_names, wrapper_ordinals = exports_of(module_pes["galaxywrp.dll"])
                exported = (int(symbol[1:]) in wrapper_ordinals if item["ordinal"]
                            else symbol in wrapper_names)
                fallback = (not item["ordinal"] and
                            (symbol in registered or symbol in registered_data))
                if exported:
                    internal_edges.append({"from": display, "to": "GalaxyWrp.dll",
                                           "symbol": symbol, "resolution": "translated"})
                elif fallback:
                    internal_edges.append({"from": display, "to": "GalaxyWrp.dll",
                                           "symbol": symbol, "resolution": "offline fallback"})
                else:
                    errors.append(f"{display}: GalaxyWrp.dll!{symbol} is neither exported by the translated wrapper nor covered by an offline fallback")
                continue
            if dll == "advapi32.dll" and symbol in ("RegOpenKeyExA", "RegQueryValueExA", "RegOpenKeyExW", "RegQueryValueExW"):
                registry_imports.append({"from": display, **item})
                if item["ordinal"] or symbol not in registry_registered:
                    errors.append(f"{display}: ADVAPI32.dll!{symbol} has no GOG install-path handler")
                continue
            provider = providers.get(dll)
            if provider:
                names, ordinals = exports_of(module_pes[provider])
                valid = int(symbol[1:]) in ordinals if item["ordinal"] else symbol in names
                if not valid:
                    errors.append(f"{display}: {dll}!{symbol} is not exported by the supplied {dll}")
                else:
                    internal_edges.append({"from": display, "to": dll, "symbol": symbol})
            else:
                external.append({"from": display, **item})

    # The GOG build must verify the whole audio chain, not merely Galaxy imports.
    exe_report = report_modules["FalloutNV.exe"]
    bink_report = report_modules["binkw32.dll"]
    dsound_source = PORT / "runtime/dsound.c"
    winmm_source = PORT / "runtime/misc.c"
    mmio_source = PORT / "runtime/oblivion_shims.c"

    if not has_import(exe_report, "DSOUND.dll", "#11"):
        errors.append("FalloutNV.exe does not import the expected DirectSoundCreate8 ordinal #11")
    if not has_import(exe_report, "binkw32.dll", "_BinkOpenDirectSound@4"):
        errors.append("FalloutNV.exe does not import BinkOpenDirectSound")
    for symbol in ("RegOpenKeyExA", "RegQueryValueExA"):
        if not has_import(exe_report, "advapi32.dll", symbol):
            errors.append(f"FalloutNV.exe does not import expected GOG registry function {symbol}")
        if symbol not in registry_registered:
            errors.append(f"GOG compatibility layer does not register ANSI {symbol}")
    if not source_has(PORT / "runtime/misc.c", r"SHIM\(RegOpenKeyA\)") or not source_has(PORT / "runtime/misc.c", r"SHIM\(RegSetValueExA\)"):
        errors.append("Runtime is missing generic ANSI registry fallback handlers")
    if not source_has(PORT / "runtime/skyrim_shims.c", r"SHIM\(RegCreateKeyExA\)"):
        errors.append("Runtime is missing RegCreateKeyExA for the GOG executable")
    if not source_has(PORT / "runtime/marvel_shims.c", r"SHIM\(GetUserNameA\)"):
        errors.append("Runtime is missing GetUserNameA for the GOG executable")
    if not has_import(bink_report, "winmm.dll", "waveOutOpen"):
        errors.append("binkw32.dll has no waveOutOpen fallback import")

    bink_waveout = ("waveOutOpen", "waveOutClose", "waveOutWrite",
                    "waveOutPrepareHeader", "waveOutUnprepareHeader",
                    "waveOutReset", "waveOutPause", "waveOutRestart",
                    "waveOutSetVolume", "timeGetTime",
                    "timeBeginPeriod", "timeEndPeriod")
    for symbol in bink_waveout:
        if not has_import(bink_report, "winmm.dll", symbol):
            errors.append(f"binkw32.dll is missing expected WINMM.dll!{symbol} import")
    mmio_functions = ("mmioOpenA", "mmioClose", "mmioRead", "mmioDescend",
                       "mmioAscend", "mmioGetInfo", "mmioAdvance")
    for symbol in mmio_functions:
        if not has_import(exe_report, "winmm.dll", symbol):
            errors.append(f"FalloutNV.exe is missing expected WINMM.dll!{symbol} audio-file import")

    if not source_has(dsound_source, r'\{"DSOUND\.dll",\s*"#11",\s*shim_DirectSoundCreate8\}'):
        errors.append("Runtime does not bind DSOUND.dll ordinal #11 to DirectSoundCreate8")
    if not source_has(dsound_source, r"AUDIO_S16SYS"):
        errors.append("GOG DirectSound backend is not configured for signed-16-bit PCM")
    if not source_has(dsound_source, r"SDL_AUDIO_ALLOW_FREQUENCY_CHANGE"):
        errors.append("GOG DirectSound backend does not allow Android sample-rate negotiation")
    if not source_has(dsound_source, r"g_mix_rate\s*=\s*\(unsigned\)have\.freq"):
        errors.append("GOG DirectSound mixer does not adapt to the opened Android sample rate")
    if not source_has(dsound_source, r"gog-audio: opened Android PCM16 stereo output"):
        errors.append("GOG DirectSound backend lacks a positive device-open diagnostic")
    if not source_has(dsound_source, r"gog-audio: PCM16 device open failed"):
        errors.append("GOG DirectSound backend lacks a device-open failure diagnostic")
    if not source_has(winmm_source, r'SHIM\(waveOutOpen\)\s*\{\s*RET\(6,\s*6\);'):
        errors.append("WINMM waveOutOpen must report no waveOut device so Bink falls back to DirectSound")
    if not source_has(mmio_source, r'\{"WINMM\.dll",\s*"mmioGetInfo",\s*shim_mmioGetInfo\}'):
        errors.append("Runtime is missing the MMIO buffered WAV-reading shim")

    audio_report = {
        "game_directsound_ordinal_11": has_import(exe_report, "DSOUND.dll", "#11"),
        "game_bink_directsound_entry": has_import(exe_report, "binkw32.dll", "_BinkOpenDirectSound@4"),
        "bink_waveout_fallback_import": has_import(bink_report, "winmm.dll", "waveOutOpen"),
        "bink_waveout_imports_checked": list(bink_waveout),
        "game_mmio_wav_imports_checked": list(mmio_functions),
        "android_output": "PCM16 stereo; negotiated sample rate; runtime open diagnostics",
    }
    report = {
        "schema": 2,
        "executable_sha256": report_modules["FalloutNV.exe"]["sha256"],
        "modules": report_modules,
        "galaxywrp_imports": galaxy_imports,
        "gog_registry_imports": registry_imports,
        "recompiled_module_edges": internal_edges,
        "external_runtime_imports": external,
        "audio_compatibility": audio_report,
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
    print(f"  Recompiled DLL dependency edges: {len(internal_edges)}")
    print(f"  External Windows/runtime imports: {len(external)}")
    print("  Audio coverage:")
    print(f"    DSOUND ordinal #11: {audio_report['game_directsound_ordinal_11']}")
    print(f"    Bink DirectSound callback import: {audio_report['game_bink_directsound_entry']}")
    print("    Android output path: " + audio_report["android_output"])
    if errors:
        print("Audit failures:")
        for error in errors:
            print("  " + error)
        return 1
    print(f"Audit report written to {args.report}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
