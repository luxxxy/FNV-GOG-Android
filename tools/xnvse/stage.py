"""Stage the pinned xNVSE core after the GOG and launcher layers."""
from pathlib import Path
import hashlib
import shutil
import subprocess
import sys
import zipfile
from bridge import bridge

src = Path(__file__).resolve().parent
port = src.parents[1] / 'port'
tmp = src.parents[1] / 'xnvse-stage'
gen = port/'gen'
java = port/'android/app/src/main/java/com/tj/oblivion'
assets = port/'android/app/src/main/assets'
runtime = port/'runtime'
dll = 'nvse_1_4.dll'
digest = 'e82c5d348bac255a8ff4cf477df2e48149304b18f02b42b2a835c3cba71f3dfb'


def backup(file):
    dest = tmp/'original'/file.relative_to(port)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(file,dest)


def add(file,target):
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(file,target)
    with (tmp/'added').open('a') as log:
        print(target.relative_to(port).as_posix(),file=log)


def edit(file,*changes):
    backup(file)
    s=file.read_text(encoding='utf-8')
    for old,new in changes:
        if old not in s:
            raise ValueError(f'{file}: missing {old}')
        s=s.replace(old,new,1)
    file.write_text(s,encoding='utf-8',newline='\n')


def stage(binary):
    if hashlib.sha256(binary.read_bytes()).hexdigest()!=digest:
        raise ValueError('Expected official xNVSE 6.4.9 core')
    tmp.mkdir()
    out=tmp/'generated'
    out.mkdir()
    analysis=tmp/'functions.json'
    for tool,args in [('discover.py', [binary,analysis]),('lift.py',[binary,analysis,out,'nvse'])]:
        subprocess.run([sys.executable,port/'tools'/tool,*args,'0D000000'],check=True)
    for f in [out/'funcs_nvse.h',*out.glob('nvse_*.c')]:
        add(f,gen/f.name)
    add(binary,assets/dll)
    add(src/'credits.txt',assets/'xnvse-credits.txt')
    for f in [src/'nv_crt.c',*src.glob('*.h')]:
        add(f,runtime/f.name)
    bridge(gen,backup)
    edit(runtime/'modules.c',
         ('X(vorbisf)','X(vorbisf) X(nvse)'),
         ('g_fn_table_vorbisf, 0},','g_fn_table_vorbisf, 0},\n    {"nvse_1_4.dll", g_fn_table_nvse, 0},'),
         ('case 4: return g_fn_count_vorbisf;', 'case 4: return g_fn_count_vorbisf;\n    case 5: return g_fn_count_nvse;'))
    edit(runtime/'main.c',
         ('int main(int argc, char **argv)', '#include "nv_start.h"\nint main(int argc, char **argv)'),
         ('    /* push a return address', '    nv_start(c,getenv("NV_XNVSE"));\n    /* push a return address'))
    edit(runtime/'kernel32.c',
         ('t_cpu = c;', 't_cpu = c;\n    extern void nv_tls_thread(CPU *); nv_tls_thread(c);'),
         ('SHIM(FindFirstFileA) {','''SHIM(FindFirstFileA) {
    extern int nv_starting;
    if(nv_starting && ARG(0) && strstr(GSTR(ARG(0)),"*.dll")) RET(-1,2);'''))
    # DLL plugins are disabled. Keep their optional log directory inactive,
    # including the literal pair of quotes in the stock nvse_config.ini.
    edit(runtime/'skyrim_shims.c',
         ('r = put_str(buf, size, v, strlen(v), 0);','''extern int nv_starting;
        if(nv_starting && !strcasecmp(app,"Logging") && !strcasecmp(key,"sPluginLogPath"))
            v="";
        r = put_str(buf, size, v, strlen(v), 0);'''))
    launcher=java/'LauncherActivity.java'
    s=launcher.read_text(encoding='utf-8')
    edit(launcher,(s[s.index('        text(mods,"NVSE"'):s.index('        File dir=PluginOrder.find')],'''        CheckBox nv=new CheckBox(this);
        nv.setText("xNVSE 6.4.9 (experimental core)");
        nv.setChecked(prefs.getBoolean("xnvse649",false));
        mods.addView(nv);
        String[] keys={"jipSubset","jgSubset","soSubset"};
        String[] groups={"JIP LN compatibility (11 commands)","JohnnyGuitar compatibility (3 commands)","ShowOff compatibility (3 commands)"};
        String[] details={"Armor, faction and race lists, water, difficulty, combat, movement, spell targets and radiation.",
            "Life state, quest failure and Pip-Boy mode.",
            "Night vision, drinking placed water and cloned references."};
        CheckBox[] subsets=new CheckBox[keys.length];
        for(int i=0;i<keys.length;i++){
            String key=keys[i];
            CheckBox option=new CheckBox(this);
            subsets[i]=option;
            option.setText(groups[i]);
            option.setChecked(prefs.getBoolean(key,false));
            option.setEnabled(nv.isChecked());
            option.setOnCheckedChangeListener((v,on)->prefs.edit().putBoolean(key,on).apply());
            mods.addView(option);
            text(mods,details[i],14,false);
        }
        nv.setOnCheckedChangeListener((v,on)->{
            prefs.edit().putBoolean("xnvse649",on).apply();
            for(CheckBox option:subsets) option.setEnabled(on);
        });
        text(mods,"Use a separate test save. Advanced hooks and DLL plugins are unsupported.",14,false);
'''),('https://nvse.silverlock.org/','https://github.com/xNVSE/NVSE/releases/tag/6.4.9'))
    edit(java/'RuntimeOptions.java',('            set("DXVK_HUD",','''            set("NV_XNVSE",null);
            set("NV_JIP",null);
            set("NV_JG",null);
            set("NV_SO",null);
            if(p.getBoolean("xnvse649",false)) {
                java.io.File core=new java.io.File(context.getFilesDir(),"nvse_1_4.dll");
                try(java.io.InputStream in=context.getAssets().open("nvse_1_4.dll");
                    java.io.FileOutputStream out=new java.io.FileOutputStream(core)) {
                    byte[] buf=new byte[32768];
                    int n;
                    while((n=in.read(buf))!=-1) out.write(buf,0,n);
                }
                if(p.getBoolean("jipSubset",false)) set("NV_JIP","1");
                if(p.getBoolean("jgSubset",false)) set("NV_JG","1");
                if(p.getBoolean("soSubset",false)) set("NV_SO","1");
                set("NV_XNVSE",core.getAbsolutePath());
            }
            set("DXVK_HUD",'''))


