#!/usr/bin/env python3
"""Add only GOG GalaxyWrp-to-offline-Steam import aliases.

The workflow restores marvel_shims.c to the exact upstream blob after the APK
has been compiled. No launcher or audio source is modified.
"""
from pathlib import Path
import subprocess
import sys

UPSTREAM_COMMIT = "e73d948d0f1c9d468c4a75cfb84883279cbe33da"
PORT = Path("port")
REL = "runtime/marvel_shims.c"

ALIASES = (
    'SHIM(SteamApi_RestartAppIfNecessary) { RETC(0); }',
    'SHIM(SteamApi_Init) { LOG("SteamApi_Init: offline stub"); RETC(1); }',
    'SHIM(SteamApi_Shutdown) { RETC(0); }',
    'SHIM(SteamApi_RunCallbacks) { RETC(0); }',
    'SHIM(SteamApi_RegisterCallback) { RETC(0); }',
    'SHIM(SteamApi_UnregisterCallback) { RETC(0); }',
    'SHIM(SteamApi_IsSteamRunning) { RETC(1); }',
)
ENTRIES = (
    'S("GalaxyWrp.dll", SteamAPI_RestartAppIfNecessary)',
    'S("GalaxyWrp.dll", SteamAPI_Init)',
    'S("GalaxyWrp.dll", SteamAPI_Shutdown)',
    'S("GalaxyWrp.dll", SteamAPI_RunCallbacks)',
    'S("GalaxyWrp.dll", SteamAPI_RegisterCallback)',
    'S("GalaxyWrp.dll", SteamAPI_UnregisterCallback)',
    'S("GalaxyWrp.dll", SteamUser)',
    'S("GalaxyWrp.dll", SteamApps)',
    'S("GalaxyWrp.dll", SteamUtils)',
    'S("GalaxyWrp.dll", SteamUserStats)',
    'S("GalaxyWrp.dll", SteamRemoteStorage)',
    'S("GalaxyWrp.dll", SteamFriends)',
    'S("GalaxyWrp.dll", SteamAPI_IsSteamRunning)',
    'S("GalaxyWrp.dll", SteamApi_RestartAppIfNecessary)',
    'S("GalaxyWrp.dll", SteamApi_Init)',
    'S("GalaxyWrp.dll", SteamApi_Shutdown)',
    'S("GalaxyWrp.dll", SteamApi_RunCallbacks)',
    'S("GalaxyWrp.dll", SteamApi_RegisterCallback)',
    'S("GalaxyWrp.dll", SteamApi_UnregisterCallback)',
    'S("GalaxyWrp.dll", SteamApi_IsSteamRunning)',
)

def git(*args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(PORT), *args], text=True, encoding="utf-8"
    ).strip()

def main() -> None:
    if git("rev-parse", "HEAD") != UPSTREAM_COMMIT:
        raise SystemExit("Unexpected upstream submodule revision.")
    path = PORT / REL
    source = path.read_text(encoding="utf-8")
    baseline = git("rev-parse", f"HEAD:{REL}")
    if git("hash-object", REL) != baseline:
        raise SystemExit("marvel_shims.c is not at the pristine upstream version.")

    function_anchor = 'SHIM(SteamAPI_IsSteamRunning) { RETC(1); }'
    if source.count(function_anchor) != 1:
        raise SystemExit("Could not uniquely locate the upstream Steam offline shim.")
    new_functions = [
        line for line in ALIASES
        if line.split("(", 1)[1].split(")", 1)[0] not in source
    ]
    if new_functions:
        source = source.replace(
            function_anchor, function_anchor + "\n" + "\n".join(new_functions), 1
        )

    entry_anchor = '    S("steam_api.dll", SteamAPI_RestartAppIfNecessary)'
    if source.count(entry_anchor) != 1:
        raise SystemExit("Could not uniquely locate the upstream Steam import table.")
    missing_entries = [line for line in ENTRIES if line not in source]
    if missing_entries:
        source = source.replace(
            entry_anchor,
            entry_anchor + "\n    " + "\n    ".join(missing_entries),
            1,
        )
    path.write_text(source, encoding="utf-8", newline="\n")

    for line in ALIASES:
        if line not in source:
            raise SystemExit(f"Missing GOG alias definition: {line}")
    for line in ENTRIES:
        if line not in source:
            raise SystemExit(f"Missing GalaxyWrp import registration: {line}")
    print(f"Added {len(ENTRIES)} GalaxyWrp import aliases to the temporary runtime build.")
    print("No launcher or audio source is touched.")

if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"GOG shim preparation failed: {error}", file=sys.stderr)
        raise
