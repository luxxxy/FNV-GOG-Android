#define TEST_DLL "nvse_stewie_tweaks.dll"
#define PLUGIN_BASE 0xe000000u
SHIM(plugin_lock) { RETC(pthread_mutex_lock(&sync_for(ARG(0))->gate)?3:0); }
SHIM(plugin_unlock) { RETC(pthread_mutex_unlock(&sync_for(ARG(0))->gate)?3:0); }
SHIM(random_device) {
    unsigned v;
    FILE *f=fopen("/dev/urandom","rb");
    if(!f || fread(&v,1,sizeof v,f)!=sizeof v) rt_fatal("random_device failed");
    fclose(f);
    RETC(v);
}

#include <sys/stat.h>
SHIM(plugin_mkdir) {
 char host[1024]={0};
 rt_host_path(GSTR(ARG(0)),host,sizeof host);
 LOG("Plugin mkdir %s",host);
 if(!host[0] || host[0]=='/' || strstr(host,"..")) RETC(-1);
 RETC(mkdir(host,0700));
}
SHIM(plugin_ticks) {
 struct timespec t;
 clock_gettime(CLOCK_MONOTONIC,&t);
 uint64_t ticks=(uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;
 c->r[2]=ticks>>32; RET(ticks,0);
}
SHIM(plugin_try) { RET(!pthread_rwlock_tryrdlock(&sync_for(ARG(0))->rw),1); }

SHIM(plugin_split) {
 if(!ARG(0)) RETC(EINVAL);
 const char *path=GSTR(ARG(0)),*dir=path+(path[0]&&path[1]==':'?2:0),*file=dir,*ext=NULL;
 for(const char *p=dir;*p;p++) {
   if(*p=='/' || *p==92) {file=p+1;ext=NULL;}
   else if(*p=='.') ext=p;
 }
 const char *end=path+strlen(path);
 const char *parts[]={path,dir,file,ext?ext:end,end};
 int err=0;
 for(unsigned i=0;i<4;i++){
    uint32_t dst=ARG(1+i*2),n=ARG(2+i*2);
    if(!dst != !n) err=EINVAL;
    else if(dst && parts[i+1]-parts[i]>=n && !err) err=ERANGE;
 }
 for(unsigned i=0;i<4;i++){
    uint32_t dst=ARG(1+i*2);
    if(!dst || !ARG(2+i*2)) continue;
    size_t len=err?0:parts[i+1]-parts[i];
    memmove(GSTR(dst),parts[i],len); M8(dst+len)=0;
 }
 RETC(err);
}

/* Both pinned DLLs are already mapped in image layout. */
static uint32_t known_plugin(const char *s) {
 const char *name=s;
 for(;*s;s++) if(*s==92 || *s=='/') name=s+1;
 return !strcasecmp(name,TEST_DLL)?PLUGIN_BASE:!strcasecmp(name,"kNVSE.dll")?0xf000000u:0;
}
SHIM(plugin_load) { RET(known_plugin(GSTR(ARG(0))),3); }
SHIM(plugin_map) {
 uint32_t b=known_plugin(GSTR(ARG(0))),m=ARG(2);
 if(!b || !m) RET(0,5);
 uint32_t nt=b+M32(b+60);
 memset(MEM+m,0,48);
 M32(m)=ARG(0);M32(m+8)=b;M32(m+12)=nt;
 M32(m+20)=M16(nt+6); M32(m+24)=nt+24+M16(nt+20);
 M32(m+28)=M16(nt+22); M32(m+44)=M32(nt+80);
 RET(1,5);
}
SHIM(plugin_unmap) { RET((M32(ARG(0)+8)==PLUGIN_BASE || M32(ARG(0)+8)==0xf000000u),1); }
static uint32_t mapped_addr(uint32_t b,uint32_t rva) {
 if((b!=PLUGIN_BASE && b!=0xf000000u) || !rva || rva>=M32(b+M32(b+60)+80)) return 0;
 return b+rva;
}
SHIM(plugin_rva) { RET(mapped_addr(ARG(1),ARG(2)),4); }
SHIM(plugin_dir) {
 uint32_t b=ARG(0),idx=ARG(2);
 if((b!=PLUGIN_BASE && b!=0xf000000u) || idx>=16) RET(0,4);
 uint32_t e=b+M32(b+60)+120+idx*8;
 if(ARG(3)) M32(ARG(3))=M32(e+4);
 RET(mapped_addr(b,M32(e)),4);
}

SHIM(plugin_module) {
 uint32_t flags=ARG(0),p=ARG(1),out=ARG(2);
 if(!out) RET(0,3);
 uint32_t b=0;
 if(flags&4) {
   if(p>=PLUGIN_BASE && p-PLUGIN_BASE<M32(PLUGIN_BASE+M32(PLUGIN_BASE+60)+80)) b=PLUGIN_BASE;
   else if(p>=0xf000000u && p-0xf000000u<M32(0xf000000u+M32(0xf00003cu)+80)) b=0xf000000u;
   else if(p>=0x400000 && p<0x14089e4) b=0x400000;
 } else b=p?known_plugin(GSTR(p)):0x400000;
 M32(out)=b; RET(b!=0,3);
}
SHIM(plugin_strlen) { RET(ARG(0)?strlen(GSTR(ARG(0))):0,1); }

/* One fiber per thread. Guest fiber switching is unsupported. */
/* Indices and callbacks are process-wide. Only values belong to the
 * calling thread. Odd generations are live, even generations are free.
 * Reusing an index must not expose values left behind in other threads. */
static pthread_mutex_t fls_lock=PTHREAD_MUTEX_INITIALIZER;
static uint32_t fls_generation[128],fls_cb[128];
static _Thread_local uint32_t fls_data[128],fls_seen[128];
static uint32_t fls_current(unsigned i) {
 return i<128 ? __atomic_load_n(&fls_generation[i],__ATOMIC_ACQUIRE) : 0;
}
SHIM(fls_alloc) {
 uint32_t cb=ARG(0),idx=UINT32_MAX;
 pthread_mutex_lock(&fls_lock);
 for(unsigned i=1;i<128;i++) {
   uint32_t gen=fls_current(i);
   if(gen&1) continue;
   fls_cb[i]=cb;
   __atomic_store_n(&fls_generation[i],gen+1,__ATOMIC_RELEASE);
   idx=i;
   break;
 }
 pthread_mutex_unlock(&fls_lock);
 if(idx==UINT32_MAX) rt_set_last_error(c,8);
 RET(idx,1);
}
SHIM(fls_set) {
 unsigned i=ARG(0);
 uint32_t gen=fls_current(i);
 if(!(gen&1)) {rt_set_last_error(c,87); RET(0,2);}
 fls_seen[i]=gen;
 fls_data[i]=ARG(1); RET(1,2);
}
SHIM(fls_get) {
 unsigned i=ARG(0);
 uint32_t gen=fls_current(i);
 if(!(gen&1)) {rt_set_last_error(c,87); RET(0,1);}
 rt_set_last_error(c,0);
 RET(fls_seen[i]==gen ? fls_data[i] : 0,1);
}
SHIM(fls_free) {
 unsigned i=ARG(0);
 pthread_mutex_lock(&fls_lock);
 uint32_t gen=fls_current(i);
 if(!(gen&1)) {
   pthread_mutex_unlock(&fls_lock);
   rt_set_last_error(c,87); RET(0,1);
 }
 uint32_t value=fls_seen[i]==gen ? fls_data[i] : 0,cb=fls_cb[i];
 __atomic_store_n(&fls_generation[i],gen+1,__ATOMIC_RELEASE);
 pthread_mutex_unlock(&fls_lock);
 if(cb && value) rt_invoke(c,cb,1,&value);
 RET(1,1);
}
SHIM(try_ex) { RET(!pthread_rwlock_trywrlock(&sync_for(ARG(0))->rw),1); }
static const ShimDef plugin_shims[]={
    {"MSVCP140","_Mtx_lock",shim_plugin_lock},
    {"MSVCP140","_Mtx_unlock",shim_plugin_unlock},
    {"MSVCP140","?_Random_device@std@@YAIXZ",shim_random_device},
    {"api-ms-win-crt-filesystem-l1-1-0","_mkdir",shim_plugin_mkdir},
    {"kernel32","GetTickCount64",shim_plugin_ticks},
    {"kernel32","TryAcquireSRWLockShared",shim_plugin_try},
    {"api-ms-win-crt-filesystem-l1-1-0","_splitpath_s",shim_plugin_split},
    {"kernel32","LoadLibraryExA",shim_plugin_load},
    {"imagehlp","MapAndLoad",shim_plugin_map},
    {"imagehlp","UnMapAndLoad",shim_plugin_unmap},
    {"imagehlp","ImageRvaToVa",shim_plugin_rva},
    {"imagehlp","ImageDirectoryEntryToData",shim_plugin_dir},
    {"kernel32","GetModuleHandleExA",shim_plugin_module},
    {"kernel32","lstrlenA",shim_plugin_strlen},
    {"kernel32","FlsAlloc",shim_fls_alloc},
    {"kernel32","FlsFree",shim_fls_free},
    {"kernel32","FlsGetValue",shim_fls_get},
    {"kernel32","FlsSetValue",shim_fls_set},
    {"kernel32","TryAcquireSRWLockExclusive",shim_try_ex},
    {NULL,NULL,NULL}
};
