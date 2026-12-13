#!/usr/bin/env python3
"""Preserve an already-live guest CRITICAL_SECTION on repeated initialization."""
from pathlib import Path

P = Path("port/runtime/kernel32.c")

OLD = """SHIM(InitializeCriticalSection) {
    memset(MEM + ARG(0), 0, 24);
    cs_get(c, ARG(0));
    RET(0, 1);
}"""

NEW = """SHIM(InitializeCriticalSection) {
    uint32_t cs = ARG(0), id;
    int already_initialized = 0;
    static int logged_tile_lock_reinit = 0;

    /* Some game paths can reach the same global lock initializer more than
       once. Never detach a host mutex that may still have owners or waiters. */
    pthread_mutex_lock(&g_tlock);
    id = M32(cs + 0x10);
    if (id && id <= (uint32_t)g_ncs && M32(cs + 0x14) == 0xC5C5C5C5u) {
        already_initialized = 1;
        if (cs == 0x011F3330u && !logged_tile_lock_reinit) {
            logged_tile_lock_reinit = 1;
            LOG("FNV_GOG_CS_REINIT_V1: preserving active Tile critical section id=%u", id);
        }
    } else {
        memset(MEM + cs, 0, 24);
    }
    pthread_mutex_unlock(&g_tlock);

    if (!already_initialized) cs_get(c, cs);
    RET(0, 1);
}"""

def main():
    source = P.read_text(encoding="utf-8").replace("\r\n", "\n")
    if "FNV_GOG_CS_REINIT_V1" in source:
        print("Critical-section reinitialization guard already installed.")
        return
    count = source.count(OLD)
    if count != 1:
        raise SystemExit(f"InitializeCriticalSection anchor expected once; found {count}")
    P.write_text(source.replace(OLD, NEW, 1), encoding="utf-8", newline="\n")
    print("Installed idempotent CRITICAL_SECTION initialization guard.")

if __name__ == "__main__":
    main()
