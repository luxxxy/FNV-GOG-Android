from zipfile import ZipFile
import sys
with ZipFile(sys.argv[1]) as apk:
    if any(n.lower().endswith(('/knvse.dll','/nvse_stewie_tweaks.dll')) for n in apk.namelist()):
        raise SystemExit('Original plugin DLL in package')
    dex=b''.join(apk.read(n) for n in apk.namelist() if n.endswith('.dex'))
    native=apk.read('lib/arm64-v8a/libmain.so')
    for b in (b'NV_PAIR',b'kNVSE.dll',b'nvse_stewie_tweaks.dll'):
        if b not in dex or b not in native: raise SystemExit('Missing pair option or module')
