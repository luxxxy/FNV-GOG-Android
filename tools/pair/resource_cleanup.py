"""Handle invalid resource references at the GOG E94EE0 cleanup site only."""
from pathlib import Path
import sys

def patch(gen):
    start='void f_E94EE0(CPU *c) {'
    files=[]
    for path in gen.glob('exe_[0-9]*.c'):
        text=path.read_text(encoding='utf-8')
        if start in text: files.append((path,text))
    if len(files)!=1: raise ValueError('Expected one GOG cleanup routine')
    path,text=files[0]
    i=text.index(start)
    j=text.index('\n}',i)
    body=text[i:j]
    def change(anchor,insert):
        nonlocal body
        if body.count(anchor)!=1: raise ValueError(anchor)
        body=body.replace(anchor,insert)
    # First 64 KiB of guest space are PROT_NONE. Do not treat offsets
    # inside that region or wrapping ranges as pointers to live objects.
    change(start,'''#include <stdio.h>
static inline int nv_resource_range(uint32_t address, uint32_t size) {
    return address >= 0x10000u && address <= UINT32_MAX-(size-1u);
}
'''+start+'''
    uint32_t nv_cell=0, nv_invalid=0;
    const char *nv_stage="entry";''')
    anchor='    esi = (uint32_t)(TL32((uint32_t)(eax + ebx*4)));'
    change(anchor,'''    if (!nv_resource_range(eax,4) || ebx > (UINT32_MAX-3u-eax)/4u || (eax&3u)) {
        fprintf(stderr,"NV resource: invalid table %08x index %u\\n",eax,ebx);
        goto L_E94F2A;
    }
    nv_cell=eax+ebx*4u;
'''+anchor)
    change('L_E94EFA:', '''L_E94EFA:
    if (!nv_resource_range(esi,32)) { nv_invalid=esi; goto nv_bad_resource; }''')
    change('L_E94F01:', '''L_E94F01:
    if (!nv_resource_range(eax,4)) {
        nv_stage="object"; nv_invalid=eax; goto nv_bad_resource;
    }''')
    anchor='    edx = (uint32_t)(TL32((uint32_t)(ecx + 0x8u)));'
    change(anchor,'''    if (!nv_resource_range(ecx,12)) {
        nv_stage="vtable"; nv_invalid=ecx; goto nv_bad_resource;
    }
'''+anchor)
    # An untrusted record must never enter Release or the game allocator.
    # Preserve the normal epilogue, and any replacement a worker published.
    body+='''
nv_bad_resource:
    if (TL32(edi+0x28u)==nv_cell-ebx*4u && ebx<TL32(edi+0x20u)) {
        uint32_t expected=esi;
        __atomic_compare_exchange_n((uint32_t *)(MEM+nv_cell), &expected, 0u,
                                    0, __ATOMIC_ACQ_REL, __ATOMIC_RELAXED);
    }
    fprintf(stderr,"NV resource: discarded invalid %s %08x owner %08x index %u\\n",
            nv_stage,nv_invalid,edi,ebx);
    goto L_E94F2A;'''
    path.write_text(text[:i]+body+text[j:],encoding='utf-8',newline='\n')

    # The caller would otherwise store a new record into an invalid table.
    # Return its existing allocation-failed result before allocating anything.
    matches=0
    for path in gen.glob('exe_[0-9]*.c'):
        text=path.read_text(encoding='utf-8')
        marker='void f_E8BFA0(CPU *c) {'
        if marker not in text: continue
        i=text.index(marker)
        j=text.index('\n}',i)
        body=text[i:j]
        anchor='    esi = (uint32_t)(TL32((uint32_t)(edi + 0x8u)));'
        change(anchor,'''    if (ebx<TL32(edi+0x20u)) {
        uint32_t table=TL32(edi+0x28u);
        if (table<0x10000u || table>UINT32_MAX-3u || (table&3u) ||
            ebx>(UINT32_MAX-3u-table)/4u) goto L_E8BFDB;
    }
'''+anchor)
        path.write_text(text[:i]+body+text[j:],encoding='utf-8',newline='\n')
        matches+=1
    if matches!=1: raise ValueError('Expected one GOG replacement routine')

if __name__=='__main__': patch(Path(sys.argv[1]))
