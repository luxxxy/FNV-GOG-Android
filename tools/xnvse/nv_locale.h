#define LOCALE_DLL "api-ms-win-crt-locale-l1-1-0.dll"
static uint32_t locales;
SHIM(codepage) { RETC(0); } /* CP_ACP in the default C locale */
SHIM(names) { RETC(locales); }
SHIM(time64) {
    int64_t now=time(NULL);
    if(ARG(0)) memcpy(MEM+ARG(0),&now,8);
    c->r[2]=(uint64_t)now>>32;
    RETC(now);
}
SHIM(ctime64) {
    static _Thread_local uint32_t buffer;
    if(!ARG(0)) RETC(0);
    int64_t value;
    memcpy(&value,MEM+ARG(0),8);
    time_t t=value;
    if(!buffer) buffer=gmalloc(32);
    RETC(ctime_r(&t,GSTR(buffer))?buffer:0);
}
SHIM(ansi) { RET(1,0); }
static const ShimDef locale_shims[]={
    {"kernel32","AreFileApisANSI",shim_ansi},
    {LOCALE_DLL,"___lc_codepage_func",shim_codepage},
    {LOCALE_DLL,"___lc_collate_cp_func",shim_codepage},
    {LOCALE_DLL,"___lc_locale_name_func",shim_names},
    {"api-ms-win-crt-time-l1-1-0.dll","_time64",shim_time64},
    {"api-ms-win-crt-time-l1-1-0.dll","_ctime64",shim_ctime64},
    {NULL,NULL,NULL}
};
