/* The executable owns slot 0. Keep xNVSE's static TLS in a separate slot. */
static uint32_t nv_tls_dir;
void nv_tls_thread(CPU *c) {
    uint32_t d=nv_tls_dir;
    if (!d) return;
    uint32_t n=M32(d+4)-M32(d), zero=M32(d+16);
    if(n>1048576 || zero>1048576) rt_fatal("Invalid xNVSE TLS template");
    uint32_t block=gmalloc(n+zero+16);
    memcpy(MEM+block,MEM+M32(d),n);
    memset(MEM+block+n,0,zero+16);
    M32(M32(c->fs_base+0x2c)+4)=block;
}
static void nv_tls_main(CPU *c,uint32_t base) {
    uint32_t opt=base+M32(base+60)+24;
    if(!M32(opt+168)) return;
    nv_tls_dir=base+M32(opt+168);
    M32(M32(nv_tls_dir+8))=1;
    nv_tls_thread(c);
    uint32_t callbacks=M32(nv_tls_dir+12);
    for(uint32_t p=callbacks;p && M32(p);p+=4)
        rt_invoke(c,M32(p),3,(uint32_t[]){base,1,0});
}
