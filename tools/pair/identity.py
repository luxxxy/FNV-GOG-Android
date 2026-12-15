from pathlib import Path
import sys
p=Path(sys.argv[1])
for path in [p/'runtime/game.h',p/'android/app/build.gradle']:
    s=path.read_text(encoding='utf-8')
    if s.count('com.tj.fallout.gog')!=1: raise ValueError('Unexpected base package')
    if path.name=='build.gradle':
        key="pkg: 'com.tj.fallout.gog', app: 'Fallout',"
        if key not in s: raise ValueError('Unexpected label')
        s=s.replace(key,key.replace("'Fallout'","'Fallout NVSE Extended Fix'"))
    path.write_text(s.replace('com.tj.fallout.gog','com.tj.fallout.gog.extendedfix'),encoding='utf-8')
