"""Rebind command operands in the static translation of GOG 1.4.0.525."""
import re
from pathlib import Path

# Counts include the shared tail at 6820FD in both translated entry points.
EXPECTED = dict(zip("593870 5AEA50 5B1120 5B1910 5BC950 681600 6819E0 681FB0 682000 682270 6822A0 682320 682380 87A8B0".split(),
                    [1,2,2,4,18,3,2,1,1,1,1,1,1,2]))
FUNCTION = re.compile(rb'^void f_(' + b'|'.join(k.encode() for k in EXPECTED) + rb')\(CPU \*c\) \{.*?^\}', re.M|re.S)
OPERAND = re.compile(rb'\b0x(11909(?:10|14|18|1C|20|22|24|30)|1196D18|1280|280)u\b')


# Direct condition metadata loads use a precomputed byte offset.
CONDITION = re.compile(rb'\b(e[abcd]x) \+ 0x(11909(?:10|20|22|24|30))u\b')


def checked_operand(m):
    return b'nv_condition_entry(%s)+%du' % (m[1],int(m[2],16)-0x1190910)


def operand(m):
    value = int(m[1],16)
    if value == 0x280:
        return b'(nv_limit-0x1000u)'
    if value == 0x1280:
        return b'nv_limit'
    if value == 0x1196D18:
        return b'nv_end_opcode'
    return b'(nv_commands+%du)' % (value-0x1190910)


def bridge(gen, backup):
    found = {}
    def patch(m):
        key = m[1].decode()
        if key in found:
            raise ValueError('Duplicate game function '+key)
        if key.startswith(('68','87')):
            code, found[key] = CONDITION.subn(checked_operand,m[0])
        else:
            code, found[key] = OPERAND.subn(operand,m[0])
        # Dispatch only registered JIP IDs. Keep all other lookups in the game.
        if key in ('5B1120','5B1910'):
            fn=b'nv_jip_lookup' if key=='5B1120' else b'nv_jip_name'
            guard=(b'\n    extern unsigned '+fn+b'(unsigned);'
                   b'\n    unsigned jip_result='+fn+b'(M32(c->r[4]+4));'
                   b'\n    if(jip_result){ c->r[0]=jip_result; c->r[4]+=4; return; }')
            code=code.replace(b'{',b'{'+guard,1)
        return code

    for file in sorted(Path(gen).glob('exe_[0-9]*.c')):
        source = file.read_bytes()
        result, n = FUNCTION.subn(patch, source)
        if n:
            backup(file)
            file.write_bytes(b'extern unsigned nv_commands,nv_limit,nv_end_opcode;\nextern unsigned nv_condition_entry(unsigned);\n'+result)
    if found != EXPECTED:
        raise ValueError(f'Unexpected GOG command references: {found}')
    print('Verified command references in',len(found),'game functions')
