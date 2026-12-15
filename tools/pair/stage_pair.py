"""Run only on a disposable, already staged xNVSE tree. No uploads."""
from pathlib import Path
import shutil,sys
src=Path(__file__).parent
port,translated=map(Path,sys.argv[1:])
rt=port/'runtime'
gen=port/'gen'
java=port/'android/app/src/main/java/com/tj/oblivion'
def edit(file,*changes):
    s=file.read_text(encoding='utf-8')
    for old,new in changes:
        if old not in s: raise ValueError(f'{file}: {old}')
        s=s.replace(old,new,1)
    file.write_text(s,encoding='utf-8',newline='\n')
for prefix in ('kn2','st'):
    folder=translated/prefix
    for f in [folder/f'funcs_{prefix}.h',folder/f'{prefix}_table.c',*folder.glob(prefix+'_[0-9]*.c')]:
        shutil.copyfile(f,gen/f.name)
for f in ('pair_tls.h','pair_imports.h'): shutil.copyfile(src/f,rt/f)
shutil.copyfile(src/'PrivatePlugins.java',java/'PrivatePlugins.java')
edit(java/'LauncherActivity.java',('        text(mods,"Use a separate test save. Advanced hooks and DLL plugins are unsupported.",14,false);','''        CheckBox pair=new CheckBox(this);
        pair.setText("kNVSE 37 + Stewie Tweaks 10.00 (experimental)");
        pair.setChecked(prefs.getBoolean("privatePair",false));
        pair.setOnCheckedChangeListener((v,on)->prefs.edit().putBoolean("privatePair",on).apply());
        mods.addView(pair);
        text(mods,"Requires xNVSE and both matching DLLs. Partial animation and Stewie INI support. Use a separate test save.",14,false);'''))
edit(java/'RuntimeOptions.java',('            set("NV_XNVSE",null);','''            set("NV_PAIR",null);
            set("NV_XNVSE",null);'''),('                set("NV_XNVSE",core.getAbsolutePath());','''                set("NV_XNVSE",core.getAbsolutePath());
                if(p.getBoolean("privatePair",false)){
                    try {
                        PrivatePlugins.prepare(new java.io.File(p.getString("folder","")),context.getFilesDir());
                        set("NV_PAIR",context.getFilesDir().getAbsolutePath());
                    } catch(Exception failure) {
                        Toast.makeText(context,"DLL test disabled. "+failure.getMessage(),Toast.LENGTH_LONG).show();
                    }
                }'''))
edit(rt/'modules.c',('X(nvse)','X(nvse) X(st) X(kn2)'),('g_fn_table_nvse, 0},','''g_fn_table_nvse, 0},
    {"nvse_stewie_tweaks.dll", g_fn_table_st, 0},
    {"kNVSE.dll", g_fn_table_kn2, 0},'''),('case 5: return g_fn_count_nvse;', '''case 5: return g_fn_count_nvse;
    case 6: return g_fn_count_st;
    case 7: return g_fn_count_kn2;'''))
edit(rt/'nv_crt.c',('void nv_crt_init(void) {','''#include "pair_imports.h"
void nv_crt_init(void) {
    if(getenv("NV_PAIR")) rt_register_shims(plugin_shims);'''))
edit(rt/'nv_tls.h',('static uint32_t nv_tls_dir;', '#include "pair_tls.h"\nstatic uint32_t nv_tls_dir;'),('void nv_tls_thread(CPU *c) {','void nv_tls_thread(CPU *c) {\n    pair_thread(c);'))
edit(rt/'nv_start.h',('    nv_tls_main(c,base);','''    nv_tls_main(c,base);
    const char *folder=getenv("NV_PAIR");
    if(folder && *folder){
        const char *names[]={"nvse_stewie_tweaks.dll","kNVSE.dll"};
        for(unsigned i=0;i<2;++i){
            char file[1024];
            int len=snprintf(file,sizeof file,"%s/%s",folder,names[i]);
            if(len<0 || len>=(int)sizeof file) rt_fatal("Invalid plugin path");
            pair_attach(c,i,file,names[i],0x0e000000u+i*0x01000000u);
        }
    }'''))
edit(rt/'version.h',('if(offset < (nv_limit-0x1000u)*40u && offset%40u==0)', '''unsigned op=0x1000u+offset/40u;
    /* Padding between plugin ranges must never hide the native commands. */
    if((op<0x168e || (op>=0x2132 && op<0x213a) || op>=0x3920) &&
       offset < (nv_limit-0x1000u)*40u && offset%40u==0)'''),('if(nv_limit!=0x168E) return 9;', '''if(nv_limit!=(getenv("NV_PAIR")?0x3952u:0x168Eu)) return 9;
    if(nv_limit==0x3952u) {
        for(unsigned op=0x2132;op<0x3952;++op) {
            if(op>=0x213a && op<0x3920) continue;
            unsigned cmd=table+(op-0x1000)*40;
            unsigned expected=op<0x3920?0xe000000u:0xf000000u;
            if(M32(cmd+8)!=op || M32(cmd+24)-expected>=0x1000000u) return 21;
        }
    }'''))
k=rt/'kernel32.c'
edit(k,('static int find_next(GFind *g, uint32_t out) {','''extern int nv_starting;
static int find_next(GFind *g, uint32_t out) {'''),('if (fnmatch(g->pat, de->d_name, FNM_CASEFOLD)) continue;', '''if (fnmatch(g->pat, de->d_name, FNM_CASEFOLD)) continue;
        if(nv_starting && !strcasecmp(g->pat,"*.dll") &&
           (strcasecmp(de->d_name,"kNVSE.dll") && strcasecmp(de->d_name,"nvse_stewie_tweaks.dll"))) continue;'''),
('if(nv_starting && ARG(0) && strstr(GSTR(ARG(0)),"*.dll"))','if(nv_starting && !getenv("NV_PAIR") && ARG(0) && strstr(GSTR(ARG(0)),"*.dll"))'),
('    if (module_absent(n)) RET(0, 1);','''    if (module_absent(n)) RET(0, 1);
    if(nv_starting && getenv("NV_PAIR") && !module_base(n)){
        const char *names[]={"kernel32","user32","ntdll","advapi32","kernelbase","msvcrt","ole32","shell32","gdi32","winmm","ws2_32","version",NULL};
        int system_module=0;
        for(int i=0;names[i];i++){
            size_t len=strlen(names[i]);
            if(!strncasecmp(n,names[i],len) && (!n[len] || !strcasecmp(n+len,".dll"))) system_module=1;
        }
        if(!system_module) RET(0,1);
    }'''))
for suffix in 'AW':
    start='SHIM(GetModuleFileName'+suffix+') {\n    const char *p = GAME_WIN_DIR "\\\\" GAME_EXE;'
    edit(k,(start,start+r'''
    if(ARG(0)==0xe000000u && getenv("NV_PAIR")) p=GAME_WIN_DIR "\\Data\\NVSE\\Plugins\\nvse_stewie_tweaks.dll";
    if(ARG(0)==0xf000000u && getenv("NV_PAIR")) p=GAME_WIN_DIR "\\Data\\NVSE\\Plugins\\kNVSE.dll";'''))
from routes import route_files
route_files(gen)

# Record which alternatives the DLL actually selected, without reading or
# exporting a second copy of the user's INI. Selection is not execution.
edit(rt/'nv_start.h',('    jip_init();','''    jip_init();
    if (getenv("NV_PAIR")) {
#include "selected_tweaks.h"
    }'''))
