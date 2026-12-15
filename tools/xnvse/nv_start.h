#include "nv_tls.h"
#include "version.h"

int nv_starting;
static void nv_start(CPU *c,const char *path) {
    if(!path || !*path) return;
    extern void nv_crt_init(void);
    nv_crt_init();
    const uint32_t base=0x0D000000u;
    uint32_t entry=load_pe(path,base,"nvse_1_4.dll");
    nv_starting=1;
    nv_tls_main(c,base);
    uint32_t args[]={base,1,0};
    if(!entry || !rt_invoke(c,entry,3,args))
        rt_fatal("xNVSE failed to initialize. Disable xNVSE under Mods.");
    nv_starting=0;
    int error=test_commands(c);
    if(error) rt_fatal("xNVSE command check failed (%d). Disable xNVSE under Mods.",error);
    if(getenv("NV_JIP") && !strcmp(getenv("NV_JIP"),"1")) jip_init();
    LOG("xNVSE 6.4.9 core: GOG command lookup and version checks passed");
}
