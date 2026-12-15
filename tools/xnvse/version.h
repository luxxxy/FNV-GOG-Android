/* NVSE SDK CommandTable.cpp and CommandTable.h, runtime 1.4.0.525. */
#include "nv_jip.h"
unsigned nv_commands=0x1190910u, nv_limit=0x1280u, nv_end_opcode=0x1196D18u;
/* Condition records carry a 16-bit index relative to opcode 0x1000.
 * A mod may refer to a command supplied by an absent DLL. The game's
 * readers index the table directly, without going through GetByOpcode.
 * Give them a named record with no parameters and no evaluator so they
 * take the game's normal unsupported-condition path. */
static uint32_t nv_missing_condition;
unsigned nv_condition_entry(unsigned offset) {
    if(!nv_missing_condition) return nv_commands+offset;
    if(offset < (nv_limit-0x1000u)*40u && offset%40u==0) {
        uint32_t entry=nv_commands+offset;
        if(M32(entry+8)==0x1000u+offset/40u &&
           (!M16(entry+18) || M32(entry+20))) return entry;
    }
    if(offset%40u==0) {
        uint32_t jip=nv_jip_lookup(0x1000u+offset/40u);
        if(jip) return jip;
    }
    /* Report each unknown 16-bit condition once so repeated lookups
       cannot hide other dependencies in the Android log. */
    static unsigned seen[2048];
    unsigned index=offset/40u;
    if(index<65536u && !(__atomic_fetch_or(&seen[index/32],1u<<(index%32),
                                         __ATOMIC_RELAXED)&(1u<<(index%32))))
        LOG("xNVSE: unsupported condition index 0x%X (opcode 0x%X)",offset/40u,0x1000u+offset/40u);
    return nv_missing_condition;
}

static int test_commands(CPU *c) {
    uint32_t table=M32(0x005B1172);
    if(table<GUEST_HEAP_BASE || table>=GUEST_HEAP_END-0x20000) return 5;
    nv_commands=table;
    nv_limit=M32(0x5B115E);
    nv_end_opcode=M32(0x5AEA59);
    if(nv_end_opcode!=table+(nv_limit-0x1000)*40+8) return 11;
    if(nv_limit!=0x168E) return 9;
    /* The original name scanner compares both strings unconditionally.
       xNVSE leaves the ShowRouletteMenu alias null. Reuse its long name. */
    for(uint32_t p=table;p<nv_end_opcode-8;p+=40) {
        if(!M32(p)) return 12;
        if(!M32(p+4)) M32(p+4)=M32(p);
    }
    nv_missing_condition=gmalloc(40);
    memset(MEM+nv_missing_condition,0,40);
    M32(nv_missing_condition)=M32(nv_missing_condition+4)=gstrdup("UnsupportedCondition");
    const char *names[]={"GetNVSEVersion","GetNVSERevision","GetNVSEBeta"};
    int expected[]={6,4,9};
    uint32_t output=gmalloc(8);
    uint32_t token=gmalloc(1024);
    for(int i=0;i<3;i++){
        uint32_t opcode=0x1400+i;
        uint32_t cmd=rt_invoke(c,0x5B1120,1,&opcode);
        if(cmd!=table+(opcode-0x1000)*40) return 10;
        if(!M32(cmd) || strcmp(GSTR(M32(cmd)),names[i])) {
            fprintf(stderr,"Unexpected command at index %d\n",i);
            return 6;
        }
        memset(MEM+token,0,1024);
        strcpy(GSTR(token),names[i]);
        if(!(rt_invoke(c,0x5B1910,1,&token)&255) || M32(token+0x208)!=opcode) return 13;
        double value=-1;
        memcpy(MEM+output,&value,8);
        uint32_t args[8]={0,0,0,0,0,0,output,0};
        uint32_t status=rt_invoke(c,M32(cmd+24),8,args);
        memcpy(&value,MEM+output,8);
        fprintf(stderr,"%s returned %g (status %u)\n", names[i],value,status&255);
        if(!(status&255) || value!=expected[i]) return 7;
    }
    gfree(token);
    gfree(output);
    return 0;
}
