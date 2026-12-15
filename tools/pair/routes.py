def route_files(gen):
    # Only route precompiled destinations at known GOG sites.
    entry='void f_8D4E80(CPU *c) {'
    edits={entry:entry+'''
    if(M8(0x8D4E80u)==0xE9 && M32(0x8D4E81u)==0xE04CEF0u-0x8D4E85u) {
        rt_call(c,0xE04CEF0u);
        return;
    }'''}
    for site,orig,target in ((0x8956be,0x493800,0xf03f120),(0x4913c4,0x4938c0,0xe07cc80),(0xa41147,0xa37260,0xf005ca0),(0xa41160,0xa40c10,0xf005cc0)):
        prefix=f'M32(esp) = 0x{site+5:X}u; SPILL(); '
        call=f'f_{orig:X}(c);'
        check=f'M8(0x{site:X}u)==0xE8 && M32(0x{site+1:X}u)==0x{target-site-5:X}u'
        edits[prefix+call]=prefix+f'if ({check}) rt_call(c,0x{target:X}u); else '+call
    from tweaks import tweak_edits
    extra, variants=tweak_edits()
    edits.update(extra)
    counts=dict.fromkeys(edits,0)
    for path in gen.glob('exe_[0-9]*.c'):
        s=path.read_text(encoding='utf-8')
        changed=False
        for anchor,replacement in edits.items():
            n=s.count(anchor)
            if n:
                counts[anchor]+=n
                s=s.replace(anchor,replacement)
                changed=True
        if changed: path.write_text(s,encoding='utf-8',newline='\n')
    for a,b in variants:
        if counts.pop(a)+counts.pop(b)!=1: raise ValueError(a)
    if any(n!=1 for n in counts.values()): raise ValueError(counts)