def restore():
    for path in (tmp/'added').read_text().splitlines():
        (port/path).unlink()
    for f in (tmp/'original').rglob('*'):
        if f.is_file():
            shutil.copyfile(f,port/f.relative_to(tmp/'original'))
    shutil.rmtree(tmp)


if __name__=='__main__':
    if sys.argv[1]=='restore':
        restore()
    elif sys.argv[1]=='verify':
        with zipfile.ZipFile(port/'Fallout-debug.apk') as apk:
            if hashlib.sha256(apk.read('assets/'+dll)).hexdigest()!=digest:
                raise ValueError('xNVSE asset mismatch')
            native=apk.read('lib/arm64-v8a/libmain.so')
            dex=b''.join(apk.read(n) for n in apk.namelist() if n.endswith('.dex'))
            if not all(label in dex for label in (b'JIP LN compatibility',b'NV_JIP',b'NV_JG',b'NV_SO',b'JohnnyGuitar compatibility',b'ShowOff compatibility')):
                raise ValueError('Missing JIP controls')
            if not all(label in native for label in (b'GetArmorClass',b'GetInFactionList',b'IsSpellTargetAlt',b'GetRadiationLevelAlt',b'GetLifeState',b'IsReferenceCloned',b'NV_JIP',b'NV_JG',b'NV_SO')):
                raise ValueError('Missing native JIP commands')
            if b'xNVSE 6.4.9 core' not in native:
                raise ValueError('Missing xNVSE integration')
    else:
        stage(Path(sys.argv[1]).resolve())
