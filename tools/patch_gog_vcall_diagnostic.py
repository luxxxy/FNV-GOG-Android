#!/usr/bin/env python3
"""Inject a narrowly-scoped diagnostic at the known GOG virtual-call failure."""
from pathlib import Path

path = Path("port/runtime/dispatch.c")
source = path.read_text(encoding="utf-8")
source = source.replace("\r\n", "\n")

marker = "/* GOG_VCALL_DIAGNOSTIC_0055270D */"
if marker in source:
    print("GOG vtable diagnostic already present")
    raise SystemExit(0)

needle = "        uint32_t ret = M32(c->r[4]), esp = c->r[4];"
if source.count(needle) != 1:
    raise SystemExit("Expected exactly one rt_call missing-target site; refusing patch")

diagnostic = r"""
        /* GOG_VCALL_DIAGNOSTIC_0055270D */
        if (ret == 0x0055270Du) {
            uint32_t target = c->r[0]; /* EAX at 0055270B: rejected function pointer */
            uint32_t obj = c->r[1]; /* ECX at 0055270B: this/object pointer */
            uint32_t vt = c->r[2];  /* EDX at 0055270B: vtable pointer */
            uint32_t o0 = 0, o1 = 0, o2 = 0, o3 = 0;
            uint32_t v0 = 0, v1 = 0, v2 = 0, v3 = 0;
            fprintf(stderr, "GOG_VCALL site=0055270B target=%08x ret=%08x EAX(target)=%08x ECX(obj)=%08x EDX(vtbl)=%08x EBP=%08x ESP=%08x\n",
                    t, ret, target, obj, vt, c->r[5], esp);
            if ((obj >= GUEST_IMAGE_BASE && obj <= GUEST_IMAGE_BASE + g_image_size - 16u) ||
                (obj >= GUEST_HEAP_BASE && obj <= GUEST_HEAP_END - 16u) ||
                (obj >= GUEST_VA_BASE && obj <= GUEST_VA_END - 16u)) {
                fprintf(stderr, "GOG_VCALL object[%08x]: %08x %08x %08x %08x\n",
                        obj, M32(obj), M32(obj + 4), M32(obj + 8), M32(obj + 12));
                if (M32(obj) != vt)
                    fprintf(stderr, "GOG_VCALL WARNING: ECX[0]=%08x differs from EDX=%08x\n", M32(obj), vt);
            } else {
                fprintf(stderr, "GOG_VCALL object pointer outside mapped guest ranges\n");
            }
            if ((vt >= GUEST_IMAGE_BASE && vt <= GUEST_IMAGE_BASE + g_image_size - 32u) ||
                (vt >= GUEST_HEAP_BASE && vt <= GUEST_HEAP_END - 32u) ||
                (vt >= GUEST_VA_BASE && vt <= GUEST_VA_END - 32u)) {
                v0 = M32(vt); v1 = M32(vt + 4); v2 = M32(vt + 8); v3 = M32(vt + 12);
                fprintf(stderr, "GOG_VCALL vtable[%08x]:", vt);
                for (unsigned k = 0; k < 8; ++k)
                    fprintf(stderr, " %08x", M32(vt + 4u * k));
                fputc('\n', stderr);
            } else {
                fprintf(stderr, "GOG_VCALL vtable pointer outside mapped guest ranges\n");
            }
            fprintf(stderr, "GOG_VCALL stack args: %08x %08x %08x %08x %08x %08x\n",
                    M32(esp + 4), M32(esp + 8), M32(esp + 12),
                    M32(esp + 16), M32(esp + 20), M32(esp + 24));
            fflush(stderr);
            rt_fatal("no recompiled code at %08x (return address %08x); GOG_VCALL EAX_target=%08x ECX_object=%08x EDX_vtable=%08x object_words=%08x,%08x,%08x,%08x vtable_slots=%08x,%08x,%08x,%08x",
                     t, ret, target, obj, vt, o0, o1, o2, o3, v0, v1, v2, v3);
        }
"""
source = source.replace(needle, needle + "\n" + diagnostic, 1)
path.write_text(source, encoding="utf-8", newline="\n")
print("Installed targeted GOG vtable diagnostic at return address 0055270D")
