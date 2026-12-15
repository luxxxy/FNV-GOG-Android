/* Slot 0 belongs to the GOG executable, slot 1 to xNVSE. */
static uint32_t pair_dirs[2];
static void pair_block(CPU *c,unsigned i,uint32_t dir) {
    if(!dir) return;
    uint32_t size=M32(dir+4)-M32(dir), zero=M32(dir+16);
    if(size>1048576 || zero>1048576) rt_fatal("Invalid plugin TLS");
    uint32_t data=gmalloc(size+zero+16);
    memcpy(MEM+data,MEM+M32(dir),size);
    memset(MEM+data+size,0,zero+16);
    M32(M32(c->fs_base+0x2c)+4*(2+i))=data;
}
static void pair_thread(CPU *c) {
    for(unsigned i=0;i<2;++i) pair_block(c,i,__atomic_load_n(pair_dirs+i,__ATOMIC_ACQUIRE));
}
static void pair_attach(CPU *c,unsigned i,const char *path,const char *name,uint32_t base) {
    uint32_t ep=load_pe(path,base,name),opt=base+M32(base+60)+24;
    if(M32(opt+168)){
        uint32_t dir=base+M32(opt+168);
        M32(M32(dir+8))=2+i;
        pair_block(c,i,dir);
        __atomic_store_n(pair_dirs+i,dir,__ATOMIC_RELEASE);
        for(uint32_t q=M32(dir+12);q && M32(q);q+=4)
            rt_invoke(c,M32(q),3,(uint32_t[]){base,1,0});
    }
    if(!ep || !(rt_invoke(c,ep,3,(uint32_t[]){base,1,0})&255))
        rt_fatal("Failed to start %s. Disable the DLL test in Mods.",name);
}
