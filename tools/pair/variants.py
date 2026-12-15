"""Compile reviewed Stewie 10.00 alternatives using the pinned port lifter.
No instructions are compiled on the device. Match the complete affected
instruction range before selecting an alternative, retaining stock fallback.
"""
import json,os,re,sys
from pathlib import Path

def load_lift(port,exe):
    os.environ["LIFT_GAME"]="falloutnv"
    sys.path.insert(0,str(port/'tools'))
    sys.argv=['lift.py',str(exe),str(port/'analysis/functions.json'),str(port/'gen'),'exe']
    import lift
    lift.img=bytearray(lift.img)
    return lift

def compile_blocks(lift,fs,entries):
    used=set()
    funcs=set(fs)
    changes={}
    for name,blocks in entries.items():
        for record in blocks:
            fn,a,b=map(lambda x:int(x,16),record[:3])
            if (a,b) not in fs[fn] or a in used: raise ValueError((name,hex(a)))
            used.add(a)
            def emit():
                lines=lift.Lifter(fn,fs[fn],funcs).emit()
                i=lines.index(f'L_{a:X}:')+1
                j=next(j for j in range(i,len(lines)) if not lines[j].startswith(' '))
                return lines[i:j]
            start=a-lift.BASE
            original=lift.img[start:b-lift.BASE]
            old=emit()
            inst=lift.decode_block(a,b)
            edits={int(x,16):v for x,v in record[3].items()}
            affected=[i for i in inst if any(i.address<=k<i.address+i.size for k in edits)]
            left=affected[0].address
            right=affected[-1].address+affected[-1].size
            for addr,value in edits.items():
                if not a<=addr<b: raise ValueError(name)
                lift.img[addr-lift.BASE]=value
            try:
                new=emit()
                window=lift.img[left-lift.BASE:right-lift.BASE]
            finally:
                lift.img[start:b-lift.BASE]=original
            if old==new or len(window)>32: raise ValueError(name)
            # Avoid duplicating calls or declarations in the common prefix.
            n=0
            while n<min(len(new),len(old)) and new[n]==old[n]: n+=1
            guards=[]
            for offset in range(0,len(window),4):
                part=window[offset:offset+4]
                if len(part)==4:
                    guards.append(f'M32(0x{left+offset:X}u)==0x{int.from_bytes(part,"little"):X}u')
                else:
                    guards.extend(f'M8(0x{left+offset+i:X}u)=={v}u' for i,v in enumerate(part))
            lines=old[:n]+['    if ('+' && '.join(guards)+') {']+new[n:]+['    } else {']+old[n:]+['    }']
            changes[a]=(old,lines,name,' && '.join(guards))
    return changes

def apply(gen,changes):
    pending=set(changes)
    labels=re.compile(r'^L_([A-F0-9]+):$',re.M)
    for path in gen.glob('exe_[0-9]*.c'):
        text=path.read_text(encoding='utf-8')
        edits=[]
        for m in labels.finditer(text):
            a=int(m[1],16)
            if a not in changes:continue
            old,new,name,_=changes[a]
            i=m.end()+1
            before=''.join(line+'\n' for line in old)
            if not text.startswith(before,i):continue
            # Shared tails can occur in more than one translated entry point.
            pending.discard(a)
            edits.append((i,i+len(before),''.join(line+'\n' for line in new)))
        if edits:
            for i,j,body in reversed(edits):text=text[:i]+body+text[j:]
            path.write_text(text,encoding='utf-8',newline='\n')
    if pending:raise ValueError([hex(a) for a in pending])

if __name__=='__main__':
    port,exe=map(Path,sys.argv[1:])
    entries=json.loads(Path(__file__).with_name('settings.json').read_text())
    lift=load_lift(port,exe)
    fs={int(k,16):[tuple(b) for b in v] for k,v in lift.data['functions'].items()}
    edits=compile_blocks(lift,fs,entries)
    apply(port/'gen',edits)
    print(f'Compiled {len(edits)} blocks for {len(entries)} additional Stewie settings')
    # Report selection separately from in-game execution. A setting that
    # spans multiple locations is only reported when all of them match.
    checks={
        'bDecreasedDialogueClickDelay':['M32(0x762534u)==256u','M32(0x7CECBAu)==256u','M16(0x7CF63Bu)==0x9066u'],
        'bFasterHackingTransition':['M32(0x76719Du)==500u'],
        'bFasterSaveMenuClose':['M32(0x7D5B2Cu)==0u'],
        'bInstantContinueButton':['M8(0x7D044Fu)==0xE8 && M32(0x7D0450u)==0x2D3Cu && M8(0x7D0454u)==0xE9 && M32(0x7D0455u)==0x34u'],
        'bKeepPipboyLightOnCellChange':['M8(0x93C456u)==0xE9 && M32(0x93C457u)==0x96u'],
        'bNoSkipDialog':['M16(0x7627A3u)==0x0AEBu'],
        'bSkipIntroVideo':['M16(0x7D586Eu)==0x18EBu']
    }
    for old,new,name,condition in edits.values():
        checks.setdefault(name,[]).append(condition)
    with (port/'runtime/selected_tweaks.h').open('w',encoding='utf-8') as out:
        print('unsigned selected=0;',file=out)
        for key,conditions in sorted(checks.items()):
            if not re.fullmatch('b[A-Za-z0-9_]+',key): raise ValueError(key)
            print('if ('+' && '.join(conditions)+') { ++selected; LOG("Stewie selected: '+key+'"); }',file=out)
        print('LOG("Stewie settings selected: %u/'+str(len(checks))+'",selected);',file=out)
