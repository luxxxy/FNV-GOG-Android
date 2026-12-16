from zipfile import ZipFile
import sys
with ZipFile(sys.argv[1]) as apk:
    if any(n.lower().endswith(('/knvse.dll','/nvse_stewie_tweaks.dll')) for n in apk.namelist()):
        raise SystemExit('Original plugin DLL in package')
    dex=b''.join(apk.read(n) for n in apk.namelist() if n.endswith('.dex'))
    native=apk.read('lib/arm64-v8a/libmain.so')
    for b in (b'NV_PAIR',b'kNVSE.dll',b'nvse_stewie_tweaks.dll'):
        if b not in dex or b not in native: raise SystemExit('Missing pair option or module')
    import json
    from pathlib import Path
    native_queries=json.loads(Path(__file__).with_name('commands.json').read_text())
    for name,*_ in native_queries:
        if name.encode()+b'\0' not in native:
            raise SystemExit('Missing native command '+name)
    for label in (b'JIP LN compatibility (36 commands)',b'JohnnyGuitar compatibility (9 commands)',b'ShowOff compatibility (12 commands)'):
        if label not in dex: raise SystemExit('Incorrect compatibility counts')
    forbidden={'nvse_stewie_tweaks.dll','knvse.dll','jip_nvse.dll','johnnyguitar.dll','showoffnvse.dll','nvse.zip'}
    if any(n.lower().split('/')[-1] in forbidden for n in apk.namelist()):
        raise SystemExit('Plugin binary or archive found in APK')
    print('Verified combined native command list and launcher labels')
