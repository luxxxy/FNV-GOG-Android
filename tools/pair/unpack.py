from pathlib import Path
import hashlib,zipfile
for module,digest in {'st': '77fdf0f116084c177dfa0665ac60fb55c5d4da9ebc5ea275a7720429d1aa8af2', 'kn2': '170c2db71ea09f2384312fc92e1c51402bfd786eb99847c8890aa79ed74b4222'}.items():
    archive=Path(__file__).parent/(module+'.zip')
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=digest: raise ValueError(module)
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            p=Path(name)
            if p.parent!=Path(module) or p.suffix not in ('.c','.h'): raise ValueError(name)
            z.extract(name,'translated')
