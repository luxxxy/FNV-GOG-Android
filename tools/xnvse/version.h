/* NVSE SDK CommandTable.cpp and CommandTable.h, runtime 1.4.0.525. */
unsigned nv_commands=0x1190910u, nv_limit=0x1280u, nv_end_opcode=0x1196D18u;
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
