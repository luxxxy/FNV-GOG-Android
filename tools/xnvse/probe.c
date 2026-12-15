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
static int jip_probe(CPU *c) {
    uint32_t mem=gmalloc(0x4000);
    memset(MEM+mem,0,0x4000);
    uint32_t ref=mem, base=mem+0x1000, list=mem+0x1200, faction=mem+0x1300;
    uint32_t gear=mem+0x1400, item=mem+0x1600, value=mem+0x1700;
    uint32_t token=mem+0x1800, record=mem+0x1C00, extra=mem+0x1D00;
    uint32_t old_player=M32(0x11DEA3C);
    M32(0x11DEA3C)=ref;
    M8(ref+4)=0x3B; M32(ref+0x20)=base; M8(base+4)=0x2A;
    M8(list+4)=0x55; M32(list+0x18)=faction;
    M32(base+0x5C)=base+0x180; M32(base+0x180)=faction;
    M32(base+0x110)=faction;
    M32(ref+0x1B4)=gear; M32(gear+0x2C+32)=item;
    M8(item+4)=0x18; M32(item+0x74)=4; M32(item+0x78)=128;
    M8(ref+0x14C)=1; M32(ref+0x7B8)=4; M8(ref+0xDF0)=1;
    M8(ref+0x651)=1; M8(ref+0x652)=1;
    uint32_t proc=mem+0x2000, effects=mem+0x2600, spell=mem+0x2700;
    uint32_t quest=mem+0x2800,ui=mem+0x2900, old_ui=M32(0x11D8A80);
    M32(0x11D8A80)=ui; M32(ui+0x4BC)=2;
    M32(ref+0x68)=proc; MF32(proc+0x234)=3; MF32(proc+0x440)=2;
    MF32(proc+0x238)=1; MF32(proc+0x23C)=0.5;
    M32(ref+0x210)=effects; M32(effects)=effects+0x20;
    M32(effects+0x28)=spell+0x18; M8(effects+0x30)=1;
    M8(spell+4)=0x14; M32(list+0x1C)=list+0x30; M32(list+0x30)=spell;
    M8(quest+4)=0x47; M8(quest+0x3C)=0x40;
    M8(ref+0xE08)=1; M8(ref+0x79A)=1; M8(ref+0xF)=255; M32(ref+0x108)=2;
    for(unsigned i=0;i<JIP_COUNT;i++) {
        JipCommand *cmd=jip_commands+i;
        uint32_t entry=rt_invoke(c,0x5B1120,1,&cmd->op);
        if(!cmd->entry) {
            if(entry || nv_condition_entry((cmd->op-0x1000)*40)!=nv_missing_condition) return 43;
            continue;
        }
        if(!entry || entry!=cmd->entry) return 31;
        strcpy(GSTR(token),cmd->name);
        if(!(rt_invoke(c,0x5B1910,1,&token)&255) || M32(token+0x208)!=cmd->op) return 32;
        M16(record)=cmd->op-0x1000;
        if(rt_invoke(c,0x682270,1,&record)!=(cmd->param!=0)) return 33;
        if(cmd->param && !(rt_invoke(c,0x6822A0,2,(uint32_t[]){record,0})&255)) return 34;
        uint32_t param=cmd->param==11?spell+0x18:cmd->param==14?quest:cmd->param==0x25?list:0;
        uint32_t a[]={ref,param,0,value};
        double expected=cmd->op==0x2264?3:cmd->op==0x273F?4:1;
        if(cmd->op==0x277C) expected=4.5;
        if(cmd->op==0x3147 || cmd->op==0x3168) expected=2;
        MF64(value)=-1;
        if(!rt_invoke(c,M32(entry+32),4,a) || MF64(value)!=expected) return 35;
        if(!cmd->param) {
            uint32_t script[]={0,0,ref,0,0,0,value,0};
            MF64(value)=-1;
            if(!rt_invoke(c,M32(entry+24),8,script) || MF64(value)!=expected) return 36;
        }
        fprintf(stderr,"%s: %g passed\n",cmd->name,expected);
    }
    M32(ref+0x48)=extra; M8(extra+4)=0x5E; M32(extra+12)=extra+16;
    M32(extra+16)=extra+32; M32(extra+32)=faction; M8(extra+36)=255;
    if(jip_factions(ref,list)) return 37;
    M32(base+0x5C)=0; M8(extra+36)=0;
    if(!jip_factions(ref,list) || jip_factions(ref,0)) return 38;
    M32(item+0x78)=8;
    if(jip_equipped(ref)!=2) return 39;
    M32(item+0x78)=0;
    if(jip_equipped(ref)!=1) return 40;
    M32(item+0x74)=0;
    if(jip_equipped(ref)!=0) return 41;
    M8(ref+0xDF1)=1;
    if(jip_value(0x26FC,0,0,0)) return 42;
    M8(effects+0x33)=1;
    if(nv_spell_target(ref,spell+0x18,0) || nv_spell_target(ref,list,1)) return 44;
    M8(effects+0x33)=0; M8(effects+0x30)=0;
    if(nv_spell_target(ref,spell+0x18,0)) return 45;
    M32(proc+0x28)=1;
    if(nv_radiation(c,ref)!=0) return 46;
    M32(proc+0x28)=0; MF32(proc+0x440)=6;
    if(nv_radiation(c,ref)!=7.5) return 47;
    M32(0x11DEA3C)=0;
    M32(proc+0x1B8)=effects; M8(effects+0x30)=1;
    if(!nv_spell_target(ref,spell+0x18,0) || !nv_spell_target(ref,list,1)) return 48;
    uint32_t loaded=mem+0x3000, old_loaded=M32(0x11C95C8);
    M32(0x11C95C8)=loaded; M32(loaded+0x94)=1; M32(loaded+0x98)=loaded+0x100;
    M32(loaded+0x9C)=1; M32(loaded+0x100)=loaded+0x120; M32(loaded+0x128)=loaded+0x140;
    M32(loaded+0x188)=loaded+0x200; M8(loaded+0x204)=0x5C; M32(loaded+0x208)=loaded+0x220;
    M8(loaded+0x224)=0x5D; MF32(loaded+0x20C)=10; MF32(loaded+0x22C)=6;
    MF32(loaded+0x170)=5;
    if(nv_radiation(c,ref)!=3) return 49;
    M32(0x11C95C8)=old_loaded; M32(0x11D8A80)=old_ui;
    M32(0x11DEA3C)=old_player;
    gfree(mem);
    return 0;
}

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
    {
        int failure=jip_probe(c);
        if(failure) return failure;
    }
    /* Exercise the GOG condition readers from the phone's loading crash. */
    uint32_t form=gmalloc(32);
    memset(MEM+form,0,32);
    g_log_level=0;
    for(unsigned i=0;i<65536;i++) {
        M16(form)=i;
        uint32_t entry=nv_condition_entry(i*40);
        unsigned valid=i<nv_limit-0x1000;
        uint32_t jip=nv_jip_lookup(i+0x1000);
        if(entry!=(valid?nv_commands+i*40:jip?jip:nv_missing_condition)) return 16;
        valid=valid || jip;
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
