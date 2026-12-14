"""Stage or restore only the launcher and its runtime option readers."""
from pathlib import Path
import subprocess
import sys
import zipfile

src = Path(__file__).resolve().parent
port = src.parents[1] / 'port'
java = 'android/app/src/main/java/com/tj/oblivion/'
changed = [java+'LauncherActivity.java',java+'OblivionActivity.java',
           'android/app/jni/CMakeLists.txt','android/app/jni/dxvk/src/vulkan/vulkan_loader.cpp',
           'runtime/d3d9_bridge.cpp','runtime/input.c','runtime/kernel32.c',
           'runtime/platform_sdl.c','runtime/skyrim_shims.c','runtime/touch.cpp']
added = [java+n+'.java' for n in ('GpuDrivers','Labels','PluginOrder','RuntimeOptions')]
added += ['runtime/nv_input.h','runtime/nv_plugins.h']
git = ['git','-C',str(port)]
if subprocess.check_output(git+['rev-parse','HEAD'],text=True).strip()!='e73d948d0f1c9d468c4a75cfb84883279cbe33da':
    raise SystemExit('Unexpected upstream revision')
if sys.argv[1:]==['restore']:
    subprocess.run(git+['checkout','--',*changed],check=True)
    for name in added:
        (port/name).unlink()
    subprocess.run(git+['diff','--exit-code','HEAD','--',*changed],check=True)
elif sys.argv[1:]==['verify']:
    with zipfile.ZipFile(port/'Fallout-debug.apk') as apk:
        for lib in ('main','dxvk_d3d9','hook_impl','main_hook'):
            apk.getinfo('lib/arm64-v8a/lib'+lib+'.so')
        dex=b''.join(apk.read(n) for n in apk.namelist() if n.endswith('.dex'))
        for label in [b'Controller mapping',b'Frame rate cap',b'Install driver ZIP',b'Auto-order',b'Gyro aiming',b'NV_PAD']:
            if label not in dex:
                raise SystemExit(f'Missing launcher control {label!r}')
        print('Checked launcher options and native libraries inside the APK.')
elif not sys.argv[1:]:
    subprocess.run(git+['diff','--exit-code','HEAD','--',*changed],check=True)
    if any((port/name).exists() for name in added):
        raise SystemExit('Unexpected pre-existing launcher files')
    patch=(src/'launcher.patch').read_bytes().replace(b'\r\n',b'\n')
    subprocess.run(git+['apply',*['--include='+name for name in changed],'-'],input=patch,check=True)
    for name in added:
        (port/name).write_bytes((src/Path(name).name).read_bytes().replace(b'\r\n',b'\n'))
else:
    raise SystemExit('Expected stage.py [restore|verify]')
