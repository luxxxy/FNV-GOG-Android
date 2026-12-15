/* Host-only integration test using the port's own module loader and CPU. */
#define main port_main
#include "main.c"
#undef main
#include "rt_table.h"
extern const FnEntry g_fn_table_nvse[];
extern const unsigned g_fn_count_nvse;
extern const FnEntry g_fn_table_exe[];
extern const unsigned g_fn_count_exe;
const FnModule g_modules[]={{GAME_EXE,g_fn_table_exe,0},{"nvse_1_4.dll",g_fn_table_nvse,0}};
const unsigned g_nmodules=2;
unsigned rt_module_count(unsigned i){return i?g_fn_count_nvse:g_fn_count_exe;}
extern void k32_init(void),msvcrt_init(void),oblivion_shims_init(void);
#define NV_BASE 0x0D000000u
#include <execinfo.h>
#include <signal.h>
static void crash(int n){void *frames[20];backtrace_symbols_fd(frames,backtrace(frames,20),2);_Exit(128+n);}
int main(int argc, char **argv) {
    MEM=mmap(NULL,1ull<<32,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS|MAP_NORESERVE,-1,0);
    if(MEM==MAP_FAILED || mprotect(MEM,65536,PROT_NONE)) return 1;
    k32_init();
    extern void skyrim_shims_init(void); skyrim_shims_init();
    msvcrt_init();
    oblivion_shims_init();
    CPU *c=rt_new_cpu();
    rt_thread_init(c);
    if (argc!=2) return 4;
    load_pe(argv[1],0,GAME_EXE);
    if(rt_invoke(c,0x5B1120,1,(uint32_t[]){0x1400})) return 8;
    g_log_level=1;
    signal(SIGSEGV,crash);
    nv_start(c,"nvse_1_4.dll");
    /* Exercise the original 6.4.9 sscanf wrapper even without an INI.
       Its UCRT call returns to 0D0D8964. Check for 64-bit overwrites. */
    uint32_t out=gmalloc(8), fmt=gstrdup("%lu");
    uint32_t args[]={gstrdup("  4294967295 trailing"),fmt,out};
    M32(out)=0;
    M32(out+4)=0xDEADBEEF;
    if(rt_invoke(c,NV_BASE+0xD8940,3,args)!=1 || M32(out)!=UINT32_MAX ||
       M32(out+4)!=0xDEADBEEF) return 14;
    gfree(args[0]);
    args[0]=gstrdup("invalid");
    if(rt_invoke(c,NV_BASE+0xD8940,3,args)!=0 || M32(out)!=UINT32_MAX) return 15;
    gfree(args[0]);
    gfree(fmt);
    gfree(out);
    fprintf(stderr,"xNVSE configuration scanner passed\n");
    /* Exercise the GOG condition readers from the phone's loading crash. */
    uint32_t form=gmalloc(32);
    memset(MEM+form,0,32);
    for(unsigned i=0;i<65536;i++) {
        M16(form)=i;
        uint32_t entry=nv_condition_entry(i*40);
        unsigned valid=i<nv_limit-0x1000;
        if(entry!=(valid?nv_commands+i*40:nv_missing_condition)) return 16;
        unsigned count=rt_invoke(c,0x682270,1,&form);
        if(count!=(valid?M16(entry+18):0)) return 17;
        if(!valid) {
            uint32_t query[]={form,0};
            if((rt_invoke(c,0x6822A0,2,query)&255) ||
               (rt_invoke(c,0x682320,2,query)&255) ||
               (rt_invoke(c,0x682380,2,query)&255)) return 18;
        }
    }
    /* Also reject a missing parameter list within the registered range. */
    M16(form)=1;
    uint32_t cmd=nv_commands+40, params=M32(cmd+20);
    if(!params || !M16(cmd+18)) return 19;
    M32(cmd+20)=0;
    if(rt_invoke(c,0x682270,1,&form) ||
       (rt_invoke(c,0x6822A0,2,(uint32_t[]){form,0})&255)) return 20;
    M32(cmd+20)=params;
    gfree(form);
    fprintf(stderr,"GOG condition checks passed for all 65536 indices\n");
    return nv_limit!=0x168E;
}
int platform_shift_down(void) {return 0;}
