/*
 * GOG-only KERNEL32 compatibility shim for the original Galaxy runtime.
 *
 * Galaxy.dll calls GetTickCount64, which the upstream 0.10.3 KERNEL32 shim
 * does not provide. Windows defines this value as monotonic milliseconds
 * since system start. Return the full ULONGLONG in EDX:EAX (x86 stdcall ABI).
 */
#include "rt.h"
#include <stdint.h>
#include <time.h>

static void gog_GetTickCount64(CPU *c) {
    struct timespec ts = {0, 0};
    uint64_t milliseconds = 0;

    if (clock_gettime(CLOCK_MONOTONIC, &ts) == 0) {
        milliseconds = (uint64_t)ts.tv_sec * 1000ull
                     + (uint64_t)ts.tv_nsec / 1000000ull;
    } else {
        LOG("GOG: clock_gettime(CLOCK_MONOTONIC) failed for GetTickCount64");
    }

    c->r[0] = (uint32_t)milliseconds;         /* EAX: low 32 bits */
    c->r[2] = (uint32_t)(milliseconds >> 32); /* EDX: high 32 bits */
    c->r[4] += 4;                             /* stdcall return, zero arguments */
}

static const ShimDef gog_kernel32_shims[] = {
    {"KERNEL32.dll", "GetTickCount64", gog_GetTickCount64},
    {NULL, NULL, NULL}
};

void gog_kernel32_init(void) {
    rt_register_shims(gog_kernel32_shims);
    LOG("GOG: KERNEL32 GetTickCount64 compatibility registered");
}
