"""Recognize only Stewie 10.00 edits observed on GOG 1.4.0.525.
Unknown bytes keep the regular compiled behavior. No INI is changed here.
"""
def tweak_edits():
    edits = {}
    variants=[]
    for site, dest, enabled in ((0x76719D, '0x76719Cu', 500),
                                (0x7D5B2C, '0x7D5B2Bu', 0)):
        # Match either direct or dispatched calls to the game clock.
        choices=[]
        for call in ('f_457FE0(c)', 'rt_call(c, 0x457FE0u)'):
            anchor = (f'M32(esp) = {dest}; SPILL(); {call}; RELOAD();\n'
                      '    eax = (uint32_t)(add32(eax, (uint32_t)0xBB8u, &f));')
            value = f'(M32(0x{site:X}u)=={enabled}u ? {enabled}u : 3000u)'
            edits[anchor] = anchor.replace('0xBB8u',value)
            choices.append(anchor)
        variants.append(choices)
    for addr, branch in ((0x762534,'if (f.cf) goto L_762549;'),
                         (0x7CECBA,'if ((f.cf || f.zf)) goto L_7CEFB3;')):
        anchor = '(void)sub32(eax, (uint32_t)0x1F4u, &f);\n    '+branch
        edits[anchor] = anchor.replace('0x1F4u',f'(M32(0x{addr:X}u)==256u ? 256u : 500u)')
    for anchor, condition in (
        ('if ((f.cf || f.zf)) goto L_7CF65F;\n    goto L_7CF63D;', 'M16(0x7CF63Bu)!=0x9066u && '),
        ('if (!f.zf) goto L_7627AF;\n    goto L_7627A5;', 'M16(0x7627A3u)==0x0AEBu || '),
        ('if (f.zf) goto L_93C4F1;\n    goto L_93C45C;', '(M8(0x93C456u)==0xE9 && M32(0x93C457u)==0x96u) || ')):
        edits[anchor] = anchor.replace('if (','if ('+condition)
    edits['L_7D586E:'] = 'L_7D586E:\n    if (M16(0x7D586Eu)==0x18EBu) goto L_7D5888;'
    edits['L_7D044F:'] = """L_7D044F:
    if (M8(0x7D044Fu)==0xE8 && M32(0x7D0450u)==0x2D3Cu &&
        M8(0x7D0454u)==0xE9 && M32(0x7D0455u)==0x34u) {
        esp -= 4; M32(esp) = 0x7D0454u; SPILL(); rt_call(c, 0x7D3190u); RELOAD();
        goto L_7D048D;
    }"""
    return edits, variants
