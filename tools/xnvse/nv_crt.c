/* CRT adapters for the 32-bit xNVSE runtime. Registered only when enabled. */
#include "rt.h"
#include <string.h>
#include "nv_stdio.h"
#include "nv_sync.h"
#include "nv_string.h"
#include "nv_locale.h"
#define CRT "api-ms-win-crt-runtime-l1-1-0.dll"
#define HEAP "api-ms-win-crt-heap-l1-1-0.dll"

SHIM(onexit_init) {
    uint32_t t=ARG(0);
    if (!t) RETC(-1);
    memset(MEM+t,0,12);
    RETC(0);
}
static uint32_t exits;
static int append_exit(uint32_t t, uint32_t callback) {
    if (!t || !callback) return -1;
    uint32_t base=M32(t), used=M32(t+4)-base;
    if (M32(t+4)==M32(t+8)) {
        uint32_t capacity=used?used*2:128;
        uint32_t p=grealloc(base,capacity);
        if (!p) return -1;
        M32(t)=base=p;
        M32(t+8)=p+capacity;
    }
    M32(base+used)=callback;
    M32(t+4)=base+used+4;
    return 0;
}
static void run_exit(CPU *c,uint32_t t) {
    while (M32(t+4)>M32(t)) {
        M32(t+4)-=4;
        uint32_t target=M32(M32(t+4));
        if (target) rt_invoke(c,target,0,NULL);
    }
    if (M32(t)) gfree(M32(t));
    memset(MEM+t,0,12);
}
SHIM(onexit_add) { RETC(append_exit(ARG(0),ARG(1))); }
SHIM(onexit_run) {
    uint32_t t=ARG(0);
    if(!t) RETC(-1);
    run_exit(c,t); RETC(0);
}
SHIM(at_exit) { RETC(append_exit(exits,ARG(0))); }
SHIM(cexit) { run_exit(c,exits); RETC(0); }
SHIM(init_e) {
    uint32_t end=ARG(1);
    for(uint32_t p=ARG(0);p<end;p+=4) if (M32(p)) {
        uint32_t r=rt_invoke(c,M32(p),0,NULL);
        if (r) RETC(r);
    }
    RETC(0);
}
/* The recompiler executes host code, never the guest data pages.
 * Record synchronization requests for the host compatibility test. */
SHIM(cache_request) {
    LOG("xNVSE requested instruction synchronization. Guest code changes are not active.");
    __atomic_thread_fence(__ATOMIC_SEQ_CST);
    RET(0,3);
}
static const ShimDef adapters[]={
    {"kernel32","FlushInstructionCache",shim_cache_request},
    {CRT,"_initialize_onexit_table",shim_onexit_init},
    {CRT,"_register_onexit_function",shim_onexit_add},
    {CRT,"_execute_onexit_table",shim_onexit_run},
    {CRT,"_crt_atexit",shim_at_exit},
    {CRT,"_cexit",shim_cexit},
    {CRT,"_initterm_e",shim_init_e},
    {NULL,NULL,NULL}
};
static void alias(const char *dll, const char *name, const char *other) {
    uint32_t addr=rt_import_opt("msvcrt.dll",other);
    if (!addr) rt_fatal("missing CRT adapter: %s",other);
    rt_register_data(dll,name,addr);
}
void nv_crt_init(void) {
    io_init();
    rt_register_shims(str_shims);
    locales=gmalloc(32); memset(MEM+locales,0,32); rt_register_shims(locale_shims);
    rt_register_shims(sync_shims);
    exits=gmalloc(12);
    memset(MEM+exits,0,12);
    rt_register_shims(adapters);
    alias(HEAP,"_malloc_base","malloc");
    alias(HEAP,"_realloc_base","realloc");
    alias(HEAP,"_free_base","free");
    static const char *const pairs[][2]={
        {CRT,"_initterm _errno abort"},
        {HEAP,"malloc realloc calloc free"},
        {"VCRUNTIME140.dll","memcpy memmove memset strrchr strchr strstr _purecall _CxxThrowException"},
        {"api-ms-win-crt-string-l1-1-0.dll","_stricmp strncmp isalpha isdigit toupper tolower isalnum isspace _strdup _strnicmp"},
        {"api-ms-win-crt-convert-l1-1-0.dll","atoi atof strtod"},
        {"api-ms-win-crt-math-l1-1-0.dll","floor ceil _CIatan2 _CIcosh _CIsinh _CItanh"},
        {NULL,NULL}
    };
    for(int i=0;pairs[i][0];i++) {
        char names[192],*save=NULL;
        strcpy(names,pairs[i][1]);
        for(char *s=strtok_r(names," ",&save);s;s=strtok_r(NULL," ",&save))
            alias(pairs[i][0],s,s);
    }
}
