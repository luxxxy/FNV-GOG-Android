#!/usr/bin/env python3
"""Make guest CRITICAL_SECTION initialization idempotent and deletion atomic."""
from pathlib import Path

P = Path("port/runtime/kernel32.c")

def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one anchor, found {count}")
    return source.replace(old, new, 1)

def main():
    s = P.read_text(encoding="utf-8").replace("\r\n", "\n")
    marker = "FNV_GOG_CS_REINIT_V3"
    if marker in s:
        print("Critical-section lifecycle guard already installed.")
        return

    # Keep one host recursive mutex attached to a live guest CRITICAL_SECTION.
    # Repeated Windows init calls must not memset the guest fields and orphan
    # a mutex that another thread may own or be waiting on.
    # A guest lock ID can be observed by a racing waiter after deletion. Never
    # recycle IDs: otherwise that waiter can acquire a different lock that reused
    # the same slot. 65,536 slots is ample for one game process.
    s = replace_once(
        s,
        """static uint32_t g_cs_free[MAX_CS];  /* ids released by DeleteCriticalSection */
static int g_ncs_free;
""",
        """/* Guest critical-section IDs are monotonic and are never recycled. */
""",
        "remove recyclable critical-section ID pool",
    )
    s = replace_once(
        s,
        """            if (g_ncs_free) id = g_cs_free[--g_ncs_free];
            else {
""",
        """            /* Never recycle an ID that a racing waiter may still hold. */
            {
""",
        "disable critical-section ID reuse",
    )

    anchor = """    return g_cs[id - 1];
}"""
    helper = """    return g_cs[id - 1];
}

/* FNV_GOG_CS_REINIT_V3: preserve host-mutex identity for active guest locks. */
static void cs_init(CPU *c, uint32_t cs) {
    uint32_t id;
    int already_initialized = 0;
    int log_tile_reinit = 0;
    static int logged_tile_lock_reinit;

    pthread_mutex_lock(&g_tlock);
    id = M32(cs + 0x10);
    if (id && id <= (uint32_t)g_ncs && M32(cs + 0x14) == 0xC5C5C5C5u) {
        already_initialized = 1;
        if (cs == 0x011F3330u && !logged_tile_lock_reinit) {
            logged_tile_lock_reinit = 1;
            log_tile_reinit = 1;
        }
    } else {
        memset(MEM + cs, 0, 24);
    }
    pthread_mutex_unlock(&g_tlock);

    if (!already_initialized) cs_get(c, cs);
    if (log_tile_reinit)
        LOG("FNV_GOG_CS_REINIT_V3: preserving active Tile critical section id=%u", id);
}"""
    s = replace_once(s, anchor, helper, "insert cs_init helper")

    s = replace_once(
        s,
        """SHIM(InitializeCriticalSection) {
    memset(MEM + ARG(0), 0, 24);
    cs_get(c, ARG(0));
    RET(0, 1);
}""",
        """SHIM(InitializeCriticalSection) {
    cs_init(c, ARG(0));
    RET(0, 1);
}""",
        "patch InitializeCriticalSection",
    )

    s = replace_once(
        s,
        """SHIM(DeleteCriticalSection) {
    uint32_t cs = ARG(0), id = M32(cs + 0x10);
    pthread_mutex_lock(&g_tlock);
    if (id && id <= (uint32_t)g_ncs && M32(cs + 0x14) == 0xC5C5C5C5u) {
        M32(cs + 0x10) = 0;
        M32(cs + 0x14) = 0;
        g_cs_free[g_ncs_free++] = id;  /* the mutex is unlocked; reuse it as is */
    }
    pthread_mutex_unlock(&g_tlock);
    RET(0, 1);
}""",
        """SHIM(DeleteCriticalSection) {
    uint32_t cs = ARG(0), id;
    pthread_mutex_lock(&g_tlock);
    id = M32(cs + 0x10);
    if (id && id <= (uint32_t)g_ncs && M32(cs + 0x14) == 0xC5C5C5C5u) {
        M32(cs + 0x10) = 0;
        M32(cs + 0x14) = 0;
        /* Keep the host mutex allocated; a racing waiter may already hold its pointer. */
    }
    pthread_mutex_unlock(&g_tlock);
    RET(0, 1);
}""",
        "make DeleteCriticalSection read and update identity under the registry lock",
    )

    s = replace_once(
        s,
        """SHIM(InitializeCriticalSectionAndSpinCount) {
    memset(MEM + ARG(0), 0, 24);
    cs_get(c, ARG(0));
    RET(1, 2);
}""",
        """SHIM(InitializeCriticalSectionAndSpinCount) {
    cs_init(c, ARG(0));
    RET(1, 2);
}""",
        "patch InitializeCriticalSectionAndSpinCount",
    )

    s = replace_once(
        s,
        'SHIM(InitializeCriticalSectionEx) { memset(MEM + ARG(0), 0, 24); cs_get(c, ARG(0)); RET(1, 3); }',
        'SHIM(InitializeCriticalSectionEx) { cs_init(c, ARG(0)); RET(1, 3); }',
        "patch InitializeCriticalSectionEx",
    )

    P.write_text(s, encoding="utf-8", newline="\n")
    print("Installed idempotent guest critical-section lifecycle handling.")

if __name__ == "__main__":
    main()
