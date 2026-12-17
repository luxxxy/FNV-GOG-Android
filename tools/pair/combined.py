"""Install native query implementations in the staged GOG port."""
import json,shutil,sys
from pathlib import Path
src=Path(__file__).parent
port=Path(sys.argv[1])
rt=port/'runtime'
java=port/'android/app/src/main/java/com/tj/oblivion/LauncherActivity.java'
def change(path,*pairs):
    text=path.read_text(encoding='utf-8')
    for key,value in pairs:
        if text.count(key)!=1: raise ValueError((path,key))
        text=text.replace(key,value)
    path.write_text(text,encoding='utf-8',newline='\n')
commands=json.loads((src/'commands.json').read_text())
assert len(set(row[1] for row in commands))==len(commands)==48
rows=[' X(%s,%s,"%s",%s,0)'%(name,op,alias,ref) for name,op,alias,ref,cond in commands]
script=' || '.join('cmd->op=='+op for name,op,alias,ref,cond in commands if not cond)
shutil.copyfile(src/'queries.h',rt/'queries.h')
change(rt/'dispatch.c',('void rt_call(CPU *c, uint32_t t) {','''int nv_game_target(uint32_t addr) {
    return addr>=0x401000 && addr<0xFE0000 && lookup(addr)!=NULL;
}
void rt_call(CPU *c, uint32_t t) {'''))
change(rt/'nv_jip.h',
 ('#include "nv_effects.h"','#include "nv_effects.h"\n#include "queries.h"'),
 (' X(GetArmorClass,',(' '+chr(92)+'\n').join(rows+[' X(GetArmorClass,'])),
 ('double v=op==0x277C?nv_radiation(c,ref):jip_value(op,ref,arg,script);',
  'double v;\n    if ('+' || '.join('op=='+row[1] for row in commands)+') v=nv_query(c,op,ref);\n    else v=op==0x277C?nv_radiation(c,ref):jip_value(op,ref,arg,script);'),
 ('M32(p+32)=rt_thunk(cmd->eval,cmd->name);\n        M32(p+36)=1;',
  'if (!('+script+')) {\n            M32(p+32)=rt_thunk(cmd->eval,cmd->name);\n            M32(p+36)=1;\n        }'))
change(java,
 ('JIP LN compatibility (11 commands)','JIP LN compatibility (44 commands)'),
 ('JohnnyGuitar compatibility (3 commands)','JohnnyGuitar compatibility (9 commands)'),
 ('ShowOff compatibility (3 commands)','ShowOff compatibility (12 commands)'),
 ('Life state, quest failure and Pip-Boy mode.','Life state, quests, speed, scale, compass and menu queries.'),
 ('Night vision, drinking placed water and cloned references.','Player state, equipment, carry weight, messages and reference queries.'))
# kNVSE raises the table ceiling to 0x3952. Empty records below it
# must not make a disabled native command appear to be installed.
change(rt/'nv_jip.h',('unsigned nv_jip_name(unsigned token) {','''int nv_disabled_query(unsigned opcode) {
    for(unsigned i=0;i<JIP_COUNT;i++)
        if(jip_commands[i].op==opcode) return !jip_commands[i].entry;
    return 0;
}
unsigned nv_jip_name(unsigned token) {'''))
anchor='unsigned jip_result=nv_jip_lookup(M32(c->r[4]+4));'
matched=0
for path in (port/'gen').glob('exe_[0-9]*.c'):
    if anchor not in path.read_text(encoding='utf-8'):continue
    change(path,(anchor,anchor+'''
    extern int nv_disabled_query(unsigned);
    if (!jip_result && nv_disabled_query(M32(c->r[4]+4))) {
        c->r[0]=0; c->r[4]+=4; return;
    }'''))
    matched+=1
if matched!=1: raise ValueError('Expected one command lookup')
# Capture only the state the game actually polls, after touch and motion mixing.
key='    M16(g + 14) = (uint16_t)ry;'
change(rt/'input.c',(key,key+'''
    if (idx == 0) {
        extern void nv_capture_pad(int,int,int,int,int,int);
        nv_capture_pad(lx,ly,rx,ry,lt,rt);
    }'''))
